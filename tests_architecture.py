"""Garde-fous du decoupage de la fenetre principale en mixins et contrat d'architecture."""

import ast
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication

from tests_assistant import _Isole, charger_sigma_module


class TestArchitecture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def test_flex_4_sans_session_colab_explique_quoi_faire(self):
        """Regression : ce chemin lisait un nom absent de barre_envoi."""
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                fen.modele_sigma = "flex_4"
                with (
                    mock.patch.object(self.sigma_mod.colab_sigma, "actif", return_value=False),
                    mock.patch.object(fen, "afficher") as afficher,
                ):
                    fen.lancer("consigne", "Explique la photosynthese", False)
                self.assertEqual(afficher.call_args.kwargs["statut"], "Colab non démarré")
            finally:
                fen.close()

    def test_palette_filtre_et_complete_au_clavier(self):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent

        import palette

        self.assertEqual([n for n, _ in palette.filtrer("/le")], ["/lecon", "/lecons"])
        self.assertEqual(palette.filtrer("/web actu"), [])
        self.assertEqual(palette.filtrer("bonjour"), [])
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                fen.show()
                fen.champ.setText("/im")
                self.assertTrue(fen.champ.palette_commandes.isVisible())
                with mock.patch.object(fen.champ, "envoyer") as envoyer:
                    fen.champ.keyPressEvent(
                        QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)
                    )
                envoyer.assert_not_called()
                self.assertEqual(fen.champ.text(), "/image ")
                self.assertFalse(fen.champ.palette_commandes.isVisible())
                fen.champ.setText("/")
                fen.echap()
                self.assertFalse(fen.champ.palette_commandes.isVisible())
                self.assertEqual(fen.champ.text(), "/")
            finally:
                fen.close()

    def test_architecture_document_long_et_chaine_complete(self):
        """ARCHITECTURE.md : 250 lignes ou plus, diagramme de sequence complet."""
        texte = (Path(__file__).resolve().parent / "ARCHITECTURE.md").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(texte.splitlines()), 250)
        debut = texte.index("## Diagramme de séquence")
        fin = texte.index("## Contrat des imports")
        diagramme = texte[debut:fin]
        self.assertIn("```mermaid", diagramme)
        for module in (
            "filtre_pii.py",
            "filtre_sensible.py",
            "routage.py",
            "routeur_gemini.py",
            "routeur_nim.py",
            "serveur_local.py",
            "outils.py",
            "mcp.py",
            "markdown_vue.py",
        ):
            self.assertIn(module, diagramme, module)

    def test_contrat_imports_aligné_sur_le_code(self):
        """La table des imports d'ARCHITECTURE.md est identique aux imports reels."""
        racine = Path(__file__).resolve().parent
        texte = (racine / "ARCHITECTURE.md").read_text(encoding="utf-8")
        debut = texte.index("## Contrat des imports")
        fin = texte.index("## Règles de dépendance")
        documentes = {}
        for ligne in texte[debut:fin].splitlines():
            if not ligne.startswith("| `"):
                continue
            cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
            nom = cellules[0].strip("` ")
            deps = set()
            if cellules[1] != "—":
                deps = {d.strip("` ") for d in cellules[1].split(",")}
            documentes[nom] = deps
        fichiers = sorted(p for p in racine.glob("*.py") if not p.name.startswith("tests_"))
        fichiers.append(racine / "sigma.pyw")
        locaux = {p.stem for p in racine.glob("*.py")}
        reels = {}
        for p in fichiers:
            arbre = ast.parse(p.read_text(encoding="utf-8-sig"))
            deps = set()
            for noeud in ast.walk(arbre):
                if isinstance(noeud, ast.Import):
                    for a in noeud.names:
                        racine_nom = a.name.split(".")[0]
                        if racine_nom in locaux:
                            deps.add(racine_nom)
                elif isinstance(noeud, ast.ImportFrom) and noeud.module and noeud.level == 0:
                    racine_nom = noeud.module.split(".")[0]
                    if racine_nom in locaux:
                        deps.add(racine_nom)
            reels[p.name] = deps
        self.assertEqual(sorted(documentes), sorted(reels), "liste des modules")
        for nom, deps in reels.items():
            self.assertEqual(documentes[nom], deps, nom)

    def test_fichiers_de_logique_sous_800_lignes(self):
        """Decoupage P1-2 : aucun fichier de logique ne depasse 800 lignes."""
        racine = Path(__file__).resolve().parent
        fichiers = sorted(p for p in racine.glob("*.py") if not p.name.startswith("tests_"))
        fichiers.append(racine / "sigma.pyw")
        for p in fichiers:
            lignes = len(p.read_text(encoding="utf-8-sig").splitlines())
            self.assertLessEqual(lignes, 800, f"{p.name} : {lignes} lignes")

    def test_fichiers_de_test_sous_1000_lignes(self):
        """Suite decoupee : chaque fichier de test reste sous 1000 lignes."""
        racine = Path(__file__).resolve().parent
        fichiers = sorted(racine.glob("tests_*.py")) + sorted((racine / "tests").glob("*.py"))
        self.assertTrue(fichiers)
        for nom in (
            "test_ui.py",
            "test_routage.py",
            "test_outils.py",
            "test_securite.py",
            "test_maths.py",
        ):
            self.assertTrue((racine / "tests" / nom).exists(), nom)
        for p in fichiers:
            lignes = len(p.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(lignes, 1000, f"{p.relative_to(racine)} : {lignes} lignes")

    def test_methodes_des_mixins_sans_doublon(self):
        vues = {}
        for classe in self.sigma_mod.Sigma.__mro__:
            if not classe.__module__.startswith(("barre_", "sigma")):
                continue
            for nom, valeur in vars(classe).items():
                if callable(valeur) and not nom.startswith("__"):
                    self.assertNotIn(nom, vues, f"{nom} : {vues.get(nom)} et {classe.__name__}")
                    vues[nom] = classe.__name__

    def test_aucun_except_pass_silencieux(self):
        """SIG-01 : aucun bloc `except: pass` ou `except: ...` dans le code."""
        racine = Path(__file__).resolve().parent
        fichiers = (
            sorted(racine.glob("*.py"))
            + sorted((racine / "tests").glob("*.py"))
            + [racine / "sigma.pyw"]
        )
        silencieux = []
        for p in fichiers:
            arbre = ast.parse(p.read_text(encoding="utf-8-sig"), filename=str(p))
            for noeud in ast.walk(arbre):
                if not isinstance(noeud, ast.ExceptHandler) or len(noeud.body) != 1:
                    continue
                corps = noeud.body[0]
                if isinstance(corps, ast.Pass) or (
                    isinstance(corps, ast.Expr)
                    and isinstance(corps.value, ast.Constant)
                    and corps.value.value is Ellipsis
                ):
                    silencieux.append(f"{p.relative_to(racine)}:{noeud.lineno}")
        self.assertEqual(silencieux, [], "blocs except/pass silencieux")


if __name__ == "__main__":
    unittest.main()
