import io
import json
import threading
import unittest
import urllib.error
from unittest import mock

import config
import routeur_libre
import routeur_tor


def _flux(*textes):
    lignes = [
        "data: " + json.dumps({"choices": [{"delta": {"content": t}}]}) + "\n" for t in textes
    ]
    return io.BytesIO("".join(lignes + ["data: [DONE]\n"]).encode())


class TestRouteurLibre(unittest.TestCase):
    def setUp(self):
        routeur_libre._en_pause.clear()
        routeur_libre._envois.clear()
        self.modeles = mock.patch.object(
            routeur_libre,
            "modeles",
            lambda f, tor=False: ["a", "b"] if f is routeur_libre.OVH else ["k:free"],
        )
        self.modeles.start()
        self.addCleanup(self.modeles.stop)

    def demander(self):
        messages = [{"role": "user", "content": "bonjour"}]
        return "".join(routeur_libre.demander_libre(messages, threading.Event()))

    def test_bascule_apres_429_sans_cle(self):
        requetes = []

        def ouvrir(req, timeout=0):
            requetes.append(req)
            if len(requetes) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "trop", {}, None)
            return _flux("Sal", "ut")

        with mock.patch("urllib.request.urlopen", ouvrir):
            self.assertEqual(self.demander(), "Salut")
        self.assertEqual([json.loads(r.data)["model"] for r in requetes], ["a", "b"])
        self.assertFalse(any(r.has_header("Authorization") for r in requetes))
        self.assertIn("OVHcloud:a", routeur_libre._en_pause)

    def test_tout_sature(self):
        def ouvrir(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 429, "trop", {}, None)

        with mock.patch("urllib.request.urlopen", ouvrir), self.assertRaises(RuntimeError):
            self.demander()

    def test_kilo_prend_le_relais_et_le_modele_est_nomme(self):
        def ouvrir(req, timeout=0):
            if "kilo" not in req.full_url:
                raise urllib.error.HTTPError(req.full_url, 429, "trop", {}, None)
            return _flux("ok")

        recu = []
        with mock.patch("urllib.request.urlopen", ouvrir):
            messages = [{"role": "user", "content": "bonjour"}]
            routeur_libre.repondre(messages, threading.Event(), None, None, recu.append, True)
        self.assertEqual(recu, [("modele", "Sigma · Kilo"), ("texte", "ok")])

    def test_chaque_modele_retenu_a_un_nom(self):
        for motif, nom in config.NOMS_LIBRES:
            self.assertTrue(config.nom_modele(motif).startswith("Sigma "), (motif, nom))

    def test_kilo_jamais_de_modele_payant(self):
        liste = {"data": [{"id": "gpt-oss-120b"}, {"id": "openai/gpt-oss-20b:free"}]}
        self.modeles.stop()
        routeur_libre._listes.clear()
        with mock.patch(
            "urllib.request.urlopen", lambda r, timeout=0: io.BytesIO(json.dumps(liste).encode())
        ):
            self.assertEqual(routeur_libre.modeles(routeur_libre.KILO), ["openai/gpt-oss-20b:free"])
        routeur_libre._listes.clear()
        self.modeles.start()

    def test_tor_coupe_kilo_et_ne_repasse_jamais_en_direct(self):
        def direct(*a, **k):
            raise AssertionError("connexion directe")

        def ouvrir(req, timeout=0, jeton=""):
            self.assertIn("ovh", req.full_url)
            raise urllib.error.HTTPError(req.full_url, 429, "trop", {}, None)

        with (
            mock.patch("urllib.request.urlopen", direct),
            mock.patch.object(routeur_tor, "attendre", lambda stop: None),
            mock.patch.object(routeur_tor, "ouvrir", ouvrir),
            self.assertRaises(RuntimeError),
        ):
            list(routeur_libre.demander_libre([], threading.Event(), kilo=True, tor=True))

    def test_tor_absent_rien_n_est_envoye(self):
        with (
            mock.patch.object(routeur_tor, "installe", return_value=False),
            mock.patch("urllib.request.urlopen", side_effect=AssertionError),
            self.assertRaisesRegex(RuntimeError, "rien n'a été envoyé"),
        ):
            list(routeur_libre.demander_libre([], threading.Event(), tor=True))

    def test_circuit_neuf_a_chaque_demande_sans_relever_la_limite(self):
        jetons = []

        def ouvrir(req, timeout=0, jeton=""):
            jetons.append(jeton)
            return _flux("ok")

        with (
            mock.patch.object(routeur_tor, "attendre", lambda stop: None),
            mock.patch.object(routeur_tor, "ouvrir", ouvrir),
        ):
            for _ in range(4):  # 2 modeles x 2 requetes par minute
                list(routeur_libre.demander_libre([], threading.Event(), tor=True))
            with self.assertRaises(RuntimeError):
                list(routeur_libre.demander_libre([], threading.Event(), tor=True))
        self.assertEqual(len(jetons), 4)
        self.assertEqual(len(set(jetons)), 4)

    def test_choix_des_modeles(self):
        noms = ["qwen3guard-gen-8b", "qwen3-vl-30b", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-120b"]
        self.assertEqual(
            routeur_libre._choisir(noms), ["gpt-oss-120b", "Meta-Llama-3_3-70B-Instruct"]
        )


if __name__ == "__main__":
    unittest.main()
