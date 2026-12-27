"""Tests de la version 0.0.5 : Colab et gardes de CI."""

from __future__ import annotations

from tests.v005_commun import *  # noqa: F401,F403
from tests.v005_commun import _ICI, _sous_processus  # noqa: F401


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
        from tests.commun import charger_sigma_module, _Isole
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

    def test_coupure_reseau_pendant_la_reponse_est_retentee(self):
        import colab_sigma
        import colab_moteur

        appels = []

        def executer(code, timeout=200):
            appels.append(code)
            raise colab_sigma.ColabReseau("Colab inaccessible (réseau) : hôte introuvable")

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "executer", side_effect=executer),
        ):
            colab_sigma._modifier(session="s", pret=True)
            with self.assertRaises(colab_sigma.ColabReseau):
                colab_moteur._executer_colab("print()", timeout=1)
            # une panne reseau ne fait pas oublier la session
            self.assertTrue(colab_sigma.session_prete())

    def test_arret_non_confirme_garde_la_session(self):
        import colab_sigma

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(colab_sigma, "DOSSIER_APP", Path(tmp)),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
        ):
            colab_sigma._modifier(session="s", pret=True)
            with mock.patch.object(
                colab_sigma, "appel_outil", side_effect=colab_sigma.ColabReseau("coupure")
            ):
                self.assertFalse(colab_sigma.arreter())
            self.assertTrue(colab_sigma.session_prete())
            with mock.patch.object(colab_sigma, "appel_outil", return_value={}):
                self.assertTrue(colab_sigma.arreter())
            self.assertFalse(colab_sigma.session_prete())

    def test_fenetre_colab_reprise_pendant_un_demarrage(self):
        from PySide6.QtWidgets import QApplication
        from tests.commun import charger_sigma_module, _Isole

        app = QApplication.instance() or QApplication([])
        m = charger_sigma_module()
        with tempfile.TemporaryDirectory() as tmp:
            fen, _ = _Isole.fenetre(m, tmp)
            try:
                fen.ouvrir_colab()
                premiere = fen._dialogue_colab
                premiere._occupe = True
                premiere.close()
                self.assertTrue(premiere._timer.isActive())
                fen.ouvrir_colab()
                self.assertIs(fen._dialogue_colab, premiere)
                premiere._occupe = False
                premiere.close()
                fen.ouvrir_colab()
                self.assertIsNot(fen._dialogue_colab, premiere)
                fen._dialogue_colab.close()
                app.processEvents()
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
            if "SIGMA_CLE" in code:
                return {"stdout": "SIGMA_CLE:cle-publique\n"}
            return {"stdout": colab_sigma.MODELE_SERVI}

        etapes = []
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
            colab_sigma.demarrer(etape=etapes.append)
            self.assertTrue(colab_sigma.session_prete())
            self.assertIn("create_runtime", outils)
            self.assertEqual(etapes, [0, 1, 2, 3, 6])
            self.assertEqual(colab_sigma._lire()["cle_serveur"], "cle-publique")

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
        from tests.commun import charger_sigma_module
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
        from tests.commun import charger_sigma_module, _Isole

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

    def test_echanges_chiffres_de_bout_en_bout(self):
        import threading

        from tests.colab_simule import SECRET_QUESTION, SECRET_REPONSE, ColabSimule
        import colab_sigma

        with ColabSimule() as colab:
            morceaux = list(
                colab_sigma.demander(
                    [{"role": "user", "content": SECRET_QUESTION}], threading.Event(), 0.4
                )
            )
            self.assertEqual("".join(morceaux), SECRET_REPONSE)
            self.assertIn(SECRET_QUESTION, colab.recu_par_le_modele)
            vu_par_google = "\n".join(colab.codes + colab.sorties) + colab.disque()
            for secret in (SECRET_QUESTION, SECRET_REPONSE, "Bonjour", "depuis"):
                self.assertNotIn(secret, vu_par_google)

    def test_cle_perimee_redemande_une_cle(self):
        from tests.colab_simule import ColabSimule
        import colab_sigma

        with ColabSimule() as colab:
            list(colab_sigma.demander([{"role": "user", "content": "un"}]))
            (colab.dossier / "cle_x25519").unlink()
            with self.assertRaisesRegex(colab_sigma.ColabErreur, "clé de chiffrement"):
                list(colab_sigma.demander([{"role": "user", "content": "deux"}]))
            self.assertTrue(list(colab_sigma.demander([{"role": "user", "content": "trois"}])))

    def test_reponse_complete_malgre_des_coupures(self):
        from tests.colab_simule import SECRET_REPONSE, ColabSimule
        import colab_moteur
        import colab_sigma

        with ColabSimule() as colab:
            normal, pannes = colab.executer, [2]

            def instable(code, timeout=200):
                if "SIGMA_FLUX" in code and "Popen" not in code and pannes[0]:
                    pannes[0] -= 1
                    raise colab_sigma.ColabReseau("coupure")
                return normal(code, timeout)

            with (
                mock.patch.object(colab_sigma, "executer", side_effect=instable),
                mock.patch.object(colab_moteur.time, "sleep"),
            ):
                morceaux = list(colab_sigma.demander([{"role": "user", "content": "x"}]))
            self.assertEqual("".join(morceaux), SECRET_REPONSE)
            self.assertEqual(pannes, [0])

    def test_reponse_tronquee_refusee(self):
        from tests.colab_simule import ColabSimule
        import colab_sigma

        with ColabSimule() as colab:
            colab.alterer = lambda flux: {**flux, "blocs": flux["blocs"][:-1]}
            with self.assertRaisesRegex(colab_sigma.ColabErreur, "refusée"):
                list(colab_sigma.demander([{"role": "user", "content": "x"}]))

    def test_session_non_demarree_refusee(self):
        import colab_sigma

        with mock.patch.object(colab_sigma, "session_prete", return_value=False):
            with self.assertRaises(colab_sigma.ColabErreur):
                list(colab_sigma.demander([{"role": "user", "content": "x"}]))

    def test_sans_cle_rien_n_est_envoye(self):
        from tests.colab_simule import ColabSimule
        import colab_sigma

        with ColabSimule():
            with mock.patch.object(colab_sigma, "executer", return_value={"stdout": ""}) as ex:
                with self.assertRaisesRegex(colab_sigma.ColabErreur, "rien n'a été envoyé"):
                    list(colab_sigma.demander([{"role": "user", "content": "x"}]))
                self.assertEqual(ex.call_count, 1)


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

        self.assertEqual(config.VERSION, "0.0.6")
        self.assertIn(
            "v0.0.6", (_ICI / "assets" / "badges" / "version.svg").read_text(encoding="utf-8")
        )
        self.assertIn("Sigma-Setup-0.0.6.exe", (_ICI / "README.md").read_text(encoding="utf-8"))
        self.assertIn("## [0.0.6]", (_ICI / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertIn("0.0.6", (_ICI / "ROADMAP.md").read_text(encoding="utf-8"))
        self.assertIn("Cloud voice", (_ICI / "SECURITY.md").read_text(encoding="utf-8"))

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
            "bar-v005-3.png",
            "answer-v005-3.png",
            "settings-v005-3.png",
            "shortcuts-v005-3.png",
        ):
            chemin = _ICI / "screenshots" / nom
            self.assertTrue(chemin.exists(), nom)
            self.assertGreater(chemin.stat().st_size, 1000, nom)
