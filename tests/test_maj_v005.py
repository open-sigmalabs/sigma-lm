"""Tests de la version 0.0.5 : attaques sur la mise a jour et les filtres."""

from __future__ import annotations

from tests.v005_commun import *  # noqa: F401,F403
from tests.v005_commun import _ICI, _sous_processus  # noqa: F401


def _empreinte_dossier(dossier):
    """Liste (chemin, contenu) sous `dossier` : prouve que rien n'a change."""
    dossier = Path(dossier)
    return sorted(
        (p.relative_to(dossier).as_posix(), p.read_bytes() if p.is_file() else None)
        for p in dossier.rglob("*")
        if not any(part in (".sauvegarde", ".maj_staging") for part in p.parts)
    )


class TestAttaquesMiseAJour(unittest.TestCase):
    """Chaque attaque doit etre refusee, et rien ne doit etre ecrit ni execute."""

    def setUp(self):
        import mise_a_jour

        self.mj = mise_a_jour
        self.tmp = Path(tempfile.mkdtemp())
        self.prog = self.tmp / "bin"
        self.prog.mkdir()
        (self.prog / "sigma.pyw").write_text("# ancien", encoding="utf-8")
        (self.prog / "config.py").write_text("VERSION = '0.0.4'\n", encoding="utf-8")
        self.avant = _empreinte_dossier(self.prog)

    def _zip(self, fichiers, symlinks=()):
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w") as z:
            for nom, contenu in fichiers.items():
                z.writestr(nom, contenu)
            for nom, cible in symlinks:
                info = zipfile.ZipInfo(nom)
                info.external_attr = 0o120777 << 16
                z.writestr(info, cible)
        return tampon.getvalue()

    def _refuse(self, octets, motif=""):
        sauvegarde = self.prog / ".sauvegarde" / "20260101-000000"
        with self.assertRaises(self.mj.ErreurMiseAJour) as ctx:
            self.mj.appliquer(octets, self.prog, sauvegarde)
        self.assertIn(motif.lower(), str(ctx.exception).lower())
        self.assertEqual(_empreinte_dossier(self.prog), self.avant)

    def test_zip_slip_et_chemins_dangereux(self):
        self._refuse(self._zip({"sigma.pyw": "# neuf", "../evil.txt": "x"}), "nom interdit")
        self.assertFalse((self.tmp / "evil.txt").exists())
        self._refuse(self._zip({"sigma.pyw": "# neuf", "/absolu.txt": "x"}), "absolu")
        self._refuse(self._zip({"sigma.pyw": "# neuf", "C:/evil.txt": "x"}), "absolu")
        self._refuse(
            self._zip({"sigma.pyw": "# neuf"}, symlinks=[("lien", "/etc/passwd")]),
            "lien symbolique",
        )

    def test_sigma_pyw_absent_refuse(self):
        self._refuse(self._zip({"config.py": "VERSION = '9.9.9'\n"}), "sigma.pyw")

    def test_fichiers_proteges_et_trop_gros_ignores(self):
        (self.prog / ".env").write_text("CLE=secret", encoding="utf-8")
        for dossier, nom in (
            ("skills", "skill.md"),
            ("modele_pii", "modele.onnx"),
            ("modeles", "modele.gguf"),
            ("llama", "llama-server.exe"),
            ("Memoire", "note.md"),
        ):
            (self.prog / dossier).mkdir()
            (self.prog / dossier / nom).write_text("local", encoding="utf-8")
        (self.prog / "gros.py").write_bytes(b"x" * (self.mj.LIMITE_FICHIER + 1))
        (self.prog / "binaire.exe").write_bytes(b"MZ")
        avant = {k: v for k, v in _empreinte_dossier(self.prog)}
        octets = self._zip(
            {
                "sigma.pyw": "# neuf",
                ".env": "CLE=vole",
                "cle.pem": "cle",
                "Memoire/note.md": "ecrase",
                "skills/skill.md": "ecrase",
                "modele_pii/modele.onnx": "ecrase",
                "modeles/modele.gguf": "ecrase",
                "llama/llama-server.exe": "ecrase",
                "gros.py": b"x" * (self.mj.LIMITE_FICHIER + 1),
                "binaire.exe": "MZ",
                "nouveau.py": "x",
            }
        )
        resultat = self.mj.appliquer(
            octets, self.prog, self.prog / ".sauvegarde" / "20260101-000000"
        )
        self.assertEqual(resultat["fichiers"], 2)  # sigma.pyw et nouveau.py seulement
        apres = dict(_empreinte_dossier(self.prog))
        self.assertEqual(apres["sigma.pyw"], b"# neuf")
        for cle in (
            ".env",
            "Memoire/note.md",
            "skills/skill.md",
            "modele_pii/modele.onnx",
            "modeles/modele.gguf",
            "llama/llama-server.exe",
            "gros.py",
            "binaire.exe",
        ):
            self.assertEqual(apres[cle], avant[cle], cle)
        self.assertNotIn("cle.pem", apres)

    def test_signature_absente_mauvaise_et_valide(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        privee = Ed25519PrivateKey.generate()
        pub = base64.b64encode(
            privee.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
        ).decode()
        octets = b"archive"
        sig = base64.b64encode(privee.sign(octets)).decode()
        self.mj.verifier_signature(octets, sig, cle=pub)
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.verifier_signature(octets, base64.b64encode(b"x" * 64).decode(), cle=pub)
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.verifier_signature(octets, "")
        # installer() refuse avant tout telechargement
        appel = mock.Mock()
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.installer({"zip": "https://github.com/a/b"}, self.prog, appel)
        appel.assert_not_called()
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.installer(
                {"zip": "https://github.com/a/b", "sha256": "0" * 64}, self.prog, appel
            )
        appel.assert_not_called()

    def test_sha256(self):
        import hashlib

        octets = b"archive"
        self.mj.verifier_empreinte(octets, hashlib.sha256(octets).hexdigest())
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.verifier_empreinte(octets, "0" * 64)
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.verifier_empreinte(octets, "")

    def test_redirection_hors_github_refusee(self):
        import urllib.request

        self.assertTrue(self.mj.hote_autorise("https://github.com/a/b"))
        self.assertTrue(self.mj.hote_autorise("https://codeload.github.com/a/b"))
        self.assertFalse(self.mj.hote_autorise("http://github.com/a/b"))
        self.assertFalse(self.mj.hote_autorise("https://evil.example/a"))
        req = urllib.request.Request("https://github.com/seed")
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj._Redirection().redirect_request(
                req, None, 302, "Found", {}, "https://evil.example/x"
            )
        with self.assertRaises(self.mj.ErreurMiseAJour):
            self.mj.telecharger("https://evil.example/x")

    def test_archive_trop_volumineuse(self):
        classe = type("_Reponse", (), {})

        class _TropGrande:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def geturl(self):
                return "https://github.com/a/b"

            def read(self, n):
                return b"x" * min(n, limite + 1)

        limite = self.mj.LIMITE_ARCHIVE
        with mock.patch.object(self.mj, "_ouvrir", return_value=_TropGrande()):
            with self.assertRaises(self.mj.ErreurMiseAJour) as ctx:
                self.mj.telecharger("https://github.com/a/b")
        self.assertIn("trop volumineuse", str(ctx.exception).lower())


class TestAttaquesFiltreEtPolitiques(unittest.TestCase):
    def test_contournements_supplementaires_restent_locaux(self):
        import filtre_sensible

        for texte in (
            "ma carte 4970\u2009 1234\u2009 5678\u2009 9012",
            "ma carte 4970\u00a0 1234 5678 9012",
            "ma carte 4970\u30001234\u2009 5678 9012",
            "ma carte 4970  1234  5678  9012",
        ):
            self.assertTrue(filtre_sensible.detecter(texte)[0], repr(texte))

    def test_mcp_sans_accord_ou_outil_non_autorise(self):
        import mcp

        with self.assertRaises(mcp.ErreurMcp) as ctx:
            mcp.appeler_outil("serveur", "outil")
        self.assertIn("accord", str(ctx.exception))
        serveurs = {"s": {"commande": "python", "outils": ["autorise"]}}
        with self.assertRaises(mcp.ErreurMcp) as ctx:
            mcp.appeler_outil("s", "autre", serveurs=serveurs, consentement=True)
        self.assertIn("non autorisé", str(ctx.exception))

    def test_politique_entreprise(self):
        import entreprise
        import en_ligne

        e = entreprise.valider(
            {
                "version": 1,
                "en_ligne": False,
                "mode": "standard",
                "mcp": {"outils": ["s/outil"], "hotes": ["mcp.example"]},
            }
        )
        self.assertEqual(e.etat, "ok")
        ok, raison = e.mcp_autorise("s", "autre")
        self.assertFalse(ok)
        self.assertIn("entreprise", raison)
        ok, raison = e.mcp_autorise("s", "outil", hote="evil.example")
        self.assertFalse(ok)
        self.assertTrue(e.mcp_autorise("s", "outil", hote="mcp.example")[0])
        voie, _raison = en_ligne.decider(
            "Explique la relativité générale en détail " * 4,
            mode="toujours",
            entreprise_interdit=True,
        )
        self.assertEqual(voie, "local")
        self.assertIn(
            "entreprise", entreprise.valider({"version": 1, "mode": "inconnu"}).message.lower()
        )

    def test_sans_reseau_coupe_le_reseau_externe(self):
        import reseau
        import urllib.request

        reseau.couper()
        try:
            with self.assertRaises(reseau.ErreurReseauCoupe):
                urllib.request.urlopen("https://example.com/", timeout=1)
            self.assertEqual(os.environ.get(reseau.VARIABLE), "1")
        finally:
            reseau.rouvrir()
