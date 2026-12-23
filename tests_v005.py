"""Tests de la version 0.0.5 (finitions du design, tests d'attaque, voix locale).

Charges par tests_assistant.py : `python -m unittest tests_assistant` les lance tous
(donc la CI aussi).
"""

from __future__ import annotations

import base64
import io
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import langue

_ICI = Path(__file__).resolve().parent


def _sous_processus(theme_choisi, code, corps):
    """Execute `corps` dans un Qt tout neuf avec SIGMA_THEME ; renvoie la sortie standard."""
    env = dict(
        os.environ, QT_QPA_PLATFORM="offscreen", HOME=tempfile.mkdtemp(), SIGMA_THEME=theme_choisi
    )
    script = (
        "import sys, tempfile; sys.path.insert(0, %r)\n"
        "from PySide6.QtWidgets import QApplication\n"
        "app = QApplication([])\n"
        "import tests_assistant as T, langue, theme, fenetre_dialogue as FD\n"
        "m = T.charger_sigma_module(); m.charger_police(app); langue.choisir(%r)\n"
        % (str(_ICI), code)
    ) + corps
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        cwd=str(_ICI),
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr[-500:])
    return proc.stdout


class TestFinitionsDesign(unittest.TestCase):
    """Cases a cocher, ordre de tabulation, Segoe UI partout, titres de pages."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from tests_assistant import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def tearDown(self):
        langue.choisir("fr")

    def test_police_segoe_ui_et_plus_de_google(self):
        import demarrage
        import interface
        import fenetre_dialogue  # noqa: F401

        self.assertEqual(interface.POLICE, "Segoe UI")
        self.assertEqual(demarrage.POLICE, "Segoe UI")
        for fichier in (
            "interface.py",
            "demarrage.py",
            "fenetre_dialogue.py",
            "fenetre_menu.py",
            "fenetre_reglages.py",
            "sigma.pyw",
            "design.py",
            "palette.py",
            "dialogue_base.py",
            "dialogue_accueil.py",
            "dialogue_colab.py",
            "dialogue_statut.py",
            "barre_disposition.py",
            "barre_peinture.py",
            "barre_voix.py",
            "barre_envoi.py",
            "barre_reponse.py",
        ):
            self.assertNotIn("Google Sans", (_ICI / fichier).read_text(encoding="utf-8"), fichier)
        self.assertNotIn("GoogleSans", (_ICI / "build_exe.ps1").read_text(encoding="utf-8"))
        self.assertFalse((_ICI / "fonts").exists())

    def test_case_a_cocher_dessinee_dans_les_deux_themes(self):
        import theme

        for choisi, (r, v, b, fichier) in (
            ("clair", (58, 111, 216, "coche_ffffff.png")),
            ("sombre", (66, 133, 244, "coche_131314.png")),
        ):
            corps = (
                "from PySide6.QtWidgets import QDialog, QVBoxLayout, QCheckBox\n"
                "d = QDialog(); d.setStyleSheet(FD._STYLE); l = QVBoxLayout(d)\n"
                "c = QCheckBox('Case cochee'); c.setChecked(True); l.addWidget(c)\n"
                "d.resize(260, 80); d.show(); app.processEvents(); app.processEvents()\n"
                "im = d.grab().toImage()\n"
                "cible = (%d, %d, %d)\n"
                "trouve = any(im.pixelColor(x, y).red() == cible[0]\n"
                "             and im.pixelColor(x, y).green() == cible[1]\n"
                "             and im.pixelColor(x, y).blue() == cible[2]\n"
                "             for y in range(im.height()) for x in range(min(80, im.width())))\n"
                "print('CASE', 'OK' if trouve else 'NON', FD._FICHIER_COCHE)\n" % (r, v, b)
            )
            sortie = _sous_processus(choisi, "fr", corps)
            self.assertIn("CASE OK", sortie, (choisi, sortie))
            self.assertIn(fichier, sortie, choisi)

    def test_ordre_de_tabulation_des_reglages(self):
        import fenetre_dialogue as fd
        from tests_assistant import _Isole

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            dlg = fd.DialogueReglages(fen)
            try:
                dlg.show()
                self.app.processEvents()
                suivant = dlg.barre_laterale.nextInFocusChain()
                for _ in range(6):  # le QListWidget a un widget interne avant la page
                    if dlg.onglets.isAncestorOf(suivant):
                        break
                    suivant = suivant.nextInFocusChain()
                self.assertTrue(dlg.onglets.isAncestorOf(suivant), type(suivant).__name__)
                # chaque page a un titre et une description
                for i in range(dlg.onglets.count()):
                    page = dlg.onglets.widget(i)
                    titres = [
                        w for w in page.findChildren(fd.QLabel) if w.objectName() == "page_titre"
                    ]
                    self.assertEqual(len(titres), 1, i)
                    self.assertTrue(titres[0].text().strip())
            finally:
                dlg.close()
                fen.close()

    def test_titres_des_pages_traduits(self):
        import fenetre_dialogue as fd
        from tests_assistant import _Isole

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            dlg = fd.DialogueReglages(fen)
            try:
                dlg.show()
                self.app.processEvents()
                self.assertEqual(dlg.onglets.tabText(5), "Voix")
                langue.choisir("en")
                langue.traduire_interface(dlg)
                self.assertEqual(dlg.onglets.tabText(5), "Voice")
                page = dlg.onglets.widget(5)
                titres = [
                    w.text() for w in page.findChildren(fd.QLabel) if w.objectName() == "page_titre"
                ]
                self.assertEqual(titres, ["Voice"])
            finally:
                dlg.close()
                fen.close()

    def test_esperluette_du_bouton_quota_et_label_dossier(self):
        import fenetre_dialogue as fd
        from tests_assistant import _Isole
        from config import VERSION

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            dlg = fd.DialogueReglages(fen)
            try:
                self.assertEqual(dlg.btn_statut.text(), "Quota && statut NVIDIA…")
                textes = [w.text() for w in dlg.findChildren(fd.QLabel)]
                self.assertTrue(
                    any(t.startswith(f"Version {VERSION}") and "dossier :" in t for t in textes),
                    textes,
                )
                langue.choisir("en")
                self.assertEqual(langue.t("Quota && statut NVIDIA…"), "NVIDIA quota and status…")
                self.assertEqual(langue.t("— dossier :"), "— folder:")
            finally:
                dlg.close()
                fen.close()


class _AppareilFactice:
    """Faux peripherique audio : readAll() rend ce qu'on lui a prepare. Aucun vrai micro."""

    def __init__(self):
        self.pret = b""

    def readAll(self):
        donnees, self.pret = self.pret, b""
        return donnees


class _SourceFactice:
    def __init__(self, echec=None):
        self.appareil = _AppareilFactice()
        self.departs = self.arrets = 0
        self.echec = echec

    def demarrer(self):
        if self.echec:
            raise OSError(self.echec)
        self.departs += 1
        return self.appareil

    def arreter(self):
        self.arrets += 1


def _son(secondes, niveau=3000):
    """Audio int16 mono 16 kHz : un carre d'amplitude `niveau` (0 = silence)."""
    from array import array
    import voix

    n = int(secondes * voix.FREQUENCE)
    return array("h", [niveau if (i // 40) % 2 else -niveau for i in range(n)]).tobytes()


class TestVoixDictee(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _dictee(self, textes, source=None):
        import voix

        textes = list(textes)

        def transcrire(_donnees, _langue="fr"):
            return textes.pop(0) if textes else ""

        source = source or _SourceFactice()
        d = voix.Dictee(source=source, transcribe=transcrire)
        recu = []
        erreurs = []
        d.provisoire.connect(recu.append)
        d.confirme.connect(lambda t: recu.append(t))
        d.erreur.connect(erreurs.append)
        return d, source, recu, erreurs

    def test_demarrage_et_arret_sans_vrai_micro(self):
        d, source, _recu, erreurs = self._dictee(["bonjour"])
        self.assertTrue(d.demarrer())
        self.assertEqual(source.departs, 1)
        self.assertTrue(d.ecoute)
        d.arreter()
        self.assertFalse(d.ecoute)
        self.assertEqual(source.arrets, 1)
        self.assertEqual(erreurs, [])
        d.arreter()  # second arret : sans effet
        self.assertEqual(source.arrets, 1)

    def test_erreur_micro_message_clair(self):
        source = _SourceFactice(echec="Aucun micro n'est branché ou autorisé.")
        d, _s, _recu, erreurs = self._dictee(["x"], source=source)
        self.assertFalse(d.demarrer())
        self.assertFalse(d.ecoute)
        self.assertTrue(any("micro" in e for e in erreurs), erreurs)

    def test_texte_incremental_provisoire_puis_confirme(self):
        d, _source, recu, _erreurs = self._dictee(["bonjour", "bonjour à tous"])
        self.assertTrue(d.demarrer())
        d.traiter(_son(1.0))  # 1 s : texte provisoire
        self.assertEqual(recu[-1], "bonjour")
        d.traiter(_son(1.0))  # 2 s : texte provisoire mis a jour
        self.assertEqual(recu[-1], "bonjour à tous")
        d.traiter(_son(1.0, niveau=0))  # silence : le segment est confirme
        self.assertEqual(recu[-1], "bonjour à tous")
        d.arreter()

    def test_disponibilite_sans_dependance(self):
        import voix

        with mock.patch("voix.importlib.util.find_spec", return_value=None):
            ok, message = voix.disponibilite()
        self.assertFalse(ok)
        self.assertIn("pack Voix", message)
        with mock.patch("voix.DOSSIER_MODELE", Path(tempfile.gettempdir()) / "absent_sigma_voix"):
            with mock.patch("voix.importlib.util.find_spec", return_value=object()):
                ok, message = voix.disponibilite()
        self.assertFalse(ok)
        self.assertIn("pack Voix", message)

    def test_lecture_windows_hors_ligne(self):
        import voix

        class _Flux:
            def __init__(self):
                self.pret = False

        class _Entree:
            def __init__(self):
                self.ecrit = b""

            def write(self, donnees):
                self.ecrit += donnees

            def close(self):
                pass

        class _Proces:
            def __init__(self):
                self.stdin = _Entree()
                self.termine = 0

            def poll(self):
                return 0 if self.termine else None

            def terminate(self):
                self.termine += 1

        proc = _Proces()
        with (
            mock.patch.object(voix, "lecture_disponible", return_value=(True, "")),
            mock.patch.object(voix, "_voix_clonee_pret", return_value=False),
            mock.patch.object(voix, "_piper_pret", return_value=False),
            mock.patch.object(voix.subprocess, "Popen", return_value=proc),
        ):
            self.assertTrue(voix.lire("bonjour"))
            self.assertTrue(voix.lecture_en_cours())
            voix.arreter_lecture()
        self.assertEqual(proc.termine, 1)
        self.assertFalse(voix.lecture_en_cours())
        with mock.patch.object(voix.sys, "platform", "linux"):
            ok, message = voix.lecture_disponible()
            self.assertFalse(ok)
            self.assertIn("Windows", message)


class TestVoixDansLaBarre(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from tests_assistant import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def tearDown(self):
        langue.choisir("fr")

    def _fen(self, tmp, valeurs=None, textes=("bonjour",)):
        import voix
        from tests_assistant import _Isole

        fen, _ini = _Isole.fenetre(self.sigma_mod, tmp, valeurs)
        fen.appels = []
        fen._demarrer_execution = lambda msgs, c, h, utiliser_cloud=False: fen.appels.append(
            (utiliser_cloud, msgs)
        )
        source = _SourceFactice()
        file_textes = list(textes)

        def transcrire(_donnees, _langue="fr"):
            return file_textes.pop(0) if file_textes else ""

        fen.voix = voix.Dictee(fen, source=source, transcribe=transcrire)
        fen.voix.provisoire.connect(fen._dictee_provisoire)
        fen.voix.confirme.connect(fen._dictee_confirme)
        fen.voix.erreur.connect(fen._dictee_erreur)
        return fen, source

    def test_texte_insere_sans_envoi_et_partie_tapee_conservee(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, source = self._fen(tmp)
            try:
                fen.show()
                fen.champ.setText("note : ")
                fen.basculer_dictee()
                self.assertTrue(fen.voix.ecoute)
                self.assertEqual(source.departs, 1)
                source.appareil.pret = _son(1.0)
                fen.voix.traiter(source.appareil.readAll())
                self.assertEqual(fen.champ.text(), "note : bonjour")
                self.assertEqual(fen.appels, [])
            finally:
                fen.close()

    def test_envoi_arrete_le_micro_puis_envoie_une_fois(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, source = self._fen(tmp)
            try:
                fen.show()
                fen.basculer_dictee()
                source.appareil.pret = _son(1.0)
                fen.voix.traiter(source.appareil.readAll())
                self.assertEqual(fen.champ.text(), "bonjour")
                fen.envoyer()
                self.assertFalse(fen.voix.ecoute)
                self.assertGreaterEqual(source.arrets, 1)
                self.assertEqual(len(fen.appels), 1)
                self.assertIn("bonjour", fen.appels[0][1][-1]["content"])
            finally:
                fen.close()

    def test_micro_libere_au_masquage_et_a_la_fermeture(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, source = self._fen(tmp)
            try:
                fen.show()
                fen.basculer_dictee()
                self.assertEqual(source.departs, 1)
                fen.hide()
                self.assertFalse(fen.voix.ecoute)
                self.assertEqual(source.arrets, 1)
                fen.show()
                fen.basculer_dictee()
                self.assertEqual(source.departs, 2)
                fen.close()
                self.assertEqual(source.arrets, 2)
            finally:
                fen.close()

    def test_reglage_desactive_la_dictee(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _source = self._fen(tmp, {"voix_dictee": False})
            try:
                fen.show()
                self.app.processEvents()
                self.assertFalse(fen.dictee_active)
                self.assertFalse(fen.b_micro.isVisible())
                fen.basculer_dictee()
                self.assertFalse(fen.voix.ecoute)
                fen.reglages.setValue("voix_dictee", True)
                fen.maj_voix()
                self.assertTrue(fen.dictee_active)
                self.assertTrue(fen.b_micro.isVisible())
            finally:
                fen.close()

    def test_dictee_locale_sans_reseau(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, source = self._fen(tmp)
            try:
                fen.show()
                with (
                    mock.patch("socket.create_connection", side_effect=AssertionError("réseau")),
                    mock.patch("urllib.request.urlopen", side_effect=AssertionError("réseau")),
                ):
                    fen.basculer_dictee()
                    source.appareil.pret = _son(1.0)
                    fen.voix.traiter(source.appareil.readAll())
                self.assertEqual(fen.champ.text(), "bonjour")
            finally:
                fen.close()

    def test_bouton_lire(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _source = self._fen(tmp)
            try:
                fen.recu = "Bonjour"
                fen.ouvert = True
                fen.placer()
                appels = []
                with (
                    mock.patch("packs.voix_installe", return_value=True),
                    mock.patch("voix.lecture_disponible", return_value=(True, "")),
                    mock.patch("voix.lire", side_effect=lambda t: appels.append(t) or True),
                    mock.patch("voix.arreter_lecture"),
                    mock.patch("voix.lecture_en_cours", return_value=False),
                ):
                    fen.basculer_lecture()
                    self.assertTrue(fen.lecture_active)
                    self.assertEqual(appels, ["Bonjour"])
                    self.assertEqual(fen.b_lire.icone, "stop")
                    fen.arreter_lecture()
                self.assertFalse(fen.lecture_active)
                self.assertEqual(fen.b_lire.icone, "lire")
            finally:
                fen.close()

    def test_lire_et_micro_telechargent_le_pack_voix(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _source = self._fen(tmp)
            try:
                fen.recu = "Bonjour"
                fen.ouvert = True
                appels_pack = []
                fen.lancer_pack = lambda nom, suite=None, modele="gemma-3-1b-it": (
                    appels_pack.append(nom)
                )
                with mock.patch("packs.voix_installe", return_value=False):
                    fen.basculer_lecture()
                self.assertEqual(appels_pack, ["voix"])
                self.assertFalse(fen.lecture_active)
                fen.voix._source = None
                fen.dictee_active = True
                with mock.patch("packs.voix_installe", return_value=False):
                    fen.basculer_dictee()
                self.assertEqual(appels_pack, ["voix", "voix"])
            finally:
                fen.close()

    def test_mode_hors_ligne_et_packs(self):
        import packs
        from tests_assistant import _Isole

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                appels = []
                fen.lancer_pack = lambda nom, suite=None, modele="gemma-3-1b-it": appels.append(
                    (nom, modele)
                )
                with (
                    mock.patch("packs.hors_ligne_installe", return_value=False),
                    mock.patch("packs.voix_installe", return_value=False),
                ):
                    self.assertFalse(packs.est_installe("hors_ligne", tmp))
                    self.assertFalse(packs.est_installe("confidentialite", tmp))
                    self.assertFalse(packs.est_installe("voix", tmp))
                    fen.activer_hors_ligne(True)
                    self.assertTrue(fen.mode_hors_ligne)
                    self.assertEqual(str(fen.reglages.value("hors_ligne")).lower(), "true")
                    self.assertEqual(appels, [("hors_ligne", "gemma-3-1b-it")])
                    self.assertTrue(self.sigma_mod.MODE_HORS_LIGNE)
                    fen.activer_hors_ligne(False)
                    self.assertFalse(self.sigma_mod.MODE_HORS_LIGNE)
                    with (
                        mock.patch.object(self.sigma_mod.colab_sigma, "actif", return_value=True),
                        mock.patch.object(
                            self.sigma_mod.colab_sigma,
                            "demander",
                            side_effect=AssertionError("Colab appelé hors-ligne"),
                        ),
                        mock.patch.object(
                            self.sigma_mod.urllib.request,
                            "urlopen",
                            side_effect=AssertionError("réseau"),
                        ),
                    ):
                        self.sigma_mod._maj_mode_hors_ligne(True)
                        flux = self.sigma_mod.demander(
                            [], __import__("threading").Event(), "m", 0.4
                        )
                        with self.assertRaises(AssertionError):
                            next(flux)
                        self.sigma_mod._maj_mode_hors_ligne(False)
            finally:
                fen.close()

    def test_page_voix_des_reglages(self):
        import fenetre_dialogue as fd
        from tests_assistant import _Isole

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ini = _Isole.fenetre(self.sigma_mod, tmp)
            dlg = fd.DialogueReglages(fen)
            try:
                self.assertEqual(dlg.onglets.tabText(5), "Voix")
                self.assertTrue(dlg.case_dictee.isChecked())
                self.assertFalse(dlg.case_lecture.isChecked())
                dlg.case_dictee.setChecked(False)
                self.assertEqual(str(fen.reglages.value("voix_dictee")).lower(), "false")
                self.assertFalse(fen.dictee_active)
            finally:
                dlg.close()
                fen.close()


def _empreinte_dossier(dossier):
    """Liste (chemin, contenu) sous `dossier` : prouve que rien n'a change."""
    dossier = Path(dossier)
    return sorted(
        (p.relative_to(dossier).as_posix(), p.read_bytes() if p.is_file() else None)
        for p in dossier.rglob("*")
        if not any(part in (".sauvegarde", ".maj_staging") for part in p.parts)
    )


class TestPacks(unittest.TestCase):
    """Packs optionnels : rien n'est telecharge sans demande explicite, SHA verifie."""

    def test_archives_et_telechargements_surs(self):
        import hashlib
        import packs

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            contenu = b"contenu de test" * 100
            sha = hashlib.sha256(contenu).hexdigest()
            reponse = mock.MagicMock()
            reponse.__enter__.return_value = reponse
            reponse.headers = {"Content-Length": str(len(contenu))}
            reponse.read.side_effect = [contenu, b""]
            vus = []
            with mock.patch("urllib.request.urlopen", return_value=reponse):
                chemin = packs._telecharger(
                    "https://exemple.invalid/f",
                    base / "f",
                    sha,
                    progres=lambda r, t: vus.append((r, t)),
                )
            self.assertEqual(chemin.read_bytes(), contenu)
            self.assertEqual(vus[-1], (len(contenu), len(contenu)))
            with self.assertRaises(ValueError):
                with mock.patch("urllib.request.urlopen", return_value=reponse):
                    reps = mock.MagicMock()
                    reps.__enter__.return_value = reps
                    reps.headers = {"Content-Length": "3"}
                    reps.read.side_effect = [b"abc", b""]
                    with mock.patch("urllib.request.urlopen", return_value=reps):
                        packs._telecharger("https://exemple.invalid/f", base / "g", "0" * 64)
            with zipfile.ZipFile(base / "ok.zip", "w") as z:
                z.writestr("llama-server.exe", "x")
            packs._extraire_zip(base / "ok.zip", base / "llama")
            self.assertTrue((base / "llama" / "llama-server.exe").is_file())
            with zipfile.ZipFile(base / "bad.zip", "w") as z:
                z.writestr("../evil.txt", "x")
            with self.assertRaises(ValueError):
                packs._extraire_zip(base / "bad.zip", base / "llama")
            self.assertFalse((base / "evil.txt").exists())

    def test_pack_hors_ligne_installe_llama_et_modele(self):
        import packs

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with zipfile.ZipFile(base / "llama.zip", "w") as z:
                z.writestr("llama-server.exe", "exe")
            appels = []

            def faux_telecharger(
                url, destination, sha256="", progres=None, arret=None, timeout=120
            ):
                appels.append(url)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.suffix == ".zip":
                    destination.write_bytes((base / "llama.zip").read_bytes())
                else:
                    destination.write_bytes(b"GGUF")
                if progres:
                    progres(10, 10)
                return destination

            def faux_modele(modele, dossier_modeles=None, progres=None, arret=None):
                cible = Path(dossier_modeles) / modele.fichier
                cible.write_bytes(b"GGUF")
                if progres:
                    progres(10, 10)
                return cible

            with (
                mock.patch.object(packs, "_telecharger", side_effect=faux_telecharger),
                mock.patch.object(packs.modeles_locaux, "telecharger", side_effect=faux_modele),
            ):
                ok = packs.installer_hors_ligne(dossier=base, journal=lambda _m: None)
            self.assertTrue(ok)
            self.assertTrue((base / "llama" / "llama-server.exe").is_file())
            self.assertTrue((base / "modeles" / "gemma-3-1b-it-Q4_K_M.gguf").is_file())
            self.assertEqual(
                packs.modeles_locaux.lire_choix(base / "modeles"), "gemma-3-1b-it-Q4_K_M.gguf"
            )
            self.assertTrue(any("llama-b13523" in u for u in appels))
            self.assertTrue(packs.hors_ligne_installe(base))

    def test_pack_voix_extrait_les_roues_et_verifie_etat(self):
        import hashlib
        import packs

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            roue = base / "fausse.whl"
            with zipfile.ZipFile(roue, "w") as z:
                z.writestr("faster_whisper/__init__.py", "# ok")
                z.writestr("piper_tts/__init__.py", "# ok")
            sha = hashlib.sha256(roue.read_bytes()).hexdigest()

            def faux_telecharger(
                url, destination, sha256="", progres=None, arret=None, timeout=120
            ):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(roue.read_bytes())
                if progres:
                    progres(5, 5)
                return destination

            def faux_whisper(destination=None, journal=print, progres=None, arret=None):
                dossier = Path(destination) if destination else base / "w"
                dossier.mkdir(parents=True, exist_ok=True)
                (dossier / "model.bin").write_bytes(b"w")
                (dossier / "config.json").write_bytes(b"{}")
                return True

            def faux_piper(destination=None, journal=print, progres=None, arret=None):
                dossier = Path(destination) if destination else base / "p"
                dossier.mkdir(parents=True, exist_ok=True)
                (dossier / "fr_FR-siwis-medium.onnx").write_bytes(b"p")
                (dossier / "fr_FR-siwis-medium.onnx.json").write_bytes(b"{}")
                return True

            with (
                mock.patch.object(packs, "ROUES_VOIX", (("fausse.whl", "https://x", sha),)),
                mock.patch.object(packs, "_telecharger", side_effect=faux_telecharger),
                mock.patch.object(packs._installer_voix, "installer", side_effect=faux_whisper),
                mock.patch.object(packs._installer_voix, "installer_piper", side_effect=faux_piper),
            ):
                ok = packs.installer_voix(dossier=base, journal=lambda _m: None)
            self.assertTrue(ok)
            self.assertTrue(
                (base / "modeles" / "voix_py" / "faster_whisper" / "__init__.py").is_file()
            )
            self.assertTrue((base / "modeles" / "voix_py" / "piper_tts" / "__init__.py").is_file())
            self.assertTrue(packs.voix_installe(base))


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


class TestDesignMaquettes(unittest.TestCase):
    """Panneau de menu en cartes, jauge du quota, interrupteurs, titres de pages."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from tests_assistant import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def tearDown(self):
        langue.choisir("fr")

    def _fen(self, tmp, valeurs=None):
        from tests_assistant import _Isole

        return _Isole.fenetre(self.sigma_mod, tmp, valeurs)[0]

    def test_panneau_menu_reprend_les_actions_du_menu(self):
        import modes
        from PySide6.QtWidgets import QPushButton
        from fenetre_menu import PanneauMenu

        attendus = {
            "fr": [
                "Nouvelle discussion",
                "Exporter",
                "Aide ?",
                "Accueil guidé",
                "Joindre une image ou un document",
                "Créer une image",
                "Capturer l'écran",
                "Réglages…",
                "Quitter",
                "Quota",
                "Modèle local",
                "Recherche web",
            ],
            "en": [
                "New chat",
                "Export",
                "Help?",
                "Guided welcome",
                "Attach an image or document",
                "Create an image",
                "Capture the screen",
                "Settings…",
                "Quit",
            ],
        }
        for code in ("fr", "en"):
            with tempfile.TemporaryDirectory() as tmp:
                fen = self._fen(tmp)
                try:
                    langue.choisir(code)
                    fen.menu_actif = PanneauMenu(fen, fen.menu())
                    p = fen.menu_actif
                    p.show()
                    self.app.processEvents()
                    boutons = p.findChildren(QPushButton)
                    textes = " | ".join(b.text() for b in boutons)
                    for attendu in attendus[code]:
                        self.assertIn(attendu, textes, (code, attendu, textes))
                    self.assertEqual(len(p.segments_mode), len(modes.MODES))
                    self.assertTrue(p.interrupteurs)
                    for bouton in boutons:
                        self.assertTrue(bouton.accessibleName().strip() or bouton.objectName())
                    self.assertEqual(sum(b.isChecked() for b in p.segments_mode), 1)
                    p.close()
                finally:
                    fen.close()
        self.assertIn("PanneauMenu", (_ICI / "fenetre_reglages.py").read_text(encoding="utf-8"))

    def test_options_retirees(self):
        for fichier in ("fenetre_reglages.py", "fenetre_dialogue.py", "fenetre_menu.py"):
            texte = (_ICI / fichier).read_text(encoding="utf-8")
            self.assertNotIn("Lancer au démarrage de Windows", texte, fichier)
            self.assertNotIn("Relancer les tests de démarrage", texte, fichier)
            self.assertNotIn("Diagnostics de démarrage", texte, fichier)
            self.assertNotIn("Mots privés", texte, fichier)
        for nom, attendu in (
            ("fenetre_reglages.py", "def regler_demarrage"),
            ("fenetre_reglages.py", "def afficher_diagnostics"),
            ("fenetre_reglages.py", "def configurer_mots_prives"),
            ("fenetre_dialogue.py", "btn_diag"),
            ("fenetre_dialogue.py", "case_demarrage"),
            ("fenetre_dialogue.py", "champ_mots"),
            ("sigma.pyw", "mots_prives"),
        ):
            self.assertNotIn(attendu, (_ICI / nom).read_text(encoding="utf-8"), (nom, attendu))
        langue.choisir("fr")
        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            try:
                textes = []
                for action in fen.menu().actions():
                    textes.append(action.text())
                    if action.menu() is not None:
                        textes += [sous.text() for sous in action.menu().actions()]
                self.assertNotIn("Lancer au démarrage de Windows", textes)
                self.assertNotIn("Relancer les tests de démarrage", textes)
            finally:
                fen.close()

    def test_jauge_du_quota(self):
        import fenetre_dialogue as fd
        import routeur_nim
        import time
        from widgets_ui import Jauge

        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            try:
                fen.quota_nim.reserver_appel()
                with mock.patch.object(
                    routeur_nim,
                    "tester_disponibilite_nim",
                    return_value=(True, "API NVIDIA joignable et clé validée"),
                ):
                    d = fd.DialogueStatut(fen)
                    d.show()
                    limite = time.time() + 3
                    while time.time() < limite and d.pastille.text() == "Vérification…":
                        self.app.processEvents()
                        time.sleep(0.02)
                    for _ in range(10):
                        self.app.processEvents()
                        time.sleep(0.01)
                    self.assertIsInstance(d.barre_minute, Jauge)
                    self.assertEqual(d.valeur_minute.text(), "39 / 40")
                    self.assertTrue(d.barre_minute.isVisible())
                    self.assertGreater(d.barre_minute.part, 0.9)
                    self.assertFalse(d.barre_jour.isVisible())
                    self.assertIn("illimité", d.sous_jour.text())
                    self.assertFalse(d.alerte.isVisible())
                    d.close()
            finally:
                fen.close()

    def test_interrupteur_se_bascule(self):
        from widgets_ui import Interrupteur

        i = Interrupteur()
        recu = []
        i.toggled.connect(recu.append)
        self.assertEqual((i.sizeHint().width(), i.sizeHint().height()), (44, 26))
        i.setChecked(True)
        self.assertEqual(recu, [True])
        self.assertFalse(i.grab().toImage().isNull())


class TestBoutonsEtImageWeb(unittest.TestCase):
    """Boutons Importer / Recherche web / Creer une image (gratuite via le web)."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from tests_assistant import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def setUp(self):
        langue.choisir("fr")

    def tearDown(self):
        langue.choisir("fr")

    def _fen(self, tmp):
        from tests_assistant import _Isole

        return _Isole.fenetre(self.sigma_mod, tmp)[0]

    def _image_png(self, tmp):
        from PySide6.QtGui import QColor, QImage

        image = QImage(8, 8, QImage.Format_RGB32)
        image.fill(QColor("blue"))
        chemin = Path(tmp) / "source.png"
        self.assertTrue(image.save(str(chemin)))
        return chemin.read_bytes()

    def test_module_image_web(self):
        import image_web

        url = image_web.adresse("un chat bleu sur un toit", largeur=512, hauteur=768, graine=7)
        self.assertTrue(url.startswith(image_web.SERVICE))
        self.assertIn("un%20chat%20bleu%20sur%20un%20toit", url)
        self.assertIn("width=512", url)
        self.assertIn("height=768", url)
        self.assertIn("nologo=true", url)
        self.assertIn("seed=7", url)
        with self.assertRaises(image_web.ErreurImage):
            image_web.adresse("   ")
        self.assertEqual(image_web.est_image(b"\xff\xd8\xff\xe0" + b"0" * 20), "image/jpeg")
        self.assertEqual(image_web.est_image(b"\x89PNG\r\n\x1a\n" + b"0" * 20), "image/png")
        self.assertEqual(image_web.est_image(b"RIFF" + b"\x00" * 4 + b"WEBP0"), "image/webp")
        self.assertEqual(image_web.est_image(b"<html>pas une image</html>"), "")
        with tempfile.TemporaryDirectory() as tmp:
            chemin = image_web.enregistrer(b"\xff\xd8\xff\xe0JPEG", "image/jpeg", tmp)
            self.assertTrue(chemin.exists())
            self.assertEqual(chemin.suffix, ".jpg")
            self.assertEqual(chemin.read_bytes(), b"\xff\xd8\xff\xe0JPEG")
            self.assertEqual(list(Path(tmp).glob("*.part")), [])

    def test_generer_avec_serveur_local(self):
        import http.server
        import threading
        import image_web

        class _Main(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.end_headers()
                self.wfile.write(b"\xff\xd8\xff\xe0" + b"x" * 64)

            def log_message(self, *args):
                pass

        serveur = http.server.HTTPServer(("127.0.0.1", 0), _Main)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(
                image_web, "SERVICE", f"http://127.0.0.1:{serveur.server_port}/prompt/"
            ):
                octets, mime = image_web.generer("un chat", graine=1)
                self.assertEqual(mime, "image/jpeg")
                self.assertTrue(octets.startswith(b"\xff\xd8"))
        finally:
            serveur.shutdown()
            serveur.server_close()

    def test_boutons_remplaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            try:
                # plus de « + » ni de boutons sous la barre : clic droit et menu
                self.assertFalse(hasattr(fen, "puces"))
                self.assertFalse(hasattr(fen, "b_plus"))
                menu = [a.text() for a in fen.menu().actions()]
                self.assertIn("Joindre une image ou un document…  (Ctrl+O)", menu)
                self.assertIn("Créer une image…", menu)
                self.assertIn("Rechercher sur le web", menu)
                self.assertNotIn("Actions rapides", menu)
                for ancien in ("Résumer", "Corriger", "Traduire"):
                    self.assertNotIn(ancien, [a.text() for a in fen.menu().actions()])
                for relance in fen.menu().actions():
                    sous_menu = relance.menu()
                    if sous_menu is None:
                        continue
                    for sous in sous_menu.actions():
                        self.assertNotIn(sous.text(), ("Résumer", "Corriger", "Traduire"))
            finally:
                fen.close()

    def test_importer_image_ou_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            vus = []
            vrai = fen.afficher
            fen.afficher = lambda message, *a, **k: (vus.append(message), vrai(message, *a, **k))
            try:
                txt = Path(tmp) / "note.txt"
                txt.write_text("bonjour", encoding="utf-8")
                self.assertTrue(fen.importer_chemin(str(txt)))
                self.assertIsNotNone(fen.document)
                self.assertIsNone(fen.image)
                png = Path(tmp) / "photo.png"
                png.write_bytes(self._image_png(tmp))
                self.assertTrue(fen.importer_chemin(str(png)))
                self.assertIsNotNone(fen.image)
                self.assertIsNone(fen.document)
                exe = Path(tmp) / "x.exe"
                exe.write_bytes(b"MZ")
                self.assertFalse(fen.importer_chemin(str(exe)))
                self.assertIn("format non pris en charge", vus[-1])
            finally:
                fen.close()

    def test_actions_du_menu_envoient_la_saisie(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            try:
                vus, lances = [], []
                fen.afficher = lambda message, *a, **k: vus.append(message)
                fen.lancer = lambda *a, **k: lances.append(a)
                fen.champ.clear()
                fen.recherche_web()
                fen.creer_image()
                self.assertEqual(lances, [])
                self.assertIn("clic droit", vus[-1])
                fen.champ.setText("météo à Paris")
                fen.recherche_web()
                self.assertEqual(lances[-1][1], "/web météo à Paris")
                fen.champ.setText("un chat bleu")
                fen.creer_image()
                self.assertEqual(lances[-1][1], "/image un chat bleu")
                fen.champ.setText("bonjour")
                fen.envoyer()
                self.assertEqual(lances[-1][1], "bonjour")
            finally:
                fen.close()

    def test_joindre_puis_envoyer(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            try:
                lances = []
                fen.lancer = lambda *a, **k: lances.append(a)
                txt = Path(tmp) / "note.txt"
                txt.write_text("bonjour", encoding="utf-8")
                fen.champ.clear()
                with mock.patch.object(
                    self.sigma_mod.QFileDialog, "getOpenFileName", return_value=(str(txt), "")
                ):
                    self.assertTrue(fen.importer_fichier())
                self.assertIsNotNone(fen.document)
                fen.envoyer()
                self.assertEqual(lances[0][1], "Résume ce document.")
            finally:
                fen.close()

    def test_flux_image_affiche_dans_la_reponse(self):
        import image_web

        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            try:
                octets = self._image_png(tmp)
                dossier = Path(tmp) / "Images"
                with (
                    mock.patch.object(
                        image_web, "generer", return_value=(octets, "image/png")
                    ) as gen,
                    mock.patch.object(image_web, "DOSSIER_DEFAUT", dossier),
                ):
                    fen._lancer_image("un chat bleu")
                    limite = time.time() + 5
                    while fen.busy and time.time() < limite:
                        self.app.processEvents()
                        time.sleep(0.02)
                    for _ in range(10):
                        self.app.processEvents()
                    self.assertFalse(fen.busy)
                    self.assertRegex(fen.recu, r"^!\[Image créée\]\(file:///")
                    self.assertEqual(fen.statut, "Image créée")
                    self.assertIn("image", [b.genre for b in fen.reponse.blocs])
                    fichiers = list(dossier.glob("sigma-*.png"))
                    self.assertEqual(len(fichiers), 1)
                    gen.assert_called_once()
            finally:
                fen.close()

    def test_image_erreur_et_donnees_personnelles(self):
        import image_web

        with tempfile.TemporaryDirectory() as tmp:
            fen = self._fen(tmp)
            vus = []
            vrai = fen.afficher
            fen.afficher = lambda message, *a, **k: (vus.append(message), vrai(message, *a, **k))
            try:
                with mock.patch.object(
                    image_web,
                    "generer",
                    side_effect=RuntimeError("HTTP Error 429: Too Many Requests"),
                ):
                    fen._lancer_image("un chat")
                    limite = time.time() + 5
                    while fen.busy and time.time() < limite:
                        self.app.processEvents()
                        time.sleep(0.02)
                    for _ in range(10):
                        self.app.processEvents()
                self.assertFalse(fen.busy)
                self.assertTrue(any("Trop de demandes" in m for m in vus), vus)
                with mock.patch.object(image_web, "generer") as gen:
                    fen._lancer_image("mon email jean@example.com")
                    self.assertFalse(fen.busy)
                    gen.assert_not_called()
                    self.assertIn("données personnelles", vus[-1])
            finally:
                fen.close()

    def test_bloc_image_dans_le_markdown(self):
        import markdown_vue

        with tempfile.TemporaryDirectory() as tmp:
            chemin = Path(tmp) / "image.png"
            chemin.write_bytes(self._image_png(tmp))
            uri = chemin.as_uri()
            morceaux = markdown_vue.decouper(f"Avant\n\n![Un chat]({uri})\n\nAprès")
            self.assertEqual(morceaux[0], ("texte", "Avant"))
            self.assertEqual(morceaux[1], ("image", uri, "Un chat"))
            self.assertEqual(morceaux[2], ("texte", "Après"))
            vue = markdown_vue.Vue()
            vue.regler_largeur(400)
            vue.rendre(f"![Un chat]({uri})")
            self.assertEqual([b.genre for b in vue.blocs], ["image"])
            self.assertGreater(vue.blocs[0].hauteur(400), 0)


class TestColab(unittest.TestCase):
    """Modele Colab gratuit : OAuth, etat local, MCP, lancement et reponse."""

    def test_url_connexion_google(self):
        import urllib.parse
        import colab_sigma

        self.addCleanup(colab_sigma.arreter_attente_oauth)
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.dict(os.environ, {"SIGMA_COLAB_CLIENT_SECRET": "secret-test"}),
        ):
            params = urllib.parse.parse_qs(urllib.parse.urlparse(colab_sigma.url_connexion()).query)
            self.assertEqual(params["redirect_uri"][0], colab_sigma.REDIRECTION_DISTANTE)
            self.assertEqual(params["token_usage"][0], "remote")
            self.assertEqual(params["code_challenge_method"][0], "S256")
            self.assertEqual(set(params["scope"][0].split()), set(colab_sigma.SCOPES))
            colab_sigma._modifier(scopes="openid " + colab_sigma.SCOPE_COLAB)
            self.assertFalse(colab_sigma.scopes_etendus())
            colab_sigma._modifier(scopes=" ".join(colab_sigma.SCOPES))
            self.assertTrue(colab_sigma.scopes_etendus())

    def test_echange_code_et_nouvel_essai(self):
        import urllib.parse
        import colab_sigma

        self.addCleanup(colab_sigma.arreter_attente_oauth)
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.dict(os.environ, {"SIGMA_COLAB_CLIENT_SECRET": "secret-test"}),
            mock.patch.object(colab_sigma.securite, "proteger", lambda s: "enc:" + s),
        ):
            params = urllib.parse.parse_qs(urllib.parse.urlparse(colab_sigma.url_connexion()).query)
            with mock.patch.object(
                colab_sigma, "_poster_formulaire", side_effect=colab_sigma.ColabErreur("code faux")
            ):
                with self.assertRaises(colab_sigma.ColabErreur):
                    colab_sigma.terminer_connexion("faux")
            vus = []

            def faux(url_token, champs, timeout=30):
                vus.append(champs)
                return {"refresh_token": "jeton-test"}

            with mock.patch.object(colab_sigma, "_poster_formulaire", side_effect=faux):
                colab_sigma.terminer_connexion("bon")
            self.assertEqual(vus[0]["redirect_uri"], colab_sigma.REDIRECTION_DISTANTE)
            self.assertEqual(
                colab_sigma.defi_pkce(vus[0]["code_verifier"]), params["code_challenge"][0]
            )

    def test_port_fixe_du_client_personnel(self):
        import colab_sigma

        self.addCleanup(colab_sigma.arreter_attente_oauth)
        with (
            mock.patch.object(colab_sigma, "client_personnel", return_value=True),
            mock.patch.dict(os.environ, {"SIGMA_COLAB_CLIENT_SECRET": "secret-test"}),
        ):
            for _ in range(2):
                colab_sigma.url_connexion()
                self.assertEqual(colab_sigma._etat_oauth["redirect"], "http://127.0.0.1:8765")
                colab_sigma.arreter_attente_oauth()

    def test_etat_et_jeton_protege(self):
        import colab_sigma

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.dict(os.environ, {"SIGMA_COLAB_CLIENT_SECRET": "secret-test"}),
            mock.patch.object(
                colab_sigma.securite,
                "proteger",
                lambda s: "enc:" + base64.b64encode(s.encode()).decode(),
            ),
            mock.patch.object(
                colab_sigma.securite, "reveler", lambda v: base64.b64decode(v[4:]).decode()
            ),
            mock.patch.object(
                colab_sigma, "_poster_formulaire", return_value={"refresh_token": "secret-jeton"}
            ),
        ):
            self.assertFalse(colab_sigma.connecte())
            colab_sigma.url_connexion()
            colab_sigma.terminer_connexion("code-test")
            self.assertTrue(colab_sigma.connecte())
            self.assertEqual(colab_sigma._jeton_enregistre(), "secret-jeton")
            self.assertNotIn("secret-jeton", colab_sigma.chemin_etat().read_text(encoding="utf-8"))
            colab_sigma.definir_projet(" sigma-colab-1 ")
            self.assertEqual(colab_sigma.projet_id(), "sigma-colab-1")
            colab_sigma.deconnecter()
            self.assertFalse(colab_sigma.connecte())
            self.assertEqual(colab_sigma.projet_id(), "sigma-colab-1")

    def test_client_oauth_personnel(self):
        import urllib.parse
        import colab_sigma

        self.addCleanup(colab_sigma.arreter_attente_oauth)
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma.securite, "proteger", lambda s: "enc:" + s),
            mock.patch.object(colab_sigma.securite, "reveler", lambda s: s[4:]),
        ):
            self.assertFalse(colab_sigma.client_personnel())
            with self.assertRaises(colab_sigma.ColabErreur):
                colab_sigma.definir_client_oauth("abc", "")
            with self.assertRaises(colab_sigma.ColabErreur):
                colab_sigma.definir_client_oauth("abc", "secret")
            colab_sigma.definir_client_oauth("123-perso.apps.googleusercontent.com", "secret-perso")
            self.assertTrue(colab_sigma.client_personnel())
            url = colab_sigma.url_connexion()
            params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(params["client_id"][0], "123-perso.apps.googleusercontent.com")
            vus = []

            def faux(url_token, champs, timeout=30):
                vus.append(champs)
                return {"refresh_token": "jeton-perso", "access_token": "a", "expires_in": 3600}

            with mock.patch.object(colab_sigma, "_poster_formulaire", side_effect=faux):
                colab_sigma.terminer_connexion("code-perso")
                colab_sigma.deconnecter()
                colab_sigma._modifier(refresh_token="enc:jeton-perso")
                colab_sigma._jeton["valeur"] = ""
                colab_sigma._jeton["expire"] = 0.0
                colab_sigma._rafraichir()
            self.assertEqual(vus[0]["client_id"], "123-perso.apps.googleusercontent.com")
            self.assertEqual(vus[0]["client_secret"], "secret-perso")
            self.assertEqual(vus[1]["client_id"], "123-perso.apps.googleusercontent.com")
            self.assertEqual(vus[1]["client_secret"], "secret-perso")
            colab_sigma.definir_client_oauth("", "")
            self.assertFalse(colab_sigma.client_personnel())
            self.assertNotIn("secret-perso", colab_sigma.chemin_etat().read_text(encoding="utf-8"))

    def test_secret_client_defaut_absent_puis_coffre(self):
        import colab_sigma

        self.addCleanup(colab_sigma.arreter_attente_oauth)
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.dict(os.environ, {"SIGMA_COLAB_CLIENT_SECRET": ""}),
            mock.patch.object(
                colab_sigma.securite,
                "proteger",
                lambda s: "enc:" + base64.b64encode(s.encode()).decode(),
            ),
            mock.patch.object(
                colab_sigma.securite, "reveler", lambda s: base64.b64decode(s[4:]).decode()
            ),
        ):
            # Secret absent : erreur claire, rien n'est ecrit en clair.
            self.assertFalse(colab_sigma.client_personnel())
            with self.assertRaises(colab_sigma.ColabErreur) as err:
                colab_sigma.url_connexion()
            self.assertIn("SIGMA_COLAB_CLIENT_SECRET", str(err.exception))
            self.assertNotIn(
                "d-FL95",
                colab_sigma.chemin_etat().read_text(encoding="utf-8")
                if colab_sigma.chemin_etat().exists()
                else "",
            )
            colab_sigma.definir_secret_client_defaut("secret-coffre")
            self.assertEqual(colab_sigma._client_oauth(), (colab_sigma.CLIENT_ID, "secret-coffre"))
            self.assertNotIn("secret-coffre", colab_sigma.chemin_etat().read_text(encoding="utf-8"))
            colab_sigma.definir_secret_client_defaut("")
            with self.assertRaises(colab_sigma.ColabErreur):
                colab_sigma._client_oauth()
            # Variable d'environnement prioritaire sur le coffre.
            colab_sigma.definir_secret_client_defaut("secret-coffre")
            with mock.patch.dict(os.environ, {"SIGMA_COLAB_CLIENT_SECRET": "secret-env"}):
                self.assertEqual(colab_sigma._client_oauth()[1], "secret-env")

    def test_fenetre_colab_recoit_le_code_meme_si_deja_connecte(self):
        from PySide6.QtWidgets import QApplication
        from tests_assistant import charger_sigma_module, _Isole
        import fenetre_dialogue as fd

        app = QApplication.instance() or QApplication([])
        m = charger_sigma_module()
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(m, tmp)
            try:
                dlg = fd.DialogueColab(fen)
                dlg._attente_code = True
                dlg.champ_code.setEnabled(True)
                vu = []
                dlg._valider_code = lambda: vu.append(dlg.champ_code.text())
                with (
                    mock.patch.object(m.colab_sigma, "connecte", return_value=True),
                    mock.patch.object(m.colab_sigma, "erreur_oauth", return_value=""),
                    mock.patch.object(m.colab_sigma, "code_oauth", return_value="4/code-local"),
                    mock.patch.object(m.colab_sigma, "effacer_code_oauth") as effacer,
                ):
                    dlg._lire_file()
                self.assertEqual(vu, ["4/code-local"])
                self.assertFalse(dlg._attente_code)
                effacer.assert_called()
                dlg.close()
            finally:
                fen.close()

    def test_choisir_spec_t4_gratuit(self):
        import colab_sigma

        specs = [
            {
                "eligible": True,
                "key": {"variant": "VARIANT_GPU", "accelerator": "A100", "shape": "SHAPE_STANDARD"},
            },
            {
                "eligible": True,
                "key": {"variant": "VARIANT_GPU", "accelerator": "T4", "shape": "SHAPE_STANDARD"},
            },
        ]
        self.assertEqual(colab_sigma.choisir_spec(specs)["accelerator"], "T4")
        with self.assertRaises(colab_sigma.ColabErreur):
            colab_sigma.choisir_spec(
                [
                    {
                        "eligible": False,
                        "key": {
                            "variant": "VARIANT_GPU",
                            "accelerator": "T4",
                            "shape": "SHAPE_STANDARD",
                        },
                    }
                ]
            )

    def test_outil_mcp_et_erreur(self):
        import colab_sigma

        with mock.patch.object(
            colab_sigma,
            "_requete_mcp",
            return_value={"structuredContent": {"name": "runtimes/sigma"}},
        ):
            self.assertEqual(colab_sigma.appel_outil("create_session")["name"], "runtimes/sigma")
        with mock.patch.object(
            colab_sigma,
            "_requete_mcp",
            return_value={"isError": True, "content": [{"type": "text", "text": "refus"}]},
        ):
            with self.assertRaises(colab_sigma.ColabErreur):
                colab_sigma.appel_outil("execute_code")

    def test_requete_mcp_reessaie_apres_429(self):
        import urllib.error
        import colab_sigma

        echec = urllib.error.HTTPError(
            colab_sigma.MCP_URL, 429, "Too Many", {"Retry-After": "1"}, None
        )
        reponse = mock.MagicMock()
        reponse.__enter__.return_value = reponse
        reponse.read.return_value = b'{"jsonrpc":"2.0","id":1,"result":{"ok":true}}'
        appels = []

        def faux_urlopen(*a, **k):
            appels.append(1)
            if len(appels) == 1:
                raise echec
            return reponse

        with (
            mock.patch.object(colab_sigma.urllib.request, "urlopen", side_effect=faux_urlopen),
            mock.patch.object(colab_sigma.time, "sleep") as dormir,
        ):
            resultat = colab_sigma._requete_mcp("tools/list", authentifie=False)
        self.assertEqual(resultat, {"ok": True})
        self.assertEqual(len(appels), 2)
        dormir.assert_called_once_with(5)

    def test_lire_reponse_sse(self):
        import colab_sigma

        sse = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"ok":true}}\n\n'
        self.assertEqual(colab_sigma._lire_reponse_http(sse)["result"], {"ok": True})
        self.assertEqual(colab_sigma._lire_reponse_http('{"result": {"a": 1}}')["result"], {"a": 1})

    def test_script_demarrage_sur_et_securise(self):
        import colab_sigma

        script = colab_sigma._script_demarrage("gemma-4-26b-a4b")
        self.assertIn("llama-b13627-bin-ubuntu-cuda-12.8-x64.tar.gz", script)
        self.assertIn("gemma-4-26B-A4B-it-UD-IQ3_XXS.gguf", script)
        self.assertIn(f"--host 127.0.0.1 --port {colab_sigma.PORT_LLAMA}", script)
        self.assertNotIn("8080", script)
        self.assertIn("seq 1 600", script)
        self.assertIn("kill -0", script)
        self.assertIn("llama.log", script)
        self.assertNotIn("cloudflared", script)
        self.assertNotIn("trycloudflare", script)

    def test_cache_google_drive(self):
        import colab_sigma

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
        ):
            self.assertFalse(colab_sigma.cache_drive_actif())
            colab_sigma.definir_cache_drive(False)
            self.assertFalse(colab_sigma.cache_drive_actif())
            colab_sigma.definir_cache_drive(True)
            self.assertTrue(colab_sigma.cache_drive_actif())
        script = colab_sigma._script_demarrage("gemma-4-26b-a4b", "JETON", "ID-DRIVE", False)
        self.assertIn("drive/v3/files/ID-DRIVE?alt=media", script)
        self.assertIn("Authorization: Bearer JETON", script)
        self.assertIn("Drive indisponible", script)
        self.assertIn("trap '", script)
        upload = colab_sigma._script_upload("JETON", "gemma-4-26b-a4b")
        self.assertIn("uploadType=resumable", upload)
        self.assertNotIn("appDataFolder", upload)
        self.assertIn("gemma-4-26B-A4B-it-UD-IQ3_XXS.gguf", upload)
        sauvegarde = colab_sigma._script_demarrage("gemma-4-26b-a4b", "JETON", "", sauvegarder=True)
        self.assertIn("huggingface.co", sauvegarde)
        self.assertIn("drive_upload.py", sauvegarde)

    def test_demarrage_complet_malgre_drive_en_panne(self):
        import colab_sigma

        outils, codes = [], []

        def outil(nom, arguments=None, timeout=60):
            outils.append(nom)
            if nom == "get_runtime":
                raise colab_sigma.ColabErreur("Requested entity was not found.")
            if nom == "list_runtime_specs":
                return {
                    "runtimeSpecs": [
                        {
                            "eligible": True,
                            "key": {
                                "variant": "VARIANT_GPU",
                                "accelerator": "T4",
                                "shape": "SHAPE_STANDARD",
                            },
                        }
                    ]
                }
            if nom == "create_session":
                return {"name": "runtimes/sigma/sessions/" + arguments["sessionId"]}
            return {}

        def executer(code, timeout=200):
            compile(code, "colab", "exec")
            codes.append(code)
            if "OCTETS" in code:
                return {"stdout": "READY\n"}
            return {"stdout": colab_sigma.MODELE_SERVI}

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
            mock.patch.object(colab_sigma, "appel_outil", side_effect=outil),
            mock.patch.object(colab_sigma, "executer", side_effect=executer),
            mock.patch.object(
                colab_sigma, "activer_api_colab", side_effect=colab_sigma.ColabErreur("403")
            ),
        ):
            colab_sigma.definir_projet("p")
            colab_sigma.definir_cache_drive(True)
            colab_sigma.demarrer()
            self.assertTrue(colab_sigma.session_prete())
            self.assertIn("create_runtime", outils)

    def test_projet_refuse_est_remplace(self):
        import io
        import urllib.error
        import colab_sigma

        refus = urllib.error.HTTPError(
            colab_sigma.MCP_URL,
            403,
            "Forbidden",
            {},
            io.BytesIO(
                b'{"result":{"content":[{"text":"Caller does not have required permission to use '
                b'project x. Grant the caller the roles/serviceusage.serviceUsageConsumer role"}]}}'
            ),
        )
        with mock.patch.object(colab_sigma.urllib.request, "urlopen", side_effect=refus):
            with self.assertRaises(colab_sigma.ProjetRefuse):
                colab_sigma._requete_mcp("tools/call", authentifie=False)

        def outil(nom, arguments=None, timeout=60):
            if colab_sigma.projet_id() == "ancien":
                raise colab_sigma.ProjetRefuse("refus")
            return {}

        def configurer(progression=None):
            colab_sigma.definir_projet("neuf")

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "appel_outil", side_effect=outil),
            mock.patch.object(colab_sigma, "configurer_automatiquement", side_effect=configurer),
            mock.patch.object(colab_sigma.time, "sleep"),
        ):
            colab_sigma.definir_projet("ancien")
            colab_sigma._verifier_projet(lambda _t: None, lambda: None)
            self.assertEqual(colab_sigma.projet_id(), "neuf")

    def test_historique_borne_et_progression(self):
        import colab_sigma

        messages = [{"role": "system", "content": "s"}]
        for i in range(20):
            messages += [
                {"role": "user", "content": "q" * 2000},
                {"role": "assistant", "content": "r" * 2000},
            ]
        messages.append({"role": "user", "content": "derniere"})
        courts = colab_sigma._ajuster_contexte(messages, 8192)
        self.assertLess(sum(len(m["content"]) for m in courts), 21000)
        self.assertEqual([m["role"] for m in courts[:2]], ["system", "user"])
        self.assertEqual(courts[-1]["content"], "derniere")
        self.assertIn(
            "(50 %)", colab_sigma.texte_telechargement("EN_COURS\nOCTETS:5700000000", 11.4)
        )

    def test_drive_trouver_modele(self):
        import colab_sigma

        fichier = colab_sigma.MODELES["gemma-4-26b-a4b"]["fichier"]
        with mock.patch.object(
            colab_sigma,
            "_google_requete",
            return_value=({"files": [{"id": "abc", "name": fichier}]}, {}),
        ):
            self.assertEqual(colab_sigma.drive_trouver_modele("gemma-4-26b-a4b"), "abc")
        with mock.patch.object(colab_sigma, "_google_requete", return_value=({"files": []}, {})):
            self.assertEqual(colab_sigma.drive_trouver_modele("gemma-4-26b-a4b"), "")

    def test_configuration_automatique(self):
        import colab_sigma

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
            mock.patch.object(
                colab_sigma, "creer_projet_colab", return_value="sigma-colab-1234"
            ) as creer,
            mock.patch.object(colab_sigma, "activer_api_colab") as activer,
        ):
            self.assertEqual(colab_sigma.configurer_automatiquement(), "sigma-colab-1234")
            creer.assert_called_once()
            activer.assert_called_with("sigma-colab-1234", None)
            self.assertEqual(colab_sigma.projet_id(), "sigma-colab-1234")
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
            mock.patch.object(
                colab_sigma, "creer_projet_colab", side_effect=colab_sigma.ColabErreur("refus")
            ),
            mock.patch.object(colab_sigma, "projets_existants", return_value=["mon-projet"]),
            mock.patch.object(colab_sigma, "activer_api_colab") as activer,
        ):
            self.assertEqual(colab_sigma.configurer_automatiquement(), "mon-projet")
            activer.assert_called_with("mon-projet", None)
            self.assertEqual(colab_sigma.projet_id(), "mon-projet")

    def test_erreur_colab_sans_appel_nvidia(self):
        import threading
        from tests_assistant import charger_sigma_module
        import en_ligne

        m = charger_sigma_module()
        with (
            mock.patch.object(m.colab_sigma, "actif", return_value=True),
            mock.patch.object(
                m.colab_sigma, "demander", side_effect=m.colab_sigma.ColabErreur("session arrêtée")
            ),
            mock.patch.object(
                m.routeur_nim,
                "demander_nim",
                side_effect=AssertionError("NVIDIA ne doit pas être appelé"),
            ) as nim,
        ):
            flux = m.demander(
                [{"role": "user", "content": "mon email jean@example.com"}],
                threading.Event(),
                "modele",
                0.4,
            )
            with self.assertRaises(m.colab_sigma.ColabErreur):
                next(flux)
            nim.assert_not_called()
        action, motif = en_ligne.decider(
            "mon email jean@example.com", mode="auto", cle=True, pseudo=False
        )
        self.assertEqual(action, "local")
        self.assertIn("Données personnelles", motif)

    def test_panne_colab_demande_accord_avant_nvidia(self):
        import threading
        from PySide6.QtWidgets import QApplication
        from tests_assistant import charger_sigma_module, _Isole

        app = QApplication.instance() or QApplication([])
        m = charger_sigma_module()
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(m, tmp)
            contenu = (
                "Explique la photosynthèse en détail, avec deux exemples simples. "
                "Mon email est jean@example.com."
            )
            fen.demande = ("systeme", contenu, True)
            fen._locaux = [
                {"role": "system", "content": "systeme"},
                {"role": "user", "content": contenu},
            ]
            fen._messages = list(fen._locaux)
            fen._cloud_utilise = False
            fen._image_utilisee = False
            fen.recu = ""
            fen.mode_en_ligne = "auto"
            with (
                mock.patch.object(
                    m.routeur_nim,
                    "demander_nim",
                    side_effect=AssertionError("NVIDIA appelé sans accord"),
                ) as nim,
                mock.patch.object(fen, "demarrer_en_ligne", create=True),
            ):
                fen.fini(erreur=m.colab_sigma.ColabErreur("session arrêtée"))
                for _ in range(5):
                    app.processEvents()
                nim.assert_not_called()
                self.assertIsNotNone(fen.demande_en_attente)
                self.assertTrue(fen._colab_consentement_propose)
            fen.close()

    def test_demander_passe_par_mcp_colab(self):
        import colab_sigma

        sortie = {"stdout": 'SIGMA_REPONSE:{"content": "Bonjour depuis Colab."}'}
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
            mock.patch.object(colab_sigma, "session_prete", return_value=True),
            mock.patch.object(colab_sigma, "executer", return_value=sortie) as executer,
        ):
            texte = "".join(
                colab_sigma.demander(
                    [
                        {"role": "system", "content": "Tu es Sigma."},
                        {"role": "user", "content": "Bonjour"},
                    ],
                    None,
                    0.4,
                )
            )
            self.assertEqual(texte, "Bonjour depuis Colab.")
            self.assertEqual(executer.call_count, 1)
            self.assertIn(
                f"127.0.0.1:{colab_sigma.PORT_LLAMA}/v1/chat/completions", executer.call_args[0][0]
            )
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "session_prete", return_value=False),
        ):
            with self.assertRaises(colab_sigma.ColabErreur):
                list(colab_sigma.demander([{"role": "user", "content": "x"}]))

    def test_demander_colab_flux_par_morceaux(self):
        import colab_sigma

        appels = []

        def faux(code, timeout=200):
            appels.append(code)
            if len(appels) == 1:
                return {"stdout": "SIGMA_DEMARRE"}
            if len(appels) == 2:
                return {"stdout": 'SIGMA_FLUX:{"texte": "Bonjour", "fini": false, "erreur": ""}'}
            return {
                "stdout": 'SIGMA_FLUX:{"texte": "Bonjour depuis Colab.", '
                '"fini": true, "erreur": ""}'
            }

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
            mock.patch.object(colab_sigma, "session_prete", return_value=True),
            mock.patch.object(colab_sigma, "executer", side_effect=faux),
            mock.patch.object(colab_sigma.time, "sleep"),
        ):
            morceaux = list(
                colab_sigma.demander([{"role": "user", "content": "Bonjour"}], None, 0.4)
            )
            self.assertEqual("".join(morceaux), "Bonjour depuis Colab.")
            self.assertEqual(len(morceaux), 2)
            self.assertEqual(len(appels), 3)
            self.assertIn("subprocess.Popen", appels[0])
            self.assertIn("SIGMA_DEMARRE", appels[0])
            self.assertIn("SIGMA_FLUX", appels[1])

    def test_erreur_modele_lisible(self):
        import colab_sigma

        with self.assertRaises(colab_sigma.ColabErreur):
            colab_sigma._extraire_reponse({"stdout": 'SIGMA_ERREUR:{"erreur": "serveur absent"}'})
        with self.assertRaises(colab_sigma.ColabErreur):
            colab_sigma._extraire_reponse({"stdout": "rien"})


class TestGardeCI(unittest.TestCase):
    def test_tout_compile_et_tests_v005_charges(self):
        import pathlib
        import py_compile

        for p in list(_ICI.glob("*.py")) + [_ICI / "sigma.pyw"]:
            py_compile.compile(str(p), doraise=True)
        texte = (_ICI / "tests_assistant.py").read_text(encoding="utf-8")
        self.assertIn("from tests_v005 import", texte)

    def test_version_et_documents_a_jour(self):
        import config

        self.assertEqual(config.VERSION, "0.0.5")
        self.assertIn(
            "v0.0.5", (_ICI / "assets" / "badges" / "version.svg").read_text(encoding="utf-8")
        )
        self.assertIn("Sigma-Setup-0.0.5.exe", (_ICI / "README.md").read_text(encoding="utf-8"))
        self.assertIn("## [0.0.5]", (_ICI / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertIn("0.0.5", (_ICI / "ROADMAP.md").read_text(encoding="utf-8"))
        self.assertIn("Local voice", (_ICI / "SECURITY.md").read_text(encoding="utf-8"))

    def test_dependance_voix_optionnelle(self):
        texte = (_ICI / "requirements-voix.txt").read_text(encoding="utf-8").lower()
        self.assertIn("faster-whisper", texte)
        self.assertTrue((_ICI / "installer_voix.py").exists())
        self.assertTrue((_ICI / "voix.py").exists())

    def test_installateur_leger_github(self):
        source = (_ICI / "installateur.cs").read_text(encoding="utf-8")
        for attendu in (
            "releases/latest/download/Sigma.exe",
            "Téléchargement en cours...",
            "Téléchargement terminé",
            "Téléchargement impossible",
            "Programs",
            "Sigma.lnk",
            "WScript.Shell",
        ):
            self.assertIn(attendu, source)
        script = (_ICI / "build_setup.ps1").read_text(encoding="utf-8")
        self.assertIn("csc.exe", script)
        self.assertIn("installateur.cs", script)
        self.assertNotIn("PyInstaller", script)
        self.assertNotIn("ISCC", script)
        self.assertNotIn("Inno Setup 6", script)
        self.assertTrue((_ICI / "installateur.cs").exists())
        self.assertFalse((_ICI / "installateur_web.py").exists())
        self.assertFalse((_ICI / "setup_sigma.iss").exists())
        self.assertFalse((_ICI / "assets" / "installateur.html").exists())

    def test_captures_v005_presentes(self):
        for nom in (
            "bar-v005-1.png",
            "answer-v005-1.png",
            "settings-v005-1.png",
            "shortcuts-v005-1.png",
        ):
            chemin = _ICI / "screenshots" / nom
            self.assertTrue(chemin.exists(), nom)
            self.assertGreater(chemin.stat().st_size, 1000, nom)


if __name__ == "__main__":
    unittest.main(verbosity=2)
