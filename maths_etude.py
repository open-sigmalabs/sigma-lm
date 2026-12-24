"""Limites, suites et etude de fonction pour maths_numworks."""

from __future__ import annotations
import journal

import math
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
        except Exception as exc:
            journal.exception("maths_etude_limite", exc)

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
        except Exception as exc:
            journal.exception("maths_etude_valeurs", exc)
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
        except Exception as exc:
            journal.exception("maths_etude_domaine", exc)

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
    except Exception as exc:
        journal.exception("maths_etude_parite", exc)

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
    except Exception as exc:
        journal.exception("maths_etude_racines", exc)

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
    except Exception as exc:
        journal.exception("maths_etude_critiques", exc)

    # Limites aux infinis
    try:
        l_moins = sp.limit(f, var, -sp.oo)
        l_plus = sp.limit(f, var, sp.oo)
    except Exception as exc:
        journal.exception("maths_etude_infinis", exc)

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
        except Exception as exc:
            journal.exception("maths_etude_variation", exc)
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
        except Exception as exc:
            journal.exception("maths_etude_nature", exc)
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
