"""Journal, rapport de support et choix du modele."""

import itertools
import json
import tempfile
import threading
import unittest
from pathlib import Path

import choix_modele
import journal
import rapport_support

SECRET = "nvapi-ABCDEF1234567890 jean.dupont@exemple.fr ma question privee"


class TestJournal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.assertTrue(journal.ouvrir(self.tmp.name))
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(journal.fermer)

    def texte(self):
        return "\n".join(journal.dernieres_lignes())

    def entrees(self):
        return [json.loads(ligne) for ligne in journal.dernieres_lignes() if ligne.strip()]

    def test_une_exception_ne_livre_jamais_son_message(self):
        try:
            raise ValueError(SECRET)
        except ValueError as exc:
            journal.exception("generation", exc)
        entree = self.entrees()[-1]
        self.assertEqual(entree["evenement"], "generation")
        self.assertEqual(entree["niveau"], "ERROR")
        self.assertIn("ValueError", entree["erreur"])
        for bout in ("nvapi", "dupont", "question"):
            self.assertNotIn(bout, self.texte())

    def test_un_champ_libre_est_masque(self):
        journal.evenement("routage", action="local", detail=SECRET)
        entree = self.entrees()[-1]
        self.assertEqual(entree["evenement"], "routage")
        self.assertEqual(entree["action"], "local")
        self.assertEqual(entree["detail"], "[masque]")

    def test_les_fils_non_attrapes_sont_traces(self):
        avant = threading.excepthook
        muet = lambda _args: None
        threading.excepthook = muet
        try:
            journal.installer(self.tmp.name)
            fil = threading.Thread(target=lambda: {}[SECRET])
            fil.start()
            fil.join()
        finally:
            threading.excepthook = avant
        entree = self.entrees()[-1]
        self.assertEqual(entree["evenement"], "fil_non_attrapee")
        self.assertEqual(entree["niveau"], "ERROR")
        self.assertIn("KeyError", entree["erreur"])
        self.assertNotIn("dupont", self.texte())

    def test_dossier_interdit_ne_plante_pas(self):
        fichier = Path(self.tmp.name) / "un_fichier"
        fichier.write_text("x")
        self.assertFalse(journal.ouvrir(fichier / "sous"))
        journal.evenement("toujours_vivant")

    def test_le_rapport_masque_utilisateur_et_cles(self):
        brut = f"{Path.home()}/x C:\\Users\\marie\\bin nvapi-ABCDEF1234567890"
        rapport = rapport_support.composer("fr", lignes=[("OK", brut)])
        self.assertNotIn("marie", rapport)
        self.assertNotIn("ABCDEF", rapport)
        self.assertNotIn(str(Path.home()) + "/x", rapport)


class TestChoixModele(unittest.TestCase):
    def resoudre(self, choix, **change):
        etat = dict(
            action_auto="demander",
            motif_auto="m",
            colab_pret=True,
            en_ligne_interdit=False,
            reseau_coupe=False,
            cle_presente=True,
            cle_refusee=False,
        )
        etat.update(change)
        return choix_modele.resoudre(choix, **etat)

    def test_auto_garde_l_avis_automatique(self):
        d = self.resoudre("auto")
        self.assertEqual((d.action, d.motif, d.categorie_nim), ("demander", "m", None))

    def test_un_modele_en_ligne_respecte_toujours_les_interdits(self):
        for choix, (interdit, coupe, cle, refus) in itertools.product(
            ("lite_3.5", "super_3.5", "ultra_3"), itertools.product((False, True), repeat=4)
        ):
            d = self.resoudre(
                choix,
                en_ligne_interdit=interdit,
                reseau_coupe=coupe,
                cle_presente=cle,
                cle_refusee=refus,
            )
            autorise = not interdit and not coupe and cle and not refus
            self.assertEqual(d.action, "en_ligne" if autorise else "refus")

    def test_sigma_mini_4_sans_cle_nvidia(self):
        d = self.resoudre("mini_4", cle_presente=False)
        self.assertEqual((d.action, d.categorie_nim), ("en_ligne", None))
        self.assertEqual(self.resoudre("mini_4", en_ligne_interdit=True).action, "refus")
        self.assertEqual(self.resoudre("mini_4", reseau_coupe=True).action, "refus")

    def test_modeles_locaux(self):
        self.assertTrue(self.resoudre("nano_3").sans_colab)
        self.assertEqual(self.resoudre("flex_4", colab_pret=False).statut, "Colab non démarré")
        self.assertEqual(self.resoudre("flex_4").action, "local")


class TestExportRapport(unittest.TestCase):
    def test_le_bouton_des_reglages_ecrit_le_fichier(self):
        from unittest import mock

        from PySide6.QtWidgets import QApplication

        import fenetre_dialogue
        from tests_assistant import _Isole, charger_sigma_module

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(charger_sigma_module(), tmp)
            dlg = fenetre_dialogue.DialogueReglages(fen)
            cible = Path(tmp) / "rapport.txt"
            try:
                with (
                    mock.patch.object(
                        fenetre_dialogue.QFileDialog,
                        "getSaveFileName",
                        return_value=(str(cible), ""),
                    ),
                    mock.patch.object(rapport_support, "composer", return_value="ok"),
                    mock.patch.object(
                        fenetre_dialogue.en_fond, "lancer", lambda f, fini, _p: fini(f(), None)
                    ),
                ):
                    dlg.btn_rapport.click()
                self.assertEqual(cible.read_text(encoding="utf-8"), "ok")
            finally:
                dlg.close()
                fen.close()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
