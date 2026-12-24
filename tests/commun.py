"""Commun aux suites de tests de Sigma Assistant : imports, environnement et aides."""

from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import patch

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent  # noqa: E402
import apps_controle  # noqa: E402
import calcul  # noqa: E402
import cartes  # noqa: E402
import coding  # noqa: E402
import demarrage  # noqa: E402
import devises  # noqa: E402
import documents as documents_57  # noqa: E402
import en_ligne as en_ligne_58  # noqa: E402
import entreprise  # noqa: E402
import fenetre_cloud as fenetre_cloud_57  # noqa: E402
import filtre_pii  # noqa: E402
import filtre_sensible  # noqa: E402
import filtre_sensible as filtre_57  # noqa: E402
import filtre_sensible as filtre_58  # noqa: E402
import formules  # noqa: E402
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import langue  # noqa: E402
import markdown_vue  # noqa: E402
import maths_numworks  # noqa: E402
import mcp  # noqa: E402
import memoire_obsidian  # noqa: E402
import messages_erreur  # noqa: E402
import modes  # noqa: E402
import outils  # noqa: E402
import problemes_texte  # noqa: E402
import pseudonymisation as pseudo_58  # noqa: E402
import raccourcis  # noqa: E402
import routage  # noqa: E402
import routeur_gemini  # noqa: E402
import routeur_nim  # noqa: E402
import securite  # noqa: E402
import skills  # noqa: E402
import verificateur  # noqa: E402
import web  # noqa: E402
import web as web_57  # noqa: E402

# La langue par defaut de Sigma est l'anglais ; les tests existants verifient
# les textes francais. TestLangue gere lui-meme le choix de langue.
langue.choisir("fr")

# les tests n'ecrivent jamais dans la vraie memoire
_BAC = Path(tempfile.mkdtemp(prefix="sigma-tests-"))
os.environ["SIGMA_MEMOIRE"] = str(_BAC)
memoire_obsidian.VAULT = _BAC
memoire_obsidian.BASE = _BAC / ".memoire.db"
memoire_obsidian.CORBEILLE = _BAC / ".corbeille.md"


def charger_sigma_module():
    chemin = ROOT / "sigma.pyw"
    loader = importlib.machinery.SourceFileLoader("sigma_app", str(chemin))
    spec = importlib.util.spec_from_loader("sigma_app", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def _pomper(app, fen, delai=10):
    t = time.time()
    while fen.busy and time.time() - t < delai:
        app.processEvents()
        time.sleep(0.02)
    for _ in range(20):
        app.processEvents()
        time.sleep(0.01)


class _Isole:
    """Fenetre dont les reglages vivent dans un .ini temporaire (pas dans le registre)."""

    @staticmethod
    def fenetre(sigma_mod, tmp, valeurs=None, quota=None):
        from PySide6.QtCore import QSettings as QS

        ini = str(Path(tmp) / "reglages.ini")
        pre = QS(ini, QS.IniFormat)
        # Les tests d'interface existants verifient les textes francais.
        reglages = {"langue": "fr"}
        reglages.update(valeurs or {})
        for cle, val in reglages.items():
            pre.setValue(cle, val)
        pre.sync()
        vrai = sigma_mod.QSettings
        sigma_mod.QSettings = lambda *a, **k: QS(ini, QS.IniFormat)
        try:
            q = quota or routeur_nim.quota_defaut(Path(tmp) / "q.json")
            fen = sigma_mod.Sigma(quota=q)
        finally:
            sigma_mod.QSettings = vrai
        fen.cle_nim = lambda: "nim-key"
        fen.historique.clear()
        return fen, ini


class _AvecFenetre:
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def fenetre(self, tmp, mode="auto"):
        q = routeur_nim.quota_defaut(Path(tmp) / "nim.json")
        fen, _ = _Isole.fenetre(self.sigma_mod, tmp, quota=q)
        fen.mode_en_ligne, fen.avis_en_ligne = mode, True
        fen.historique.clear()
        fen.appels = []
        fen._demarrer_execution = lambda msgs, c, h, utiliser_cloud=False: fen.appels.append(
            (utiliser_cloud, msgs, h)
        )
        fen.affiches = []
        vrai_afficher = fen.afficher

        def enregistrer(
            texte, *a, **k
        ):  # la vue ne rend pas de texte brut : on garde ce qu'on lui donne
            fen.affiches.append(
                " ".join([str(texte)] + [str(x) for x in a] + [str(v) for v in k.values()])
            )
            return vrai_afficher(texte, *a, **k)

        fen.afficher = enregistrer
        fen.vu = lambda: " ".join(fen.affiches).replace("\xa0", " ")
        fen.appels_mcp = []
        fen.commande_mcp = lambda *a, **k: fen.appels_mcp.append(a)
        fen.proposer_appel_mcp = lambda *a, **k: fen.appels_mcp.append(a)
        return fen

    def fichier(self, tmp, nom, texte):
        p = Path(tmp) / nom
        p.write_text(texte, encoding="utf-8")
        return p
