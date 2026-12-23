"""Derivees, integrales, limites, suites et etude de fonction."""

from __future__ import annotations

import math
import numpy as np
import re
import sympy as sp
from maths_base import (
    _SYM_N,
    _SYM_X,
    _aff,
    _bloc_graphique,
    _deriver,
    _detecter_variable,
    _extraire_fonction,
    _fmt_num,
    _fmt_sympy,
    _math,
    _propre,
    _sans_accents,
    _spec_courbes,
    _tex,
    _tex_vers,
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
        except Exception:
            pass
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
def _calculer_limite(question: str) -> str | None:
    q = question.strip().rstrip(" ?.")
    q_s = _sans_accents(q)
    if not re.search(r"\b(limites?|lim)\b", q_s):
        return None

    m = re.search(
        r"(?i)(?:limite(?:\s+de)?|lim)\s+(.+?)\s+(?:quand\s+[xt]\s+(?:tend\s+vers|->)|en|[xt]\s*->)\s*([^\s]+)$",
        q,
    )
    if not m:
        m2 = re.search(
            r"(?i)(?:limite|lim)\s+[xt]\s*(?:->|tend\s+vers)\s*([^\s]+)\s+(?:de\s+)?(.+)$",
            q,
        )
        if not m2:
            return None
        cible_txt, brut = m2.group(1), m2.group(2)
    else:
        brut, cible_txt = m.group(1), m.group(2)

    direction = None
    if cible_txt.endswith("+") and cible_txt not in ("+", "+oo", "+inf", "+infini"):
        direction = "+"
        cible_txt = cible_txt[:-1]
    elif cible_txt.endswith("-") and cible_txt not in ("-", "-oo", "-inf", "-infini"):
        direction = "-"
        cible_txt = cible_txt[:-1]

    try:
        expr_txt, var = _extraire_fonction(brut)
        f = parser_expression(expr_txt)
        cible = parser_expression(cible_txt)
    except Exception:
        return None
    var = _detecter_variable(f)

    v = var.name
    lignes: list[str] = []
    if direction:
        res = sp.limit(f, var, cible, dir=direction)
        cote = "à gauche" if direction == "-" else "à droite"
        lignes.extend(
            [
                f"La limite {cote} de ${_tex(f)}$ quand ${v} \\to {_tex(cible)}$ est **{_math(res)}**.",
                "",
                "On étudie le comportement de la fonction au voisinage de cette valeur :",
                "",
                _aff(f"{v} \\to {_tex(cible)} \\Rightarrow {_tex(f)} \\to {_tex(res)}"),
            ]
        )
        limite_val = res
    else:
        try:
            g = sp.limit(f, var, cible, dir="-")
            d = sp.limit(f, var, cible, dir="+")
            if g == d:
                lignes.extend(
                    [
                        f"La limite de ${_tex(f)}$ quand ${v} \\to {_tex(cible)}$ est **{_math(d)}**.",
                        "",
                        "On remplace, puis on lève l'indétermination éventuelle en simplifiant l'expression :",
                        "",
                        _aff(f"{v} \\to {_tex(cible)} \\Rightarrow {_tex(f)} \\to {_tex(d)}"),
                    ]
                )
                limite_val = d
            else:
                lignes.extend(
                    [
                        f"La fonction ${_tex(f)}$ n'a pas de limite en ${_tex(cible)}$ : "
                        "les limites à gauche et à droite sont différentes.",
                        "",
                        f"À gauche, quand ${v}$ tend vers ${_tex(cible)}$ par valeurs inférieures, "
                        f"on obtient **{_math(g)}**.",
                        "",
                        f"À droite, quand ${v}$ tend vers ${_tex(cible)}$ par valeurs supérieures, "
                        f"on obtient **{_math(d)}**.",
                    ]
                )
                limite_val = None
        except Exception:
            res = sp.limit(f, var, cible)
            lignes.extend(
                [
                    f"La limite de ${_tex(f)}$ quand ${v} \\to {_tex(cible)}$ est **{_math(res)}**.",
                    "",
                    _aff(f"{v} \\to {_tex(cible)} \\Rightarrow {_tex(f)} \\to {_tex(res)}"),
                ]
            )
            limite_val = res

    if cible == sp.oo:
        xmin, xmax = 0.0, 25.0
    elif cible == -sp.oo:
        xmin, xmax = -25.0, 0.0
    else:
        try:
            c_num = float(sp.N(cible))
            xmin, xmax = c_num - 4.0, c_num + 4.0
        except Exception:
            xmin, xmax = -5.0, 5.0

    lignes_h = []
    pts = []
    if limite_val is not None and limite_val not in (sp.oo, -sp.oo, sp.zoo):
        try:
            lv = float(sp.N(limite_val))
            if math.isfinite(lv):
                lignes_h.append({"y": lv, "label": f"L = {_fmt_num(lv, 3)}", "couleur": "#0f9d58"})
                if cible not in (sp.oo, -sp.oo):
                    pts.append({"x": float(sp.N(cible)), "y": lv, "label": f"L={_fmt_num(lv, 2)}"})
        except Exception:
            pass

    spec = _spec_courbes(
        f"Comportement de f({var}) vers {_fmt_sympy(cible)}",
        [(f"f({var})", f, "#3a6fd8", False)],
        xmin,
        xmax,
        points_remarquables=pts,
        lignes_h=lignes_h,
        var=var,
    )
    lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 5. Suites numeriques
# ---------------------------------------------------------------------------
def _etudier_suite(question: str) -> str | None:
    q = question.strip().rstrip(" ?.")
    q_s = _sans_accents(q)
    if not re.search(r"\b(suites?|u_?n|u\(n\)|u_?\{?n\+1\}?|u\(n\+1\))\b", q_s):
        return None

    # Suite recurrente: u0 = 1, u_{n+1} = 0.5*u_n + 2
    m_rec = re.search(
        r"(?i)u[_(\s]*0\)?\s*=\s*([^,;]+)[,;]\s*u[_(\s]*\{?n\s*\+\s*1\}?\)?\s*=\s*(.+)$",
        q,
    )
    if m_rec:
        u0_txt, rel_txt = m_rec.group(1).strip(), m_rec.group(2).strip()
        rel_norm = re.sub(r"(?i)u[_(\s]*\{?n\}?\)?", "x", rel_txt)
        try:
            u0 = float(sp.N(parser_expression(u0_txt)))
            g_expr = parser_expression(rel_norm)
        except Exception:
            return None
        valeurs = [u0]
        cur = u0
        for _ in range(12):
            try:
                nxt = float(sp.N(g_expr.subs(_SYM_X, cur)))
            except Exception:
                break
            if not math.isfinite(nxt) or abs(nxt) > 1e12:
                break
            valeurs.append(nxt)
            cur = nxt

        diffs = [valeurs[i + 1] - valeurs[i] for i in range(len(valeurs) - 1)]
        if diffs and all(d >= -1e-9 for d in diffs):
            sens = "croissante"
        elif diffs and all(d <= 1e-9 for d in diffs):
            sens = "décroissante"
        else:
            sens = "non monotone"

        g_txt = _tex(g_expr).replace("x", "u_n").strip()
        g_ell = _tex(g_expr).replace("x", "ℓ").strip()

        limite = None
        try:
            for p in sp.solve(sp.Eq(_SYM_X, g_expr), _SYM_X):
                if abs(complex(sp.N(p, 12)).imag) < 1e-9:
                    limite = _propre(sp.simplify(p))
                    break
        except Exception:
            limite = None

        raison = None
        if limite is not None:
            try:
                raison = sp.simplify(sp.diff(g_expr, _SYM_X).subs(_SYM_X, limite))
                if abs(complex(sp.N(raison, 12)).imag) > 1e-9:
                    raison = None
            except Exception:
                raison = None

        phrase = (
            f"La suite définie par $u_0 = {_fmt_num(u0)}$ et $u_{{n+1}} = {g_txt}$ est **{sens}**"
        )
        if limite is not None and raison is not None and abs(complex(sp.N(raison))) < 1:
            phrase += f" et converge vers **${_tex(limite)}$**."
        elif limite is not None and raison is not None:
            phrase += f" et **diverge** : le point fixe ${_tex(limite)}$ est répulsif."
        else:
            phrase += "."

        lignes = [phrase, "", "On calcule les premiers termes de la suite :", ""]
        lignes.append("| $n$ | $u_n$ |")
        lignes.append("| :---: | :---: |")
        for i, val in enumerate(valeurs[:11]):
            lignes.append(f"| {i} | {_fmt_num(val, 5)} |")

        if limite is not None:
            lignes.append("")
            lignes.append(
                "Si la suite converge, sa limite ℓ est le point fixe de la relation, "
                f"c'est-à-dire la solution de $\\ell = {g_ell}$ :"
            )
            lignes.append(_aff(f"\\ell = {g_ell} \\implies \\ell = {_tex(limite)}"))
            if raison is not None and abs(complex(sp.N(raison))) < 1:
                ecart = _fmt_num(u0 - float(sp.N(limite)), 5)
                lignes.append("")
                lignes.append(
                    f"À chaque étape, l'écart à la limite est multiplié par {_tex(raison)}, "
                    "inférieur à 1 en valeur absolue, donc la convergence est assurée :"
                )
                lignes.append(
                    _aff(f"u_n - {_tex(limite)} = {ecart} \\times {_tex(raison)}^n \\to 0")
                )

        spec = {
            "type": "suite",
            "titre": "Termes de la suite récurrente (u_n)",
            "points": [[i, v] for i, v in enumerate(valeurs)],
            "couleur": "#3a6fd8",
        }
        lignes.extend(["", _bloc_graphique(spec)])
        return "\n".join(lignes)

    # Suite explicite: u_n = ... ou suite (u_n =) ...
    m_exp = re.search(r"(?i)(?:u[_(\s]*n\)?\s*=\s*|suite\s*:?\s*(?:u[_(\s]*n\)?\s*=\s*)?)(.+)$", q)
    if not m_exp:
        return None
    expr_txt = m_exp.group(1).strip()
    try:
        u_expr = parser_expression(expr_txt)
    except Exception:
        return None
    var = _SYM_N if _SYM_N in u_expr.free_symbols else _detecter_variable(u_expr)

    valeurs: list[tuple[int, float]] = []
    for i in range(0, 13):
        try:
            v = complex(sp.N(u_expr.subs(var, i)))
            if abs(v.imag) < 1e-9 and math.isfinite(v.real):
                valeurs.append((i, float(v.real)))
        except Exception:
            pass
    if not valeurs:
        return None

    diffs = [valeurs[i + 1][1] - valeurs[i][1] for i in range(len(valeurs) - 1)]
    if diffs and all(d <= 1e-9 for d in diffs):
        sens = "décroissante"
    elif diffs and all(d >= -1e-9 for d in diffs):
        sens = "croissante"
    else:
        sens = "non monotone"

    try:
        lim = sp.limit(u_expr, var, sp.oo)
        if lim in (sp.zoo, sp.nan):
            lim = None
    except Exception:
        lim = None

    phrase = f"La suite $u_n = {_tex(u_expr)}$ est **{sens}**"
    if lim is not None:
        phrase += f" et tend vers **${_tex_vers(lim)}$** quand $n \\to +\\infty$."
    else:
        phrase += "."

    lignes = [
        phrase,
        "",
        "On calcule les premiers termes :",
        "",
        "| $n$ | $u_n$ |",
        "| :---: | :---: |",
    ]
    for i, v in valeurs[:10]:
        lignes.append(f"| {i} | {_fmt_num(v, 5)} |")

    if lim is not None:
        lignes.append("")
        lignes.append("On fait ensuite tendre $n$ vers $+\\infty$ dans l'expression :")
        lignes.append(_aff(f"\\lim_{{{var.name} \\to +\\infty}} u_n = {_tex_vers(lim)}"))

    spec = {
        "type": "suite",
        "titre": f"Suite u_n = {_fmt_sympy(u_expr)}",
        "points": [[i, v] for i, v in valeurs],
        "couleur": "#3a6fd8",
    }
    lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 8. Etude de fonction et trace
# ---------------------------------------------------------------------------
def _etudier_fonction(question: str) -> str | None:
    q = question.strip().rstrip(" ?.")
    q_s = _sans_accents(q)
    est_etude = bool(re.search(r"\b(etude|etudie[rz]?|variations?|tableau de variations?)\b", q_s))
    est_trace = bool(
        re.search(r"\b(trace[rz]?|dessine[rz]?|affiche[rz]?|graphe|graphique|courbe)\b", q_s)
    )
    est_fx = bool(re.match(r"(?i)^[fgh]\s*\(\s*[xt]\s*\)\s*=", q))
    if not (est_etude or est_trace or est_fx):
        return None

    brut = re.sub(
        r"(?i)^.*?\b(?:[eé]tude(?:\s+compl[eè]te)?(?:\s+de)?(?:\s+la\s+fonction)?|"
        r"[eé]tudie[rz]?(?:\s+la\s+fonction)?|tableau\s+de\s+variations(?:\s+de)?|"
        r"trace[rz]?|dessine[rz]?|affiche[rz]?|(?:le\s+)?graphe(?:\s+de)?|"
        r"(?:le\s+)?graphique(?:\s+de)?|(?:la\s+)?courbe(?:\s+de)?)\b\s*:?\s*",
        "",
        q,
    ).strip()

    # Intervalle optionnel: sur [-5, 5] ou sur [-5; 5]
    xmin, xmax = -6.0, 6.0
    m_dom = re.search(r"\s+sur\s*\[\s*([^,;]+)\s*[,;]\s*([^]]+)\s*\]$", brut, re.I)
    if m_dom:
        try:
            xmin = float(sp.N(parser_expression(m_dom.group(1))))
            xmax = float(sp.N(parser_expression(m_dom.group(2))))
            brut = brut[: m_dom.start()].strip()
        except Exception:
            pass

    expr_txt, var = _extraire_fonction(brut)
    try:
        f = parser_expression(expr_txt)
    except Exception:
        return None
    if not f.free_symbols:
        return None
    var = _detecter_variable(f)
    df = _deriver(f, var)

    # Parite
    parite = "ni paire ni impaire"
    try:
        f_neg = f.subs(var, -var)
        if sp.simplify(f_neg - f) == 0:
            parite = "paire (symétrique / axe $Oy$)"
        elif sp.simplify(f_neg + f) == 0:
            parite = "impaire (symétrique / origine $O$)"
    except Exception:
        pass

    pts: list[dict[str, Any]] = []
    reelles: list[float] = []
    pts_crit: list[tuple[float, float]] = []
    l_moins = l_plus = None
    y0 = None

    try:
        y0 = sp.simplify(f.subs(var, 0))
        if y0 in (sp.zoo, sp.nan, sp.oo, -sp.oo):
            y0 = None
    except Exception:
        y0 = None

    # Racines
    try:
        for r in sp.solve(f, var):
            v = complex(sp.N(r, 10))
            if abs(v.imag) < 1e-9 and math.isfinite(v.real):
                reelles.append(float(v.real))
                pts.append({"x": float(v.real), "y": 0.0, "label": f"({_fmt_num(v.real, 2)}; 0)"})
    except Exception:
        pass

    # Points critiques
    try:
        for c in sp.solve(df, var):
            vc = complex(sp.N(c, 10))
            if abs(vc.imag) < 1e-9 and math.isfinite(vc.real):
                yc = complex(sp.N(f.subs(var, vc.real), 10))
                if abs(yc.imag) < 1e-9 and math.isfinite(yc.real):
                    pts_crit.append((float(vc.real), float(yc.real)))
                    pts.append(
                        {
                            "x": float(vc.real),
                            "y": float(vc.real),
                            "label": f"Ext({_fmt_num(vc.real, 2)})",
                        }
                    )
    except Exception:
        pass

    # Limites aux infinis
    try:
        l_moins = sp.limit(f, var, -sp.oo)
        l_plus = sp.limit(f, var, sp.oo)
    except Exception:
        pass

    parite_court = parite.split(" (")[0]
    phrase = f"La fonction $f({var}) = {_tex(f)}$ est **{parite_court}**"

    # Sens de variation sur chaque intervalle separe par les points critiques
    bornes = sorted({cx for cx, _ in pts_crit})
    morceaux = []
    if bornes:
        jalons = [None] + bornes + [None]
        for i in range(len(jalons) - 1):
            gauche, droite = jalons[i], jalons[i + 1]
            if gauche is None and droite is None:
                continue
            if gauche is None:
                test = droite - 1.0
            elif droite is None:
                test = gauche + 1.0
            else:
                test = (gauche + droite) / 2.0
            try:
                signe = float(sp.N(df.subs(var, test)))
            except Exception:
                continue
            if abs(signe) < 1e-12:
                continue
            sens = "croissante" if signe > 0 else "décroissante"
            g_txt = "-∞" if gauche is None else _fmt_num(gauche, 3)
            d_txt = "+∞" if droite is None else _fmt_num(droite, 3)
            morceaux.append(f"{sens} sur ]{g_txt} ; {d_txt}[")
    else:
        try:
            signe = float(sp.N(df.subs(var, 1.0)))
            if signe > 0:
                morceaux.append("strictement croissante")
            elif signe < 0:
                morceaux.append("strictement décroissante")
        except Exception:
            pass
    if morceaux:
        if len(morceaux) == 1:
            phrase += ", " + morceaux[0]
        else:
            phrase += ", " + ", ".join(morceaux[:-1]) + " puis " + morceaux[-1]

    natures = []
    for cx, cy in sorted(pts_crit)[:5]:
        nature = "extremum"
        try:
            d2 = float(sp.N(sp.diff(f, var, 2).subs(var, cx)))
            if d2 > 0:
                nature = "minimum"
            elif d2 < 0:
                nature = "maximum"
        except Exception:
            pass
        natures.append(f"un {nature} en ${var} = {_fmt_num(cx, 3)}$ (où $f = {_fmt_num(cy, 3)}$)")
    if natures:
        phrase += ", avec " + " et ".join(natures)
    phrase += "."

    lignes = [
        phrase,
        "",
        "On dérive $f$, on étudie le signe de $f'$, puis on en déduit les variations :",
        _aff(f"f'({var}) = {_tex(df)}"),
    ]
    if pts_crit:
        valeurs_crit = " ; ".join(f"{var} = {_fmt_num(cx, 3)}" for cx, _ in sorted(pts_crit)[:5])
        lignes.append(_aff(f"f'({var}) = 0 \\iff {valeurs_crit}"))

    details = []
    if y0 is not None:
        details.append(f"Ordonnée à l'origine : $f(0) = {_tex(y0)}$.")
    if reelles:
        details.append(
            "Racines : "
            + " ; ".join(f"${var} = {_fmt_num(r, 3)}$" for r in sorted(reelles)[:6])
            + "."
        )
    if l_moins is not None and l_plus is not None:
        details.append(
            f"Limites : $f \\to {_tex_vers(l_moins)}$ en $-\\infty$ et "
            f"$f \\to {_tex_vers(l_plus)}$ en $+\\infty$."
        )
    if details:
        lignes.extend(["", " ".join(details)])

    if not m_dom and pts:
        xs_p = [p["x"] for p in pts]
        xmin = min(xmin, min(xs_p) - 2.0)
        xmax = max(xmax, max(xs_p) + 2.0)

    spec = _spec_courbes(
        f"Courbe de f({var}) = {_fmt_sympy(f)}",
        [(f"f({var})", f, "#3a6fd8", False), (f"f'({var})", df, "#ff6d00", True)],
        xmin,
        xmax,
        points_remarquables=pts[:10],
        var=var,
    )
    lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


# --- arithmetique elementaire : PGCD, PPCM, premiers, diviseurs ----------------
