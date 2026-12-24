"""Tests d'observabilite : journal JSON structure et aucun print dans la logique."""

import ast
import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAMPS = (
    "timestamp",
    "trace_id",
    "module",
    "latence_ms",
    "provider",
    "modele",
    "tokens_in",
    "tokens_out",
    "erreur",
)


class TestJournalJSON(unittest.TestCase):
    def setUp(self):
        import journal

        self.journal = journal
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(journal.fermer)
        self.assertTrue(journal.ouvrir(self.tmp.name))
        self.addCleanup(journal.effacer_trace)

    def lignes(self):
        chemin = Path(self.tmp.name) / "sigma.log"
        return [
            json.loads(ligne)
            for ligne in chemin.read_text(encoding="utf-8").splitlines()
            if ligne.strip()
        ]

    def test_evenement_ecrit_un_json_complet_et_masque_le_texte(self):
        trace = self.journal.nouveau_trace()
        self.journal.evenement(
            "generation",
            module="demo",
            latence_ms=42,
            provider="nvidia",
            modele="nvidia/nemotron-3.5-lightning-30b-a3b",
            tokens_in=12,
            tokens_out=34,
            erreur=None,
            secret="texte prive avec espaces",
        )
        lignes = self.lignes()
        self.assertEqual(len(lignes), 1)
        entree = lignes[0]
        for champ in CHAMPS:
            self.assertIn(champ, entree, champ)
        self.assertEqual(entree["evenement"], "generation")
        self.assertEqual(entree["niveau"], "INFO")
        self.assertEqual(entree["trace_id"], trace)
        self.assertEqual(entree["module"], "demo")
        self.assertEqual(entree["latence_ms"], 42)
        self.assertEqual(entree["provider"], "nvidia")
        self.assertEqual(entree["modele"], "nvidia/nemotron-3.5-lightning-30b-a3b")
        self.assertEqual(entree["tokens_in"], 12)
        self.assertEqual(entree["tokens_out"], 34)
        self.assertIsNone(entree["erreur"])
        self.assertEqual(entree["secret"], "[masque]")
        moment = datetime.fromisoformat(entree["timestamp"].replace("Z", "+00:00"))
        self.assertIsNotNone(moment.tzinfo)

    def test_exception_ecrit_le_type_et_la_pile_sans_le_message(self):
        try:
            raise ValueError("question privee de l'utilisateur")
        except ValueError as exc:
            self.journal.exception("generation", exc)
        entree = self.lignes()[0]
        for champ in CHAMPS:
            self.assertIn(champ, entree, champ)
        self.assertEqual(entree["niveau"], "ERROR")
        self.assertEqual(entree["evenement"], "generation")
        self.assertIn("ValueError", entree["erreur"])
        self.assertIn("test_observabilite.py", entree["erreur"])
        self.assertNotIn("question privee", json.dumps(entree, ensure_ascii=False))
        self.assertTrue(entree["trace_id"])

    def test_console_trace_et_garde_la_sortie_cli(self):
        flux = io.StringIO()
        with contextlib.redirect_stdout(flux):
            self.journal.console("OK : test", module="sbom", code_retour=0)
        self.assertEqual(flux.getvalue(), "OK : test\n")
        entree = self.lignes()[0]
        self.assertEqual(entree["evenement"], "console")
        self.assertEqual(entree["module"], "sbom")
        self.assertEqual(entree["code_retour"], 0)


class TestZeroPrint(unittest.TestCase):
    def test_aucun_print_dans_la_logique_ni_les_scripts(self):
        fichiers = sorted(p for p in ROOT.glob("*.py") if not p.name.startswith("tests_"))
        fichiers.append(ROOT / "sigma.pyw")
        trouves = {}
        for p in fichiers:
            arbre = ast.parse(p.read_text(encoding="utf-8-sig"))
            appels = [
                n
                for n in ast.walk(arbre)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"
            ]
            if appels:
                trouves[p.name] = len(appels)
        self.assertEqual(trouves, {})
