"""Tests P2-2 : cascade N0 deterministe -> N1 score local -> N2 local ou cloud."""

from __future__ import annotations

import time
import unittest
from unittest import mock

import apps_controle
import devises
import filtre_pii
import piily_onnx
import routage
from evals import eval_runner


class QuotaDispo:
    disponible = True
    raison_blocage = ""


def _calculer(question):
    return "ok", None


def _taux(de, vers):
    return 1.1, "2026-12-11"


class TestCascadeN0(unittest.TestCase):
    def setUp(self):
        p1 = mock.patch.object(apps_controle, "resoudre_ouverture", return_value=(None, ""))
        p2 = mock.patch.object(apps_controle.psutil, "process_iter", return_value=[])
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_outils_deterministes_et_latence_sous_50ms(self):
        for _ in range(3):  # charge les modules avant la mesure
            routage.cascade("Bonjour", _calculer, _taux, quota=QuotaDispo(), pseudo=True)
        resultat = routage.cascade("100 euros en dollars", _calculer, _taux)
        self.assertEqual(resultat.etage, "N0")
        self.assertEqual(resultat.decision, "outil")
        self.assertEqual(resultat.cible, "outil")
        self.assertEqual(resultat.outil, "devise")
        self.assertIn("110", resultat.reponse or "")
        self.assertLess(resultat.latence_ms, 50.0)

        maths = routage.cascade("résous x^2 - 4 = 0", lambda q: ("ok", "**2**"), _taux)
        self.assertEqual(maths.etage, "N0")
        self.assertEqual(maths.outil, "maths")
        self.assertLess(maths.latence_ms, 50.0)

        commande = routage.cascade("/mode auto", _calculer, _taux)
        self.assertEqual(commande.outil, "commande")
        self.assertEqual(commande.niveau, "N0")

    def test_devises_analyser_sans_reseau(self):
        self.assertTrue(devises.est_conversion("100 euros en dollars"))
        self.assertFalse(devises.est_conversion("explique la photosynthèse"))
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("réseau")):
            resultat = routage.cascade("100 euros en dollars", _calculer, _taux)
        self.assertEqual(resultat.outil, "devise")


class TestCascadeN1N2(unittest.TestCase):
    def setUp(self):
        p1 = mock.patch.object(apps_controle, "resoudre_ouverture", return_value=(None, ""))
        p2 = mock.patch.object(apps_controle.psutil, "process_iter", return_value=[])
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_score_onnx_local(self):
        class FauxEncodeur:
            def encode(self, texte, add_special_tokens=False):
                return type("Enc", (), {"ids": [1, 2] if texte else []})()

        class Ligne:
            def max(self):
                return 0.8

        class Matrice:
            size = 2

            def sum(self, axis=1):
                return Ligne()

        faux = object.__new__(piily_onnx.PiiLy)
        faux.tokenizer = FauxEncodeur()
        faux._class_probabilities = lambda ids: Matrice()
        self.assertAlmostEqual(faux.score("Bonjour"), 0.8)
        self.assertEqual(faux.score(""), 0.0)

    def test_n1_confidentiel_simple_reste_local_sans_cloud(self):
        with (
            mock.patch.object(filtre_pii, "disponible", return_value=True),
            mock.patch.object(filtre_pii, "score", return_value=0.92),
        ):
            resultat = routage.cascade(
                "Quelle est la capitale du Japon ?",
                _calculer,
                _taux,
                quota=QuotaDispo(),
                pseudo=True,
            )
        self.assertTrue(resultat.confidentiel)
        self.assertAlmostEqual(resultat.score_n1, 0.92)
        self.assertEqual(resultat.decision, "local")
        self.assertEqual(resultat.cible, "modeles_locaux")
        self.assertEqual(resultat.etages, ("N0", "N1", "N2"))
        self.assertTrue(resultat.modele_local.endswith(".gguf"))

    def test_repli_regex_si_modele_onnx_absent(self):
        with mock.patch.object(filtre_pii, "disponible", return_value=False):
            resultat = routage.cascade(
                "mon email est jean@example.com",
                _calculer,
                _taux,
                quota=QuotaDispo(),
                pseudo=True,
            )
        self.assertTrue(resultat.confidentiel)
        self.assertAlmostEqual(resultat.score_n1, 1.0)
        self.assertEqual(resultat.decision, "local")
        self.assertIn("Confidentiel", resultat.motif)

    def test_confidentiel_complexe_garde_la_pseudonymisation(self):
        question = "Rédige un courrier pour marie@example.org sur les nuages"
        with mock.patch.object(filtre_pii, "disponible", return_value=False):
            cloud = routage.cascade(question, _calculer, _taux, quota=QuotaDispo(), pseudo=True)
            local = routage.cascade(question, _calculer, _taux, quota=QuotaDispo(), pseudo=False)
        self.assertTrue(cloud.confidentiel)
        self.assertEqual(cloud.decision, "cloud")
        self.assertEqual(local.decision, "local")

    def test_requete_complexe_part_au_cloud_nim(self):
        resultat = routage.cascade(
            "écris un poème sur la mer et les vagues",
            _calculer,
            _taux,
            quota=QuotaDispo(),
            pseudo=True,
        )
        self.assertEqual(resultat.etage, "N2")
        self.assertEqual(resultat.decision, "cloud")
        self.assertEqual(resultat.cible, "routeur_nim")
        self.assertTrue(resultat.modele_cloud)
        self.assertTrue(resultat.categorie_cloud)
        self.assertTrue(resultat.motif.startswith("Cloud"))

    def test_simple_et_politiques(self):
        for phrase in ("Bonjour", "merci beaucoup", "comment vas-tu ?"):
            resultat = routage.cascade(phrase, _calculer, _taux, quota=QuotaDispo())
            self.assertEqual(resultat.decision, "local", phrase)
            self.assertEqual(resultat.motif, "Local", phrase)

        question = "explique la photosynthèse aux enfants"
        self.assertEqual(
            routage.cascade(
                question, _calculer, _taux, quota=QuotaDispo(), entreprise_interdit=True
            ).decision,
            "local",
        )
        self.assertEqual(
            routage.cascade(
                question, _calculer, _taux, quota=QuotaDispo(), forcer_local=True
            ).decision,
            "local",
        )

        class Plein:
            disponible = False
            raison_blocage = "Quota atteint"

        local = routage.cascade(question, _calculer, _taux, quota=Plein())
        self.assertEqual(local.decision, "local")
        self.assertIn("mode standard", local.motif)

        demander = routage.cascade(question, _calculer, _taux, quota=QuotaDispo(), mode="demander")
        self.assertEqual(demander.decision, "demander")
        externe = routage.cascade(question, _calculer, _taux, quota=QuotaDispo(), externe=True)
        self.assertEqual(externe.decision, "demander")

    def test_baisse_mesurable_des_appels_cloud(self):
        resultat = eval_runner.evaluer_cascade()
        self.assertGreaterEqual(resultat["total"], 20)
        self.assertEqual(resultat["cascade_decision_accuracy"], 1.0, resultat["ecarts"])
        self.assertLess(resultat["cloud_apres"], resultat["cloud_avant"])
        self.assertGreaterEqual(resultat["cascade_cloud_reduction"], 0.30)


if __name__ == "__main__":
    unittest.main()
