"""Reponse de maths courte d'abord, detail a la demande."""

from __future__ import annotations

import re

_GRAPHE = re.compile(r"(?s)```sigma-(?:graph|map)\b.*?```")


def resumer(markdown: str) -> str:
    """Le resultat et les graphiques ; rend le texte intact s'il n'y a rien a replier."""
    graphes = _GRAPHE.findall(markdown)
    blocs = [b.strip() for b in _GRAPHE.sub("", markdown).split("\n\n") if b.strip()]
    if len(blocs) < 2:
        return markdown
    garde = 1
    # « Les premiers nombres premiers sont : » sans la liste ne repond a rien
    while garde < len(blocs) and blocs[garde - 1].rstrip("*").endswith(":"):
        garde += 1
    # titre seul, puis le resultat
    while garde < len(blocs) and blocs[garde - 1].startswith("#"):
        garde += 1
    if garde >= len(blocs):
        return markdown
    return "\n\n".join(blocs[:garde] + graphes)
