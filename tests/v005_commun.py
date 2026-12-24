"""Commun aux tests de la version 0.0.5 : imports, racine et sous-processus Qt."""

from __future__ import annotations

import stat
import subprocess
import sys
import tempfile
import time
import zipfile

from tests.commun import *  # noqa: F401,F403
from tests.commun import ROOT  # noqa: F401

_ICI = ROOT


def _sous_processus(theme_choisi, code, corps):
    """Execute `corps` dans un Qt tout neuf avec SIGMA_THEME ; renvoie la sortie standard."""
    env = dict(
        os.environ, QT_QPA_PLATFORM="offscreen", HOME=tempfile.mkdtemp(), SIGMA_THEME=theme_choisi
    )
    script = (
        "import sys, tempfile; sys.path.insert(0, %r)\n"
        "from PySide6.QtWidgets import QApplication\n"
        "app = QApplication([])\n"
        "import tests_assistant as T, langue, theme, fenetre_dialogue as FD\n"
        "m = T.charger_sigma_module(); m.charger_police(app); langue.choisir(%r)\n"
        % (str(_ICI), code)
    ) + corps
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        cwd=str(_ICI),
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr[-500:])
    return proc.stdout
