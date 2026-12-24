"""Utilitaires de texte pour la memoire : jetons, racines, extraits."""

from __future__ import annotations

import hashlib
import re
import unicodedata


_MOTS_VIDES = {
    "a",
    "ai",
    "au",
    "aux",
    "avec",
    "ce",
    "ces",
    "cet",
    "cette",
    "dans",
    "de",
    "des",
    "du",
    "elle",
    "en",
    "est",
    "et",
    "eu",
    "fait",
    "faire",
    "fois",
    "il",
    "ils",
    "je",
    "la",
    "le",
    "les",
    "leur",
    "lui",
    "ma",
    "mais",
    "me",
    "mes",
    "moi",
    "mon",
    "ne",
    "nos",
    "notre",
    "nous",
    "on",
    "ou",
    "par",
    "pas",
    "peu",
    "pour",
    "pourquoi",
    "que",
    "quel",
    "quelle",
    "qui",
    "sa",
    "se",
    "ses",
    "si",
    "son",
    "sont",
    "sur",
    "ta",
    "te",
    "tes",
    "toi",
    "ton",
    "tu",
    "un",
    "une",
    "vos",
    "votre",
    "vous",
    "y",
    "the",
    "and",
    "comment",
    "combien",
    "quand",
    "donne",
    "donner",
    "peux",
    "veux",
    "veut",
    "svp",
    "merci",
    "stp",
    "sil",
    "plait",
    "aide",
    "aider",
    "explique",
}


_DECHETS = (
    "service indisponible",
    "reponse vide",
    "arrete.",
    "aucun texte cible",
    "aucun texte ciblé",
    "quota gemini",
    "erreur :",
)


_SUFFIXES = (
    "issements",
    "issement",
    "ations",
    "ation",
    "euses",
    "eux",
    "ee",
    "es",
    "s",
    "e",
    "er",
    "ez",
    "ant",
)


def _sans_accents(texte: str) -> str:
    retour = unicodedata.normalize("NFD", texte)
    return "".join(c for c in retour if unicodedata.category(c) != "Mn")


def _racine(mot: str) -> str:
    """Racine grossiere : derivee/deriver -> deriv, puissances/puissance -> puissanc."""
    for suffixe in _SUFFIXES:
        if mot.endswith(suffixe) and len(mot) - len(suffixe) >= 4:
            return mot[: -len(suffixe)]
    return mot


def jetons(texte: str) -> list[str]:
    """Mots significatifs normalises (sans accents, sans mots vides, racines)."""
    brut = _sans_accents(texte.lower())
    trouve = re.findall(r"[a-z]{3,}[a-z0-9]*|[0-9]{2,}", brut)
    return [_racine(mot) for mot in trouve if mot not in _MOTS_VIDES]


def _titre(question: str, maximum: int = 70) -> str:
    propre = " ".join(question.split())
    if len(propre) > maximum:
        propre = propre[: maximum - 1].rstrip() + "…"
    return propre or "(question vide)"


def _empreinte(titre: str, extrait: str) -> str:
    return hashlib.sha1(f"{titre}\x1f{extrait}".encode("utf-8")).hexdigest()


def _est_dechet(texte: str) -> bool:
    plat = _sans_accents(texte.lower()).strip()
    if len(plat) < 24:
        return True
    return any(_sans_accents(mot) in plat for mot in _DECHETS)


def _valeur(corps: str, usages: int) -> float:
    """Importance approximative : contenu, chiffres, reutilisation."""
    note = 0.55 * min(1.0, len(jetons(corps)) / 40.0)
    note += 0.25 if re.search(r"\d", corps) else 0.0
    note += 0.20 * min(1.0, usages / 5.0)
    return note
