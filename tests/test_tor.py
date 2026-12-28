"""Tests du routage Tor : poignee de main SOCKS5, etat et securite."""

import contextlib
import socket
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import tor_sigma


class _ServeurSocks(threading.Thread):
    """Faux proxy SOCKS5 : accepte la poignee de main et garde les octets recus."""

    def __init__(self, reponse_code=0):
        super().__init__(daemon=True)
        self.reponse_code = reponse_code
        self.ecoute = socket.socket()
        self.ecoute.bind(("127.0.0.1", 0))
        self.ecoute.listen(1)
        self.port = self.ecoute.getsockname()[1]
        self.recu = b""
        self.start()

    def run(self):
        try:
            client, _ = self.ecoute.accept()
            try:
                entete = client.recv(2)
                methodes = client.recv(entete[1]) if len(entete) == 2 else b""
                self.recu += entete + methodes
                client.sendall(b"\x05\x00")
                debut = client.recv(4)
                self.recu += debut
                if len(debut) == 4 and debut[3] == 3:
                    longueur = client.recv(1)
                    self.recu += longueur
                    self.recu += client.recv(longueur[0] + 2)
                client.sendall(bytes([5, self.reponse_code, 0, 1, 127, 0, 0, 1, 0, 0]))
                client.settimeout(5)
                with contextlib.suppress(OSError):
                    client.recv(1)
            finally:
                client.close()
        finally:
            self.ecoute.close()


class TestSocks5(unittest.TestCase):
    def test_poignee_de_main(self):
        serveur = _ServeurSocks()
        sock = tor_sigma.connecter_socks("exemple.test", 443, serveur.port, timeout=3)
        try:
            serveur.join(3)
            self.assertEqual(serveur.recu[:3], b"\x05\x01\x00")
            self.assertIn(b"exemple.test", serveur.recu)
            self.assertIn(struct.pack("!H", 443), serveur.recu)
        finally:
            sock.close()

    def test_connexion_refusee(self):
        serveur = _ServeurSocks(reponse_code=4)
        with self.assertRaises(tor_sigma.ErreurTor):
            tor_sigma.connecter_socks("exemple.test", 443, serveur.port, timeout=3)
        serveur.join(3)

    def test_proxy_absent(self):
        with self.assertRaises(tor_sigma.ErreurTor):
            tor_sigma.connecter_socks("exemple.test", 443, 1, timeout=1)

    def test_urlopen_refuse_sans_tor_pret(self):
        req = urllib.request.Request("https://exemple.test/")
        with mock.patch.object(tor_sigma, "_etat", "arrete"):
            with self.assertRaises(tor_sigma.ErreurTor):
                tor_sigma.urlopen(req)

    def test_urlopen_refuse_http_non_https(self):
        req = urllib.request.Request("http://exemple.test/")
        with mock.patch.object(tor_sigma, "_etat", "pret"), mock.patch.object(
            tor_sigma, "_port", 9999
        ):
            with self.assertRaises(tor_sigma.ErreurTor):
                tor_sigma.urlopen(req)


class TestEtat(unittest.TestCase):
    def test_present_et_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(tor_sigma.present(tmp))
            with mock.patch.object(tor_sigma, "_etat", "arrete"):
                self.assertFalse(tor_sigma.demarrer(tmp))
                self.assertEqual(tor_sigma.etat()[0], "absent")
                self.assertIn("tor.exe est absent", tor_sigma.texte_etat())
                with self.assertRaises(tor_sigma.ErreurTor):
                    tor_sigma.assurer_pret(attente=0.1)
            (Path(tmp) / "tor.exe").write_text("x", encoding="utf-8")
            self.assertTrue(tor_sigma.present(tmp))

    def test_texte_etat_pret(self):
        with mock.patch.object(tor_sigma, "_etat", "pret"):
            self.assertIn("Tor est prêt", tor_sigma.texte_etat())


if __name__ == "__main__":
    unittest.main()
