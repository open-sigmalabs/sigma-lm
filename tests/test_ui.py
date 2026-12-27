"""Tests de l'interface : demarrage, ergonomie et accueil guide."""

from __future__ import annotations

from tests.commun import *  # noqa: F401,F403
from tests.commun import _Isole, _pomper, charger_sigma_module  # noqa: F401


class TestDemarrageEtUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def test_diagnostics_demarrage(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = routeur_nim.quota_defaut(Path(tmp) / "nim.json")
            rapport_ok = demarrage.executer_diagnostics(
                cle_nim="fake-key",
                quota=q,
                tester_nim_fn=lambda k: (True, "OK mock"),
            )
            self.assertEqual(len(rapport_ok), 4)
            self.assertTrue(all(r.statut == "ok" for r in rapport_ok))

            rapport_ko = demarrage.executer_diagnostics(
                cle_nim="",
                quota=q,
                tester_nim_fn=lambda k: (False, "Clé absente"),
            )
            etape = [r for r in rapport_ko if r.id == "nvidia"][0]
            self.assertEqual(etape.statut, "echec")
            self.assertIn("Clé absente", etape.detail)

    def test_routage_nvidia_avec_accord(self):
        code_complexe = (
            "Analyse cette architecture :\n```python\n"
            + "\n".join(f"def fn_{i}(x): return x + {i}" for i in range(12))
            + "\n```"
        )
        with tempfile.TemporaryDirectory() as tmp:
            q = routeur_nim.quota_defaut(Path(tmp) / "nim.json")
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp, quota=q)
            fen.mode_en_ligne = "demander"  # le defaut est desormais « automatique »
            vus, appels = [], []
            vrai_afficher = fen.afficher

            def noter(message, *a, **k):
                vus.append(message)
                return vrai_afficher(message, *a, **k)

            fen.afficher = noter
            fen._demarrer_execution = lambda msgs, c, h, utiliser_cloud=False: appels.append(
                utiliser_cloud
            )

            # 1. Bouton sans texte -> message clair, aucun appel LLM
            QApplication.clipboard().clear()
            fen.historique.clear()
            fen.champ.clear()
            fen.creer_image()
            self.assertEqual(appels, [])
            self.assertTrue(fen.ouvert)
            self.assertEqual(fen.statut, "Créer une image")

            # 2. Texte complexe -> accord demande, rien ne part ni n'est decompte
            fen.lancer("SYS", code_complexe, True)
            self.assertEqual(fen.demande_en_attente["type"], "relais")
            self.assertEqual(appels, [])
            self.assertEqual(q.etat().rpd_utilise, 0)
            self.assertIn("NVIDIA", vus[-1])
            self.assertIn("enregistre", vus[-1])  # l'avertissement est affiche
            fen.accepter_confirmation()
            self.assertEqual(appels, [True])
            self.assertEqual(q.etat().rpd_utilise, 1)

            # 3. Refus -> Sigma en local, quota intact
            fen.lancer("SYS", code_complexe, True)
            fen.refuser_confirmation()
            self.assertEqual(appels, [True, False])
            self.assertEqual(q.etat().rpd_utilise, 1)
            fen.close()

        # 4. Quota du jour epuise -> mode local, sans proposition
        with tempfile.TemporaryDirectory() as tmp:
            q = routeur_nim.quota_defaut(Path(tmp) / "nim.json")
            q.rpd_limite = 1
            q.reserver_appel()
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp, quota=q)
            appels = []
            fen._demarrer_execution = lambda msgs, c, h, utiliser_cloud=False: appels.append(
                utiliser_cloud
            )
            fen.lancer("SYS", code_complexe, True)
            self.assertEqual(appels, [False])
            self.assertIn("mode standard", fen._note_routage)
            fen.close()

    def test_donnees_personnelles_pseudonymisees_avant_envoi(self):
        """5.8 : une donnee personnelle ne bloque plus l'envoi, elle est remplacee par un jeton."""
        texte = (
            "Analyse cette architecture :\n```python\n"
            + "\n".join(f"def fn_{i}(x): return x + {i}" for i in range(12))
            + "\n```\nMon numéro de téléphone est le 06 12 34 56 78."
        )
        with tempfile.TemporaryDirectory() as tmp:
            q = routeur_nim.quota_defaut(Path(tmp) / "nim.json")
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp, quota=q)
            envois = []
            fen._demarrer_execution = lambda msgs, c, h, utiliser_cloud=False: envois.append(
                (utiliser_cloud, msgs)
            )
            fen.lancer("SYS", texte, True)
            # mode automatique : l'envoi part sans accord, avec le texte transforme
            self.assertIsNone(fen.demande_en_attente)
            self.assertEqual([c for c, _ in envois], [True])
            contenu = "\n".join(m["content"] for m in envois[0][1])
            self.assertNotIn("06 12 34 56 78", contenu)
            self.assertIn("[TEL_1]", contenu)
            self.assertEqual(q.etat().rpd_utilise, 1)
            self.assertIn("pseudonymisé", fen._note_routage)
            fen.close()

    def test_rendu_graphique_offscreen(self):
        md = maths_numworks.repondre("résous x^2 - 4 = 0")
        vue = markdown_vue.Vue()
        vue.resize(560, 420)
        vue.regler_largeur(540)
        vue.rendre(md)
        self.assertTrue(any(isinstance(b, markdown_vue.BlocGraphique) for b in vue.blocs))
        pix = vue.grab()
        self.assertFalse(pix.isNull())

    def test_ecran_demarrage_offscreen(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = routeur_gemini.QuotaGemini(chemin=Path(tmp) / "q.json")
            ecran = demarrage.EcranDemarrage()
            fins = []
            ecran.termine.connect(lambda: fins.append(True))
            for instant in (0.0, 0.3, 0.7, 1.0, ecran.DUREE):
                ecran.t = instant
                self.assertFalse(ecran.grab().isNull())
            ecran.terminer()
            ecran.terminer()  # un clic pendant la sortie ne relance rien
            self.assertEqual(fins, [True])

            recus = []
            controles = demarrage.Diagnostics(quota=q)
            controles.termine.connect(recus.append)
            with mock.patch.object(demarrage, "executer_diagnostics", return_value=["ok"]):
                controles.lancer()
                app = QApplication.instance()
                for _ in range(200):
                    app.processEvents()
                    if recus:
                        break
                    time.sleep(0.01)
            self.assertEqual(recus, [["ok"]])

    def test_controle_en_echec_signale_sans_bloquer(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                rapport = [demarrage.ResultatEtape("maths", "Maths", "echec", "panne")]
                fen.recevoir_diagnostics(rapport)
                self.assertEqual(fen.rapport_demarrage, rapport)
                self.assertIn("contrôle", fen.statut)
            finally:
                fen.close()

    def test_lancement_sans_sympy(self):
        import subprocess
        import sys

        from tests.commun import ROOT

        code = (
            "import sys, importlib.util, importlib.machinery\n"
            "l = importlib.machinery.SourceFileLoader('s', 'sigma.pyw')\n"
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('s', l))\n"
            "l.exec_module(m)\n"
            "print('sympy' in sys.modules)"
        )
        sortie = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60
        )
        self.assertEqual(sortie.stdout.strip(), "False", sortie.stderr[-800:])

    def test_bloc_carte_statique_sans_moteur_web(self):
        import carte_statique
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QColor, QImage

        md = cartes.repondre("carte de Paris")
        self.assertTrue(md.startswith("Voici votre carte de **Paris** :"))
        self.assertNotIn("Ouvrir dans Google Maps", md)
        map_spec = [b for b in markdown_vue.decouper(md) if b[0] == "map"][0]
        app = QApplication.instance() or QApplication([])
        carte_w = markdown_vue.BlocCarte()
        self.assertFalse(hasattr(carte_w, "vue_web"))
        self.assertFalse(hasattr(carte_w, "_assurer_web"))
        self.assertFalse(hasattr(carte_w, "b_ouvrir"))
        self.assertFalse(hasattr(carte_w, "b_toggle"))
        self.assertFalse(hasattr(carte_w, "b_toggle"))
        source = QImage(64, 64, QImage.Format_ARGB32)
        source.fill(QColor("#dfe6f5"))
        tampon = QBuffer()
        tampon.open(QIODevice.WriteOnly)
        source.save(tampon, "PNG")
        png = bytes(tampon.data())
        appels = []

        def faux_charger(spec, largeur, hauteur, satellite=False, pause=None):
            appels.append((spec.get("titre"), satellite, largeur, hauteur))
            return png

        with mock.patch("carte_statique.charger_image", side_effect=faux_charger):
            carte_w.resize(540, 326)
            carte_w.maj(map_spec)
            for _ in range(100):
                app.processEvents()
                if not carte_w.en_chargement:
                    break
                time.sleep(0.01)
            self.assertEqual(carte_w.erreur, "")
            self.assertFalse(carte_w.image.isNull())
            self.assertTrue(hasattr(carte_w, "b_couche"))
            self.assertEqual(carte_w.b_couche.text(), "Satellite")
            carte_w.basculer_couche()
            for _ in range(100):
                app.processEvents()
                if not carte_w.en_chargement:
                    break
                time.sleep(0.01)
            self.assertEqual(carte_w.b_couche.text(), "Plan")
            self.assertEqual(appels[-1][1], True)
            self.assertFalse(carte_w.grab().isNull())
            self.assertNotIn("QtWebEngine", " ".join(sorted(sys.modules)))
            # le widget est detruit ici, pas plus tard par le ramasse-miettes pendant une autre
            # boucle d'evenements (sinon un evenement poste vise un objet deja libere)
            carte_w.hide()
            carte_w.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()

        # Image native reelle (geocodage et tuiles simules, aucun reseau).
        with (
            mock.patch.object(carte_statique, "geocoder", return_value=(48.8566, 2.3522)),
            mock.patch.object(carte_statique, "tuile", return_value=png),
        ):
            octets = carte_statique.charger_image(
                cartes.analyser_demande("carte de Paris"), 320, 200
            )
            self.assertTrue(octets.startswith(b"\x89PNG"))
            octets_sat = carte_statique.charger_image(
                cartes.analyser_demande("carte de Paris"), 320, 200, satellite=True
            )
            self.assertTrue(octets_sat.startswith(b"\x89PNG"))


class TestErgonomie13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def test_liste_raccourcis(self):
        touches = {t for t, _ in raccourcis.RACCOURCIS}
        for attendu in (
            "Entrée",
            "Maj+Entrée",
            "Échap",
            "Ctrl+L",
            "Ctrl+Maj+C",
            "↑ (champ vide)",
            "? (champ vide)",
            "Ctrl+N",
            "Ctrl+Maj+S",
            "Ctrl+Alt+G",
        ):
            self.assertIn(attendu, touches)
        for touche, effet in raccourcis.RACCOURCIS:
            self.assertTrue(touche.strip() and effet.strip())

    def test_messages_erreur(self):
        cas = (
            ("Connection refused", "modèle local"),
            ("HTTP 401", "clé API"),
            ("timed out", "trop de temps"),
            ("429 Too Many Requests", "Trop de demandes"),
            ("Limite par minute atteinte (40/40)", "Trop de demandes"),
            ("Erreur NVIDIA HTTP 503 : Overloaded queue max_wait", "très demandé"),
            ("Erreur NVIDIA HTTP 404 : model not found", "modèle"),
            ("Erreur NVIDIA HTTP 400 : Bad Request", "refusée"),
            ("RemoteDisconnected", "connexion"),
            ("Name or service not known", "connexion réseau"),
            ("Traceback (most recent call last)", "erreur"),
        )
        for brut, attendu in cas:
            phrase = messages_erreur.lisible(brut)
            self.assertIn(attendu, phrase, brut)
            self.assertNotIn("Traceback", phrase)
            self.assertNotIn("\n", phrase)

    def test_dialogue_statut_moderne(self):
        import fenetre_dialogue

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                fen.quota_nim.reserver_appel()
                with mock.patch.object(
                    routeur_nim,
                    "tester_disponibilite_nim",
                    return_value=(True, "API NVIDIA joignable et clé validée"),
                ):
                    dlg = fenetre_dialogue.DialogueStatut(fen)
                    dlg.show()
                    limite = time.time() + 3
                    while time.time() < limite and dlg.pastille.text() == "Vérification…":
                        self.app.processEvents()
                        time.sleep(0.02)
                    for _ in range(10):
                        self.app.processEvents()
                        time.sleep(0.01)
                    self.assertEqual(dlg.pastille.text(), "Accès OK")
                    self.assertIn("joignable", dlg.texte_acces.text())
                    self.assertEqual(dlg.valeur_minute.text(), "39 / 40")
                    self.assertEqual(dlg.valeur_jour.text(), "1")
                    self.assertIn("illimité", dlg.sous_jour.text())
                    self.assertFalse(dlg.barre_jour.isVisible())
                    self.assertTrue(dlg.barre_minute.isVisible())
                    self.assertFalse(dlg.alerte.isVisible())
                    dlg.close()
            finally:
                fen.close()

    def test_dialogue_cle_en_carte(self):
        import fenetre_dialogue
        import securite
        from PySide6.QtCore import Qt

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                fen._cle_nim_invalide = True
                appels = []
                dlg = fenetre_dialogue.DialogueCle(fen, apres=lambda: appels.append(True))
                self.assertTrue(dlg.testAttribute(Qt.WA_TranslucentBackground))
                self.assertTrue(bool(dlg.windowFlags() & Qt.FramelessWindowHint))
                self.assertTrue(bool(dlg.windowFlags() & Qt.WindowStaysOnTopHint))
                self.assertEqual(
                    dlg.champ_cle.echoMode(), fenetre_dialogue.QLineEdit.PasswordEchoOnEdit
                )
                dlg.champ_cle.setText("  nvapi-test-0123456789abcdef  ")
                dlg.bouton_enregistrer.click()
                self.assertEqual(
                    securite.reveler(str(fen.reglages.value("nim_api_key"))),
                    "nvapi-test-0123456789abcdef",
                )
                self.assertFalse(fen._cle_nim_invalide)
                self.assertEqual(appels, [True])
                dlg2 = fenetre_dialogue.DialogueCle(fen, apres=lambda: None)
                self.assertEqual(dlg2.champ_cle.text(), "nvapi-test-0123456789abcdef")
                dlg2.champ_cle.setText("")
                dlg2._enregistrer()
                self.assertEqual(securite.reveler(str(fen.reglages.value("nim_api_key"))), "")
            finally:
                fen.close()

    def test_menu_et_dialogues(self):
        import fenetre_dialogue

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                menu = fen.menu()
                textes = [a.text() for a in menu.actions()]
                for attendu in (
                    "Conversation",
                    "Modèle",
                    "Web et outils",
                    "Système",
                    "Réglages…",
                    "Aide et raccourcis clavier…  (?)",
                    "Appeler un outil MCP…  (/mcp)",
                    "Quitter",
                ):
                    self.assertIn(attendu, textes)
                self.assertNotIn("Mots privés (toujours en local)…", textes)
                aide = fenetre_dialogue.DialogueAide(fen)
                from PySide6.QtCore import Qt

                self.assertEqual(len(aide.textes()), len(raccourcis.RACCOURCIS))
                self.assertTrue(any("Ctrl+L" in t for t in aide.textes()))
                self.assertTrue(aide.testAttribute(Qt.WA_TranslucentBackground))
                self.assertTrue(bool(aide.windowFlags() & Qt.FramelessWindowHint))
                self.assertTrue(bool(aide.windowFlags() & Qt.WindowStaysOnTopHint))
                self.assertIn("QLabel#touche", aide.styleSheet())
                aide.close()
                dlg = fenetre_dialogue.DialogueReglages(fen)
                from PySide6.QtCore import Qt

                self.assertEqual(
                    [dlg.onglets.tabText(i) for i in range(dlg.onglets.count())],
                    ["Modèle et envoi", "Confidentialité", "Système", "MCP", "Mode", "Voix"],
                )
                self.assertTrue(dlg.testAttribute(Qt.WA_TranslucentBackground))
                self.assertTrue(bool(dlg.windowFlags() & Qt.FramelessWindowHint))
                self.assertTrue(bool(dlg.windowFlags() & Qt.WindowStaysOnTopHint))
                self.assertIn("QPushButton#primaire", dlg.styleSheet())
                dlg.combo_en_ligne.setCurrentIndex(dlg.combo_en_ligne.findData("demander"))
                self.assertEqual(fen.mode_en_ligne, "demander")
                dlg.combo_niveau.setCurrentIndex(dlg.combo_niveau.findData("high"))
                self.assertEqual(fen.niveau_contexte, "high")
                self.assertFalse(hasattr(dlg, "champ_mots"))
                self.assertFalse(hasattr(dlg, "_enregistrer_mots"))
                dlg.close()
            finally:
                fen.close()

    def test_touche_question_et_raccourcis(self):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        from interface import Saisie

        ouvert = []
        saisie = Saisie(None, lambda: None, lambda: None, lambda: ouvert.append(True))
        saisie.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Question, Qt.ShiftModifier, "?"))
        self.assertEqual(ouvert, [True])
        saisie.setText("abc")
        saisie.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Question, Qt.ShiftModifier, "?"))
        self.assertEqual(ouvert, [True])
        self.assertIn("?", saisie.text())
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                cles = [s.key().toString() for s in fen.findChildren(self.sigma_mod.QShortcut)]
                self.assertIn("Ctrl+L", cles)
                self.assertIn("Ctrl+Shift+C", cles)
            finally:
                fen.close()


class TestAccueilGuide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def setUp(self):
        self.vault = (memoire_obsidian.VAULT, memoire_obsidian.BASE, memoire_obsidian.CORBEILLE)
        self.filtre = filtre_pii.actif()
        self._vide = tempfile.TemporaryDirectory()
        vide = Path(self._vide.name)
        memoire_obsidian.VAULT = vide
        memoire_obsidian.BASE = vide / ".memoire.db"
        memoire_obsidian.CORBEILLE = vide / ".corbeille.md"
        self._mcp_config = mcp.CONFIG
        mcp.CONFIG = vide / "pas_de_mcp.json"
        self._p_precharger = mock.patch.object(memoire_obsidian, "precharger", return_value=True)
        self._p_precharger.start()

    def tearDown(self):
        self._p_precharger.stop()
        mcp.CONFIG = self._mcp_config
        memoire_obsidian.VAULT, memoire_obsidian.BASE, memoire_obsidian.CORBEILLE = self.vault
        memoire_obsidian._CACHE.update({"cle": None, "ids": None, "mat": None})
        filtre_sensible.activer_modele_pii(self.filtre)
        self._vide.cleanup()

    def test_premier_lancement_une_seule_fois(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                self.assertFalse(
                    str(fen.reglages.value("accueil_fait", False)).lower() in ("true", "1")
                )
                # la mise a jour auto peut deja avoir ecrit maj_derniere : l'etat
                # capture au demarrage reste prioritaire pour l'accueil
                fen._installation_avant = False
                fen.reglages.setValue("maj_derniere", 123.0)
                dlg = fen.verifier_accueil()
                self.assertIsNotNone(dlg)
                self.assertEqual(list(dlg.ETAPES), ["Mode", "Clé API", "Notes", "MCP"])
                self.assertEqual(dlg.pages.count(), len(fen.etapes_accueil_utiles()))
                self.assertEqual(dlg.bouton_passer.text(), "Passer")
                self.assertIn(f"Étape 1 / {dlg.pages.count()} — Mode", dlg.label_etape.text())
                self.assertTrue(dlg.choix_auto.isChecked())
                self.assertEqual(dlg.mode_choisi(), "auto")
                from PySide6.QtCore import Qt

                self.assertTrue(dlg.testAttribute(Qt.WA_TranslucentBackground))
                self.assertTrue(bool(dlg.windowFlags() & Qt.FramelessWindowHint))
                self.assertIn("QPushButton#primaire", dlg.styleSheet())
                dlg.show()
                self.app.processEvents()
                self.assertFalse(dlg.grab().isNull())
                dlg.close()
                self.assertEqual(str(fen.reglages.value("accueil_fait")).lower(), "true")
                self.assertIsNone(fen.verifier_accueil())
                # revoir l'accueil reste possible depuis le menu
                dlg2 = fen.revoir_accueil()
                self.assertIsNotNone(dlg2)
                dlg2.close()
            finally:
                fen.close()

    def test_navigation_et_passer_sans_enregistrer(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                dlg = fen.revoir_accueil()
                self.assertEqual(dlg.pages.currentIndex(), 0)
                self.assertFalse(dlg.bouton_precedent.isEnabled())
                for attendu in (1, 2, 3):
                    dlg.bouton_suivant.click()
                    self.assertEqual(dlg.pages.currentIndex(), attendu)
                    self.assertIn(dlg.ETAPES[attendu], dlg.label_etape.text())
                self.assertEqual(dlg.bouton_suivant.text(), "Terminer")
                dlg.bouton_precedent.click()
                self.assertEqual(dlg.pages.currentIndex(), 2)
                # des choix modifies ne doivent pas etre enregistres par « Passer »
                dlg.choix_auto.setChecked(True)
                dlg.champ_cle.setText("nvapi-cle-ignoree-0123456789")
                dlg.champ_notes.setText(str(Path(tmp) / "notes"))
                dlg.case_ouvrir_mcp.setChecked(True)
                dlg.bouton_passer.click()
                self.assertEqual(str(fen.reglages.value("accueil_fait")).lower(), "true")
                self.assertFalse(fen.reglages.contains("en_ligne"))
                self.assertFalse(fen.reglages.contains("nim_api_key"))
                self.assertFalse(fen.reglages.contains("dossier_notes"))
                self.assertFalse(fen.reglages.contains("filtre_pii"))
                self.assertEqual(filtre_pii.actif(), self.filtre)
            finally:
                fen.close()

    def test_terminer_enregistre_les_reglages(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / "MesNotes"
            notes.mkdir()
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                dlg = fen.revoir_accueil()
                dlg.choix_demander.setChecked(True)
                dlg.champ_cle.setText("nvapi-test-0123456789abcdef")
                dlg.champ_notes.setText(str(notes))
                dlg.case_ouvrir_mcp.setChecked(False)
                dlg.terminer()
                self.assertEqual(fen.mode_en_ligne, "demander")
                self.assertEqual(str(fen.reglages.value("en_ligne")), "demander")
                self.assertEqual(
                    securite.reveler(str(fen.reglages.value("nim_api_key"))),
                    "nvapi-test-0123456789abcdef",
                )
                self.assertFalse(fen.reglages.contains("filtre_pii"))
                self.assertEqual(str(fen.reglages.value("dossier_notes")), str(notes))
                self.assertEqual(memoire_obsidian.VAULT, notes)
                self.assertEqual(str(fen.reglages.value("accueil_fait")).lower(), "true")
                self.assertIsNone(fen.verifier_accueil())
            finally:
                fen.close()

    def test_mode_par_defaut_et_hors_ligne(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                dlg = fen.revoir_accueil()
                self.assertTrue(dlg.choix_auto.isChecked())
                dlg.terminer()
                self.assertEqual(fen.mode_en_ligne, "auto")
                self.assertEqual(str(fen.reglages.value("en_ligne")), "auto")
                appels = []
                fen.lancer_pack = lambda nom, suite=None, modele="gemma-3-1b-it": appels.append(nom)
                dlg2 = fen.revoir_accueil()
                with mock.patch("packs.hors_ligne_installe", return_value=False):
                    dlg2.choix_local.setChecked(True)
                    dlg2.terminer()
                self.assertEqual(fen.mode_en_ligne, "jamais")
                self.assertIn("hors_ligne", appels)
            finally:
                fen.close()

    def test_aucun_reseau_pendant_l_accueil(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                with (
                    mock.patch.object(
                        mcp, "_ouvrir_http", side_effect=AssertionError("reseau MCP")
                    ),
                    mock.patch.object(
                        mcp._Session, "__enter__", side_effect=AssertionError("processus MCP")
                    ),
                    mock.patch(
                        "urllib.request.urlopen", side_effect=AssertionError("reseau urllib")
                    ),
                ):
                    dlg = fen.verifier_accueil()
                    dlg.show()
                    for _ in range(dlg.pages.count() - 1):
                        dlg.bouton_suivant.click()
                    dlg.terminer()
                    self.app.processEvents()
                self.assertEqual(str(fen.reglages.value("accueil_fait")).lower(), "true")
            finally:
                fen.close()

    def test_menu_revoir_accueil(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                menu = fen.menu()
                textes = [a.text() for a in menu.actions()]
                self.assertIn("Revoir l'accueil guidé…", textes)
            finally:
                fen.close()

    def test_installation_existante_ne_redemande_rien(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp, {"en_ligne": "demander"})
            try:
                self.assertTrue(fen.installation_existante())
                self.assertIsNone(fen.verifier_accueil())
                self.assertEqual(str(fen.reglages.value("accueil_fait")).lower(), "true")
            finally:
                fen.close()

    def test_etapes_deja_connues_ignorees(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / "MesNotes"
            notes.mkdir()
            cle = securite.proteger("nvapi-deja-connue-0123456789")
            fen, _ = _Isole.fenetre(
                self.sigma_mod,
                tmp,
                {"nim_api_key": cle, "filtre_pii": False, "dossier_notes": str(notes)},
            )
            try:
                attendu = ["Mode", "MCP"]
                self.assertEqual(fen.etapes_accueil_utiles(), attendu)
                dlg = fen.revoir_accueil()
                self.assertEqual(dlg.pages.count(), 4)
                dlg.close()
                from fenetre_dialogue import DialogueAccueil

                dlg = DialogueAccueil(fen, etapes=fen.etapes_accueil_utiles())
                self.assertEqual(dlg.pages.count(), len(attendu))
                self.assertFalse(hasattr(dlg, "champ_cle"))
                self.assertFalse(hasattr(dlg, "case_filtre"))
                self.assertFalse(hasattr(dlg, "champ_notes"))
                dlg.choix_demander.setChecked(True)
                dlg.terminer()
                self.assertEqual(fen.mode_en_ligne, "demander")
                self.assertEqual(str(fen.reglages.value("nim_api_key")), cle)
                self.assertEqual(str(fen.reglages.value("filtre_pii")).lower(), "false")
                self.assertEqual(str(fen.reglages.value("dossier_notes")), str(notes))
            finally:
                fen.close()

    def test_etape_modele_local(self):
        import modeles_locaux
        from fenetre_dialogue import DialogueAccueil

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            try:
                dlg = DialogueAccueil(fen, etapes=["Modèle"])
                self.assertEqual(dlg.pages.count(), 1)
                self.assertIn("Modèle", dlg.label_etape.text())
                self.assertTrue(hasattr(dlg, "btn_telecharger"))
                self.assertEqual(len(dlg._choix_modeles), len(modeles_locaux.MODELES))
                choisie = dlg.modele_selectionne()
                self.assertIsNotNone(choisie)
                if modeles_locaux.est_present(choisie):
                    self.assertFalse(dlg.btn_telecharger.isEnabled())
                    self.assertIn("déjà installé", dlg.label_modele.text())
                else:
                    self.assertTrue(dlg.btn_telecharger.isEnabled())
                    self.assertIn("pas encore téléchargé", dlg.label_modele.text())
                dlg.passer()
            finally:
                fen.close()

    def test_revoir_accueil_prefill_les_infos_existantes(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / "MesNotes"
            notes.mkdir()
            cle = securite.proteger("nvapi-deja-connue-0123456789")
            fen, _ = _Isole.fenetre(
                self.sigma_mod,
                tmp,
                {
                    "en_ligne": "demander",
                    "nim_api_key": cle,
                    "filtre_pii": False,
                    "dossier_notes": str(notes),
                },
            )
            try:
                dlg = fen.revoir_accueil()
                self.assertEqual(dlg.pages.count(), 4)
                self.assertTrue(dlg.choix_demander.isChecked())
                self.assertFalse(dlg.choix_local.isChecked())
                self.assertFalse(hasattr(dlg, "case_filtre"))
                self.assertEqual(dlg.champ_notes.text(), str(notes))
                self.assertIn("déjà enregistrée", dlg.champ_cle.placeholderText())
                dlg.passer()
                self.assertEqual(str(fen.reglages.value("en_ligne")), "demander")
                self.assertEqual(str(fen.reglages.value("nim_api_key")), cle)
                self.assertEqual(str(fen.reglages.value("filtre_pii")).lower(), "false")
                self.assertEqual(str(fen.reglages.value("dossier_notes")), str(notes))
            finally:
                fen.close()
