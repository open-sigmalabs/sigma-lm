"""Tests des outils : cartes, applications, rendu, web, maths graphiques et MCP."""

from __future__ import annotations

from tests.commun import *  # noqa: F401,F403
from tests.commun import _Isole, _pomper, charger_sigma_module  # noqa: F401


class TestGoogleMaps(unittest.TestCase):
    def test_lieu_et_itineraire(self):
        lieu = cartes.analyser_demande("carte de Tour Eiffel Paris")
        self.assertIsNotNone(lieu)
        self.assertEqual(lieu["type"], "lieu")
        self.assertIn("https://www.google.com/maps/search/", lieu["url"])

        itin = cartes.analyser_demande("itinéraire de Paris à Lyon en train")
        self.assertIsNotNone(itin)
        self.assertEqual(itin["type"], "itineraire")
        self.assertEqual(itin["mode"], "transit")
        self.assertIn("origin=Paris", itin["url"])
        self.assertIn("destination=Lyon", itin["url"])

        md = cartes.repondre("montre-moi la carte de Marseille")
        self.assertIsNotNone(md)
        self.assertIn("```sigma-map", md)
        blocs = markdown_vue.decouper(md)
        self.assertTrue(any(b[0] == "map" for b in blocs))

    def test_demandes_polies_de_carte(self):
        for q in (
            "Peux-tu me montrer une carte de Paris ?",
            "Génère une carte image de Paris",
            "Peux-tu générer ou afficher une carte de Paris ?",
            "Je voudrais voir la carte de Paris",
            "Donne-moi un plan de Paris",
            "Tu peux afficher une carte de Paris s'il te plaît",
        ):
            spec = cartes.analyser_demande(q)
            self.assertIsNotNone(spec, q)
            self.assertEqual(spec["type"], "lieu", q)
            self.assertEqual(spec["lieu"], "Paris", q)
        for q in (
            "Traduis la carte de visite",
            "Fais-moi un plan de dissertation",
            "Explique-moi la carte de visite",
        ):
            self.assertIsNone(cartes.analyser_demande(q), q)


class TestAppsControle(unittest.TestCase):
    def test_analyse_et_securite(self):
        self.assertEqual(
            apps_controle.analyser_demande("ouvre la calculatrice"),
            apps_controle.IntentionApp("ouvrir", "calculatrice"),
        )
        self.assertEqual(
            apps_controle.analyser_demande("ferme bloc-notes"),
            apps_controle.IntentionApp("fermer", "bloc-notes"),
        )
        self.assertIsNone(apps_controle.analyser_demande("ouvre google maps pour Paris"))
        self.assertIsNone(apps_controle.analyser_demande("ouvre une nouvelle discussion"))

        with mock.patch.object(
            apps_controle, "resoudre_ouverture", return_value=("calc.exe", "test")
        ):
            ok, msg = apps_controle.ouvrir_application("calculatrice", dry_run=True)
        self.assertTrue(ok)
        self.assertIn("Simulation", msg)

        # Securite : ne ferme jamais Sigma ni les processus systeme critiques
        prot_self, _ = apps_controle.est_processus_protege(
            os.getpid(), "python.exe", ["python.exe", "sigma.pyw"]
        )
        self.assertTrue(prot_self)
        prot_exp, _ = apps_controle.est_processus_protege(999999, "explorer.exe", [])
        self.assertTrue(prot_exp)

        ok_sigma, msg_sigma = apps_controle.fermer_application("Sigma", dry_run=True)
        self.assertFalse(ok_sigma)
        self.assertIn("Sécurité", msg_sigma)

        ok_sys, msg_sys = apps_controle.fermer_application("explorer", dry_run=True)
        self.assertFalse(ok_sys)
        self.assertIn("Sécurité", msg_sys)

    def test_confirmation_fermeture_multiprocessus_et_hors_catalogue(self):
        # 5 processus Chrome -> demande confirmation avant de fermer
        faux_procs = []
        for idx in range(5):
            p = mock.MagicMock()
            p.info = {"pid": 5000 + idx, "name": "chrome.exe", "cmdline": ["chrome.exe"]}
            faux_procs.append(p)
        with mock.patch.object(apps_controle.psutil, "process_iter", return_value=faux_procs):
            res = apps_controle.fermer_application_detail("chrome", dry_run=True, force=False)
            self.assertTrue(res.requiert_confirmation)
            self.assertEqual(res.nb_processus, 5)
            self.assertFalse(res.hors_catalogue)

            res_force = apps_controle.fermer_application_detail("chrome", dry_run=True, force=True)
            self.assertFalse(res_force.requiert_confirmation)
            self.assertTrue(res_force.ok)

        # 1 processus hors catalogue -> demande confirmation
        p_ext = mock.MagicMock()
        p_ext.info = {"pid": 7001, "name": "monoutil.exe", "cmdline": ["monoutil.exe"]}
        with mock.patch.object(apps_controle.psutil, "process_iter", return_value=[p_ext]):
            res_ext = apps_controle.fermer_application_detail("monoutil", dry_run=True, force=False)
            self.assertTrue(res_ext.requiert_confirmation)
            self.assertTrue(res_ext.hors_catalogue)


class TestRendu(unittest.TestCase):
    def test_formules_en_blocs(self):
        md = maths_numworks.repondre("résous x^2 - 5x + 6 = 0")
        self.assertIn("formule", [m[0] for m in markdown_vue.decouper(md)])
        mat = markdown_vue.decouper(maths_numworks.repondre("matrice [[1, 2], [3, 4]]"))
        self.assertNotIn("table", [m[0] for m in mat])

    def test_composition(self):
        app = QApplication.instance() or QApplication([])
        bloc = formules.BlocFormule(markdown_vue._LATEX_SYMBOLES, "#000000")
        bloc.maj(
            (
                "formule",
                r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a} = \begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}",
            )
        )
        self.assertGreater(bloc.hauteur(560), 30)
        self.assertGreater(len(bloc.lignes), 0)
        self.assertGreater(bloc.hauteur(150), bloc.TAILLE)
        for casse in (r"\frac{", "{{{{", r"\begin{pmatrix} 1", "^", "{" * 500):
            bloc.maj(("formule", casse))
            bloc.hauteur(300)

    def test_carte_sans_reseau(self):
        import carte_statique

        app = QApplication.instance() or QApplication([])
        with mock.patch(
            "carte_statique.charger_image",
            side_effect=carte_statique.ErreurCarte(
                "Fond de carte injoignable : vérifiez la connexion."
            ),
        ):
            carte = markdown_vue.BlocCarte()
            carte.resize(540, 300)
            carte.maj(markdown_vue.decouper(cartes.repondre("itinéraire de Nantes à Paris"))[-1])
            for _ in range(100):
                app.processEvents()
                if not carte.en_chargement:
                    break
                time.sleep(0.01)
            self.assertTrue(carte.erreur)
            self.assertIn("injoignable", carte.erreur)
            self.assertTrue(carte.image.isNull())
            self.assertFalse(carte.grab().isNull())
            # detruit ici, pas pendant une autre boucle d'evenements (voir l'autre test de carte)
            carte.hide()
            carte.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()


class TestCorrectifs(unittest.TestCase):
    def test_arithmetique_sans_faux_positifs(self):
        for q in (
            "Qui était Premier ministre en 2020 ?",
            "le premier homme sur la lune en 1969",
            "le facteur passe à 15 heures",
            "c'est quoi le facteur 50 d'une crème solaire",
        ):
            self.assertIsNone(maths_numworks._calculer_arithmetique(q), q)
        rep = maths_numworks._calculer_arithmetique
        self.assertIn("**6**", rep("PGCD de 12, 18 et 24"))
        self.assertIn("**60**", rep("ppcm de 4, 6 et 10"))
        self.assertIn(
            "2, 3, 5, 7, 11, 13, 17, 19, 23, 29", rep("donne les 10 premiers nombres premiers")
        )
        self.assertIn("est un nombre premier", rep("17 est-il un nombre premier ?"))

    def test_formules_generees_bien_formees(self):
        for q in (
            "étude de f(x) = (x^2-4)/(x-1)",
            "dérivée de 1/(x+1)^2",
            "dérivée de ln(x^2+1)",
            "intégrale de 1/(x+1) de 0 à 1",
            "limite de (x^2-1)/(x-1) quand x tend vers 1",
        ):
            for formule in re.findall(r"\$\$(.+?)\$\$", maths_numworks.repondre(q) or "", re.S):
                niveau = 0
                for car in formule:
                    niveau += {"{": 1, "}": -1}.get(car, 0)
                    self.assertGreaterEqual(niveau, 0, formule)
                self.assertEqual(niveau, 0, formule)

    def test_historique_personnel_reste_local(self):
        messages = [
            {"role": "system", "content": "consigne"},
            {"role": "user", "content": "j'habite 12 rue des Lilas, où aller courir ?"},
            {"role": "assistant", "content": "Près de chez toi, au parc."},
            {"role": "user", "content": "c'est quoi une dérivée ?"},
            {"role": "assistant", "content": "Une pente."},
            {"role": "user", "content": "démontre le théorème"},
        ]
        envoye = [m["content"] for m in filtre_sensible.epurer(messages)]
        self.assertEqual(
            envoye, ["consigne", "c'est quoi une dérivée ?", "Une pente.", "démontre le théorème"]
        )

    def test_demarrage_dechiffre_la_cle(self):
        import fenetre_dialogue

        source = Path(demarrage.__file__).read_text(encoding="utf-8")
        self.assertIn('securite.reveler(str(self.reglages.value("nim_api_key"', source)
        dialogue = Path(fenetre_dialogue.__file__).read_text(encoding="utf-8")
        self.assertIn('setValue("nim_api_key", securite.proteger(', dialogue)


class TestRacinesNiemes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_ecriture_texte(self):
        import racines

        self.assertEqual(racines.racine_texte("", "x"), "√x")
        self.assertEqual(racines.racine_texte("2", "25"), "√25")
        self.assertEqual(racines.racine_texte("3", "27"), "³√27")
        self.assertEqual(racines.racine_texte("4", "2"), "⁴√2")
        self.assertEqual(racines.racine_texte("12", "x+1"), "¹²√(x+1)")
        self.assertEqual(racines.racine_texte("n", "a"), "ⁿ√a")
        self.assertEqual(racines.racine_texte("m", "a"), "(m)√a")
        self.assertEqual(racines.vers_texte("2^(1/4)"), "⁴√2")
        self.assertEqual(racines.vers_texte("3*2^(1/4)"), "3*⁴√2")
        self.assertEqual(racines.vers_texte("x^(1/2)"), "√x")
        self.assertEqual(racines.vers_texte("2^(3/4)"), "2^(3/4)")
        self.assertEqual(racines.vers_texte("2^(1/1)"), "2^(1/1)")

    def test_rendu_en_ligne(self):
        for tex, attendu in (
            (r"$x = \sqrt{x}$", "x = √x"),
            (r"$x = \sqrt[3]{27}$", "x = ³√27"),
            (r"$x = \sqrt[4]{2}$", "x = ⁴√2"),
            (r"$x = - \sqrt[5]{3}$", "x = - ⁵√3"),
            (r"$\sqrt[12]{x+1}$", "¹²√(x+1)"),
            (r"$\sqrt[n]{a}$", "ⁿ√a"),
        ):
            self.assertEqual(markdown_vue.formater_latex(tex), attendu, tex)

    def test_solveur_n_ieme(self):
        for q, tex in (
            ("résous x^4 - 2 = 0", r"\sqrt[4]{2}"),
            ("résous x^3 - 2 = 0", r"\sqrt[3]{2}"),
            ("résous x^6 - 5 = 0", r"\sqrt[6]{5}"),
            ("racine cubik de 27", r"\sqrt[3]{27}"),
            ("racine quatrième de 16", r"\sqrt[4]{16}"),
        ):
            rep = maths_numworks.repondre(q)
            self.assertIsNotNone(rep, q)
            self.assertIn(tex, rep, q)
        self.assertNotIn("2^(1/4)", maths_numworks.repondre("résous x^4 - 2 = 0"))

    def test_geometrie_racine(self):
        lignes = formules.composer(r"\sqrt[4]{2}", 26, markdown_vue._LATEX_SYMBOLES)
        avec = next(b for b in lignes if isinstance(b, formules.Racine))
        sans = next(
            b
            for b in formules.composer(r"\sqrt{2}", 26, markdown_vue._LATEX_SYMBOLES)
            if isinstance(b, formules.Racine)
        )
        self.assertGreater(avec.crochet, sans.crochet)
        for cas in (
            r"\sqrt[3]{2}",
            r"\sqrt[12]{x+1}",
            r"\sqrt[n]{a^2+b}",
            r"\sqrt[3]{\frac{1}{2}}",
        ):
            self.assertTrue(formules.composer(cas, 26, markdown_vue._LATEX_SYMBOLES), cas)


_SCRIPT_MCP = r"""
import json, sys

def rep(i, result):
    print(json.dumps({"jsonrpc": "2.0", "id": i, "result": result}), flush=True)

for ligne in sys.stdin:
    ligne = ligne.strip()
    if not ligne:
        continue
    try:
        msg = json.loads(ligne)
    except ValueError:
        continue
    methode = msg.get("method")
    if methode == "initialize":
        rep(msg["id"], {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "faux", "version": "1"}})
    elif methode == "tools/list":
        rep(msg["id"], {"tools": [{"name": "echo", "description": "renvoie le texte"},
                                   {"name": "cache", "description": "non autorise"}]})
    elif methode == "tools/call":
        nom = msg.get("params", {}).get("name")
        args = msg.get("params", {}).get("arguments", {})
        if nom == "echo":
            rep(msg["id"], {"content": [{"type": "text", "text": "echo:" + str(args.get("texte", ""))}],
                              "isError": False})
        else:
            rep(msg["id"], {"content": [{"type": "text", "text": "inconnu"}], "isError": True})
"""


class TestMcpLocal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.script = d / "serveur.py"
        self.script.write_text(_SCRIPT_MCP, encoding="utf-8")
        self.journal = d / "journal.jsonl"
        self.serveurs = {
            "faux": {
                "commande": sys.executable,
                "arguments": [str(self.script)],
                "env": {},
                "outils": ["echo"],
            }
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_config_invalide_ignoree(self):
        d = Path(self.tmp.name)
        chemin = d / "mcp.json"
        chemin.write_text(
            json.dumps(
                {
                    "serveurs": {
                        "a": {"commande": 5},
                        "b": {"commande": "x", "arguments": "non"},
                        "c": {"commande": "python", "outils": "echo"},
                        "ok": {"commande": "python", "arguments": ["s.py"], "actif": True},
                    }
                }
            ),
            encoding="utf-8",
        )
        config = mcp.lire_config(chemin)
        self.assertEqual(list(config), ["ok"])
        self.assertEqual(config["ok"]["arguments"], ["s.py"])
        chemin.write_text("pas du json", encoding="utf-8")
        self.assertEqual(mcp.lire_config(chemin), {})

    def test_liste_outils_filtre_par_allowlist(self):
        outils = mcp.lister_outils("faux", self.serveurs, delai=5)
        self.assertEqual([o["nom"] for o in outils], ["echo"])
        self.assertEqual(outils[0]["description"], "renvoie le texte")

    def test_appel_exige_accord_et_journalise(self):
        with self.assertRaises(mcp.ErreurMcp):
            mcp.appeler_outil(
                "faux",
                "echo",
                {"texte": "salut"},
                self.serveurs,
                consentement=False,
                chemin_journal=self.journal,
            )
        self.assertFalse(self.journal.exists())
        with self.assertRaises(mcp.ErreurMcp):
            mcp.appeler_outil(
                "faux", "cache", {}, self.serveurs, consentement=True, chemin_journal=self.journal
            )
        self.assertFalse(self.journal.exists())
        res = mcp.appeler_outil(
            "faux",
            "echo",
            {"texte": "salut"},
            self.serveurs,
            consentement=True,
            chemin_journal=self.journal,
            delai=5,
        )
        self.assertIn("echo:salut", mcp.texte_resultat(res))
        lignes = self.journal.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lignes), 1)
        entree = json.loads(lignes[0])
        self.assertEqual(
            (entree["serveur"], entree["outil"], entree["accord"], entree["ok"]),
            ("faux", "echo", True, True),
        )

    def test_serveur_inconnu_et_arguments_invalides(self):
        with self.assertRaises(mcp.ErreurMcp):
            mcp.lister_outils("absent", self.serveurs)
        with self.assertRaises(mcp.ErreurMcp):
            mcp.appeler_outil(
                "faux",
                "echo",
                ["pas", "objet"],
                self.serveurs,
                consentement=True,
                chemin_journal=self.journal,
            )

    def test_commande_mcp_dans_la_barre(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "serveur.py"
            script.write_text(_SCRIPT_MCP, encoding="utf-8")
            config = Path(tmp) / "mcp.json"
            config.write_text(
                json.dumps(
                    {
                        "serveurs": {
                            "faux": {
                                "commande": "python",
                                "arguments": [str(script)],
                                "outils": ["echo"],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            journal = Path(tmp) / "journal.jsonl"
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            vrais = (mcp.CONFIG, mcp.CHEMIN_JOURNAL)
            mcp.CONFIG, mcp.CHEMIN_JOURNAL = config, journal
            try:
                fen.lancer("SYS", '/mcp faux echo {"texte": "salut"}', True)
                self.assertEqual(fen.demande_en_attente["type"], "mcp")
                self.assertTrue(fen.b_voir.isHidden())
                self.assertEqual(
                    (fen.b_confirmer.text(), fen.b_annuler.text()), ("Appeler l'outil", "Annuler")
                )
                fen.refuser_confirmation()
                self.assertEqual(fen.statut, "Annulé")
                self.assertFalse(journal.exists())
                fen.lancer("SYS", '/mcp faux echo {"texte": "salut"}', True)
                fen.accepter_confirmation()
                t = time.time()
                while fen.statut != "MCP terminé" and time.time() - t < 8:
                    self.app.processEvents()
                    time.sleep(0.02)
                self.assertEqual(fen.statut, "MCP terminé")
                self.assertIn("echo:salut", fen.recu)
                self.assertEqual(len(journal.read_text(encoding="utf-8").splitlines()), 1)
            finally:
                mcp.CONFIG, mcp.CHEMIN_JOURNAL = vrais
                fen.close()


class _ReponseHttpFausse:
    def __init__(self, corps=b"", entetes=None):
        self.corps = corps
        self.headers = entetes or {}

    def read(self, n=-1):
        if n is None or n < 0:
            return self.corps
        return self.corps[:n]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _ServeurHttpFaux:
    """Serveur MCP distant simule : repond en JSON ou en SSE, sans reseau."""

    def __init__(self, mode="json"):
        self.mode = mode
        self.appels = []

    def ouvrir(self, req, timeout, hotes):
        charge = json.loads(req.data.decode("utf-8"))
        self.appels.append(
            {
                "url": req.full_url,
                "entetes": {k.lower(): v for k, v in req.header_items()},
                "charge": charge,
                "timeout": timeout,
            }
        )
        entetes = {"Mcp-Session-Id": "session-1"}
        if "id" not in charge:
            return _ReponseHttpFausse(b"", entetes)
        ident, methode = charge["id"], charge.get("method")
        if methode == "initialize":
            resultat = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "faux", "version": "1"},
            }
        elif methode == "tools/list":
            resultat = {
                "tools": [
                    {"name": "echo", "description": "renvoie le texte"},
                    {"name": "cache", "description": "non autorise"},
                ]
            }
        elif methode == "tools/call":
            nom = charge.get("params", {}).get("name")
            args = charge.get("params", {}).get("arguments", {})
            if nom == "echo":
                resultat = {
                    "content": [{"type": "text", "text": "echo:" + str(args.get("texte", ""))}],
                    "isError": False,
                }
            else:
                return _ReponseHttpFausse(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": ident,
                            "error": {"code": -32601, "message": "outil inconnu"},
                        }
                    ).encode("utf-8"),
                    entetes,
                )
        else:
            resultat = {}
        if self.mode == "sse":
            corps = (
                "event: message\ndata: "
                + json.dumps({"jsonrpc": "2.0", "id": ident, "result": resultat})
                + "\n\n"
            ).encode("utf-8")
            return _ReponseHttpFausse(corps, {**entetes, "Content-Type": "text/event-stream"})
        return _ReponseHttpFausse(
            json.dumps({"jsonrpc": "2.0", "id": ident, "result": resultat}).encode("utf-8"), entetes
        )


class TestMcpDistant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.journal = self.d / "journal.jsonl"
        self.serveurs = {
            "distant": {
                "transport": "https",
                "url": "https://mcp.exemple.fr/rpc",
                "hotes_autorises": ["mcp.exemple.fr"],
                "jeton_env": "MCP_JETON",
                "entetes_env": {},
                "outils": ["echo"],
            }
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_config_distant_et_liste_blanche(self):
        chemin = self.d / "mcp.json"
        chemin.write_text(
            json.dumps(
                {
                    "hotes_autorises": ["MCP.Exemple.FR", ".", ""],
                    "serveurs": {
                        "local": {"commande": "python", "arguments": ["s.py"]},
                        "distant": {
                            "url": "https://mcp.exemple.fr/rpc",
                            "outils": ["echo"],
                            "jeton_env": "MCP_JETON",
                            "entetes_env": {"X-Test": "MCP_JETON"},
                        },
                        "inactif": {"url": "https://mcp.exemple.fr/rpc", "actif": False},
                        "ambigu": {"commande": "python", "url": "https://mcp.exemple.fr/rpc"},
                        "mauvais_jeton": {
                            "url": "https://mcp.exemple.fr/rpc",
                            "jeton_env": "pas un nom",
                        },
                        "mauvais_entete": {
                            "url": "https://mcp.exemple.fr/rpc",
                            "entetes_env": {"X-Test\nInjection": "MCP_JETON"},
                        },
                    },
                }
            ),
            encoding="utf-8",
        )
        config = mcp.lire_config(chemin)
        self.assertEqual(sorted(config), ["distant", "local"])
        self.assertEqual(config["local"]["transport"], "stdio")
        self.assertEqual(config["distant"]["transport"], "https")
        self.assertEqual(config["distant"]["hotes_autorises"], ["mcp.exemple.fr"])
        self.assertEqual(config["distant"]["entetes_env"], {"X-Test": "MCP_JETON"})

        # sans liste blanche globale, le serveur distant est refuse a l'usage
        chemin.write_text(
            json.dumps({"serveurs": {"distant": {"url": "https://mcp.exemple.fr/rpc"}}}),
            encoding="utf-8",
        )
        sans_allowlist = mcp.lire_config(chemin)
        self.assertEqual(sans_allowlist["distant"]["hotes_autorises"], [])
        with self.assertRaises(mcp.ErreurMcp) as cm:
            mcp.lister_outils("distant", sans_allowlist)
        self.assertIn("hôte MCP non autorisé", str(cm.exception))

    def test_https_accepte_jeton_et_journal_sans_secret(self):
        faux = _ServeurHttpFaux()
        with (
            mock.patch.dict(os.environ, {"MCP_JETON": "secret-token-123"}),
            mock.patch.object(mcp, "_ouvrir_http", faux.ouvrir),
        ):
            outils = mcp.lister_outils("distant", self.serveurs, delai=3)
            self.assertEqual([o["nom"] for o in outils], ["echo"])
            self.assertEqual(faux.appels[0]["timeout"], 3)
            self.assertTrue(
                all(
                    a["entetes"].get("authorization") == "Bearer secret-token-123"
                    for a in faux.appels
                )
            )
            self.assertTrue(all(a["url"] == "https://mcp.exemple.fr/rpc" for a in faux.appels))
            # la session renvoyee par le serveur est rejouee ensuite
            self.assertEqual(faux.appels[-1]["entetes"].get("mcp-session-id"), "session-1")
            tous = mcp.lister_tous(self.serveurs, delai=3)
            self.assertTrue(tous["distant"]["distant"])
            self.assertEqual([o["nom"] for o in tous["distant"]["outils"]], ["echo"])

            with self.assertRaises(mcp.ErreurMcp):
                mcp.appeler_outil(
                    "distant",
                    "echo",
                    {"texte": "salut"},
                    self.serveurs,
                    consentement=False,
                    chemin_journal=self.journal,
                )
            self.assertFalse(self.journal.exists())
            res = mcp.appeler_outil(
                "distant",
                "echo",
                {"texte": "salut"},
                self.serveurs,
                consentement=True,
                chemin_journal=self.journal,
                delai=3,
            )
        self.assertIn("echo:salut", mcp.texte_resultat(res))
        texte_journal = self.journal.read_text(encoding="utf-8")
        self.assertNotIn("secret-token-123", texte_journal)
        entree = json.loads(texte_journal.splitlines()[0])
        self.assertEqual(
            (entree["transport"], entree["hote"], entree["accord"], entree["ok"]),
            ("https", "mcp.exemple.fr", True, True),
        )

    def test_reponse_sse_acceptee(self):
        faux = _ServeurHttpFaux(mode="sse")
        with mock.patch.object(mcp, "_ouvrir_http", faux.ouvrir):
            outils = mcp.lister_outils("distant", self.serveurs, delai=3)
        self.assertEqual([o["nom"] for o in outils], ["echo"])

    def test_http_et_hote_non_autorise_refuses(self):
        for url, hotes, attendu in (
            ("http://mcp.exemple.fr/rpc", ["mcp.exemple.fr"], "HTTPS"),
            ("https://evil.example/rpc", ["mcp.exemple.fr"], "non autorisé"),
            ("https://mcp.exemple.fr/rpc", [], "non autorisé"),
            ("https://user:motdepasse@mcp.exemple.fr/rpc", ["mcp.exemple.fr"], "identifiants"),
            ("pas une url", ["mcp.exemple.fr"], "invalide"),
        ):
            serveurs = {"x": {**self.serveurs["distant"], "url": url, "hotes_autorises": hotes}}
            with self.assertRaises(mcp.ErreurMcp) as cm:
                mcp.lister_outils("x", serveurs, delai=1)
            self.assertIn(attendu, str(cm.exception), url)
        self.assertEqual(mcp.hote_serveur(self.serveurs["distant"]), "mcp.exemple.fr")
        self.assertTrue(mcp.est_distant(self.serveurs["distant"]))
        self.assertFalse(mcp.est_distant({"commande": "python"}))
        refus = mcp.lister_tous(
            {"x": {**self.serveurs["distant"], "url": "https://evil.example/rpc"}}, delai=1
        )
        self.assertEqual(refus["x"]["outils"], [])
        self.assertIn("non autorisé", refus["x"]["erreur"])

    def test_redirection_refusee_hors_liste_blanche(self):
        import urllib.request

        gestion = mcp._RedirectionMcp(["mcp.exemple.fr"])
        req = urllib.request.Request("https://mcp.exemple.fr/rpc")
        ok = gestion.redirect_request(req, None, 302, "Found", {}, "https://mcp.exemple.fr/rpc2")
        self.assertIsNotNone(ok)
        for cible in (
            "https://evil.example/rpc",
            "http://mcp.exemple.fr/rpc",
            "https://mcp.exemple.fr.evil.example/rpc",
            "https://autre.exemple.fr/rpc",
        ):
            with self.assertRaises(mcp.ErreurMcp):
                gestion.redirect_request(req, None, 302, "Found", {}, cible)

    def test_certificat_invalide_et_tls_verifie(self):
        import ssl
        import urllib.error

        contexte = mcp._contexte_tls()
        self.assertEqual(contexte.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(contexte.check_hostname)
        for erreur in (
            ssl.SSLCertVerificationError("certificat invalide"),
            urllib.error.URLError(ssl.SSLCertVerificationError("certificat invalide")),
        ):
            with mock.patch.object(mcp, "_ouvrir_http", side_effect=erreur):
                with self.assertRaises(mcp.ErreurMcp) as cm:
                    mcp.lister_outils("distant", self.serveurs, delai=1)
            self.assertIn("certificat", str(cm.exception))

    def test_delai_et_taille_max_respectes(self):
        for erreur in (TimeoutError(), OSError("timed out")):
            with mock.patch.object(mcp, "_ouvrir_http", side_effect=erreur):
                with self.assertRaises(mcp.ErreurMcp) as cm:
                    mcp.lister_outils("distant", self.serveurs, delai=1)
            self.assertIn("délai dépassé", str(cm.exception))

        classe = type(
            "TropGros",
            (),
            {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *_: False,
                "headers": {"Mcp-Session-Id": "s"},
                "read": lambda self, n=-1: b"x" * (n if n and n > 0 else 1000),
            },
        )
        with (
            mock.patch.object(mcp, "TAILLE_MAX_REPONSE", 100),
            mock.patch.object(mcp, "_ouvrir_http", return_value=classe()),
        ):
            with self.assertRaises(mcp.ErreurMcp) as cm:
                mcp.lister_outils("distant", self.serveurs, delai=1)
        self.assertIn("trop volumineuse", str(cm.exception))

    def test_outil_non_autorise_et_erreur_http(self):
        import urllib.error

        faux = _ServeurHttpFaux()
        with mock.patch.object(mcp, "_ouvrir_http", faux.ouvrir):
            with self.assertRaises(mcp.ErreurMcp) as cm:
                mcp.appeler_outil(
                    "distant",
                    "cache",
                    {},
                    self.serveurs,
                    consentement=True,
                    chemin_journal=self.journal,
                    delai=3,
                )
            self.assertIn("non autorisé", str(cm.exception))
            self.assertFalse(self.journal.exists())
        with mock.patch.object(
            mcp,
            "_ouvrir_http",
            side_effect=urllib.error.HTTPError(
                "https://mcp.exemple.fr/rpc", 403, "Forbidden", {}, None
            ),
        ):
            with self.assertRaises(mcp.ErreurMcp) as cm:
                mcp.lister_outils("distant", self.serveurs, delai=1)
        self.assertIn("HTTP 403", str(cm.exception))

    def test_dialogues_et_accord_montrent_le_distant_sans_jeton(self):
        import fenetre_dialogue

        config = self.d / "mcp.json"
        config.write_text(
            json.dumps(
                {
                    "hotes_autorises": ["mcp.exemple.fr"],
                    "serveurs": {
                        "distant": {
                            "url": "https://mcp.exemple.fr/rpc",
                            "jeton_env": "MCP_JETON",
                            "outils": ["echo"],
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        faux = _ServeurHttpFaux()
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(self.sigma_mod, tmp)
            vrai = mcp.CONFIG
            mcp.CONFIG = config
            try:
                with (
                    mock.patch.dict(os.environ, {"MCP_JETON": "secret-token-123"}),
                    mock.patch.object(mcp, "_ouvrir_http", faux.ouvrir),
                ):
                    dlg = fenetre_dialogue.DialogueReglages(fen)
                    textes = [dlg.liste_mcp.item(i).text() for i in range(dlg.liste_mcp.count())]
                    self.assertTrue(any("HTTPS mcp.exemple.fr" in t for t in textes), textes)
                    self.assertFalse(any("secret-token-123" in t for t in textes))
                    dlg.close()
                    mcp_dlg = fenetre_dialogue.DialogueMcp(fen)
                    from PySide6.QtCore import Qt

                    self.assertIn("Outil MCP", mcp_dlg.windowTitle())
                    self.assertTrue(mcp_dlg.testAttribute(Qt.WA_TranslucentBackground))
                    self.assertTrue(bool(mcp_dlg.windowFlags() & Qt.FramelessWindowHint))
                    self.assertIn("QPushButton#primaire", mcp_dlg.styleSheet())
                    self.assertEqual(mcp_dlg.combo_serveur.currentText(), "distant")
                    self.assertEqual(mcp_dlg.liste_outils.item(0).text(), "echo")
                    self.assertNotIn("secret-token-123", mcp_dlg.label_etat.text())
                    mcp_dlg.close()
                    fen.proposer_appel_mcp("distant", "echo", {"texte": "salut"})
                    self.assertEqual(fen.demande_en_attente["type"], "mcp")
                    self.assertIn("HTTPS", fen.demande_en_attente["texte"])
                    self.assertIn("mcp.exemple.fr", fen.demande_en_attente["texte"])
                    self.assertNotIn("secret-token-123", fen.demande_en_attente["texte"])
                    self.assertEqual(fen.statut, "Accord MCP requis")
            finally:
                mcp.CONFIG = vrai
                fen.close()
