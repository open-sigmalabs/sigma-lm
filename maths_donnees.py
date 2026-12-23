"""Matrices, statistiques et probabilites."""

from __future__ import annotations

import json
import math
import numpy as np
import re
import sympy as sp
from maths_base import (
    _SYM_X,
    _aff,
    _bloc_graphique,
    _fmt_num,
    _par,
    _propre,
    _sans_accents,
    _spec_courbes,
    _tex,
    _tex_matrice,
    _valeurs_propres_simples,
    parser_expression,
)


# ---------------------------------------------------------------------------
# 6. Matrices
# ---------------------------------------------------------------------------
def _parser_matrice(bloc: str) -> sp.Matrix:
    lignes_str = json.loads(bloc)
    if not isinstance(lignes_str, list) or not lignes_str or not isinstance(lignes_str[0], list):
        raise ValueError("Format matrice invalide")
    return sp.Matrix([[sp.nsimplify(v) for v in row] for row in lignes_str])


def _matrice_markdown(M: sp.Matrix) -> str:
    return _aff(_tex_matrice(M))


def _calculer_matrice(question: str) -> str | None:
    q_s = _sans_accents(question)
    blocs = re.findall(r"\[\s*\[.*?\]\s*\]", question.replace(" ", ""))
    if not blocs and "matrice" not in q_s:
        return None
    if not blocs:
        return None

    try:
        matrices = [_parser_matrice(b) for b in blocs]
    except Exception:
        return None

    lignes: list[str] = []
    if len(matrices) == 2:
        A, B = matrices
        if "+" in question:
            R, nom, verbe = A + B, "A + B", "La somme"
        elif "-" in question:
            R, nom, verbe = A - B, "A - B", "La différence"
        else:
            R, nom, verbe = A * B, "A \\times B", "Le produit"
        return "\n\n".join(
            [
                f"{verbe} ${nom}$ donne la matrice :",
                _aff(_tex_matrice(R)),
                "On combine les coefficients des deux matrices, ligne par colonne.",
            ]
        )

    A = matrices[0]
    m_pow = re.search(r"\]\s*\^\s*(\d+)", question)
    if m_pow:
        k = int(m_pow.group(1))
        if 0 <= k <= 12 and A.is_square:
            return "\n\n".join(
                [
                    f"La puissance ${k}$ de la matrice $A$ vaut :",
                    _aff(_tex_matrice(A**k)),
                    "On multiplie la matrice par elle-même successivement."
                    if k > 1
                    else "Par convention, $A^0$ est la matrice identité.",
                ]
            )

    det = A.det() if A.is_square else None
    principal = "det"
    if re.search(r"\brang\b", q_s):
        principal = "rang"
    elif re.search(r"\binvers", q_s):
        principal = "inverse"
    elif re.search(r"\btrace\b", q_s):
        principal = "trace"
    elif re.search(r"\btranspos", q_s):
        principal = "transposee"
    elif re.search(r"\b(valeurs? propres?|diagonalis)", q_s):
        principal = "vp"

    tete: list[str] = []
    if principal == "det" and det is not None:
        tete.append(f"Le déterminant de la matrice $A$ vaut **${_tex(det)}$**.")
        tete.append("")
        if A.rows == 2 and A.cols == 2:
            p1 = sp.simplify(A[0, 0] * A[1, 1])
            p2 = sp.simplify(A[0, 1] * A[1, 0])
            tete.append(
                "On retranche le produit de la seconde diagonale à celui de la diagonale principale :"
            )
            tete.append(
                _aff(
                    f"\\det {_tex_matrice(A)} = ({_tex(A[0, 0])} \\times {_tex(A[1, 1])}) "
                    f"- ({_tex(A[0, 1])} \\times {_tex(A[1, 0])}) = {_tex(p1)} - {_tex(p2)} = {_tex(det)}"
                )
            )
        elif A.rows == 3 and A.cols == 3:
            morceaux = []
            for j in range(3):
                mineur = sp.simplify(A.minor(0, j))
                signe = "+" if j % 2 == 0 else "-"
                morceaux.append(f"{signe} ({_tex(A[0, j])} \\times {_par(mineur)})")
            developpement = " ".join(morceaux).strip()
            if developpement.startswith("+"):
                developpement = developpement[1:].strip()
            tete.append("On développe le déterminant selon la première ligne :")
            tete.append(_aff(f"\\det {_tex_matrice(A)} = {developpement} = {_tex(det)}"))
        else:
            tete.append(_aff(f"\\det {_tex_matrice(A)} = {_tex(det)}"))
        tete.append("")
    elif principal == "rang":
        tete.append(f"Le rang de la matrice $A$ est **{A.rank()}**.")
        tete.append("")
        tete.append(
            "On échelonne la matrice : le rang est le nombre de lignes non nulles qu'il reste."
        )
        tete.append("")
    elif principal == "trace" and A.is_square:
        diagonale = " + ".join(_tex(A[i, i]) for i in range(A.rows))
        tete.append(f"La trace de la matrice $A$ vaut **${_tex(A.trace())}$**.")
        tete.append("")
        tete.append("On additionne les coefficients de la diagonale principale :")
        tete.append(_aff(f"\\text{{tr}}(A) = {diagonale} = {_tex(A.trace())}"))
        tete.append("")
    elif principal == "transposee":
        tete.append("La transposée $A^T$ s'obtient en échangeant les lignes et les colonnes :")
        tete.append("")
        tete.append(_aff(_tex_matrice(A.T)))
        tete.append("")
    elif principal == "inverse":
        if det is None or det == 0:
            tete.append("Cette matrice **n'est pas inversible** : son déterminant est nul.")
        else:
            tete.append(
                "La matrice inverse $A^{-1}$ est la matrice qui vérifie $A \\times A^{-1} = I$ :"
            )
            tete.append("")
            tete.append(_aff(_tex_matrice(A.inv())))
        tete.append("")
    elif principal == "vp":
        valeurs_propres = _valeurs_propres_simples(A)
        if valeurs_propres:
            liste_vp = ", ".join(f"${_tex(_propre(v))}$" for v in valeurs_propres)
            tete.append(f"Les valeurs propres de $A$ sont {liste_vp}.")
            tete.append("")
            tete.append("On cherche les réels $\\lambda$ qui annulent $\\det(A - \\lambda I)$ :")
            tete.append("")
        else:
            tete.append(
                "Les valeurs propres de cette matrice s'écrivent de façon trop compliquée pour être affichées simplement."
            )
            tete.append("")

    lignes = tete + [f"**Matrice $A$ ({A.rows}×{A.cols}) :**", _matrice_markdown(A)]
    lignes.append("")
    lignes.append("**Transposée $A^T$ :**")
    lignes.append(_matrice_markdown(A.T))

    if A.is_square:
        complements = []
        if principal != "rang":
            complements.append(f"rang **{A.rank()}**")
        if principal != "trace":
            complements.append(f"trace **{_tex(A.trace())}**")
        complements.append("matrice inversible" if det else "matrice **non inversible**")
        lignes.append("")
        lignes.append("Compléments : " + ", ".join(complements) + ".")
        if det and principal != "inverse":
            lignes.append("")
            lignes.append("**Matrice inverse $A^{-1}$ :**")
            lignes.append(_matrice_markdown(A.inv()))
        if principal != "vp" and A.rows <= 3:
            vp = _valeurs_propres_simples(A)
            if vp:
                lignes.append("")
                lignes.append(
                    "Valeurs propres : "
                    + ", ".join(
                        f"${_tex(_propre(val))}$" + (f" (multiplicité {mult})" if mult > 1 else "")
                        for val, mult in vp.items()
                    )
                    + "."
                )
        if A.rows == 2 and A.cols == 2:
            c1 = [float(sp.N(A[0, 0])), float(sp.N(A[1, 0]))]
            c2 = [float(sp.N(A[0, 1])), float(sp.N(A[1, 1]))]
            spec = {
                "type": "vecteurs",
                "titre": "Transformation des vecteurs de base (î, ĵ)",
                "vecteurs": [
                    {"label": "î = (1,0)", "x": 1.0, "y": 0.0, "couleur": "#9aa0a6"},
                    {"label": "ĵ = (0,1)", "x": 0.0, "y": 1.0, "couleur": "#9aa0a6"},
                    {
                        "label": f"A·î = ({_fmt_num(c1[0], 1)}, {_fmt_num(c1[1], 1)})",
                        "x": c1[0],
                        "y": c1[1],
                        "couleur": "#3a6fd8",
                    },
                    {
                        "label": f"A·ĵ = ({_fmt_num(c2[0], 1)}, {_fmt_num(c2[1], 1)})",
                        "x": c2[0],
                        "y": c2[1],
                        "couleur": "#ff6d00",
                    },
                ],
            }
            lignes.extend(["", _bloc_graphique(spec)])
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 7. Statistiques et probabilites
# ---------------------------------------------------------------------------
def _norm_cdf(x: float, mu: float, sigma: float) -> float:
    return 0.5 * (1.0 + math.erf((x - mu) / (sigma * math.sqrt(2.0))))


def _calculer_stats_proba(question: str) -> str | None:
    q_s = _sans_accents(question)

    # Loi binomiale B(n, p)
    m_bin = re.search(
        r"(?:loi\s+binomiale|binomiale|\bB)\s*\(\s*(\d+)\s*[,;]\s*(0?\.\d+|0?,\d+|\d+/\d+)\s*\)",
        question,
        re.I,
    )
    if m_bin:
        n = int(m_bin.group(1))
        p_txt = m_bin.group(2).replace(",", ".")
        p = float(sp.N(parser_expression(p_txt)))
        if not (1 <= n <= 60 and 0.0 <= p <= 1.0):
            return None
        esp, var_b = n * p, n * p * (1.0 - p)
        sigma = math.sqrt(var_b)
        pmf = [math.comb(n, k) * (p**k) * ((1.0 - p) ** (n - k)) for k in range(n + 1)]
        lignes = [
            f"Pour la loi binomiale $\\mathcal{{B}}({n};\\ {_fmt_num(p, 4)})$, l'espérance vaut "
            f"**$n p = {_fmt_num(esp, 4)}$** et l'écart-type **{_fmt_num(sigma, 4)}**.",
            "",
            "On multiplie le nombre d'essais par la probabilité de succès, puis on applique la formule de la variance :",
            _aff(f"E(X) = n p = {n} \\times {_fmt_num(p, 4)} = {_fmt_num(esp, 4)}"),
            _aff(
                f"V(X) = n p (1 - p) = {_fmt_num(var_b, 4)}, \\quad "
                f"\\sigma(X) = \\sqrt{{{_fmt_num(var_b, 4)}}} = {_fmt_num(sigma, 4)}"
            ),
        ]
        k_cible = None
        m_eq = re.search(r"P\s*\(\s*X\s*(<=|<|>=|>|=)\s*(\d+)\s*\)", question, re.I)
        if m_eq:
            op, k = m_eq.group(1), int(m_eq.group(2))
            k_cible = (op, k)
            if op == "=":
                prob = pmf[k] if 0 <= k <= n else 0.0
            elif op == "<=":
                prob = sum(pmf[: min(n + 1, k + 1)])
            elif op == "<":
                prob = sum(pmf[: min(n + 1, k)])
            elif op == ">=":
                prob = sum(pmf[max(0, k) :])
            else:
                prob = sum(pmf[max(0, k + 1) :])
            lignes.append("")
            op_tex = {"<=": "\\leq", "<": "<", ">=": "\\geq", ">": ">", "=": "="}.get(op, op)
            lignes.append(
                f"La probabilité $P(X {op_tex} {k})$ vaut **{_fmt_num(prob, 6)}**, "
                f"soit {_fmt_num(prob * 100, 2)} %."
            )

        barres = []
        for k, pk in enumerate(pmf):
            actif = False
            if k_cible:
                op, kc = k_cible
                actif = (
                    (op == "=" and k == kc)
                    or (op == "<=" and k <= kc)
                    or (op == "<" and k < kc)
                    or (op == ">=" and k >= kc)
                    or (op == ">" and k > kc)
                )
            barres.append({"label": str(k), "valeur": pk, "actif": actif})
        spec = {
            "type": "barres",
            "titre": f"Distribution B({n}, {_fmt_num(p, 2)})",
            "barres": barres,
        }
        lignes.extend(["", _bloc_graphique(spec)])
        return "\n".join(lignes)

    # Loi normale N(mu, sigma)
    m_norm = re.search(
        r"(?:loi\s+normale|normale|\bN)\s*\(\s*(-?\d+(?:[.,]\d+)?)\s*[,;]\s*(\d+(?:[.,]\d+)?)\s*\)",
        question,
        re.I,
    )
    if m_norm:
        mu = float(m_norm.group(1).replace(",", "."))
        sigma = float(m_norm.group(2).replace(",", "."))
        if sigma <= 0:
            return None
        lignes = [
            f"Pour la loi normale $\\mathcal{{N}}({_fmt_num(mu)};\\ {_fmt_num(sigma)}^2)$, la moyenne vaut "
            f"$\\mu = {_fmt_num(mu)}$ et l'écart-type $\\sigma = {_fmt_num(sigma)}$.",
            "",
            "La probabilité cherchée est l'aire sous la courbe de Gauss, entre les bornes demandées :",
        ]
        a_zone = b_zone = None
        m_int = re.search(
            r"P\s*\(\s*(-?\d+(?:[.,]\d+)?)\s*<=?\s*X\s*<=?\s*(-?\d+(?:[.,]\d+)?)\s*\)",
            question,
            re.I,
        )
        m_uni = re.search(r"P\s*\(\s*X\s*(<=|<|>=|>)\s*(-?\d+(?:[.,]\d+)?)\s*\)", question, re.I)
        if m_int:
            a_zone = float(m_int.group(1).replace(",", "."))
            b_zone = float(m_int.group(2).replace(",", "."))
            prob = max(0.0, _norm_cdf(b_zone, mu, sigma) - _norm_cdf(a_zone, mu, sigma))
            lignes.append("")
            lignes.append(
                f"La probabilité $P({_fmt_num(a_zone)} \\leq X \\leq {_fmt_num(b_zone)})$ vaut "
                f"**{_fmt_num(prob, 6)}**, soit {_fmt_num(prob * 100, 2)} %."
            )
        elif m_uni:
            op = m_uni.group(1)
            val = float(m_uni.group(2).replace(",", "."))
            if op in ("<", "<="):
                prob = _norm_cdf(val, mu, sigma)
                a_zone, b_zone = mu - 4 * sigma, val
            else:
                prob = 1.0 - _norm_cdf(val, mu, sigma)
                a_zone, b_zone = val, mu + 4 * sigma
            lignes.append("")
            op_tex = {"<=": "\\leq", "<": "<", ">=": "\\geq", ">": ">"}.get(op, op)
            lignes.append(
                f"La probabilité $P(X {op_tex} {_fmt_num(val)})$ vaut **{_fmt_num(prob, 6)}**, "
                f"soit {_fmt_num(prob * 100, 2)} %."
            )

        gauss = (1.0 / (sigma * sp.sqrt(2 * sp.pi))) * sp.exp(
            -((_SYM_X - mu) ** 2) / (2 * sigma**2)
        )
        aires = (
            [{"courbe": 0, "a": a_zone, "b": b_zone, "couleur": "#3a6fd8"}]
            if a_zone is not None and b_zone is not None
            else None
        )
        spec = _spec_courbes(
            f"Densité N({_fmt_num(mu)}, {_fmt_num(sigma)})",
            [("f(x)", gauss, "#3a6fd8", False)],
            mu - 4 * sigma,
            mu + 4 * sigma,
            aires=aires,
        )
        lignes.extend(["", _bloc_graphique(spec)])
        return "\n".join(lignes)

    # Regression lineaire: x=[...] y=[...]
    m_reg = re.search(r"x\s*=\s*\[([^\]]+)\].*?y\s*=\s*\[([^\]]+)\]", question, re.I)
    if m_reg and re.search(r"\b(regression|affine|correlation|nuage)\b", q_s):
        try:
            xs = [
                float(v.strip().replace(",", ".")) for v in m_reg.group(1).split(",") if v.strip()
            ]
            ys = [
                float(v.strip().replace(",", ".")) for v in m_reg.group(2).split(",") if v.strip()
            ]
        except ValueError:
            return None
        if len(xs) >= 2 and len(xs) == len(ys):
            xa, ya = np.array(xs, dtype=float), np.array(ys, dtype=float)
            a, b = np.polyfit(xa, ya, 1)
            r = float(np.corrcoef(xa, ya)[0, 1]) if len(xs) > 1 else 1.0
            if abs(float(b)) < 1e-12:
                droite_txt = f"y = {_fmt_num(float(a), 4)} x"
            else:
                signe_b = "-" if float(b) < 0 else "+"
                droite_txt = f"y = {_fmt_num(float(a), 4)} x {signe_b} {_fmt_num(abs(float(b)), 4)}"
            lignes = [
                f"La droite d'ajustement du nuage de points est ${droite_txt}$, "
                f"avec un coefficient de corrélation $r = {_fmt_num(r, 4)}$.",
                "",
                "On ajuste le nuage par une droite des moindres carrés, puis on mesure la qualité de l'ajustement :",
                _aff(droite_txt),
                "",
                f"Le coefficient de détermination vaut $r^2 = {_fmt_num(r * r, 4)}$, "
                f"ce qui signifie que le modèle explique environ {_fmt_num(r * r * 100, 1)} % des variations.",
            ]
            droite = float(a) * _SYM_X + float(b)
            pts = [{"x": x, "y": y, "label": ""} for x, y in zip(xs, ys)]
            marge = max(1.0, (max(xs) - min(xs)) * 0.15)
            spec = _spec_courbes(
                "Nuage de points et régression",
                [("Régression", droite, "#ff6d00", False)],
                min(xs) - marge,
                max(xs) + marge,
                points_remarquables=pts,
            )
            lignes.extend(["", _bloc_graphique(spec)])
            return "\n".join(lignes)

    # Statistiques descriptives sur une liste de nombres
    if re.search(
        r"\b(statistiques?|stats|moyenne|mediane|ecart[- ]?type|variance|quartiles?)\b", q_s
    ):
        # Cherche des nombres dans [...] ou apres le mot-cle
        m_liste = re.search(r"\[([^\]]+)\]", question)
        zone = m_liste.group(1) if m_liste else re.sub(r"^.*?(?:de|:)\s*", "", question, flags=re.I)
        nums = [float(v.replace(",", ".")) for v in re.findall(r"-?\d+(?:[.,]\d+)?", zone)]
        if len(nums) >= 2:
            arr = np.sort(np.array(nums, dtype=float))
            n = len(arr)
            moy = float(np.mean(arr))
            med = float(np.median(arr))
            q1 = float(np.percentile(arr, 25))
            q3 = float(np.percentile(arr, 75))
            var_pop = float(np.var(arr, ddof=0))
            std_pop = float(np.std(arr, ddof=0))
            somme_txt = " + ".join(_fmt_num(float(v)) for v in nums[:8]) + (
                " + …" if len(nums) > 8 else ""
            )
            carres_txt = " + ".join(
                f"({_fmt_num(float(v))} - {_fmt_num(moy)})^2" for v in nums[:6]
            ) + (" + …" if len(nums) > 6 else "")
            serie = ", ".join(_fmt_num(float(v)) for v in nums[:8]) + (
                ", …" if len(nums) > 8 else ""
            )
            lignes = [
                f"La série ${serie}$ a pour moyenne **{_fmt_num(moy)}** et pour écart-type **{_fmt_num(std_pop)}**.",
                "",
                "On additionne les valeurs, on divise par l'effectif, puis on applique la formule de l'écart-type :",
                _aff(f"\\bar{{x}} = \\frac{{{somme_txt}}}{{{n}}} = {_fmt_num(moy)}"),
                _aff(f"\\sigma = \\sqrt{{\\frac{{{carres_txt}}}{{{n}}}}} = {_fmt_num(std_pop)}"),
                "",
                "| Indicateur | Valeur |",
                "| :--- | :---: |",
                f"| Effectif ($N$) | **{n}** |",
                f"| Minimum | {_fmt_num(float(arr[0]))} |",
                f"| Quartile $Q_1$ | {_fmt_num(q1)} |",
                f"| Médiane | **{_fmt_num(med)}** |",
                f"| Quartile $Q_3$ | {_fmt_num(q3)} |",
                f"| Maximum | {_fmt_num(float(arr[-1]))} |",
                f"| Moyenne ($\\bar{{x}}$) | **{_fmt_num(moy)}** |",
                f"| Variance ($\\sigma^2$) | {_fmt_num(var_pop)} |",
                f"| Écart-type ($\\sigma$) | **{_fmt_num(std_pop)}** |",
            ]
            if abs(med - moy) < 1e-9:
                lignes.extend(
                    [
                        "",
                        f"La distribution est symétrique autour de **{_fmt_num(moy)}** : moyenne et médiane sont égales.",
                    ]
                )
            spec = {
                "type": "barres",
                "titre": "Valeurs de la série statistique",
                "barres": [
                    {"label": str(i + 1), "valeur": float(v), "actif": False}
                    for i, v in enumerate(nums[:30])
                ],
            }
            lignes.extend(["", _bloc_graphique(spec)])
            return "\n".join(lignes)

    return None
