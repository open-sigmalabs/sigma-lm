"""Garde-fou anti-invention.

Le petit modele peut affirmer un resultat faux avec assurance. Ce module
recalcule les egalites numeriques citees dans une reponse libre et signale
les erreurs, au lieu de les laisser passer pour certaines.

Il ne verifie que ce qui est verifiable : les calculs ecrits sous la forme
`a op b = c` ou `x % de y = z`. Le reste (opinions, faits, definitions)
n'est pas juge : on se contente alors d'un avertissement discret.
"""

from __future__ import annotations

import re
from fractions import Fraction

_SIGNE = r"-?\d+(?:[.,]\d+)?"
_MOTIF_OPERATION = re.compile(
    r"(?<![\d.,])(" + _SIGNE + r")\s*([+\-×x*÷/])\s*(" + _SIGNE + r")\s*=\s*(" + _SIGNE + r")(?!\d)"
)
_MOTIF_POURCENTAGE = re.compile(
    r"(" + _SIGNE + r")\s*%\s*(?:de|d')\s*(" + _SIGNE + r")\s*=\s*(" + _SIGNE + r")"
)
_MOTIF_CODE = re.compile(r"```[\s\S]*?```|`[^`\n]*`|\$\$[\s\S]*?\$\$|\$[^$\n]*\$")
# chiffres qui engagent l'exactitude : pourcentage, unite, annee, decimal
_MOTIF_AFFIRMATION = re.compile(
    r"\d\s*%|\d[\d\s.,]*\s*(?:€|euros?|km|kg|cm|mm|litres?|habitants?|millions?)\b"
    r"|\b(?:19|20)\d{2}\b|\d+[.,]\d+"
)


def _nombre(texte: str) -> Fraction | None:
    try:
        return Fraction(texte.replace(" ", "").replace("\u202f", "").replace(",", "."))
    except Exception:
        return None


def _arrondi_acceptable(trouve: Fraction, attendu: Fraction, ecrit: str) -> bool:
    """« 1/3 = 0,33 » est un arrondi, pas une erreur."""
    if trouve == attendu:
        return True
    decimales = 0
    if "," in ecrit:
        decimales = len(ecrit.split(",")[-1])
    elif "." in ecrit:
        decimales = len(ecrit.split(".")[-1])
    return abs(trouve - attendu) <= Fraction(1, 2 * 10**decimales)


def _afficher(valeur: Fraction) -> str:
    if valeur.denominator == 1:
        return str(valeur.numerator)
    decimal = float(valeur)
    texte = f"{decimal:.6f}".rstrip("0").rstrip(".")
    return texte.replace(".", ",")


def _calculer(a: str, op: str, b: str) -> Fraction | None:
    gauche, droite = _nombre(a), _nombre(b)
    if gauche is None or droite is None:
        return None
    try:
        if op == "+":
            return gauche + droite
        if op == "-":
            return gauche - droite
        if op in ("×", "x", "*"):
            return gauche * droite
        if op in ("÷", "/"):
            return None if droite == 0 else gauche / droite
    except Exception:
        return None
    return None


def _propre(texte: str) -> str:
    """On ignore ce qui est dans du code ou des formules LaTeX."""
    return _MOTIF_CODE.sub(" ", texte or "")


def controler(texte: str) -> list[dict]:
    """Liste les calculs faux trouves dans le texte (vide si tout est juste)."""
    contenu = _propre(texte)
    problemes: list[dict] = []

    for trouve in _MOTIF_POURCENTAGE.finditer(contenu):
        taux, base, annonce = trouve.groups()
        attendu = _calculer(taux, "*", base)
        if attendu is None:
            continue
        attendu = attendu / 100
        valeur = _nombre(annonce)
        if valeur is None:
            continue
        if not _arrondi_acceptable(valeur, attendu, annonce):
            problemes.append(
                {
                    "extrait": trouve.group(0).strip(),
                    "attendu": _afficher(attendu),
                }
            )

    for trouve in _MOTIF_OPERATION.finditer(contenu):
        a, op, b, annonce = trouve.groups()
        attendu = _calculer(a, op, b)
        if attendu is None:
            continue
        valeur = _nombre(annonce)
        if valeur is None:
            continue
        if not _arrondi_acceptable(valeur, attendu, annonce):
            problemes.append(
                {
                    "extrait": trouve.group(0).strip(),
                    "attendu": _afficher(attendu),
                }
            )

    vus, uniques = set(), []
    for probleme in problemes:
        if probleme["extrait"] in vus:
            continue
        vus.add(probleme["extrait"])
        uniques.append(probleme)
    return uniques[:5]


def contient_affirmations(texte: str) -> bool:
    """La reponse avance-t-elle des chiffres qui engagent son exactitude ?"""
    return bool(_MOTIF_AFFIRMATION.search(_propre(texte)))


def bloc_alerte(problemes: list[dict]) -> str:
    """Bloc markdown ajoute a la reponse quand un calcul est faux."""
    if not problemes:
        return ""
    lignes = ["**Vérification automatique :** ce calcul est incorrect.", ""]
    for probleme in problemes:
        lignes.append(f"- `{probleme['extrait']}` → le bon résultat est **{probleme['attendu']}**")
    lignes.append("")
    lignes.append(
        "*Corrigé par le vérificateur local ; le reste de la réponse n'a pas été contrôlé.*"
    )
    return "\n".join(lignes)


def pied_non_verifie() -> str:
    """Mention discrete quand rien n'a pu etre verifie."""
    return (
        "*Réponse non vérifiée : aucun solveur exact ni note de mémoire ne couvre cette question.*"
    )


def resume(problemes: list[dict]) -> str:
    if not problemes:
        return "calculs cohérents"
    return f"{len(problemes)} calcul(s) corrigé(s)"
