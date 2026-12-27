import io
import json
import threading
import unittest
import urllib.error
from unittest import mock

import routeur_libre


def _flux(*textes):
    lignes = [
        "data: " + json.dumps({"choices": [{"delta": {"content": t}}]}) + "\n" for t in textes
    ]
    return io.BytesIO("".join(lignes + ["data: [DONE]\n"]).encode())


class TestRouteurLibre(unittest.TestCase):
    def setUp(self):
        routeur_libre._en_pause.clear()
        self.modeles = mock.patch.object(routeur_libre, "modeles", lambda: ["a", "b"])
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
        self.assertIn("a", routeur_libre._en_pause)

    def test_tout_sature(self):
        def ouvrir(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 429, "trop", {}, None)

        with mock.patch("urllib.request.urlopen", ouvrir), self.assertRaises(RuntimeError):
            self.demander()

    def test_choix_des_modeles(self):
        noms = ["qwen3guard-gen-8b", "qwen3-vl-30b", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-120b"]
        self.assertEqual(
            routeur_libre._choisir(noms), ["gpt-oss-120b", "Meta-Llama-3_3-70B-Instruct"]
        )


if __name__ == "__main__":
    unittest.main()
