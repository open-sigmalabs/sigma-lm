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
        self.modeles = mock.patch.object(routeur_libre, "modeles", lambda *a, **k: ["a", "b"])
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

    def test_sigma_mini_4_et_niveaux_effort(self):
        noms = [
            "Meta-Llama-3_3-70B-Instruct",
            "gpt-oss-20b",
            "gpt-oss-120b",
            "Qwen3.5-397B-A17B",
            "Qwen3.5-9B",
            "Mistral-Small-3.2-24B-Instruct-2506",
        ]
        self.assertEqual(routeur_libre.NOM, "Sigma Mini 4")
        for niveau, premier in (
            ("small", "Meta-Llama-3_3-70B-Instruct"),
            ("medium", "gpt-oss-120b"),
            ("high", "Qwen3.5-397B-A17B"),
        ):
            liste = routeur_libre._choisir(noms, niveau)
            self.assertEqual(len(liste), 3)
            self.assertEqual(liste[0], premier)
            self.assertNotIn("gpt-oss-20b", liste)
        self.assertEqual(
            routeur_libre._choisir(noms, "inconnu"), routeur_libre._choisir(noms, "medium")
        )

    def test_niveau_effort_envoye_au_routeur(self):
        recus = []

        def faux_modeles(*args, **kwargs):
            recus.append(kwargs.get("niveau"))
            return ["high_m", "medium_m"]

        requetes = []

        def ouvrir(req, timeout=0):
            requetes.append(req)
            return _flux("Oui")

        messages = [{"role": "user", "content": "bonjour"}]
        with (
            mock.patch.object(routeur_libre, "modeles", faux_modeles),
            mock.patch("urllib.request.urlopen", ouvrir),
        ):
            texte = "".join(
                routeur_libre.demander_libre(messages, threading.Event(), niveau="high")
            )
        self.assertEqual(texte, "Oui")
        self.assertEqual(recus, ["high"])
        self.assertEqual(json.loads(requetes[0].data)["model"], "high_m")


    def test_via_tor_passe_par_le_proxy(self):
        requetes = []

        def ouvrir_tor(req, timeout=0):
            requetes.append(req)
            return _flux("Oui")

        messages = [{"role": "user", "content": "bonjour"}]
        with (
            mock.patch.object(routeur_libre, "modeles", lambda *a, **k: ["a", "b"]),
            mock.patch.object(routeur_libre.tor_sigma, "assurer_pret") as pret,
            mock.patch.object(routeur_libre.tor_sigma, "urlopen", ouvrir_tor),
            mock.patch("urllib.request.urlopen") as direct,
        ):
            texte = "".join(
                routeur_libre.demander_libre(messages, threading.Event(), via_tor=True)
            )
        self.assertEqual(texte, "Oui")
        pret.assert_called_once()
        direct.assert_not_called()
        self.assertEqual(len(requetes), 1)

    def test_sans_tor_garde_le_direct(self):
        with (
            mock.patch.object(routeur_libre, "modeles", lambda *a, **k: ["a"]),
            mock.patch.object(routeur_libre.tor_sigma, "assurer_pret") as pret,
            mock.patch.object(routeur_libre.tor_sigma, "urlopen") as par_tor,
            mock.patch("urllib.request.urlopen", lambda req, timeout=0: _flux("Direct")),
        ):
            texte = "".join(
                routeur_libre.demander_libre(
                    [{"role": "user", "content": "bonjour"}], threading.Event()
                )
            )
        self.assertEqual(texte, "Direct")
        pret.assert_not_called()
        par_tor.assert_not_called()

    def test_tor_indisponible_message_clair(self):
        with (
            mock.patch.object(routeur_libre, "modeles", lambda *a, **k: ["a"]),
            mock.patch.object(
                routeur_libre.tor_sigma,
                "assurer_pret",
                side_effect=routeur_libre.tor_sigma.ErreurTor("Tor n'est pas prêt."),
            ),
            self.assertRaises(RuntimeError) as ctx,
        ):
            list(
                routeur_libre.demander_libre(
                    [{"role": "user", "content": "bonjour"}],
                    threading.Event(),
                    via_tor=True,
                )
            )
        self.assertIn("Tor", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
