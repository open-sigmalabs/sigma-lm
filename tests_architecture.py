"""Garde-fous du decoupage de la fenetre principale en mixins."""

import tempfile
import unittest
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

    def test_methodes_des_mixins_sans_doublon(self):
        vues = {}
        for classe in self.sigma_mod.Sigma.__mro__:
            if not classe.__module__.startswith(("barre_", "sigma")):
                continue
            for nom, valeur in vars(classe).items():
                if callable(valeur) and not nom.startswith("__"):
                    self.assertNotIn(nom, vues, f"{nom} : {vues.get(nom)} et {classe.__name__}")
                    vues[nom] = classe.__name__


if __name__ == "__main__":
    unittest.main()
