"""Puerto (CAPA 1) para funciones matemáticas ingresadas por el usuario.

Los casos de uso reciben objetos que cumplen `FuncionUsuario`; la implementación con SymPy vive en
`infrastructure/math_parser.py`. Así `use_cases/` no depende de SymPy.
"""
from dataclasses import dataclass
from typing import Any, Protocol


class FuncionUsuario(Protocol):
    texto: str  # expresión tal como la escribió el usuario
    latex: str  # expresión en LaTeX

    def __call__(self, *valores: Any) -> Any:  # recibe y devuelve mpmath.mpf
        ...


class Derivable(FuncionUsuario, Protocol):
    def derivada(self) -> "FuncionUsuario": ...


@dataclass(frozen=True)
class IntegralExacta:
    """Integral definida resuelta de forma analítica (todo en LaTeX, salvo `valor`).

    `antiderivada` es None cuando f(x) no tiene antiderivada elemental (o no se halló a tiempo);
    en ese caso `en_a`, `en_b` y `exacto` también son None y `valor` es la integral numérica.
    """

    antiderivada: str | None  # ∫ f(x) dx sin la constante C
    en_b: str | None  # antiderivada evaluada en b (valor exacto)
    en_a: str | None  # antiderivada evaluada en a (valor exacto)
    exacto: str | None  # I exacta simplificada
    valor: Any  # mpmath.mpf con el valor de I


class IntegrableAnaliticamente(FuncionUsuario, Protocol):
    def integral_definida(self, a: str, b: str) -> IntegralExacta: ...


class ErrorMetodo(ValueError):
    """Error de datos de entrada o caso borde del método (se responde con HTTP 422)."""
