"""Ecriture en texte des racines d'indice n : « ⁴√2 » au lieu de « 2^(1/4) ».

Bibliotheque standard uniquement : sert aussi bien au rendu Markdown (Qt) qu'aux
modules de maths, qui tournent dans un sous-processus sans Qt.
"""

from __future__ import annotations

import re

_EXPOSANTS = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
_PERMIS = set("0123456789+-=()nijk")


def indice_unicode(indice: str) -> str | None:
    """L'indice en exposants Unicode, ou None si un caractere n'a pas d'exposant."""
    s = indice.strip()
    if s and all(c in _PERMIS for c in s):
        return s.translate(_EXPOSANTS)
    return None


def racine_texte(indice: str, base: str) -> str:
    """Racine d'indice `indice` de `base`. Indice vide ou 2 : racine carree."""
    n = indice.strip()
    if n in ("", "2"):
        marque = "√"
    else:
        marque = (indice_unicode(n) or f"({n})") + "√"
    base = base.strip()
    return marque + (base if base.isalnum() else f"({base})")


_PUISSANCE_FRACTION = re.compile(r"(?<![\w.)])(\d+|[A-Za-z]\w*)\^\(1/(\d+)\)")


def vers_texte(texte: str) -> str:
    """Remplace `2^(1/4)` par `⁴√2` dans un texte (exposants 1/n avec n >= 2)."""

    def remplacer(m):
        return racine_texte(m.group(2), m.group(1)) if int(m.group(2)) >= 2 else m.group(0)

    return _PUISSANCE_FRACTION.sub(remplacer, texte)
