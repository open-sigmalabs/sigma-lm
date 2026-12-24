"""Derivees, integrales, limites, suites et etude de fonction."""

from __future__ import annotations
import journal

import numpy as np
import re
import sympy as sp
from maths_base import (
    _aff,
    _bloc_graphique,
    _deriver,
    _detecter_variable,
    _extraire_fonction,
    _fmt_num,
    _math,
    _sans_accents,
    _spec_courbes,
    _tex,
    parser_expression,
)
from typing import (
    Any,
)


# ---------------------------------------------------------------------------
# 2. Derivees et tangentes
# ---------------------------------------------------------------------------
def _methode_derivee(f: sp.Expr, df: sp.Expr, var: sp.Symbol) -> tuple[str, str]:
    """Phrase de méthode + calcul détaillé, comme une correction rédigée."""
    v = var.name
    coeff, reste = f.as_coeff_Mul()
    if reste == var:
        avant = "" if coeff == 1 else _tex(coeff) + " "
        return (
            f"La fonction est linéaire, de pente constante ${_tex(coeff)}$ :",
            f"\\frac{{d}}{{d{v}}}({avant}{v}) = {_tex(coeff)}",
        )
    if (
        reste.is_Pow
        and reste.base == var
        and reste.exp.is_number
        and reste.exp.is_integer
        and reste.exp.is_positive
    ):
        n = int(reste.exp)
        avant = "" if coeff == 1 else _tex(coeff) + " "
        methode = (
            "On applique la règle de dérivation des puissances "
            f"$\\frac{{d}}{{d{v}}}({v}^n) = n\\,{v}^{{n-1}}$ avec $n = {n}$"
        )
        if coeff != 1:
            methode += f", en gardant le coefficient ${_tex(coeff)}$ devant"
        methode += " :"
        if coeff != 1:
            calcul = (
                f"\\frac{{d}}{{d{v}}}({avant}{v}^{{{n}}}) = {_tex(coeff)} \\cdot {n}\\,{v}^{{{n}-1}}"
                f" = {_tex(df)}"
            )
        else:
            calcul = f"\\frac{{d}}{{d{v}}}({v}^{{{n}}}) = {n}\\,{v}^{{{n}-1}} = {_tex(df)}"
        return methode, calcul

    fonctions = {str(a.func) for a in sp.preorder_traversal(f)}
    if fonctions & {"sin", "cos", "tan"}:
        methode = (
            "On utilise les dérivées des fonctions trigonométriques et, si besoin, "
            "la règle de la chaîne :"
        )
    elif fonctions & {"exp", "log"}:
        methode = (
            "On utilise les dérivées de l'exponentielle et du logarithme, puis la "
            "règle de la chaîne :"
        )
    elif f.is_Add:
        methode = "On dérive terme à terme, en appliquant les règles usuelles :"
    elif f.is_Mul:
        methode = "On applique la règle du produit $(uv)' = u'v + uv'$, puis on simplifie :"
    elif f.is_Pow:
        methode = "On applique la règle de la chaîne $\\frac{d}{dx}f(u) = u'\\,f'(u)$ :"
    else:
        methode = "On applique les règles usuelles de dérivation, puis on simplifie :"
    return methode, f"\\frac{{d}}{{d{v}}}({_tex(f)}) = {_tex(df)}"


def _calculer_derivee(question: str) -> str | None:
    q_s = _sans_accents(question)
    m_tan = re.search(
        r"tangente\s+(?:a|de)?\s*(.+?)\s+(?:en|au point)\s*(?:x\s*=\s*)?(-?\d+(?:[.,]\d+)?)",
        q_s,
    )
    m_der = re.search(
        r"(?:d[eé]riv[eé]e(?:\s+de)?|d[eé]rive|d/d[xt]|f'\(x\)\s*(?:pour|de|=)?)\s*:?\s*(.+)$",
        question.strip(),
        flags=re.IGNORECASE,
    )
    if not m_tan and not m_der:
        return None

    x0 = None
    if m_tan:
        brut = m_tan.group(1)
        x0 = float(m_tan.group(2).replace(",", "."))
    else:
        brut = m_der.group(1)
    brut = brut.strip(" ?.")
    expr_txt, var = _extraire_fonction(brut)
    # Enleve un eventuel "en x = 2" a la fin d'une demande de derivee
    m_pt = re.search(r"\s+(?:en|pour)\s+[xt]\s*=\s*(-?\d+(?:[.,]\d+)?)$", expr_txt, re.I)
    if m_pt and x0 is None:
        x0 = float(m_pt.group(1).replace(",", "."))
        expr_txt = expr_txt[: m_pt.start()].strip()

    try:
        f = parser_expression(expr_txt)
    except Exception:
        return None
    var = _detecter_variable(f)
    df = _deriver(f, var)
    d2f = _deriver(df, var)

    methode, calcul = _methode_derivee(f, df, var)
    v = var.name
    lignes = [
        f"La dérivée de ${_tex(f)}$ par rapport à ${v}$ est **${_tex(df)}$**.",
        "",
        methode,
        "",
        _aff(calcul),
        "",
        f"On dérive une seconde fois pour obtenir $f''({v}) = {_tex(d2f)}$.",
    ]

    courbes: list[tuple[str, sp.Expr, str, bool]] = [
        (f"f({var})", f, "#3a6fd8", False),
        (f"f'({var})", df, "#ff6d00", True),
    ]
    pts: list[dict[str, Any]] = []
    xmin, xmax = -6.0, 6.0

    if x0 is not None:
        y0 = sp.simplify(f.subs(var, sp.nsimplify(x0)))
        pente = sp.simplify(df.subs(var, sp.nsimplify(x0)))
        tangente = sp.simplify(pente * (var - sp.nsimplify(x0)) + y0)
        lignes.extend(
            [
                "",
                f"**Tangente au point $x_0 = {_fmt_num(x0)}$**",
                "",
                f"Le point de contact a pour ordonnée $f(x_0)$ = {_math(y0)} et la pente "
                f"vaut $f'(x_0)$ = {_math(pente)}, d'où l'équation de la tangente :",
                "",
                _aff(f"y = {_tex(tangente)}"),
            ]
        )
        courbes.append(("Tangente", tangente, "#0f9d58", False))
        try:
            pts.append(
                {
                    "x": float(x0),
                    "y": float(sp.N(y0)),
                    "label": f"({_fmt_num(x0, 2)}; {_fmt_num(float(sp.N(y0)), 2)})",
                }
            )
        except Exception as exc:
            journal.exception("maths_analyse_point", exc)
        xmin, xmax = x0 - 5.0, x0 + 5.0

    spec = _spec_courbes(
        f"f({var}) et sa dérivée f'({var})",
        courbes,
        xmin,
        xmax,
        points_remarquables=pts,
        var=var,
    )
    lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 3. Integrales et primitives
# ---------------------------------------------------------------------------
def _methode_integrale(f: sp.Expr, var: sp.Symbol) -> str:
    """Phrase de méthode pour le calcul de primitive."""
    v = var.name
    coeff, reste = f.as_coeff_Mul()
    if reste == var:
        return (
            f"On applique la règle d'intégration des puissances "
            f"$\\int {v}^n\\,d{v} = \\frac{{{v}^{{n+1}}}}{{n+1}} + C$ avec $n = 1$ :"
        )
    if reste.is_Pow and reste.base == var and reste.exp.is_number:
        n = reste.exp
        if n != -1:
            return (
                "On applique la règle d'intégration des puissances "
                f"$\\int {v}^n\\,d{v} = \\frac{{{v}^{{n+1}}}}{{n+1}} + C$ "
                f"avec $n = {_tex(n)}$ :"
            )
        return f"On reconnaît la dérivée du logarithme, $\\int \\frac{{1}}{{{v}}}\\,d{v} = \\ln({v}) + C$ :"
    fonctions = {str(a.func) for a in sp.preorder_traversal(f)}
    if fonctions & {"sin", "cos"}:
        return "On primitive les fonctions trigonométriques en utilisant leurs dérivées connues :"
    if fonctions & {"exp"}:
        return "On utilise le fait que l'exponentielle est sa propre primitive, à un coefficient près :"
    if f.is_Add:
        return "On intègre terme à terme, en appliquant les primitives usuelles :"
    return "On cherche une fonction dont la dérivée redonne l'intégrande :"


def _calculer_integrale(question: str) -> str | None:
    q = question.strip().rstrip(" ?.")
    q_s = _sans_accents(q)
    if not re.search(r"\b(integrale?|primitive)\b|∫", q_s):
        return None

    a_expr = b_expr = None
    # Forme: integrale de <expr> de <a> a <b>  / entre <a> et <b> / sur [a, b]
    m_bornes = re.search(
        r"(?i)(?:int[eé]grale(?:\s+de)?|primitive(?:\s+de)?|∫)\s+(.+?)\s+"
        r"(?:(?:de|entre)\s+([^\s]+)\s+(?:a|à|et)\s+([^\s]+)|"
        r"sur\s*\[\s*([^,;]+)\s*[,;]\s*([^]]+)\s*\])\s*(?:d[xt])?$",
        q,
    )
    if m_bornes:
        brut = m_bornes.group(1)
        a_txt = m_bornes.group(2) or m_bornes.group(4)
        b_txt = m_bornes.group(3) or m_bornes.group(5)
        try:
            a_expr = parser_expression(a_txt)
            b_expr = parser_expression(b_txt)
        except Exception:
            return None
    else:
        m_simple = re.search(
            r"(?i)(?:int[eé]grale(?:\s+de)?|primitive(?:\s+de)?|∫)\s*:?\s*(.+?)(?:\s+d[xt])?$",
            q,
        )
        if not m_simple:
            return None
        brut = m_simple.group(1)

    brut = re.sub(r"(?i)\s+d[xt]\s*$", "", brut).strip()
    expr_txt, var = _extraire_fonction(brut)
    try:
        f = parser_expression(expr_txt)
    except Exception:
        return None
    var = _detecter_variable(f)
    prim = sp.integrate(f, var)

    v = var.name
    lignes: list[str] = []
    if prim.has(sp.Integral):
        lignes.append(
            f"La primitive de ${_tex(f)}$ par rapport à ${v}$ ne s'exprime pas avec "
            "les fonctions élémentaires."
        )
    else:
        lignes.extend(
            [
                f"Une primitive de ${_tex(f)}$ par rapport à ${v}$ est **${_tex(prim)}$**, "
                "à une constante près.",
                "",
                _methode_integrale(f, var),
                "",
                _aff(f"\\int {_tex(f)}\\,d{v} = {_tex(prim)} + C"),
            ]
        )

    if a_expr is not None and b_expr is not None:
        val_exacte = sp.integrate(f, (var, a_expr, b_expr))
        try:
            a_num = float(sp.N(a_expr))
            b_num = float(sp.N(b_expr))
        except Exception:
            a_num, b_num = 0.0, 4.0
        if val_exacte.has(sp.Integral):
            # Fallback numerique
            f_num = sp.lambdify(var, f, modules=["numpy"])
            xs_num = np.linspace(a_num, b_num, 400)
            val_num = (
                float(np.trapezoid(f_num(xs_num), xs_num))
                if hasattr(np, "trapezoid")
                else float(np.trapz(f_num(xs_num), xs_num))
            )
            lignes.extend(
                [
                    "",
                    f"Sur $[{_tex(a_expr)} ; {_tex(b_expr)}]$, le calcul numérique donne :",
                    "",
                    _aff(
                        f"\\int_{{{_tex(a_expr)}}}^{{{_tex(b_expr)}}} {_tex(f)}\\,d{v} \\approx {_fmt_num(val_num, 5)}"
                    ),
                ]
            )
        else:
            prim_b = sp.simplify(prim.subs(var, b_expr))
            prim_a = sp.simplify(prim.subs(var, a_expr))
            lignes.extend(
                [
                    "",
                    f"Sur $[{_tex(a_expr)} ; {_tex(b_expr)}]$, on applique le théorème fondamental "
                    "en remplaçant dans la primitive :",
                    "",
                    _aff(
                        f"\\int_{{{_tex(a_expr)}}}^{{{_tex(b_expr)}}} {_tex(f)}\\,d{v} = "
                        f"\\left[ {_tex(prim)} \\right]_{{{_tex(a_expr)}}}^{{{_tex(b_expr)}}} = "
                        f"{_tex(prim_b)} - {_tex(prim_a)} = {_tex(val_exacte)}"
                    ),
                ]
            )
        lo, hi = min(a_num, b_num), max(a_num, b_num)
        marge = max(2.0, (hi - lo) * 0.6)
        spec = _spec_courbes(
            f"Aire sous f({var}) sur [{_fmt_num(lo, 2)}; {_fmt_num(hi, 2)}]",
            [(f"f({var})", f, "#3a6fd8", False)],
            lo - marge,
            hi + marge,
            aires=[{"courbe": 0, "a": lo, "b": hi, "couleur": "#3a6fd8"}],
            var=var,
        )
    else:
        courbes = [(f"f({var})", f, "#3a6fd8", False)]
        if not prim.has(sp.Integral):
            courbes.append((f"F({var})", prim, "#0f9d58", True))
        spec = _spec_courbes(f"f({var}) et sa primitive F({var})", courbes, -6.0, 6.0, var=var)

    lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 4. Limites
# ---------------------------------------------------------------------------
from maths_etude import (  # noqa: E402,F401
    _calculer_limite,
    _etudier_suite,
    _etudier_fonction,
)
