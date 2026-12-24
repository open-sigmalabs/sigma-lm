"""Arithmetique et factorisation pour maths_numworks."""

from __future__ import annotations

import racines

import re
import sympy as sp
from maths_base import (
    _sans_accents,
    parser_expression,
)
from typing import (
    Any,
)


# ---------------------------------------------------------------------------
# 0. Algebre : factorisation, developpement, valeurs exactes
# ---------------------------------------------------------------------------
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
