"""Rapport de support : controle d'installation + journal, a joindre a un ticket."""

from __future__ import annotations

import platform
import re
from pathlib import Path

import config
import diagnostic
import journal


def masquer(texte: str) -> str:
    """Retire le nom d'utilisateur des chemins, et toute cle qui trainerait."""
    maison = str(Path.home())
    if len(maison) > 1:
        texte = texte.replace(maison, "~")
    texte = re.sub(r"(?i)([a-z]:\\Users\\|/home/|/Users/)[^\\/\n]+", r"\1[utilisateur]", texte)
    return re.sub(r"(?i)\b(nvapi-|sk-|hf_|AIza)[\w-]{8,}", "[cle]", texte)


def composer(lg: str = "fr", lignes=None) -> str:
    if lignes is None:
        lignes = diagnostic.controler(lg)
    parties = [
        f"Sigma {config.VERSION} | {platform.system()} {platform.release()} | "
        f"Python {platform.python_version()}",
        "",
        diagnostic.rediger(lignes, lg),
        "",
        "--- journal ---",
        *(journal.dernieres_lignes() or ["(vide)"]),
    ]
    return masquer("\n".join(parties)) + "\n"
