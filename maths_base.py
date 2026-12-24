"""Socle des solveurs : lecture des expressions, mise en forme, graphiques."""

from __future__ import annotations
import journal

import racines

import json
import math
import numpy as np
import re
import sympy as sp
import unicodedata
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)
from typing import (
    Any,
)


TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)


_SYM_X = sp.Symbol("x", real=True)


_SYM_Y = sp.Symbol("y", real=True)


_SYM_N = sp.Symbol("n", integer=True, nonnegative=True)


_SYM_T = sp.Symbol("t", real=True)


_SYM_K = sp.Symbol("k", real=True)


_LOCALS_BASE: dict[str, Any] = {
    "x": _SYM_X,
    "y": _SYM_Y,
    "n": _SYM_N,
    "t": _SYM_T,
    "k": _SYM_K,
    "pi": sp.pi,
    "e": sp.E,
    "E": sp.E,
    "oo": sp.oo,
    "inf": sp.oo,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "asin": sp.asin,
    "arcsin": sp.asin,
    "acos": sp.acos,
    "arccos": sp.acos,
    "atan": sp.atan,
    "arctan": sp.atan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "exp": sp.exp,
    "log": sp.log,
    "ln": sp.log,
    "log10": lambda v: sp.log(v, 10),
    "sqrt": sp.sqrt,
    "racine": sp.sqrt,
    "abs": sp.Abs,
    "Abs": sp.Abs,
    "floor": sp.floor,
    "ceil": sp.ceiling,
    "factorial": sp.factorial,
}


def _sans_accents(texte: str) -> str:
    norm = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def _normaliser_expr(expr: str, virgule_decimale: bool = True) -> str:
    s = expr.strip()
    s = (
        s.replace("−", "-")
        .replace("–", "-")
        .replace("×", "*")
        .replace("·", "*")
        .replace("÷", "/")
        .replace("π", "pi")
        .replace("²", "^2")
        .replace("³", "^3")
        .replace("∞", "oo")
        .replace("infini", "oo")
    )
    if virgule_decimale:
        s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    s = re.sub(r"\be\^([a-zA-Z0-9_().+-]+)", r"exp(\1)", s)
    s = re.sub(r"\b(\d+(?:\.\d+)?)e\b", r"\1*e", s)
    return s


_MOTS_COURTS_FRANCAIS = frozenset(
    "au ce de du en et il je la le ma me ne on ou sa se si ta te tu un va".split()
)


def _refuser_texte(expr: str, noms: dict[str, Any]) -> None:
    """Leve une erreur si l'« expression » est en fait une phrase.

    Sans ce controle, « l'integrale des oeuvres » devenait un produit de lettres.
    """
    for mot in re.findall(r"[^\W\d_]+", expr):
        if len(mot) == 1 and (mot.isascii() or "\u0370" <= mot <= "\u03ff"):
            continue
        if mot in noms or mot.lower() in noms or set(mot) <= set("xyztn"):
            continue
        if len(mot) == 2 and mot.isascii() and mot.lower() not in _MOTS_COURTS_FRANCAIS:
            continue  # ax, bx, xy...
        raise ValueError(f"Ce n'est pas une expression : {mot}")


def parser_expression(expr: str, extra_locals: dict[str, Any] | None = None) -> sp.Expr:
    """Parse une expression mathematique de maniere securisee."""
    propre = _normaliser_expr(expr, virgule_decimale=True)
    if not propre or len(propre) > 250:
        raise ValueError("Expression vide ou trop longue")
    if "__" in propre:
        raise ValueError("Expression non autorisee")
    loc = dict(_LOCALS_BASE)
    if extra_locals:
        loc.update(extra_locals)
    _refuser_texte(propre, loc)
    return parse_expr(
        propre,
        local_dict=loc,
        global_dict={
            "__builtins__": {},
            "Integer": sp.Integer,
            "Float": sp.Float,
            "Rational": sp.Rational,
            "Symbol": sp.Symbol,
        },
        transformations=TRANSFORMATIONS,
        evaluate=True,
    )


def _fmt_num(v: float, dec: int = 4) -> str:
    if abs(v) < 1e-10:
        return "0"
    if abs(v - round(v)) < 1e-9 and abs(v) < 1e12:
        return str(int(round(v)))
    s = f"{v:.{dec}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _fmt_sympy(expr: Any) -> str:
    try:
        s = str(sp.simplify(expr))
    except Exception:
        s = str(expr)
    s = s.replace("**", "^").replace("oo", "∞").replace("log(", "ln(")
    return s


def _fmt_exact_et_approx(expr: sp.Expr) -> str:
    exact = racines.vers_texte(_fmt_sympy(expr))
    try:
        val = complex(sp.N(expr, 12))
        if abs(val.imag) < 1e-10:
            approx = _fmt_num(val.real, 4)
            if exact != approx and not re.fullmatch(r"-?\d+(?:,\d+)?", exact):
                return f"`{exact}` (≈ `{approx}`)"
    except Exception as exc:
        journal.exception("maths_base_approximation", exc)
    return f"`{exact}`"


def _tex(expr: Any) -> str:
    """Ecriture LaTeX comprise par le rendu maison (formater_latex)."""
    try:
        s = sp.latex(expr)
    except Exception:
        return _fmt_sympy(expr)
    s = s.replace(r"\left", "").replace(r"\right", "")
    s = s.replace(r"\log", r"\ln")
    s = s.replace(" )", ")").replace("( ", "(")
    # \sin{(x)} -> \sin(x), sans toucher aux accolades de \frac ou des exposants
    s = re.sub(r"(\\(?:sin|cos|tan|ln|exp))\s*\{(\([^(){}]*\))\}", r"\1\2", s)
    s = re.sub(r"(?<=\d)\.(?=\d)", ",", s)
    return " ".join(s.split())


def _propre(expr: Any) -> Any:
    """Ramene un flottant quasi entier a un entier exact (2.0 -> 2)."""
    try:
        if getattr(expr, "is_number", False):
            v = complex(sp.N(expr, 15))
            if abs(v.imag) < 1e-12 and abs(v.real - round(v.real)) < 1e-10:
                return sp.Integer(int(round(v.real)))
            r = sp.nsimplify(expr, rational=True)
            if r.is_rational:
                return r
    except Exception as exc:
        journal.exception("maths_base_simplification", exc)
    return expr


def _tex_factorise(expr: Any) -> str:
    """Ecriture LaTeX factorisee, facteurs ranges dans l'ordre croissant."""
    try:
        coef, facteurs = sp.factor_list(expr)
    except Exception:
        return _tex(sp.factor(expr))
    morceaux = []
    if coef != 1:
        morceaux.append(_tex(coef))
    for base, expo in facteurs:
        morceaux.append("(" + _tex(base) + ")" + (f"^{{{expo}}}" if expo != 1 else ""))
    return " ".join(morceaux) if morceaux else _tex(expr)


def _valeurs_propres_simples(A: Any) -> dict | None:
    """Valeurs propres d'une matrice, seulement si leur ecriture reste lisible."""
    try:
        vp = A.eigenvals()
    except Exception:
        return None
    if any(len(_tex(val)) > 30 for val in vp):
        return None
    return vp


def _tex_matrice(M: Any) -> str:
    """Ecriture LaTeX d'une matrice (environnement pmatrix)."""
    corps = " \\\\ ".join(" & ".join(_tex(M[i, j]) for j in range(M.cols)) for i in range(M.rows))
    return "\\begin{pmatrix} " + corps + " \\end{pmatrix}"


def _deriver(expr: Any, var: sp.Symbol) -> Any:
    """Derivee, developpee quand le resultat reste un polynome."""
    d = sp.diff(expr, var)
    try:
        if d.is_polynomial(var) and sp.expand(expr) == expr:
            return sp.expand(d)
    except Exception as exc:
        journal.exception("maths_base_derivee", exc)
    return sp.simplify(d)


def _racine_carree_simple(terme: Any) -> Any:
    """Racine carree exacte d'un terme, ou None si elle ne s'ecrit pas simplement."""
    try:
        if terme.is_number:
            r = sp.sqrt(terme)
            return r if r.is_rational else None
        if terme.is_symbol:
            return terme
        if terme.is_Pow and terme.exp.is_Integer and terme.exp % 2 == 0:
            return sp.Pow(terme.base, terme.exp // 2)
        if terme.is_Mul:
            facteurs = []
            for fac in terme.args:
                r = _racine_carree_simple(fac)
                if r is None:
                    return None
                facteurs.append(r)
            return sp.Mul(*facteurs)
    except Exception:
        return None
    return None


def _tex_vers(val: Any) -> str:
    """Ecriture LaTeX d'une limite, avec le signe pour les infinis."""
    if val == sp.oo:
        return "+\\infty"
    if val == -sp.oo:
        return "-\\infty"
    return _tex(val)


def _par(expr: Any) -> str:
    """Ecriture LaTeX d'une valeur, entre parentheses si elle est negative."""
    t = _tex(expr)
    return f"({t})" if t.lstrip().startswith("-") else t


def _aff(tex: str) -> str:
    """Bloc de formule mis en valeur (ligne d'affichage)."""
    return "$$%s$$" % tex.strip()


def _math(expr: Any) -> str:
    """Valeur en ligne : exacte, suivie de l'arrondi quand il diffère."""
    exact = racines.vers_texte(_fmt_sympy(expr))
    try:
        val = complex(sp.N(expr, 12))
        if abs(val.imag) < 1e-10:
            arr = _fmt_num(val.real, 4)
            if arr != exact and not re.fullmatch(r"-?\d+(?:,\d+)?", exact):
                return f"${_tex(expr)}$ (≈ {arr})"
    except Exception as exc:
        journal.exception("maths_base_tex", exc)
    return f"${_tex(expr)}$"


def _bloc_graphique(spec: dict[str, Any]) -> str:
    return "```sigma-graph\n" + json.dumps(spec, ensure_ascii=False) + "\n```"


def _evaluer_grille(expr: sp.Expr, var: sp.Symbol, xs: np.ndarray) -> list[list[float | None]]:
    """Evalue une expression sur une grille numpy en coupant les discontinuites."""
    try:
        f = sp.lambdify(var, expr, modules=["numpy"])
        with np.errstate(all="ignore"):
            ys = f(xs)
        if np.isscalar(ys):
            ys = np.full_like(xs, float(ys), dtype=float)
        ys = np.asarray(ys, dtype=np.complex128)
    except Exception:
        out: list[float | None] = []
        for x in xs:
            try:
                val = complex(expr.subs(var, float(x)).evalf())
                if abs(val.imag) < 1e-7 and math.isfinite(val.real):
                    out.append(float(val.real))
                else:
                    out.append(None)
            except Exception:
                out.append(None)
        return [list(p) for p in zip(xs.tolist(), out)]

    valeurs: list[float | None] = []
    for y in ys:
        if abs(y.imag) < 1e-7 and np.isfinite(y.real) and abs(y.real) < 1e6:
            valeurs.append(float(y.real))
        else:
            valeurs.append(None)

    # Coupe les sauts verticaux brutaux (asymptotes comme 1/x ou tan(x))
    # en inserant None entre deux points dont la pente explose.
    y_valides = [abs(v) for v in valeurs if v is not None]
    echelle = float(np.percentile(y_valides, 90)) if y_valides else 10.0
    seuil_saut = max(25.0, echelle * 6.0)
    points: list[list[float | None]] = []
    for i, (x_val, y_val) in enumerate(zip(xs.tolist(), valeurs)):
        if (
            i > 0
            and y_val is not None
            and valeurs[i - 1] is not None
            and abs(y_val - valeurs[i - 1]) > seuil_saut
        ):
            points.append([float(x_val), None])
        points.append([float(x_val), y_val])
    return points


def _bornes_y(
    courbes: list[dict[str, Any]], points: list[dict[str, Any]] | None = None
) -> tuple[float, float]:
    ys: list[float] = []
    for c in courbes:
        for _, y in c.get("points", []):
            if y is not None and math.isfinite(y):
                ys.append(y)
    if points:
        for p in points:
            if math.isfinite(p["y"]):
                ys.append(p["y"])
    if not ys:
        return -5.0, 5.0
    arr = np.array(ys, dtype=float)
    q_low, q_high = float(np.percentile(arr, 4)), float(np.percentile(arr, 96))
    if q_high - q_low < 1e-6:
        return q_low - 2.0, q_high + 2.0
    marge = (q_high - q_low) * 0.18
    ymin, ymax = max(-1000.0, q_low - marge), min(1000.0, q_high + marge)
    if ymin > 0 and ymin < (ymax - ymin) * 0.35:
        ymin = 0.0
    if ymax < 0 and abs(ymax) < (ymax - ymin) * 0.35:
        ymax = 0.0
    return ymin, ymax


def _spec_courbes(
    titre: str,
    exprs: list[tuple[str, sp.Expr, str, bool]],
    xmin: float = -10.0,
    xmax: float = 10.0,
    points_remarquables: list[dict[str, Any]] | None = None,
    aires: list[dict[str, Any]] | None = None,
    lignes_h: list[dict[str, Any]] | None = None,
    var: sp.Symbol = _SYM_X,
) -> dict[str, Any]:
    xs = np.linspace(xmin, xmax, 260)
    courbes = []
    for label, expr, couleur, pointille in exprs:
        courbes.append(
            {
                "label": label,
                "couleur": couleur,
                "pointille": pointille,
                "points": _evaluer_grille(expr, var, xs),
            }
        )
    ymin, ymax = _bornes_y(courbes, points_remarquables)
    spec: dict[str, Any] = {
        "type": "courbes",
        "titre": titre,
        "xmin": float(xmin),
        "xmax": float(xmax),
        "ymin": float(ymin),
        "ymax": float(ymax),
        "courbes": courbes,
    }
    if points_remarquables:
        spec["points"] = points_remarquables
    if aires:
        spec["aires"] = aires
    if lignes_h:
        spec["lignes_h"] = lignes_h
    return spec


def _extraire_fonction(texte: str) -> tuple[str, sp.Symbol]:
    """Extrait l'expression et sa variable principale depuis une phrase."""
    t = re.sub(r"(?i)^\s*[a-z]\s*\(\s*([xt])\s*\)\s*=\s*", "", texte.strip())
    var = _SYM_T if re.search(r"\bt\b", t) and not re.search(r"\bx\b", t) else _SYM_X
    return t, var


def _detecter_variable(expr: sp.Expr) -> sp.Symbol:
    syms = sorted(expr.free_symbols, key=lambda s: s.name)
    for s in syms:
        if s.name in ("x", "t", "n"):
            return s
    return syms[0] if syms else _SYM_X
