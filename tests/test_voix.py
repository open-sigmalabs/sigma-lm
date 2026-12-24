"""Tests de la version 0.0.5 : dictee vocale locale et packs de voix."""

from __future__ import annotations

from tests.v005_commun import *  # noqa: F401,F403
from tests.v005_commun import _ICI, _sous_processus  # noqa: F401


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
        from tests.commun import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def tearDown(self):
        langue.choisir("fr")

    def _fen(self, tmp, valeurs=None, textes=("bonjour",)):
        import voix
        from tests.commun import _Isole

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
        from tests.commun import _Isole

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
        from tests.commun import _Isole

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
