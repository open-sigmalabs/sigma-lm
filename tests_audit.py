"""Journal des connexions sortantes. Aucun octet ne part pendant ces tests."""

import re
import tempfile
import unittest
import urllib.request
from pathlib import Path

import audit_reseau
import reseau

ICI = Path(__file__).resolve().parent


class TestAuditReseau(unittest.TestCase):
    def setUp(self):
        origine = urllib.request.OpenerDirector.open
        self.addCleanup(setattr, urllib.request.OpenerDirector, "open", origine)
        urllib.request.OpenerDirector.open = lambda *a, **k: "faux"
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.assertTrue(audit_reseau.activer(self.tmp.name))
        self.addCleanup(audit_reseau.desactiver)
        self.fichier = Path(self.tmp.name) / "connexions.jsonl"

    def test_une_requete_est_notee_sans_chemin_ni_contenu(self):
        urllib.request.urlopen("https://exemple.fr/recherche?q=secret", data=b"ma question")
        entrees, intacte = audit_reseau.lire()
        self.assertEqual([(e["hote"], e["methode"]) for e in entrees], [("exemple.fr", "POST")])
        self.assertTrue(intacte)
        texte = self.fichier.read_text(encoding="utf-8")
        for bout in ("secret", "question", "recherche"):
            self.assertNotIn(bout, texte)

    def test_la_machine_locale_n_est_pas_notee(self):
        urllib.request.urlopen("http://127.0.0.1:1234/v1/models")
        self.assertEqual(audit_reseau.lire()[0], [])

    def test_rien_n_est_note_quand_le_reseau_est_coupe(self):
        from unittest import mock

        with mock.patch.object(reseau, "coupe", return_value=True):
            urllib.request.urlopen("https://exemple.fr/")
        self.assertEqual(audit_reseau.lire()[0], [])

    def test_modification_et_suppression_se_voient(self):
        for hote in ("a.fr", "b.fr", "c.fr"):
            urllib.request.urlopen(f"https://{hote}/")
        lignes = self.fichier.read_text(encoding="utf-8").splitlines()
        for abime in (
            [lignes[0], lignes[2]],
            [lignes[0].replace("a.fr", "z.fr"), lignes[1], lignes[2]],
        ):
            self.fichier.write_text("\n".join(abime) + "\n", encoding="utf-8")
            self.assertFalse(audit_reseau.lire()[1])

    def test_la_chaine_continue_apres_redemarrage(self):
        urllib.request.urlopen("https://a.fr/")
        audit_reseau.activer(self.tmp.name)
        urllib.request.urlopen("https://b.fr/")
        entrees, intacte = audit_reseau.lire()
        self.assertEqual(len(entrees), 2)
        self.assertTrue(intacte)
        self.assertIn("b.fr", audit_reseau.resume())


class TestAucuneSortieCachee(unittest.TestCase):
    def test_pas_d_autre_client_http_que_urllib(self):
        """Un autre client HTTP echapperait au journal : il faudrait le signaler."""
        motif = re.compile(
            r"^\s*(import|from)\s+(requests|httpx|aiohttp|urllib3|websockets)\b", re.M
        )
        for f in list(ICI.glob("*.py")) + [ICI / "sigma.pyw"]:
            self.assertIsNone(motif.search(f.read_text(encoding="utf-8-sig")), f.name)

    def test_la_recherche_web_est_signalee(self):
        """ddgs ne passe pas par urllib : web.py doit la noter lui-meme."""
        source = (ICI / "web.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("DDGS(timeout"), 1)
        self.assertIn('audit_reseau.noter("https://duckduckgo.com"', source)


if __name__ == "__main__":
    unittest.main()
