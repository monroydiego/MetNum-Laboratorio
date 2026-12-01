// Consolas del sector de Integración: el problema se plantea como la integral definida que hay que integrar,
// escrita con KaTeX. Los límites de integración (a y b) NO se entregan como datos sueltos: el jugador los
// deduce de la integral. Solo presentación: no cambia la entrada que se envía al servidor.
import { Sigma } from 'lucide-react';
import { Latex } from './Latex';

/** Métodos del sector de Integración cuya entrada es f(x), a, b y n. */
export const SLUGS_INTEGRAL = new Set(['trapezoidal', 'newton-cotes-cerradas', 'newton-cotes-abiertas', 'simpson-1-3', 'simpson-3-8']);

/** Campos que se muestran dentro de la integral (y por eso se ocultan del formulario). */
export const CAMPOS_EN_INTEGRAL = new Set(['funcion', 'a', 'b']);

interface Props {
  entrada: Record<string, unknown>;
  /** Consolas del juego: aviso de integrar primero y deducir los límites. Modo profesor: solo la integral. */
  variante?: 'consola' | 'profesor';
}

export function IntegralProblema({ entrada, variante = 'consola' }: Props) {
  const funcion = String(entrada.funcion ?? '');
  const a = String(entrada.a ?? '');
  const b = String(entrada.b ?? '');
  const tex = `\\int_{${limiteALatex(a)}}^{${limiteALatex(b)}} ${integrandoALatex(funcion)} \\, dx`;

  return (
    <div className="flex flex-col gap-3">
      {variante === 'consola' ? (
        <p className="m-0 flex items-start gap-2 rounded-xl border-[length:var(--trazo-medio)] border-tinta bg-ambar-2/15 px-3 py-2 text-sm text-tinta shadow-tinta-sm">
          <Sigma size={18} className="mt-0.5 shrink-0" aria-hidden />
          <span>
            <strong className="font-display font-normal">Primero integra lo que se te otorga.</strong> Los límites de integración no se te dan por
            separado: dedúcelos de la integral y después aplica el método del libro.
          </span>
        </p>
      ) : (
        <h3 className="m-0 flex items-center gap-2 text-xl">
          <Sigma size={20} className="shrink-0" aria-hidden /> Integral a resolver
        </h3>
      )}
      <div
        className="overflow-x-auto rounded-lg border-[length:var(--trazo-medio)] border-tinta bg-papel px-4 py-5 text-center text-2xl text-tinta shadow-tinta-sm sm:text-3xl"
        role="math"
        aria-label={`Integral de ${funcion} con respecto a x`}
      >
        <Latex latex={tex} display />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------
// f(x) en texto (como la escribe el generador: "x^3 e^x", "sen(2x) + 3x^3", "1/(1+x^2)") → LaTeX.
// ---------------------------------------------------------------------------------------------

const FUNCIONES: Record<string, (arg: string) => string> = {
  sen: (x) => `\\operatorname{sen}${x}`,
  sin: (x) => `\\operatorname{sen}${x}`,
  cos: (x) => `\\cos${x}`,
  tan: (x) => `\\tan${x}`,
  tg: (x) => `\\operatorname{tg}${x}`,
  ctg: (x) => `\\operatorname{ctg}${x}`,
  cot: (x) => `\\cot${x}`,
  sec: (x) => `\\sec${x}`,
  csc: (x) => `\\csc${x}`,
  ln: (x) => `\\ln${x}`,
  log: (x) => `\\log${x}`,
};
const NOMBRES = ['sqrt', 'exp', 'abs', ...Object.keys(FUNCIONES)].sort((p, q) => q.length - p.length);

type Token = { t: 'num' | 'id' | 'fn' | 'op'; v: string };

/** Nodo ya convertido: `tex` para mostrarlo en su sitio; `crudo` (grupos entre paréntesis) sin los paréntesis. */
interface Nodo {
  tex: string;
  crudo?: string;
  suma?: boolean;
  num?: boolean;
}

function tokenizar(s: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  const texto = s.replace(/\*\*/g, '^').replace(/[·×]/g, '*').replace(/−/g, '-');
  while (i < texto.length) {
    const c = texto[i];
    if (/\s/.test(c)) {
      i++;
      continue;
    }
    const num = /^\d+(\.\d+)?|^\.\d+/.exec(texto.slice(i));
    if (num) {
      tokens.push({ t: 'num', v: num[0] });
      i += num[0].length;
      continue;
    }
    if (/[a-zA-Z]/.test(c)) {
      const resto = texto.slice(i).toLowerCase();
      const fn = NOMBRES.find((n) => resto.startsWith(n));
      if (fn) {
        tokens.push({ t: 'fn', v: fn });
        i += fn.length;
      } else if (resto.startsWith('pi')) {
        tokens.push({ t: 'id', v: '\\pi' });
        i += 2;
      } else {
        tokens.push({ t: 'id', v: c });
        i++;
      }
      continue;
    }
    if ('+-*/^()'.includes(c)) {
      tokens.push({ t: 'op', v: c });
      i++;
      continue;
    }
    throw new Error(`Símbolo no reconocido: ${c}`);
  }
  return tokens;
}

function convertir(s: string): Nodo {
  const tk = tokenizar(s);
  let p = 0;
  const ver = () => tk[p];
  const esOp = (v: string) => tk[p]?.t === 'op' && tk[p].v === v;

  function expresion(): Nodo {
    let tex = termino().tex;
    let suma = false;
    while (esOp('+') || esOp('-')) {
      const op = tk[p++].v;
      tex += ` ${op} ${termino().tex}`;
      suma = true;
    }
    return { tex, suma };
  }

  function termino(): Nodo {
    let izq = unario();
    for (;;) {
      if (esOp('/')) {
        p++;
        const der = unario();
        izq = { tex: `\\frac{${izq.crudo ?? izq.tex}}{${der.crudo ?? der.tex}}` };
      } else if (esOp('*') || (ver() && (ver().t !== 'op' || ver().v === '('))) {
        if (esOp('*')) p++;
        const der = potencia();
        const sep = der.num || /^\d/.test(der.tex) ? ' \\cdot ' : ' ';
        izq = { tex: `${envolverSuma(izq)}${sep}${envolverSuma(der)}` };
      } else return izq;
    }
  }

  function unario(): Nodo {
    if (esOp('-')) {
      p++;
      return { tex: `-${envolverSuma(unario())}` };
    }
    if (esOp('+')) p++;
    return potencia();
  }

  function potencia(): Nodo {
    const base = primario();
    if (!esOp('^')) return base;
    p++;
    const exp = esOp('-') ? (p++, { tex: `-${primario().tex}` }) : primario();
    const texBase = base.crudo !== undefined || base.num || /^[a-zA-Z]$|^\\pi$/.test(base.tex) ? base.tex : `\\left(${base.tex}\\right)`;
    return { tex: `${texBase}^{${exp.crudo ?? exp.tex}}` };
  }

  function primario(): Nodo {
    const t = tk[p++];
    if (!t) throw new Error('Expresión incompleta');
    if (t.t === 'num') return { tex: t.v, num: true };
    if (t.t === 'id') return { tex: t.v };
    if (t.t === 'fn') {
      const arg = esOp('(') ? primario() : potencia();
      const dentro = arg.crudo ?? arg.tex;
      if (t.v === 'sqrt') return { tex: `\\sqrt{${dentro}}` };
      if (t.v === 'exp') return { tex: `e^{${dentro}}` };
      if (t.v === 'abs') return { tex: `\\left|${dentro}\\right|` };
      return { tex: FUNCIONES[t.v](arg.crudo !== undefined ? `\\left(${dentro}\\right)` : ` ${dentro}`) };
    }
    if (t.v === '(') {
      const dentro = expresion();
      if (!esOp(')')) throw new Error('Falta cerrar un paréntesis');
      p++;
      return { tex: `\\left(${dentro.tex}\\right)`, crudo: dentro.tex };
    }
    throw new Error(`Operador inesperado: ${t.v}`);
  }

  const r = expresion();
  if (p < tk.length) throw new Error('Sobran símbolos');
  return r;
}

function envolverSuma(n: Nodo): string {
  return n.suma ? `\\left(${n.tex}\\right)` : n.tex;
}

function textoLiteral(s: string): string {
  return `\\text{${s.replace(/[\\{}^_$#&%~]/g, (c) => (c === '\\' ? '\\textbackslash{}' : c === '^' ? '\\textasciicircum{}' : c === '~' ? '\\textasciitilde{}' : `\\${c}`))}}`;
}

/** Integrando listo para ir tras ∫: entre paréntesis si es una suma (∫ (1 − x²) dx). */
function integrandoALatex(funcion: string): string {
  try {
    const n = convertir(funcion);
    return n.suma ? `\\left(${n.tex}\\right)` : n.tex;
  } catch {
    return `\\left(${textoLiteral(funcion)}\\right)`;
  }
}

function limiteALatex(limite: string): string {
  try {
    return convertir(limite).tex;
  } catch {
    return textoLiteral(limite);
  }
}
