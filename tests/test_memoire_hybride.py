"""Tests P2-3 : memoire hybride BM25 + embeddings denses locaux, RRF, cache RAM."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import config
import memoire_obsidian as mo
import memoire_recherche as mr
from evals import eval_runner


class TestMemoireHybride(unittest.TestCase):
    def setUp(self):
        self.ancien_vault = mo.VAULT
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        mr.reinitialiser_cache()
        mo.regler_dossier(self.tmp.name)
        self.addCleanup(self._restaurer)
        self.patch_emb = mock.patch.object(mr, "_embeddings", return_value=None)
        self.patch_emb.start()
        self.addCleanup(self.patch_emb.stop)

    def _restaurer(self):
        mo.regler_dossier(self.ancien_vault)
        mr.reinitialiser_cache()

    def ecrire(self, nom, titre, texte):
        contenu = f"# Notes\n\n## {titre}\n\n{texte}\n"
        (Path(self.tmp.name) / nom).write_text(contenu, encoding="utf-8", newline="\n")

    def test_embedding_dense_local_deterministe_et_normalise(self):
        v1 = mr.embedding_dense_local("La facture détaille le montant à payer.")
        v2 = mr.embedding_dense_local("La facture détaille le montant à payer.")
        np.testing.assert_array_equal(v1, v2)
        self.assertAlmostEqual(float(np.linalg.norm(v1)), 1.0, places=5)
        proche = mr.embedding_dense_local("Le paiement de la facture")
        loin = mr.embedding_dense_local("Les crêpes cuisent dans la poêle")
        self.assertGreater(float(v1 @ proche), float(v1 @ loin))

    def test_bm25_et_fusion_rrf(self):
        self.ecrire("a.md", "Facture et paiement", "La facture détaille le montant à payer.")
        self.ecrire("b.md", "Cuisine des plats", "Pour bien cuire un plat, surveiller le feu.")
        self.ecrire("c.md", "Jardin potager", "Le jardin demande des tomates au printemps.")
        mo.precharger()
        resultats = mo.chercher("facturation client", k=5)
        self.assertTrue(resultats)
        self.assertEqual(resultats[0]["titre"], "Facture et paiement")
        self.assertGreater(resultats[0]["score"], 0.0)

        scores = mr.fusion_rrf({1: 5.0, 2: 4.0}, {2: 0.9, 3: 0.8}, k=60)
        self.assertEqual(max(scores, key=scores.get), 2)
        self.assertGreater(scores[2], scores[1])
        self.assertGreater(scores[2], scores[3])

    def test_repli_dense_local_sans_serveur_embeddings(self):
        self.ecrire("cuire.md", "Cuisine des plats", "Pour bien cuire un plat, le feu doux suffit.")
        self.ecrire("autre.md", "Piano", "Jouer une gamme lente chaque matin.")
        mo.precharger()
        with mock.patch.object(config, "MEMOIRE_HYBRIDE", True):
            resultats = mo.chercher("cuisson des plats", k=5)
        self.assertEqual(resultats[0]["titre"], "Cuisine des plats")

    def test_chargement_paresseux_et_budget_ram(self):
        self.ecrire("a.md", "Facture", "La facture détaille le montant à payer.")
        mo.precharger()
        conn = mo._connexion()
        self.assertIsNotNone(conn)
        doc_id, cle = conn.execute("SELECT id, cle FROM docs LIMIT 1").fetchone()
        vecteur = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
        conn.execute(
            "INSERT OR REPLACE INTO vecteurs(cle, dim, data) VALUES (?, ?, ?)",
            (cle, 4, vecteur.tobytes()),
        )
        conn.execute("UPDATE docs SET cle = ? WHERE id = ?", (cle, doc_id))
        conn.commit()
        conn.close()

        mr.reinitialiser_cache()
        with (
            mock.patch.object(config, "MEMOIRE_LAZY_LOADING", True),
            mock.patch.object(
                mr, "_vecteur_question", return_value=np.array([1, 0, 0, 0], dtype=np.float32)
            ),
        ):
            self.assertTrue(mo.precharger())
            self.assertIsNone(mo._CACHE["mat"])
            resultats = mo.chercher("facture", k=5)
            self.assertTrue(resultats)
            self.assertIsNotNone(mo._CACHE["mat"])
            self.assertGreater(mr.taille_cache_octets(), 0)

            mr.reinitialiser_cache()
            with mock.patch.dict(os.environ, {"SIGMA_MEMOIRE_RAM_MB": "0"}, clear=False):
                self.assertEqual(mr.budget_octets(), 0)
                conn = mo._connexion()
                self.assertIsNotNone(conn)
                scores = mr._scores_semantiques(conn, "facture")
                conn.close()
                self.assertTrue(scores)
                self.assertIsNone(mo._CACHE["mat"])

    def test_migration_ancienne_base(self):
        import sqlite3

        base = Path(self.tmp.name) / ".memoire.db"
        conn = sqlite3.connect(base)
        conn.execute(
            "CREATE TABLE docs(id INTEGER PRIMARY KEY, fichier TEXT, pos INTEGER, titre TEXT, "
            "extrait TEXT, cle TEXT, sigma INTEGER DEFAULT 1, usages INTEGER DEFAULT 0)"
        )
        conn.execute("CREATE TABLE mots(doc_id INTEGER, mot TEXT)")
        conn.execute("CREATE TABLE vecteurs(cle TEXT PRIMARY KEY, dim INTEGER, data BLOB)")
        conn.commit()
        conn.close()
        self.ecrire("note.md", "Note ancienne", "Un contenu lisible pour la migration.")
        self.assertTrue(mo.precharger())
        conn = mo._connexion()
        self.assertIsNotNone(conn)
        colonnes_docs = {ligne[1] for ligne in conn.execute("PRAGMA table_info(docs)")}
        colonnes_mots = {ligne[1] for ligne in conn.execute("PRAGMA table_info(mots)")}
        conn.close()
        self.assertIn("longueur", colonnes_docs)
        self.assertIn("tf", colonnes_mots)

    def test_recall_at_5_superieur_a_la_recherche_textuelle_simple(self):
        resultat = eval_runner.evaluer_memoire()
        self.assertGreaterEqual(resultat["total_requetes"], 10)
        self.assertGreaterEqual(resultat["memoire_recall_at_5"], 0.9, resultat["details"])
        self.assertLess(resultat["recall_at_5_textuel_simple"], resultat["memoire_recall_at_5"])
        self.assertGreater(resultat["gain_recall_at_5"], 0.2)


if __name__ == "__main__":
    unittest.main()
