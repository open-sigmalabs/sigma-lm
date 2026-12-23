"""Arithmetique, factorisation, calcul algebrique, equations et systemes."""

from __future__ import annotations

import racines

import math
import re
import sympy as sp
from maths_base import (
    _SYM_X,
    _SYM_Y,
    _aff,
    _bloc_graphique,
    _detecter_variable,
    _extraire_fonction,
    _fmt_num,
    _fmt_sympy,
    _racine_carree_simple,
    _sans_accents,
    _spec_courbes,
    _tex,
    _tex_factorise,
    parser_expression,
)
from typing import (
    Any,
)


# ---------------------------------------------------------------------------
# 0. Algebre : factorisation, developpement, valeurs exactes
# ---------------------------------------------------------------------------
_FONCTIONS_SIMPLES = {"sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "exp": sp.exp}


# « carrée » ecrit avec ou sans accent, avec une ou deux erreurs courantes
# (carre, caree, caré, carées...) reste une racine carrée.
_MOT_CARRE = re.compile(r"^c+a+r+[eéy]+r?[eéy]?s?$")


_MOT_CUBIQUE = re.compile(r"^c+u+b+i+[qk]+u*e?s?$")


def _est_mot_carre(mot: str) -> bool:
    return bool(_MOT_CARRE.fullmatch(_sans_accents(mot).lower()))


def _est_mot_cubique(mot: str) -> bool:
    return bool(_MOT_CUBIQUE.fullmatch(_sans_accents(mot).lower()))


_ORDRES = {
    "quatrieme": 4,
    "cinquieme": 5,
    "sixieme": 6,
    "septieme": 7,
    "huitieme": 8,
    "neuvieme": 9,
    "dixieme": 10,
    "onzieme": 11,
    "douzieme": 12,
}


def _indice_ordinal(mot: str) -> int | None:
    """« quatrieme », « 4eme », « 4e » -> 4 (ou None si ce n'est pas un indice)."""
    m = _sans_accents(mot).lower()
    if m in _ORDRES:
        return _ORDRES[m]
    if re.fullmatch(r"\d{1,2}(?:e|eme|ieme)", m):
        n = int(re.match(r"\d+", m).group(0))
        if 2 <= n <= 20:
            return n
    return None


def _evaluer_simple(brut: str):
    """Evalue une petite expression ecrite en francais. Retourne (valeur, texte)."""
    t = brut.strip().rstrip(" ?.=").strip().lower()
    t = t.replace(" au carre", "^2").replace(" au cube", "^3")
    t = re.sub(r"\bpuissance\s+", "^", t)
    t = re.sub(r"\bmultiplie\s+par\b|\bfois\b", "*", t)
    t = re.sub(r"\bdivise\s+par\b", "/", t)
    try:
        m = re.fullmatch(r"(?:l[a']\s*)?racine\s+(.+)", t)
        if m:
            # le mot qui suit decide : « cubique » ou « carree » (mal ecrit compris)
            mots = m.group(1).split()
            indice = 2
            if mots and _est_mot_cubique(mots[0]):
                indice, mots = 3, mots[1:]
            elif mots and _est_mot_carre(mots[0]):
                mots = mots[1:]
            elif mots and _indice_ordinal(mots[0]):
                indice, mots = _indice_ordinal(mots[0]), mots[1:]
            if mots and _sans_accents(mots[0]) in ("de", "d", "du"):
                mots = mots[1:]
            corps = " ".join(mots).strip()
            if not corps:
                return None
            e = parser_expression(corps)
            if e.is_number:
                e = sp.nsimplify(e)  # 0,25 devient 1/4 : la racine reste exacte
            if indice == 2:
                return sp.sqrt(e), "\\sqrt{%s}" % _fmt_sympy(e)
            return sp.Pow(e, sp.Rational(1, indice)), "\\sqrt[%d]{%s}" % (indice, _fmt_sympy(e))
        m = re.fullmatch(r"(?:log(?:arithme)?(?:\s+decimal)?|log10)\s*(?:de\s+)?(.+)", t)
        if m:
            e = parser_expression(m.group(1))
            return sp.log(e, 10), "\\log(%s)" % _fmt_sympy(e)
        m = re.fullmatch(r"ln\s*(?:de\s+)?(.+)", t)
        if m:
            e = parser_expression(m.group(1))
            return sp.log(e), "\\ln(%s)" % _fmt_sympy(e)
        m = re.fullmatch(r"(sin|cos|tan|exp)\s*(?:de\s+)?\(?\s*(.+?)\s*\)?", t)
        if m:
            e = parser_expression(m.group(2))
            return _FONCTIONS_SIMPLES[m.group(1)](e), "%s(%s)" % (m.group(1), _fmt_sympy(e))
        m = re.fullmatch(r"factorielle\s+(?:de\s+)?(.+)", t)
        if m:
            e = parser_expression(m.group(1))
            return sp.factorial(e), "%s!" % _fmt_sympy(e)
        m = re.fullmatch(r"(.+)!", t)
        if m:
            e = parser_expression(m.group(1))
            return sp.factorial(e), "%s!" % _fmt_sympy(e)
        if not re.fullmatch(r"[-+]?[\d\s+\-*/^().,]+", t):
            return None
        e = parser_expression(t)
        if e.free_symbols or not e.is_number:
            return None
        return e, _fmt_sympy(e)
    except Exception:
        return None


def _methode_valeur(texte: str) -> str:
    """Phrase de méthode adaptée au type de calcul exact."""
    t = texte.lower()
    m = re.search(r"\\sqrt\[(\d+)\]", t)
    if m:
        n = int(m.group(1))
        return (
            f"On cherche le nombre dont la puissance {n} vaut la quantité donnée (racine {n}-ième)."
        )
    if "sqrt" in t:
        return (
            "On utilise la définition de la racine carrée : $\\sqrt{a}$ est le nombre "
            "positif dont le carré vaut $a$."
        )
    if "log(" in t:
        return "On utilise la définition du logarithme décimal : $\\log(10^n) = n$."
    if "ln(" in t:
        return "On utilise la définition du logarithme népérien : $\\ln(e^n) = n$."
    if t.endswith("!"):
        return (
            "On multiplie tous les entiers de $1$ à $n$ : $n! = 1 \\times 2 \\times ... \\times n$."
        )
    if t.startswith(("sin", "cos", "tan")):
        return (
            "On utilise les valeurs remarquables des fonctions trigonométriques, "
            "l'angle étant exprimé en radians."
        )
    if "^{1/3}" in t:
        return "On cherche le nombre dont le cube vaut la quantité donnée (racine cubique)."
    return "On effectue le calcul exact, sans arrondi intermédiaire."


def _calculer_algebre(question: str) -> str | None:
    q = question.strip().rstrip(" ?.")
    if not q or len(q) > 120:
        return None
    q_s = _sans_accents(q)

    m = re.search(r"\bfactoris\w*\s*:?\s*(.+)$", q_s)
    if m:
        try:
            source = _extraire_fonction(m.group(1))[0].strip()
            f = parser_expression(source)
        except Exception:
            return None
        fact = sp.factor(f)
        carres = None
        if f.is_Add and len(f.args) == 2:
            positifs = [t for t in f.args if not t.is_negative]
            negatifs = [t for t in f.args if t.is_negative]
            if len(positifs) == 1 and len(negatifs) == 1:
                ra = _racine_carree_simple(positifs[0])
                rb = _racine_carree_simple(-negatifs[0])
                if ra is not None and rb is not None:
                    carres = (ra, rb)
        if carres:
            a_c, b_c = carres
            methode = (
                "On utilise l'identité remarquable $a^2 - b^2 = (a - b)(a + b)$ "
                f"avec $a = {_tex(a_c)}$ et $b = {_tex(b_c)}$ "
                f"(car ${_tex(b_c)}^2 = {_tex(b_c**2)}$) :"
            )
            detail = f"{source} = {_tex(a_c)}^2 - {_tex(b_c)}^2 = {_tex(fact)}"
        else:
            methode = (
                "On factorise l'expression à l'aide des identités remarquables "
                "et des racines du polynôme :"
            )
            detail = f"{source} = {_tex(fact)}"
        return "\n\n".join(
            [
                f"La factorisation de ${source}$ donne **${_tex(fact)}$**.",
                methode,
                _aff(detail),
            ]
        )

    m = re.search(r"\bdevelopp\w*\s*:?\s*(.+)$", q_s)
    if m:
        try:
            source = _extraire_fonction(m.group(1))[0].strip()
            f = parser_expression(source)
        except Exception:
            return None
        dev = sp.expand(f)
        return "\n\n".join(
            [
                f"Le développement de ${source}$ donne **${_tex(dev)}$**.",
                "On développe avec la distributivité, puis on réduit les termes semblables :",
                _aff(f"{source} = {_tex(dev)}"),
            ]
        )

    m = re.search(
        r"^(?:calcul(?:e|er|ez)?|combien\s+(?:font|fait|vaut)|que\s+vaut|"
        r"valeur\s+(?:exacte\s+)?(?:de\s+)?|donne(?:-moi)?)\s+(.+)$",
        q_s,
    )
    if m:
        brut = m.group(1).strip()
    else:
        brut = q_s.strip()
        if not re.match(
            r"^(?:l[a']\s*)?(?:racine|sqrt|log|ln|sin|cos|tan|exp|factorielle)\b", brut
        ) and not brut.endswith("!"):
            return None

    resultat = _evaluer_simple(brut)
    if resultat is None:
        return None
    valeur, texte = resultat
    exacte = _tex(valeur)
    # « 2+2*3 » : montrer le calcul demande, pas seulement son resultat
    if re.fullmatch(r"[\d\s.,+\-*/^()×÷]+", brut) and re.search(r"\d\s*[+\-*/^×÷]", brut):
        pose = re.sub(r"\s*(?:\*|×)\s*", r" \\times ", brut.strip())
        return "\n\n".join(
            [
                f"${pose}$ = **${exacte}$**",
                "On applique les priorités : parenthèses, puissances, "
                "multiplications et divisions, puis additions et soustractions.",
            ]
        )
    if exacte == texte:
        try:
            arrondi = _fmt_num(float(sp.N(valeur, 15)), 6)
        except Exception:
            arrondi = None
        if arrondi:
            return "\n\n".join(
                [
                    f"La valeur de ${texte}$ vaut **environ {arrondi}** (valeur exacte conservée).",
                    _methode_valeur(texte),
                ]
            )
    return "\n\n".join(
        [
            f"La valeur de ${texte}$ est **${exacte}$**.",
            _methode_valeur(texte),
            _aff(f"{texte} = {exacte}"),
        ]
    )


# ---------------------------------------------------------------------------
# 1. Equations et systemes
# ---------------------------------------------------------------------------
def _resoudre_equation(question: str) -> str | None:
    q = question.strip()
    q_s = _sans_accents(q)
    # « racine carree de 25 » est un calcul, pas une equation
    if re.match(r"^(?:l[a']\s*)?(?:racine|sqrt)\b", q_s) and "=" not in q:
        return None
    if not (
        re.search(r"\b(resou[ds]?|resoudre|equation|systeme|racines?)\b", q_s)
        or (
            "=" in q
            and not re.search(
                r"\b(derivee|integrale|primitive|limite|suite|f\s*\(\s*x\s*\)|etud)", q_s
            )
        )
    ):
        return None
    if re.search(r"\bu[_(\s]*0|u_?\{?n\+1\}?|u\(n\+1\)", q_s):
        return None

    nettoye = re.sub(
        r"(?i)^.*?\b(?:r[eé]sou[ds]?|r[eé]soudre|[eé]quation|syst[eè]me(?:\s+d'[eé]quations)?)\b\s*:?\s*",
        "",
        q,
    ).strip(" ?.")
    nettoye = re.sub(
        r"(?i)^(?:l['’]?[eé]quation|le\s+syst[eè]me|syst[eè]me|de|pour)\s+", "", nettoye
    ).strip()
    # Systeme d'equations (separees par ; ou , ou retours a la ligne)
    brut_eqs = [
        p.strip()
        for p in re.split(r"[;\n]|(?<=[^0-9]),\s*(?=[^0-9])", nettoye.strip("{}[]"))
        if "=" in p
    ]
    if len(brut_eqs) >= 2:
        eqs = []
        syms = set()
        for b in brut_eqs:
            g, d = b.split("=", 1)
            eg, ed = parser_expression(g), parser_expression(d)
            eqs.append(sp.Eq(eg, ed))
            syms |= eg.free_symbols | ed.free_symbols
        vars_triees = sorted(syms, key=lambda s: s.name)
        if not vars_triees:
            return None
        sols = sp.solve(eqs, vars_triees, dict=True)
        lignes = []
        if not sols:
            lignes.append(
                "Ce système d'équations **n'admet aucune solution** : les équations sont incompatibles."
            )
        else:
            for sol in sols:
                paire = " et ".join(
                    f"**${v} = {_tex(val)}$**"
                    for v, val in sorted(sol.items(), key=lambda kv: kv[0].name)
                )
                lignes.append(f"Le système admet pour solution {paire}.")
        lignes.append("")
        lignes.append("On écrit les équations, puis on les combine pour éliminer une inconnue :")
        for b in brut_eqs:
            lignes.append(_aff(b.strip()))

        # Trace si 2 variables x et y
        if set(vars_triees) == {_SYM_X, _SYM_Y} and len(eqs) == 2:
            courbes = []
            couleurs = ("#3a6fd8", "#ff6d00")
            for idx, eq in enumerate(eqs):
                try:
                    ys = sp.solve(eq, _SYM_Y)
                    if ys:
                        courbes.append((f"Éq. {idx + 1}", ys[0], couleurs[idx % 2], False))
                except Exception:
                    pass
            pts = []
            if len(sols) == 1 and _SYM_X in sols[0] and _SYM_Y in sols[0]:
                try:
                    px, py = float(sp.N(sols[0][_SYM_X])), float(sp.N(sols[0][_SYM_Y]))
                    if math.isfinite(px) and math.isfinite(py):
                        pts.append(
                            {"x": px, "y": py, "label": f"({_fmt_num(px, 2)}; {_fmt_num(py, 2)})"}
                        )
                except Exception:
                    pass
            if courbes:
                cx = pts[0]["x"] if pts else 0.0
                spec = _spec_courbes(
                    "Système d'équations", courbes, cx - 8.0, cx + 8.0, points_remarquables=pts
                )
                lignes.extend(["", _bloc_graphique(spec)])
        return "\n".join(lignes)

    if "=" not in nettoye:
        return None
    gauche, droite = nettoye.split("=", 1)
    try:
        eg = parser_expression(gauche)
        ed = parser_expression(droite)
    except Exception:
        return None
    diff = sp.simplify(eg - ed)
    if len(diff.free_symbols) > 2:
        return None
    var = _detecter_variable(diff)
    if not diff.free_symbols:
        vrai = bool(sp.simplify(diff) == 0)
        return f"L'égalité `{nettoye}` est **{'toujours vraie' if vrai else 'fausse (aucune solution)'}**."

    sols = sp.solve(sp.Eq(eg, ed), var)
    eq_affichee = f"{gauche.strip()} = {droite.strip()}"
    lignes: list[str] = []
    reelles: list[float] = []

    def _enregistrer_reelles(liste_sols):
        for s in liste_sols:
            try:
                val = complex(sp.N(s, 12))
                if abs(val.imag) < 1e-9 and math.isfinite(val.real):
                    reelles.append(float(val.real))
            except Exception:
                pass

    degre2_traite = False
    try:
        poly = sp.Poly(diff, var)
        if poly.degree() == 2:
            a, b, c_coef = poly.all_coeffs()
            delta = sp.simplify(b**2 - 4 * a * c_coef)
            b2 = sp.simplify(b**2)
            quatre_ac = sp.simplify(4 * a * c_coef)
            a_s, b_s, c_s = _fmt_sympy(a), _fmt_sympy(b), _fmt_sympy(c_coef)
            b_par = f"({b_s})" if "-" in b_s or "+" in b_s else b_s
            a_par = f"({a_s})"
            c_par = f"({c_s})"

            lignes.append(
                f"On identifie les coefficients de l'équation : $a = {a_s}$, $b = {b_s}$ et $c = {c_s}$."
            )
            lignes.append("")
            lignes.append("On calcule le discriminant, puis les racines :")
            lignes.append("")
            terme_ac = f"+ {_tex(-quatre_ac)}" if quatre_ac.is_negative else f"- {_tex(quatre_ac)}"
            lignes.append(
                f"$$\\Delta = b^2 - 4ac = {b_par}^2 - 4{a_par}{c_par} = "
                f"{_tex(b2)} {terme_ac} = {_tex(delta)}$$"
            )
            lignes.append("")

            delta_num = complex(sp.N(delta, 12))
            if abs(delta_num.imag) < 1e-9:
                dv = delta_num.real
                if dv > 1e-12:
                    sq_d = sp.simplify(sp.sqrt(delta))
                    radical = _tex(sq_d) if sq_d.is_rational else "\\sqrt{" + _tex(delta) + "}"
                    x1 = sp.simplify((-b - sq_d) / (2 * a))
                    x2 = sp.simplify((-b + sq_d) / (2 * a))
                    deux_a = sp.simplify(2 * a)
                    moins_b = sp.simplify(-b)
                    num1 = sp.simplify(moins_b - sq_d)
                    num2 = sp.simplify(moins_b + sq_d)
                    _enregistrer_reelles([x1, x2])
                    n1 = f"{_tex(moins_b)} - {radical}" if moins_b != 0 else _tex(num1)
                    n2 = f"{_tex(moins_b)} + {radical}" if moins_b != 0 else _tex(num2)

                    lignes.append(
                        "Comme $\\Delta > 0$, l'équation admet deux racines réelles distinctes :"
                    )
                    lignes.append(
                        f"${var}_1 = \\frac{{-b - \\sqrt{{\\Delta}}}}{{2a}} = "
                        f"\\frac{{{n1}}}{{{_tex(deux_a)}}} = "
                        f"\\frac{{{_tex(num1)}}}{{{_tex(deux_a)}}} = {_tex(x1)}$"
                    )
                    lignes.append(
                        f"${var}_2 = \\frac{{-b + \\sqrt{{\\Delta}}}}{{2a}} = "
                        f"\\frac{{{n2}}}{{{_tex(deux_a)}}} = "
                        f"\\frac{{{_tex(num2)}}}{{{_tex(deux_a)}}} = {_tex(x2)}$"
                    )
                    lignes.append("")
                    lignes.append(
                        f"Sous forme factorisée, cela s'écrit ${_tex_factorise(diff)} = 0$."
                    )
                    lignes.append("")
                    lignes.insert(0, "")
                    lignes.insert(
                        0,
                        f"Les solutions de l'équation ${eq_affichee}$ sont "
                        f"**${var} = {_tex(x1)}$** et **${var} = {_tex(x2)}$**.",
                    )
                elif abs(dv) <= 1e-12:
                    x0 = sp.simplify(-b / (2 * a))
                    _enregistrer_reelles([x0])
                    lignes.append("Comme $\\Delta = 0$, la racine est double :")
                    lignes.append(_aff(f"{var}_0 = \\frac{{-b}}{{2a}} = {_tex(x0)}"))
                    lignes.append("")
                    lignes.append(
                        f"Sous forme factorisée, cela s'écrit ${_tex_factorise(diff)} = 0$."
                    )
                    lignes.insert(0, "")
                    lignes.insert(
                        0,
                        f"L'équation ${eq_affichee}$ admet une unique solution (racine double) : "
                        f"**${var} = {_tex(x0)}$**.",
                    )
                else:
                    sq_abs = sp.simplify(sp.sqrt(-delta))
                    z1 = sp.simplify((-b - sp.I * sq_abs) / (2 * a))
                    z2 = sp.simplify((-b + sp.I * sq_abs) / (2 * a))
                    lignes.append(
                        "Comme $\\Delta < 0$, il n'y a pas de solution réelle ; "
                        "les racines sont complexes conjuguées :"
                    )
                    lignes.append(_aff(f"{var}_1 = {_tex(z1)}"))
                    lignes.append(_aff(f"{var}_2 = {_tex(z2)}"))
                    lignes.insert(0, "")
                    lignes.insert(
                        0,
                        f"L'équation ${eq_affichee}$ n'a pas de solution réelle : "
                        f"son discriminant est négatif ($\\Delta = {_tex(delta)}$).",
                    )
                degre2_traite = True
        elif poly.degree() == 1:
            a, b = poly.all_coeffs()
            x0 = sp.simplify(-b / a)
            _enregistrer_reelles([x0])
            gauche = var if a == 1 else (f"-{var}" if a == -1 else f"{_tex(a)} {var}")
            lignes.append("On isole l'inconnue, puis on divise par son coefficient :")
            lignes.append(_aff(f"{gauche} = {_tex(-b)}"))
            lignes.append(_aff(f"{var} = \\frac{{{_tex(-b)}}}{{{_tex(a)}}} = {_tex(x0)}"))
            lignes.append("")
            lignes.insert(0, "")
            lignes.insert(
                0,
                f"La solution de l'équation ${eq_affichee}$ est **${var} = {_tex(x0)}$**.",
            )
            degre2_traite = True
    except Exception:
        degre2_traite = False

    if not degre2_traite:
        if not sols:
            lignes.append(f"L'équation ${eq_affichee}$ n'a **aucune solution**.")
        else:
            liste = ", ".join(f"**${var} = {_tex(s)}$**" for s in sols)
            lignes.append(
                f"L'équation ${eq_affichee}$ a pour solution{'s' if len(sols) > 1 else ''} {liste}."
            )
            lignes.append("")
            lignes.append("On isole l'inconnue, puis on vérifie la solution :")
            for s in sols:
                lignes.append(_aff(f"{var} = {_tex(s)}"))
            _enregistrer_reelles(sols)

    if reelles:
        xmin = min(reelles) - 4.0
        xmax = max(reelles) + 4.0
        if xmax - xmin < 8.0:
            c_mid = (xmin + xmax) / 2.0
            xmin, xmax = c_mid - 5.0, c_mid + 5.0
    else:
        xmin, xmax = -8.0, 8.0

    pts = [{"x": r, "y": 0.0, "label": _fmt_num(r, 2)} for r in reelles[:8]]
    spec = _spec_courbes(
        f"f({var}) = {_fmt_sympy(diff)} = 0",
        [(f"f({var})", diff, "#3a6fd8", False)],
        xmin,
        xmax,
        points_remarquables=pts,
        var=var,
    )
    lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


_PETITS_PREMIERS = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31)


def _pgcd(a: int, b: int) -> int:
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def _est_premier(n: int) -> bool:
    if n < 2:
        return False
    for p in _PETITS_PREMIERS:
        if n % p == 0:
            return n == p
    d = 37
    while d * d <= n:
        if n % d == 0:
            return False
        d += 2
    return True


def _decomposer(n: int) -> list[tuple[int, int]]:
    """Facteurs premiers avec leur exposant, du plus petit au plus grand."""
    facteurs: list[tuple[int, int]] = []
    reste, d = n, 2
    while d * d <= reste:
        if reste % d == 0:
            puissance = 0
            while reste % d == 0:
                reste //= d
                puissance += 1
            facteurs.append((d, puissance))
        d += 1 if d == 2 else 2
    if reste > 1:
        facteurs.append((reste, 1))
    return facteurs


def _diviseurs(n: int) -> list[int]:
    petits, grands = [], []
    d = 1
    while d * d <= n:
        if n % d == 0:
            petits.append(d)
            if d != n // d:
                grands.append(n // d)
        d += 1
    return petits + grands[::-1]


def _euclide(a: int, b: int) -> str:
    etapes = []
    while b:
        q, r = divmod(a, b)
        etapes.append(f"{a} = {q} × {b} + {r}")
        a, b = b, r
    return ", ".join(etapes)


def _facteurs_texte(facteurs: list[tuple[int, int]]) -> str:
    return " × ".join(str(p) if e == 1 else f"{p}^{e}" for p, e in facteurs)


def _calculer_arithmetique(question: str) -> str | None:
    """Arithmetique de college/lycee, calculee exactement et sans modele."""
    q = _sans_accents(question)
    # une expression algebrique n'est pas de l'arithmetique elementaire
    if re.search(r"\b[xzy]\b|fonction|deriv|integr|equation|suite|matrice", q):
        return None
    if re.search(r"\d[a-z]|[a-z]\d", q):
        return None  # 2x^2, 3n + 1... : expression algebrique, pas un entier
    nombres = [int(n) for n in re.findall(r"\d+", q)]
    if not nombres:
        return None

    liste_txt = ", ".join(f"**{n}**" for n in nombres[:-1]) + f" et **{nombres[-1]}**"

    if "pgcd" in q or "plus grand commun diviseur" in q or "plus grand diviseur commun" in q:
        if not 2 <= len(nombres) <= 8 or max(nombres) > 10**15:
            return None
        d = nombres[0]
        etapes = []
        for n in nombres[1:]:
            if d and n:
                etapes.append(_euclide(d, n))
            d = _pgcd(d, n)
        return (
            f"Le PGCD de {liste_txt} est **{d}**.\n\n"
            f"Algorithme d'Euclide : {' ; puis '.join(etapes)}."
        )

    if "ppcm" in q or "plus petit commun multiple" in q or "plus petit multiple commun" in q:
        if not 2 <= len(nombres) <= 8 or min(nombres) <= 0 or max(nombres) > 10**12:
            return None
        m, etapes = nombres[0], []
        for n in nombres[1:]:
            d = _pgcd(m, n)
            etapes.append(f"{m} × {n} / {d} = {m * n // d}")
            m = m * n // d
        return (
            f"Le PPCM de {liste_txt} est **{m}**.\n\n"
            f"On utilise PPCM(a, b) = a × b / PGCD(a, b) : {' ; puis '.join(etapes)}."
        )

    combien = re.search(r"\b(\d+)\s+premiers\s+nombres\s+premiers\b", q)
    if combien:
        k = int(combien.group(1))
        if not 1 <= k <= 200:
            return None
        liste, n = [], 2
        while len(liste) < k:
            if _est_premier(n):
                liste.append(n)
            n += 1
        return (
            f"Les **{k}** premiers nombres premiers sont :\n\n"
            + ", ".join(str(p) for p in liste)
            + "."
        )

    if re.search(r"\bnombres?\s+premiers?\b", q) and re.search(r"jusqu", q):
        limite = nombres[0]
        if not 2 <= limite <= 2000:
            return None
        liste = [n for n in range(2, limite + 1) if _est_premier(n)]
        return (
            f"Il y a **{len(liste)}** nombres premiers jusqu'à **{limite}** :\n\n"
            + ", ".join(str(p) for p in liste)
            + "."
        )

    # « 17 est-il premier ? », pas « Premier ministre en 2020 » ni « le 1er homme »
    primalite = re.search(
        r"(?<![\d,.])(\d+)\s+(?:est(?:[- ](?:il|elle))?\s+)?(?:bien\s+)?(?:un\s+)?"
        r"(?:nombre\s+)?premier\b(?!\s+ministre)",
        q,
    )
    if primalite:
        n = int(primalite.group(1))
        if n > 10**12:
            return None
        if n < 2:
            return (
                f"**{n}** n'est pas premier : par convention, 1 n'est pas "
                "premier et aucun nombre plus petit ne l'est."
            )
        if _est_premier(n):
            return f"**{n}** est un nombre premier : ses seuls diviseurs sont 1 et lui-même."
        return f"**{n}** n'est pas premier : {n} = {_facteurs_texte(_decomposer(n))}."

    facteurs = re.search(
        r"\b(?:factoris|decompos)\w*\s+(?:le\s+nombre\s+|l'entier\s+)?(\d+)\s*(?:$|[?.!]|en\b)", q
    )
    if facteurs or ("facteurs premiers" in q and len(nombres) == 1):
        n = int(facteurs.group(1)) if facteurs else nombres[0]
        if not 2 <= n <= 10**12:
            return None
        return (
            f"**{n}** = {_facteurs_texte(_decomposer(n))}.\n\n"
            "On divise par les nombres premiers successifs jusqu'à obtenir 1."
        )

    diviseurs = re.search(r"\bdiviseurs\s+(?:de\s+|du\s+nombre\s+)(\d+)\b", q)
    if diviseurs:
        n = int(diviseurs.group(1))
        if not 1 <= n <= 10**9:
            return None
        liste = _diviseurs(n)
        return (
            f"Les diviseurs de **{n}** sont : "
            + ", ".join(str(d) for d in liste)
            + f" ({len(liste)} diviseurs)."
        )

    return None


_MOTIF_FACTORISATION = re.compile(
    r"\b(?:factoris\w*|decompos\w*|mets?\s+sous\s+forme\s+de\s+produit)\b"
)


def _texte_produit(expr: Any) -> str:
    """Produit lisible : (x - 1) (x + 1) plutot que (x - 1)*(x + 1).

    On evite _fmt_sympy ici : simplify() redevelopperait le produit et l'on
    perdrait justement la forme factorisee.
    """
    try:
        brut = str(expr)
    except Exception:
        brut = f"{expr}"
    brut = re.sub(r"(\d+)\*\*\(1/2\)", r"√\1", brut)
    brut = re.sub(r"(\d+)\*\*\(1/3\)", r"∛\1", brut)
    brut = re.sub(r"(\d+)\*\*\(2/3\)", lambda m: f"∛{int(m.group(1)) ** 2}", brut)
    brut = brut.replace("**", "^").replace("oo", "∞")
    brut = re.sub(r"sqrt\(([^()]+)\)", r"√\1", brut)
    brut = racines.vers_texte(brut)
    return re.sub(r"(?<=[)\w])\s*\*\s*(?=[(\w])", " ", brut)


def _factorisation_reelle(expr: Any) -> Any:
    """Factorisation sur les reels, y compris avec des racines mixtes.

    x^2 - 2 donne (x - √2)(x + √2) ; x^3 - 2 donne (x - ∛2)(x^2 + ∛2 x + ∛4),
    un facteur de degre 1 et un facteur de degre 2 sans racine reelle.
    """
    try:
        symboles = sorted(expr.free_symbols, key=lambda s: s.name)
        if len(symboles) != 1:
            return None
        var = symboles[0]
        poly = sp.Poly(expr, var)
        if poly.degree() < 2:
            return None
        # avec un symbole suppose reel, solve ne rend que les racines reelles :
        # on ne peut donc pas exiger autant de racines que le degre
        racines = sp.solve(sp.Eq(expr, 0), var)
        if not racines:
            return None
        reelles = [racine for racine in racines if getattr(racine, "is_real", None) is True]
        if not reelles:
            return None
        # sympy factorise dans l'extension engendree par une racine reelle :
        # x^2 - 2 -> (x - √2)(x + √2) ; x^3 - 2 -> (x - ∛2)(x^2 + ∛2 x + ∛4)
        for racine in reelles:
            try:
                essaye = sp.factor(expr, extension=racine)
            except Exception:
                continue
            if _texte_produit(essaye) == _texte_produit(expr):
                continue
            if sp.simplify(sp.expand(essaye) - sp.expand(expr)) == 0:
                return essaye
        return None
    except Exception:
        return None


def _calculer_factorisation(question: str) -> str | None:
    """Factorisation symbolique : polynomes et expressions algebriques."""
    q = _sans_accents(question)
    if not _MOTIF_FACTORISATION.search(q):
        return None
    brut = _MOTIF_FACTORISATION.split(q, maxsplit=1)[-1]
    brut = re.sub(
        r"\b(?:en|sous|forme|de|du|des|le|la|les|produit|facteurs?|premiers?|"
        r"irreductibles?|polynome|merci|stp|plait)\b",
        " ",
        brut,
    )
    brut = brut.replace("?", " ").replace(":", " ").replace("=", " ")
    brut = re.sub(r"\s+", " ", brut).strip().strip(".!")
    if not brut:
        return None
    try:
        expr = parser_expression(brut)
    except Exception:
        return None
    if not getattr(expr, "free_symbols", None):
        return None  # les entiers relevent de l'arithmetique
    try:
        factorise = sp.factor(expr)
        identite = sp.simplify(sp.expand(factorise) - sp.expand(expr)) == 0
    except Exception:
        return None
    if not identite:
        return None
    if _texte_produit(factorise) == _texte_produit(expr):
        reel = _factorisation_reelle(expr)
        if reel is not None and _texte_produit(reel) != _texte_produit(expr):
            return (
                f"La factorisation de **{_texte_produit(expr)}** donne "
                f"**{_texte_produit(reel)}** sur les réels.\n\n"
                f"On vérifie en développant : {_texte_produit(reel)} = "
                f"{_texte_produit(sp.expand(reel))}."
            )
        return (
            f"**{_texte_produit(expr)}** ne se factorise pas sur les nombres "
            "rationnels : c'est déjà un produit irréductible."
        )
    return (
        f"La factorisation de **{_texte_produit(expr)}** donne "
        f"**{_texte_produit(factorise)}**.\n\n"
        f"On vérifie en développant : {_texte_produit(factorise)} = "
        f"{_texte_produit(sp.expand(factorise))}."
    )
