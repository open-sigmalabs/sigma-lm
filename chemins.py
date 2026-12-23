"""Dossiers de Sigma, pour la version source et pour l'executable PyInstaller.

- DOSSIER_RESSOURCES : code, images, polices, assets (dans l'exe : dossier interne).
- DOSSIER_APP : dossier modifiable, ou vivent Memoire/, modeles/, llama/, .env,
  mcp.json, skills/, modele_pii/. Dans l'exe : le dossier qui contient Sigma.exe.
"""

from __future__ import annotations

import sys
from pathlib import Path


def est_fige() -> bool:
    """Vrai dans l'executable PyInstaller (sys.frozen)."""
    return bool(getattr(sys, "frozen", False))


def dossier_ressources() -> Path:
    if est_fige():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def dossier_application() -> Path:
    if est_fige():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


DOSSIER_RESSOURCES = dossier_ressources()
DOSSIER_APP = dossier_application()
