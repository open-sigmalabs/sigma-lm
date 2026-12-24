"""Tests du harnais d'evaluation P2-1 : corpus, metriques et alerte de regression."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from evals import eval_runner

ROOT = Path(__file__).resolve().parent.parent


class TestEvalCorpus(unittest.TestCase):
    def test_corpus_routage_500_cas(self):
        cas = eval_runner.charger_tsv(ROOT / "tests_corpus.tsv")
        self.assertGreaterEqual(len(cas), 500)
        outils = {attendu for attendu, _ in cas}
        for nom in ("carte", "commande", "devise", "maths", "modele", "outils", "app", "refus"):
            self.assertIn(nom, outils)

    def test_corpus_maths_et_pii(self):
        maths = eval_runner.charger_tsv(ROOT / "evals" / "maths_eval.tsv")
        pii = eval_runner.charger_tsv(ROOT / "evals" / "pii_eval.tsv")
        self.assertGreaterEqual(len(maths), 80)
        self.assertGreaterEqual(len(pii), 80)
        self.assertEqual({label for _, label in pii}, {"0", "1"})
        total = len(eval_runner.charger_tsv(ROOT / "tests_corpus.tsv")) + len(maths) + len(pii)
        self.assertGreaterEqual(total, 500)


class TestEvalMetriques(unittest.TestCase):
    def test_routage_exactitude(self):
        resultat = eval_runner.evaluer_routage()
        self.assertGreaterEqual(resultat["total"], 500)
        self.assertEqual(resultat["routing_accuracy"], 1.0, resultat["ecarts"][:3])

    def test_maths_em_echantillon(self):
        resultat = eval_runner.evaluer_maths(moteur="direct", limite=8)
        self.assertEqual(resultat["total"], 8)
        self.assertGreaterEqual(resultat["maths_em"], 0.875, resultat)

    def test_pii_f1(self):
        resultat = eval_runner.evaluer_pii()
        self.assertGreaterEqual(resultat["total"], 80)
        self.assertGreaterEqual(resultat["pii_f1"], 0.8, resultat["pii_detail"])
        self.assertIn("filtre_pii_f1", resultat)

    def test_regression_au_dela_de_2_points(self):
        baseline = {"routing_accuracy": 1.0, "maths_em": 1.0, "pii_f1": 1.0}
        courant = {"routing_accuracy": 0.979, "maths_em": 0.99, "pii_f1": 1.0}
        regressions = eval_runner.verifier_regression(courant, baseline)
        self.assertEqual([r["metrique"] for r in regressions], ["routing_accuracy"])
        self.assertAlmostEqual(regressions[0]["baisse_points"], 2.1, places=2)

    def test_pas_d_alerte_a_2_points(self):
        baseline = {"routing_accuracy": 1.0}
        courant = {"routing_accuracy": 0.98}
        self.assertEqual(eval_runner.verifier_regression(courant, baseline), [])

    def test_baseline_valide(self):
        baseline = json.loads((ROOT / "evals" / "baseline.json").read_text(encoding="utf-8"))
        for nom in eval_runner.MESURES:
            self.assertIn(nom, baseline)
            if baseline[nom] is not None:
                self.assertGreaterEqual(baseline[nom], 0.0)
                self.assertLessEqual(baseline[nom], 1.0)

    def _cli(self, phrase_routage: str):
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp)
            (dossier / "routage.tsv").write_text(phrase_routage, encoding="utf-8")
            (dossier / "maths.tsv").write_text("Combien font 2+2 ?\t4\n", encoding="utf-8")
            (dossier / "pii.tsv").write_text("jean@example.com\t1\nbonjour\t0\n", encoding="utf-8")
            (dossier / "baseline.json").write_text(
                json.dumps(
                    {
                        "routing_accuracy": 1.0,
                        "maths_em": 1.0,
                        "pii_f1": 1.0,
                        "filtre_pii_f1": None,
                    }
                ),
                encoding="utf-8",
            )
            code = eval_runner.main(
                [
                    "--corpus",
                    str(dossier / "routage.tsv"),
                    "--maths",
                    str(dossier / "maths.tsv"),
                    "--pii",
                    str(dossier / "pii.tsv"),
                    "--baseline",
                    str(dossier / "baseline.json"),
                    "--moteur-maths",
                    "direct",
                    "--check-regression",
                    "--rapport",
                    str(dossier / "rapport.json"),
                ]
            )
            rapport = None
            chemin = dossier / "rapport.json"
            if chemin.exists():
                rapport = json.loads(chemin.read_text(encoding="utf-8"))
        return code, rapport

    def test_cli_sans_regression_code_0(self):
        code, rapport = self._cli("modele\tExplique la photosynthèse\n")
        self.assertEqual(code, 0)
        self.assertEqual(rapport["regressions"], [])

    def test_cli_alerte_regression_code_3(self):
        code, rapport = self._cli("maths\tExplique la photosynthèse\n")
        self.assertEqual(code, 3)
        self.assertEqual([r["metrique"] for r in rapport["regressions"]], ["routing_accuracy"])


if __name__ == "__main__":
    unittest.main()
