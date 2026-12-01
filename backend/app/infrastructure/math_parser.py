"""Evaluador seguro con SymPy (parse_expr con diccionario cerrado, sin eval/exec propios).

Acepta la notación del libro: `sen`, `tg`, `Ln`, `e^x`, `2x` (multiplicación implícita), `^` como potencia.
"""
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TiempoAgotado
from dataclasses import dataclass, field
from typing import Any

import mpmath
import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from app.domain.funciones import ErrorMetodo, IntegralExacta

_TRANSFORMACIONES = standard_transformations + (implicit_multiplication_application, convert_xor)

_FUNCIONES: dict[str, Any] = {
    "sen": sp.sin,
    "sin": sp.sin,
    "cos": sp.cos,
    "tg": sp.tan,
    "tan": sp.tan,
    "sec": sp.sec,
    "csc": sp.csc,
    "cot": sp.cot,
    "ctg": sp.cot,  # notación de las Actividades Fundamentales (context/OR)
    "ln": sp.log,
    "Ln": sp.log,
    "log": sp.log,
    "exp": sp.exp,
    "sqrt": sp.sqrt,
    "raiz": sp.sqrt,
    "abs": sp.Abs,
    "e": sp.E,
    "E": sp.E,
    "pi": sp.pi,
}

# sp.integrate puede tardar mucho con funciones raras (Modo profesor, datos libres): se le pone un límite.
_SEGUNDOS_INTEGRAL = 6
_HILOS_INTEGRAL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="integral")


def _latex(expr: sp.Expr) -> str:
    return sp.latex(expr, ln_notation=True)  # el libro escribe Ln, no log


def _limite(texto: str) -> sp.Expr:
    """a o b como número exacto: "2", "-1", "1/2", "0.25" → Rational; "pi" → π."""
    try:
        return sp.Rational(texto.strip())
    except (TypeError, ValueError):
        return sp.nsimplify(_parsear(texto, ()), rational=True)


_ELEMENTALES = (
    sp.exp, sp.log, sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc,
    sp.asin, sp.acos, sp.atan, sp.acot, sp.asec, sp.acsc,
    sp.sinh, sp.cosh, sp.tanh, sp.coth, sp.asinh, sp.acosh, sp.atanh, sp.acoth, sp.Abs,
)


def _antiderivada(expr: sp.Expr, x: sp.Symbol) -> sp.Expr | None:
    """∫ f(x) dx sin constante; None si no es elemental o no se obtuvo a tiempo."""
    futuro = _HILOS_INTEGRAL.submit(sp.integrate, expr, x)
    try:
        F = futuro.result(timeout=_SEGUNDOS_INTEGRAL)
    except TiempoAgotado:
        futuro.cancel()
        return None
    except Exception:  # noqa: BLE001 — SymPy no pudo integrar: se informa como no elemental
        return None
    if F.has(sp.Integral) or any(not isinstance(g, _ELEMENTALES) for g in F.atoms(sp.Function)):
        return None  # sin antiderivada elemental (SymPy daría erf, Si, Ei…: no se integra a mano)
    return sp.simplify(F) if sp.count_ops(F) > 40 else F


def _evaluar_en(F: sp.Expr, x: sp.Symbol, punto: sp.Expr, lado: str) -> sp.Expr:
    """F(punto); si queda indeterminado (p. ej. x Ln x en 0) se toma el límite por dentro de [a, b]."""
    valor = sp.simplify(F.subs(x, punto))
    if valor.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
        valor = sp.simplify(sp.limit(F, x, punto, lado))
    return valor


_PROHIBIDO = ("__", "import", "lambda", "exec", "eval", "open", ";", "[", "{")


def _parsear(texto: str, variables: tuple[str, ...], evaluar: bool = True) -> sp.Expr:
    limpio = texto.strip().replace("**", "^").replace("·", "*")
    if not limpio or len(limpio) > 300 or any(p in limpio for p in _PROHIBIDO):
        raise ErrorMetodo(f"Expresión no permitida: {texto!r}")
    simbolos = {v: sp.Symbol(v) for v in variables}
    try:
        expr = parse_expr(
            limpio,
            local_dict={**_FUNCIONES, **simbolos},
            global_dict={"Integer": sp.Integer, "Float": sp.Float, "Rational": sp.Rational,
                         "Symbol": sp.Symbol, "Function": sp.Function,
                         "Mul": sp.Mul, "Add": sp.Add, "Pow": sp.Pow},
            transformations=_TRANSFORMACIONES,
            evaluate=evaluar,
        )
    except Exception as exc:  # noqa: BLE001 — cualquier error de sintaxis se reporta igual
        raise ErrorMetodo(f"No se pudo interpretar la expresión {texto!r}") from exc
    if not isinstance(expr, sp.Expr):
        raise ErrorMetodo(f"La expresión {texto!r} no es una función matemática")
    sobrantes = {str(s) for s in expr.free_symbols} - set(variables)
    if sobrantes:
        raise ErrorMetodo(
            f"Variables no reconocidas en {texto!r}: {', '.join(sorted(sobrantes))}. "
            f"Usa solo: {', '.join(variables)}"
        )
    return expr


@dataclass
class FuncionSympy:
    """Implementa `domain.funciones.FuncionUsuario` / `Derivable`."""

    texto: str
    variables: tuple[str, ...]
    expr: sp.Expr = field(repr=False)
    latex: str = ""

    def __post_init__(self) -> None:
        if not self.latex:
            self.latex = sp.latex(self.expr, ln_notation=True)  # el libro escribe Ln, no log
        self._f = sp.lambdify([sp.Symbol(v) for v in self.variables], self.expr, modules="mpmath")

    def __call__(self, *valores: Any) -> Any:
        try:
            resultado = self._f(*valores)
        except ZeroDivisionError as exc:
            raise ErrorMetodo(f"División entre cero al evaluar {self.texto}") from exc
        return mpmath.mpf(resultado) if isinstance(resultado, (int, float)) else resultado

    def derivada(self, variable: str | None = None) -> "FuncionSympy":
        var = sp.Symbol(variable or self.variables[0])
        d = sp.diff(self.expr, var)
        return FuncionSympy(texto=str(d), variables=self.variables, expr=d)


    def integral_definida(self, a: str, b: str) -> IntegralExacta:
        """Integral definida de a a b: antiderivada, evaluación en b y en a, y valor exacto."""
        x = sp.Symbol(self.variables[0])
        lim_a, lim_b = _limite(a), _limite(b)
        try:
            numerica = mpmath.quad(lambda t: self(t), [mpmath.mpf(str(sp.N(lim_a, 50))), mpmath.mpf(str(sp.N(lim_b, 50)))])
        except (ErrorMetodo, ValueError, TypeError, ZeroDivisionError):
            numerica = None
        F = _antiderivada(self.expr, x)
        if F is None:
            if numerica is None or not mpmath.isfinite(numerica) or isinstance(numerica, mpmath.mpc):
                raise ErrorMetodo(f"La integral de {self.texto} de {a} a {b} no da un número real finito")
            return IntegralExacta(antiderivada=None, en_b=None, en_a=None, exacto=None, valor=numerica)
        Fb, Fa = _evaluar_en(F, x, lim_b, "-"), _evaluar_en(F, x, lim_a, "+")
        exacto = sp.simplify(Fb - Fa)
        numero = sp.N(exacto, 60)
        if not numero.is_real or not numero.is_finite:
            raise ErrorMetodo(f"La integral de {self.texto} de {a} a {b} no da un número real finito")
        valor = mpmath.mpf(str(numero))
        # F(b) − F(a) solo vale si f(x) es continua en [a, b] (p. ej. 1/x² de −1 a 1 daría −2): se contrasta.
        if numerica is None or isinstance(numerica, mpmath.mpc) or not mpmath.isfinite(numerica) or (
            abs(numerica - valor) > mpmath.mpf("1e-8") * max(1, abs(valor))
        ):
            raise ErrorMetodo(f"f(x) = {self.texto} no es continua en [{a}, {b}]: la integral no se puede evaluar así")
        return IntegralExacta(
            antiderivada=_latex(F), en_b=_latex(Fb), en_a=_latex(Fa), exacto=_latex(exacto), valor=valor
        )


def crear_funcion(texto: str, variables: tuple[str, ...] = ("x",)) -> FuncionSympy:
    expr = _parsear(texto, variables)
    try:
        # LaTeX con la forma que escribió el usuario (sin reordenar términos), como en el libro.
        latex = sp.latex(_parsear(texto, variables, evaluar=False), ln_notation=True, order="none")
    except ErrorMetodo:
        latex = ""
    return FuncionSympy(texto=texto, variables=variables, expr=expr, latex=latex)
