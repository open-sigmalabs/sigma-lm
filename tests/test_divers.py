"""Tests divers : langue, chemins, serveur local, modeles locaux et flux."""

from __future__ import annotations

from tests.commun import *  # noqa: F401,F403
from tests import test_routage  # noqa: E402
from tests.commun import _AvecFenetre, _Isole, _pomper, charger_sigma_module  # noqa: F401


class TestEtiquettesEtPrechargement(unittest.TestCase):
    def test_iban_etiquete_correctement(self):
        sensible, raison = filtre_sensible.detecter("FR76 3000 6000 0112 3456 7890 189")
        self.assertTrue(sensible)
        self.assertEqual(raison, "IBAN")
        self.assertEqual(filtre_sensible.detecter("06 12 34 56 78")[1], "numéro de téléphone")
        self.assertEqual(filtre_sensible.detecter("jean@example.com")[1], "adresse e-mail")

    def test_prechargement_memoire(self):
        self.assertTrue(memoire_obsidian.precharger())
        self.assertIsInstance(memoire_obsidian.chercher("facteur"), list)

    def test_recherche_web_et_confidentialite(self):
        # une donnee personnelle ne part jamais sur le web
        self.assertFalse(web.faut_chercher("mon IBAN FR76 3000 6000 0112 3456 7890 189")[0])
        # un fait stable ne declenche plus de recherche
        self.assertFalse(web.faut_chercher("quelle est la capitale de l'Italie ?")[0])
        # une question d'actualite, si
        self.assertTrue(web.faut_chercher("actualités de la Coupe du monde 2026")[0])
        self.assertFalse(web.faut_chercher("dérivée de x^2")[0])


class TestCorpus(unittest.TestCase):
    """Chaque phrase du corpus doit arriver au bon outil."""

    def test_aiguillage(self):
        ecarts = []
        lignes = Path(ROOT / "tests_corpus.tsv").read_text(encoding="utf-8").splitlines()
        cas = [l.split("\t", 1) for l in lignes if l and not l.startswith("#")]
        self.assertGreaterEqual(len(cas), 100)

        def calculer(q):
            return "ok", maths_numworks.repondre(q)

        with (
            patch.object(apps_controle, "resoudre_ouverture", return_value=(None, "")),
            patch.object(apps_controle.psutil, "process_iter", return_value=[]),
        ):
            for attendu, phrase in cas:
                obtenu = routage.aiguiller(
                    phrase, calculer, lambda d, v: (1.1, "2026-12-11"), simuler=True
                ).outil
                if obtenu != attendu:
                    ecarts.append(f"{phrase!r} : {attendu} attendu, {obtenu} obtenu")
        self.assertEqual(ecarts, [], "\n" + "\n".join(ecarts))


class TestAiguilleurCommandes(unittest.TestCase):
    def test_commandes_mots_entiers(self):
        for ok in (
            "/mode",
            "/MODE coding",
            "/lecons liste",
            "/lecon",
            "/fichiers",
            "/lire a.md",
            "/ecrire a.py",
            "/écrire a.py",
            "/skill liste",
            "/mcp",
        ):
            self.assertTrue(routage.est_commande(ok), ok)
        for non in ("/modele", "mode", "le /mode", "/moder x", "/lirez", "bonjour"):
            self.assertFalse(routage.est_commande(non), non)

    def test_normalisation(self):
        self.assertEqual(routage.normaliser("  L’ÉTÉ   d'ici "), "l'ete d'ici")
        self.assertEqual(routeur_gemini._sans_accents("Où  est   l’été"), "ou est l'ete")

    def test_regroupement_des_motifs(self):
        self.assertTrue(
            routeur_gemini.capacite_locale_insuffisante("Rédige une dissertation sur la liberté")[0]
        )
        self.assertFalse(
            routeur_gemini.capacite_locale_insuffisante("Quelle est la capitale du Japon ?")[0]
        )
        # mot entier : « codex » ne déclenche pas « code »
        self.assertFalse(routeur_gemini.capacite_locale_insuffisante("Parle-moi du codex")[0])

    def test_commande_canonique(self):
        self.assertEqual(routage.canonique("/Leçon toujours relire"), "/lecon toujours relire")
        self.assertEqual(routage.canonique("/ÉCRIRE a.py"), "/ecrire a.py")
        self.assertEqual(routage.canonique("/LECONS liste"), "/lecons liste")
        self.assertEqual(routage.canonique("/Leçons"), "/lecons")
        self.assertEqual(routage.canonique("Bonjour Été"), "Bonjour Été")
        self.assertEqual(routage.canonique("/modele x"), "/modele x")

    def test_corpus_couvre_les_modes(self):
        lignes = (ROOT / "tests_corpus.tsv").read_text(encoding="utf-8")
        for mot in ("/mode coding", "/lecons liste", "/fichiers", "/lire", "/ecrire"):
            self.assertIn(mot, lignes)
        self.assertIn("commande\t", lignes)


class TestCommandeAccentuee(_AvecFenetre, unittest.TestCase):
    def test_lecon_avec_cedille_atteint_la_commande(self):
        with tempfile.TemporaryDirectory() as tmp:
            fen = self.fenetre(tmp)
            recus = []
            fen.commande_lecon = lambda c: recus.append(c)
            fen.lancer("système", "/Leçon toujours relire", True)
            self.assertEqual(recus, ["/lecon toujours relire"])
            self.assertEqual(fen.appels, [])


class TestLangue(unittest.TestCase):
    """Choix de langue : textes francais par defaut, anglais si choisi."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        import langue

        self._avant = langue.langue()

    def tearDown(self):
        import langue

        langue.choisir(self._avant)

    def test_francais_par_defaut(self):
        import langue

        langue.choisir("fr")
        self.assertEqual(langue.t("Nouvelle discussion"), "Nouvelle discussion")
        self.assertEqual(langue.t("Étape 3 / 6 — Modèle"), "Étape 3 / 6 — Modèle")
        self.assertEqual(
            langue.t_message("### Mise à jour\n\nVérification en cours…"),
            "### Mise à jour\n\nVérification en cours…",
        )

    def test_anglais_textes_simples_et_dynamiques(self):
        import langue

        langue.choisir("en")
        self.assertEqual(langue.t("Nouvelle discussion"), "New chat")
        self.assertEqual(langue.t("Fermer"), "Close")
        self.assertEqual(langue.t("Étape 3 / 6 — Modèle"), "Step 3 / 6 — Model")
        self.assertIn("GB received", langue.t("Téléchargement en cours : 45 % (1.2 Go reçus)…"))
        self.assertEqual(langue.t("3 outil(s) disponible(s)."), "3 tool(s) available.")

    def test_messages_du_modele_non_traduits(self):
        import langue

        langue.choisir("en")
        texte = "La photosynthèse est le processus qui transforme la lumière."
        self.assertEqual(langue.t_message(texte), texte)

    def test_message_interface_dynamique_traduit(self):
        import langue

        langue.choisir("en")
        msg = (
            "### Mise à jour\n\nSigma 0.0.2 est à jour "
            "(dépôt surveillé : `open-sigmalabs/sigma-lm`)."
        )
        self.assertTrue(langue.t_message(msg).startswith("### Update\n\nSigma 0.0.2 is up to date"))

    def test_config_consignes_suivent_la_langue(self):
        import config
        import langue

        langue.choisir("fr")
        self.assertEqual(config.systeme(), config.SYSTEM)
        self.assertEqual(config.actions()[0][2], "Joindre")
        self.assertEqual(config.actions()[1][2], "Rechercher")
        self.assertEqual(config.actions()[2][2], "Créer")
        langue.choisir("en")
        self.assertEqual(config.systeme(), config.SYSTEM_EN)
        self.assertIn("English", config.systeme_en_ligne())
        self.assertEqual(config.actions()[0][2], "Attach")
        self.assertEqual(config.actions()[1][2], "Search")
        self.assertEqual(config.actions()[2][2], "Create")

    def test_choix_enregistre_dans_les_reglages(self):
        import langue
        from PySide6.QtCore import QSettings

        with tempfile.TemporaryDirectory() as tmp:
            reglages = QSettings(str(Path(tmp) / "t.ini"), QSettings.IniFormat)
            langue.choisir("en", reglages)
            self.assertEqual(reglages.value("langue"), "en")
            langue.choisir("fr")
            self.assertEqual(langue.charger(reglages), "en")

    def test_interface_traduite_puis_retour_au_francais(self):
        from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget
        import langue

        parent = QWidget()
        layout = QVBoxLayout(parent)
        label = QLabel("Nouvelle discussion")
        bouton = QPushButton("Fermer")
        layout.addWidget(label)
        layout.addWidget(bouton)
        langue.choisir("en")
        langue.traduire_interface(parent)
        self.assertEqual(label.text(), "New chat")
        self.assertEqual(bouton.text(), "Close")
        label.setText("Étape 3 / 6 — Modèle")
        langue.traduire_interface(parent)
        self.assertEqual(label.text(), "Step 3 / 6 — Model")
        langue.choisir("fr")
        langue.traduire_interface(parent)
        self.assertEqual(label.text(), "Étape 3 / 6 — Modèle")
        self.assertEqual(bouton.text(), "Fermer")

    def test_combos_et_onglets_traduits(self):
        from PySide6.QtWidgets import QComboBox, QTabWidget, QWidget
        import langue

        onglets = QTabWidget()
        onglets.addTab(QWidget(), "Confidentialité")
        onglets.addTab(QWidget(), "Système")
        combo = QComboBox()
        for libelle in ("Automatique", "Jamais", "Français", "English"):
            combo.addItem(libelle)
        langue.choisir("en")
        langue.traduire_interface(onglets)
        langue.traduire_interface(combo)
        self.assertEqual([onglets.tabText(i) for i in range(2)], ["Privacy", "System"])
        self.assertEqual(
            [combo.itemText(i) for i in range(4)], ["Automatic", "Never", "Français", "English"]
        )

    def test_anglais_par_defaut(self):
        import config
        import langue
        from PySide6.QtCore import QSettings

        with tempfile.TemporaryDirectory() as tmp:
            reglages = QSettings(str(Path(tmp) / "vide.ini"), QSettings.IniFormat)
            self.assertEqual(langue.charger(reglages), "en")
        self.assertEqual(langue.t("Nouvelle discussion"), "New chat")
        self.assertEqual(langue.t("Demande à Sigma"), "Ask Sigma")
        self.assertEqual(config.systeme(), config.SYSTEM_EN)
        self.assertIn("English", config.systeme_en_ligne())

    def test_relancer_ne_transmet_pas_les_variables_pyinstaller(self):
        import langue

        vus = {}

        class FauxProcessus:
            def setProgram(self, programme):
                vus["programme"] = programme

            def setArguments(self, arguments):
                vus["arguments"] = list(arguments)

            def setProcessEnvironment(self, env):
                vus["env"] = env

            def startDetached(self):
                vus["lance"] = True
                return True

        noms = ("_PYI_APPLICATION_HOME_DIR", "_PYI_PARENT_PROCESS_LEVEL")
        anciens = {n: os.environ.get(n) for n in noms}
        os.environ["_PYI_APPLICATION_HOME_DIR"] = r"C:\Temp\_MEI123"
        os.environ["_PYI_PARENT_PROCESS_LEVEL"] = "1"
        try:
            with (
                mock.patch("PySide6.QtCore.QProcess", FauxProcessus),
                mock.patch("PySide6.QtWidgets.QApplication") as app_cls,
                mock.patch("chemins.est_fige", return_value=True),
                mock.patch("sys.executable", r"C:\Sigma\Sigma.exe"),
                mock.patch.object(sys, "argv", [r"C:\Sigma\Sigma.exe"]),
            ):
                app_cls.instance.return_value = None
                langue.relancer()
        finally:
            for n, v in anciens.items():
                if v is None:
                    os.environ.pop(n, None)
                else:
                    os.environ[n] = v
        self.assertTrue(vus.get("lance"))
        self.assertEqual(vus["programme"], r"C:\Sigma\Sigma.exe")
        self.assertEqual(vus["arguments"], [])
        self.assertFalse(vus["env"].contains("_PYI_APPLICATION_HOME_DIR"))
        self.assertFalse(vus["env"].contains("_PYI_PARENT_PROCESS_LEVEL"))


class TestChemins(unittest.TestCase):
    """Dossiers de Sigma : mode source et mode executable PyInstaller."""

    def test_dossiers_par_defaut(self):
        import chemins

        self.assertFalse(chemins.est_fige())
        self.assertEqual(chemins.DOSSIER_APP, ROOT)
        self.assertEqual(chemins.DOSSIER_RESSOURCES, ROOT)

    def test_dossiers_en_mode_fige(self):
        import chemins

        with (
            mock.patch.object(chemins.sys, "frozen", True, create=True),
            mock.patch.object(chemins.sys, "_MEIPASS", r"C:\temp\sigma", create=True),
            mock.patch.object(chemins.sys, "executable", r"C:\Sigma\Sigma.exe"),
        ):
            self.assertTrue(chemins.est_fige())
            self.assertEqual(chemins.dossier_ressources(), Path(r"C:\temp\sigma"))
            self.assertEqual(chemins.dossier_application(), Path(r"C:\Sigma"))


class TestServeurLocal(unittest.TestCase):
    """Modele local llama.cpp : detection des fichiers, serveur pret, demarrage."""

    def setUp(self):
        self._force = os.environ.pop("SIGMA_MODELE_GGUF", None)

    def tearDown(self):
        os.environ.pop("SIGMA_MODELE_GGUF", None)
        if self._force is not None:
            os.environ["SIGMA_MODELE_GGUF"] = self._force

    def test_modele_gguf_choisit_gemma(self):
        import serveur_local

        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp)
            (dossier / "autre.gguf").write_bytes(b"x")
            self.assertEqual(serveur_local.modele_gguf(dossier).name, "autre.gguf")
            (dossier / "gemma-3-1b-it-Q4_K_M.gguf").write_bytes(b"x")
            self.assertEqual(serveur_local.modele_gguf(dossier).name, "gemma-3-1b-it-Q4_K_M.gguf")
            self.assertIsNone(serveur_local.modele_gguf(dossier / "absent"))

    def test_modele_gguf_suit_le_fichier_choisi(self):
        import serveur_local

        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp)
            (dossier / "gemma-3-1b-it-Q4_K_M.gguf").write_bytes(b"x")
            (dossier / "Qwen3-4B-Q4_K_M.gguf").write_bytes(b"x")
            self.assertEqual(serveur_local.modele_gguf(dossier).name, "gemma-3-1b-it-Q4_K_M.gguf")
            (dossier / "choisi.txt").write_text("Qwen3-4B-Q4_K_M.gguf\n", encoding="utf-8")
            self.assertEqual(serveur_local.modele_gguf(dossier).name, "Qwen3-4B-Q4_K_M.gguf")
            (dossier / "choisi.txt").write_text("absent.gguf\n", encoding="utf-8")
            self.assertEqual(serveur_local.modele_gguf(dossier).name, "gemma-3-1b-it-Q4_K_M.gguf")

    def test_modele_gguf_force_par_environnement(self):
        import serveur_local

        with tempfile.TemporaryDirectory() as tmp:
            force = Path(tmp) / "mon.gguf"
            force.write_bytes(b"x")
            os.environ["SIGMA_MODELE_GGUF"] = str(force)
            self.assertEqual(serveur_local.modele_gguf(Path(tmp) / "vide"), force)

    def test_installe_exige_exe_et_modele(self):
        import serveur_local

        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp)
            llama, modeles = dossier / "llama", dossier / "modeles"
            modeles.mkdir()
            (modeles / "gemma-3-1b-it-Q4_K_M.gguf").write_bytes(b"x")
            self.assertFalse(serveur_local.installe(llama, modeles))
            llama.mkdir()
            (llama / "llama-server.exe").write_bytes(b"x")
            self.assertTrue(serveur_local.installe(llama, modeles))
            self.assertFalse(serveur_local.installe(llama, dossier / "absent"))

    def test_pret_sans_serveur(self):
        import serveur_local

        with mock.patch("urllib.request.urlopen", side_effect=OSError("refused")):
            self.assertFalse(serveur_local.pret(delai=0.1))

    def test_pret_avec_serveur(self):
        import serveur_local

        reponse = mock.MagicMock()
        reponse.__enter__.return_value = reponse
        reponse.read.return_value = json.dumps({"data": [{"id": "gemma-3-1b-it"}]}).encode()
        with mock.patch("urllib.request.urlopen", return_value=reponse):
            self.assertTrue(serveur_local.pret(delai=0.1))

    def test_demarrer_sans_installation(self):
        import serveur_local

        with (
            mock.patch.object(serveur_local, "chemin_exe", return_value=Path("absent.exe")),
            mock.patch.object(serveur_local, "modele_gguf", return_value=None),
            mock.patch.object(serveur_local, "pret", return_value=False),
        ):
            self.assertFalse(serveur_local.demarrer(delai=0.1))

    def test_supporte_expert_streaming(self):
        import serveur_local

        exe = Path("llama-server.exe")
        resultat = mock.MagicMock(stdout=b"--expert-streaming  skip prefetching")
        with (
            mock.patch.object(serveur_local.Path, "is_file", return_value=True),
            mock.patch("subprocess.run", return_value=resultat) as run,
        ):
            self.assertTrue(serveur_local.supporte_expert_streaming(exe))
            self.assertEqual(run.call_args.kwargs.get("stdout"), subprocess.PIPE)
        resultat.stdout = b"--help ancien sans streaming"
        with (
            mock.patch.object(serveur_local.Path, "is_file", return_value=True),
            mock.patch("subprocess.run", return_value=resultat),
        ):
            self.assertFalse(serveur_local.supporte_expert_streaming(exe))
        with mock.patch.object(serveur_local.Path, "is_file", return_value=False):
            self.assertFalse(serveur_local.supporte_expert_streaming(exe))

    def test_arguments_demarrage_ajoute_expert_streaming(self):
        import serveur_local

        exe = Path("llama-server.exe")
        modele = Path("Ling-3.0-tiny-Q4_K_M.gguf")
        with mock.patch.object(serveur_local, "supporte_expert_streaming", return_value=False):
            args = serveur_local.arguments_demarrage(exe, modele)
            self.assertNotIn("--expert-streaming", args)
        with mock.patch.object(serveur_local, "supporte_expert_streaming", return_value=True):
            args = serveur_local.arguments_demarrage(exe, modele)
            self.assertIn("--expert-streaming", args)
            self.assertIn("--expert-prefetch", args)
            self.assertEqual(args[args.index("--alias") + 1], "Ling-3.0-tiny-Q4_K_M")


class TestModelesLocaux(unittest.TestCase):
    """Catalogue GGUF et telechargement verifie (etape Modele de l'accueil)."""

    def test_catalogue_quatre_modeles(self):
        import modeles_locaux

        self.assertEqual(
            [m.cle for m in modeles_locaux.MODELES],
            ["gemma-3-1b-it", "qwen3-1.7b", "gemma-3-4b-it", "qwen3-4b", "ling-3.0-tiny"],
        )
        self.assertIn("recommandé", modeles_locaux.MODELES[0].note)
        self.assertEqual(modeles_locaux.par_cle("qwen3-1.7b").fichier, "Qwen3-1.7B-Q4_K_M.gguf")
        self.assertEqual(
            modeles_locaux.par_cle("ling-3.0-tiny").fichier, "Ling-3.0-tiny-Q4_K_M.gguf"
        )
        self.assertIsNone(modeles_locaux.par_cle("zzz"))

    def test_telecharger_verifie_et_note_le_choix(self):
        import hashlib
        import modeles_locaux

        contenu = b"GGUF-factice" * 1000
        modele = modeles_locaux.Modele(
            "essai",
            "Essai",
            "essai.gguf",
            "1 Ko",
            "https://exemple.invalid/essai.gguf",
            hashlib.sha256(contenu).hexdigest(),
        )
        reponse = mock.MagicMock()
        reponse.__enter__.return_value = reponse
        reponse.headers = {"Content-Length": str(len(contenu))}
        reponse.read.side_effect = [contenu[:5000], contenu[5000:], b""]
        vus = []
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch("urllib.request.urlopen", return_value=reponse),
        ):
            chemin = modeles_locaux.telecharger(
                modele, tmp, progres=lambda recu, total: vus.append((recu, total))
            )
            self.assertEqual(chemin.read_bytes(), contenu)
            self.assertEqual(modeles_locaux.lire_choix(tmp), "essai.gguf")
            self.assertEqual(vus[-1], (len(contenu), len(contenu)))
            self.assertFalse((Path(tmp) / "essai.gguf.part").exists())
            with mock.patch("urllib.request.urlopen", side_effect=AssertionError("reseau")):
                self.assertEqual(modeles_locaux.telecharger(modele, tmp), chemin)

    def test_telecharger_refuse_un_sha_invalide(self):
        import modeles_locaux

        contenu = b"mauvais contenu"
        modele = modeles_locaux.Modele(
            "essai", "Essai", "essai.gguf", "1 Ko", "https://exemple.invalid/essai.gguf", "0" * 64
        )
        reponse = mock.MagicMock()
        reponse.__enter__.return_value = reponse
        reponse.headers = {"Content-Length": str(len(contenu))}
        reponse.read.side_effect = [contenu, b""]
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch("urllib.request.urlopen", return_value=reponse),
        ):
            with self.assertRaises(ValueError):
                modeles_locaux.telecharger(modele, tmp)
            self.assertFalse((Path(tmp) / "essai.gguf").exists())
            self.assertFalse((Path(tmp) / "essai.gguf.part").exists())
            self.assertEqual(modeles_locaux.lire_choix(tmp), "")


class TestFluxPseudonymise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def lancer(self, tmp, faux, phrase=None, local=None):
        """Lance une vraie demande avec un faux NVIDIA ; rend (fenetre, tables vues)."""
        vrai, vrai_local = routeur_nim.demander_nim, self.sigma_mod.demander
        routeur_nim.demander_nim = faux
        if local:
            self.sigma_mod.demander = local
        fen, _ = _Isole.fenetre(self.sigma_mod, tmp, {"en_ligne": "auto"})
        fen.avis_en_ligne = True
        fen.afficher_apres = None
        tables = []
        origine = fen._demarrer_execution

        def espion(msgs, c, h, utiliser_cloud=False):
            tables.append(fen._table_pseudo)
            return origine(msgs, c, h, utiliser_cloud=utiliser_cloud)

        fen._demarrer_execution = espion
        self.addCleanup(setattr, routeur_nim, "demander_nim", vrai)
        self.addCleanup(setattr, self.sigma_mod, "demander", vrai_local)
        fen.lancer(self.sigma_mod.SYSTEM, phrase or test_routage.TestRoutageTroisVoies.PHRASE, True)
        return fen, tables

    def test_reponse_en_flux_reinjectee_et_table_videe(self):
        recus = []

        def faux(messages, stop, cle, modele=None, temperature=None, categorie=None):
            recus.append((messages, categorie))
            for morceau in ("Contrat pour [PERS", "ONNE_1] : salaire [MONT", "ANT_1]. " + "z" * 70):
                yield morceau

        with tempfile.TemporaryDirectory() as tmp:
            fen, tables = self.lancer(tmp, faux)
            _pomper(self.app, fen)
            self.assertEqual(recus[0][1], "profond")
            envoye = " ".join(m["content"] for m in recus[0][0])
            self.assertNotIn("Jean Dupont", envoye)
            self.assertNotIn("3000", envoye)
            self.assertIn("[PERSONNE_1]", envoye)
            self.assertIn("Contrat pour Jean Dupont : salaire 3000 euros", fen.recu)
            self.assertNotRegex(fen.recu, r"\[(PERSONNE|MONTANT|SECRET|CHEMIN)_\d+\]")
            self.assertTrue(tables[0].purgee)
            self.assertIsNone(fen._table_pseudo)
            # rien de la table sur disque : ni jeton, ni correspondance
            for chemin in Path(tmp).rglob("*"):
                if chemin.is_file():
                    contenu = chemin.read_text(encoding="utf-8", errors="ignore")
                    self.assertNotRegex(contenu, r"\[(PERSONNE|MONTANT)_\d+\]", chemin.name)
                    self.assertNotIn("Jean Dupont", contenu, chemin.name)
            fen.close()

    def test_table_videe_apres_erreur_et_repli_429(self):
        def faux(messages, stop, cle, modele=None, temperature=None, categorie=None):
            raise RuntimeError("Erreur NVIDIA HTTP 429 : trop de requetes")
            yield ""

        vus = []

        def local(messages, stop, modele, temperature=0.4):
            vus.append(messages)
            yield "Réponse locale. " + "z" * 70

        with tempfile.TemporaryDirectory() as tmp:
            fen, tables = self.lancer(tmp, faux, local=local)
            _pomper(self.app, fen)
            self.assertTrue(tables[0].purgee)
            self.assertIn("reprise en local", fen._note_routage)
            self.assertIn("Réponse locale", fen.recu)
            self.assertIsNone(fen._table_pseudo)
            fen.close()

    def test_table_videe_apres_annulation(self):
        def faux(messages, stop, cle, modele=None, temperature=None, categorie=None):
            yield "début "
            while not stop.is_set():
                time.sleep(0.01)

        with tempfile.TemporaryDirectory() as tmp:
            fen, tables = self.lancer(tmp, faux)
            self.assertGreater(len(tables[0]), 0)
            fen.arreter()
            self.assertTrue(tables[0].purgee)
            self.assertEqual(len(tables[0]), 0)
            self.assertIsNone(fen._table_pseudo)
            fen.close()

    def test_modele_inconnu_repli_sur_le_generaliste(self):
        categories = []

        def faux(messages, stop, cle, modele=None, temperature=None, categorie=None):
            categories.append(categorie)
            if categorie == "profond":
                raise RuntimeError("Erreur NVIDIA HTTP 404 : model not found")
            yield "Réponse du secours. " + "z" * 70

        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = self.lancer(tmp, faux)
            _pomper(self.app, fen)
            self.assertEqual(categories, ["profond", "generaliste"])
            self.assertIn("secours", fen.recu)
            fen.close()
