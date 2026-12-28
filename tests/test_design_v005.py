"""Tests de la version 0.0.5 : finitions du design et maquettes."""

from __future__ import annotations

from tests.v005_commun import *  # noqa: F401,F403
from tests.v005_commun import _ICI, _sous_processus  # noqa: F401


class TestFinitionsDesign(unittest.TestCase):
    """Cases a cocher, ordre de tabulation, Segoe UI partout, titres de pages."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from tests.commun import charger_sigma_module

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
        from tests.commun import _Isole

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
        from tests.commun import _Isole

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
        from tests.commun import _Isole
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


class TestDesignMaquettes(unittest.TestCase):
    """Panneau de menu en cartes, jauge du quota, interrupteurs, titres de pages."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from tests.commun import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def tearDown(self):
        langue.choisir("fr")

    def _fen(self, tmp, valeurs=None):
        from tests.commun import _Isole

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
                "Réglages…",
                "Quitter",
                "Quota",
                "Sigma Nano 3",
                "Recherche web",
            ],
            "en": [
                "New chat",
                "Export",
                "Help?",
                "Guided welcome",
                "Attach an image or document",
                "Create an image",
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
                    self.assertFalse(p.interrupteurs)  # la mise a jour n'est plus reglable
                    for retire in ("Capture", "Montrer la barre", "Show the bar"):
                        self.assertNotIn(retire, textes, (code, retire))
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
        from tests.commun import charger_sigma_module

        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def setUp(self):
        langue.choisir("fr")

    def tearDown(self):
        langue.choisir("fr")

    def _fen(self, tmp):
        from tests.commun import _Isole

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
