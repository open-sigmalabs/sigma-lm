"""Tests du mode degrade : circuit-breaker, file locale persistante, bascule locale, UI."""

from __future__ import annotations

import sys

import en_ligne as en_ligne_58
import reseau
import routeur_nim
import serveur_local
from tests.commun import *  # noqa: F401,F403
from tests.commun import _Isole, _pomper, charger_sigma_module  # noqa: F401


class TestCircuitBreaker(unittest.TestCase):
    def tearDown(self):
        reseau.reinitialiser_circuit()

    def test_ouvre_apres_trois_timeouts_et_se_ferme(self):
        horloge = [100.0]
        cb = reseau.CircuitBreaker(seuil=3, delai=60.0, horloge=lambda: horloge[0])
        self.assertEqual(cb.etat(), "ferme")
        self.assertTrue(cb.permettre())
        self.assertFalse(cb.echec())
        self.assertFalse(cb.echec())
        self.assertEqual(cb.etat(), "ferme")
        self.assertTrue(cb.echec())
        self.assertEqual(cb.etat(), "ouvert")
        self.assertFalse(cb.permettre())
        horloge[0] += 61.0
        self.assertEqual(cb.etat(), "semi_ouvert")
        self.assertTrue(cb.permettre())
        self.assertTrue(cb.echec())
        self.assertEqual(cb.etat(), "ouvert")
        horloge[0] += 61.0
        self.assertTrue(cb.permettre())
        cb.succes()
        self.assertEqual(cb.etat(), "ferme")
        self.assertEqual(cb.echecs, 0)

    def test_fonctions_module_et_detection_timeout(self):
        reseau.reinitialiser_circuit()
        self.assertFalse(reseau.circuit_ouvert())
        for _ in range(reseau.SEUIL_TIMEOUTS - 1):
            self.assertFalse(reseau.signaler_timeout())
        self.assertTrue(reseau.signaler_timeout())
        self.assertTrue(reseau.circuit_ouvert())
        etat = reseau.etat_resilience()
        self.assertTrue(etat["mode_degrade"])
        self.assertEqual(etat["circuit"], "ouvert")
        self.assertIn("Mode dégradé", reseau.resume_resilience())
        self.assertIn("circuit ouvert", reseau.resume_resilience())
        reseau.signaler_succes()
        self.assertFalse(reseau.circuit_ouvert())
        for erreur in (TimeoutError(), OSError("timed out"), "délai dépassé"):
            self.assertTrue(reseau.est_timeout(erreur), erreur)
        self.assertFalse(reseau.est_timeout(RuntimeError("Erreur NVIDIA HTTP 503")))
        self.assertTrue(reseau.est_erreur_reseau("Connection refused"))
        self.assertTrue(reseau.est_erreur_reseau(RuntimeError("API injoignable")))
        self.assertFalse(reseau.est_erreur_reseau("Erreur NVIDIA HTTP 429"))


class TestFileAttenteLocale(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.chemin = Path(self.tmp.name) / "file_attente.json"
        if sys.platform != "win32":  # DPAPI simule ; Windows utilise le vrai
            self._simuler_dpapi()

    def tearDown(self):
        self.tmp.cleanup()

    def _patcher(self, nom, fonction):
        patch = mock.patch.object(reseau, nom, fonction)
        patch.start()
        self.addCleanup(patch.stop)

    def _simuler_dpapi(self):
        self._patcher("_chiffrer_file", lambda t: "dpapi:" + t.encode("utf-8").hex())
        self._patcher("_dechiffrer_file", lambda v: bytes.fromhex(v[6:]).decode("utf-8"))

    def _ecrire_ancien_format(self, jours=0, contenu="alice@example.com"):
        date = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=jours)
        entree = {"id": "a", "date": date.isoformat(), "contenu": contenu}
        self.chemin.write_text(json.dumps({"entrees": [entree]}), encoding="utf-8")

    def _fichiers(self):
        return sorted(p.name for p in Path(self.tmp.name).iterdir())

    def test_sans_dpapi_rien_n_est_ecrit(self):
        self._patcher("_chiffrer_file", lambda t: None)
        file = reseau.FileAttenteLocale(self.chemin)
        file.ajouter("alice@example.com")
        self.assertEqual(file.taille(), 1, "la demande reste en memoire")
        self.assertEqual(self._fichiers(), [])
        self.assertIn("non enregistrée", file.erreur)

    def test_migration_echouee_signalee_et_clair_supprime(self):
        self._ecrire_ancien_format()
        self._patcher("_chiffrer_file", lambda t: None)
        file = reseau.FileAttenteLocale(self.chemin)
        self.assertEqual(file.taille(), 1)
        self.assertIn("non enregistrée", file.erreur)
        self.assertEqual(self._fichiers(), [])

    def test_migration_non_verifiee_n_est_pas_reussie(self):
        self._simuler_dpapi()
        self._ecrire_ancien_format()
        self._patcher("_dechiffrer_file", lambda v: None)
        file = reseau.FileAttenteLocale(self.chemin)
        self.assertIn("non enregistrée", file.erreur)
        self.assertEqual(self._fichiers(), [])

    def test_vider_sans_dpapi_supprime_le_fichier(self):
        file = reseau.FileAttenteLocale(self.chemin)
        premiere = file.ajouter("question 1")
        file.ajouter("question 2")
        self._patcher("_chiffrer_file", lambda t: None)
        self.assertTrue(file.retirer(premiere["id"]))
        self.assertEqual(self._fichiers(), [], "l'entree retiree ne doit pas revenir")
        file.vider()
        self.assertEqual(file.erreur, "")

    def test_ancien_fichier_entierement_expire_supprime(self):
        self._ecrire_ancien_format(jours=30)
        self.assertEqual(reseau.FileAttenteLocale(self.chemin).taille(), 0)
        self.assertEqual(self._fichiers(), [])

    def test_entree_expiree_retiree_du_disque(self):
        file = reseau.FileAttenteLocale(self.chemin)
        file.ajouter("question")
        file._entrees[0]["date"] = "2000-01-01T00:00:00+00:00"
        file._sauver()
        self.assertEqual(reseau.FileAttenteLocale(self.chemin).taille(), 0)
        self.assertEqual(self._fichiers(), [])

    def test_fichier_chiffre_illisible_mis_de_cote(self):
        reseau.FileAttenteLocale(self.chemin).ajouter("ancienne")
        ancien = self.chemin.read_bytes()
        with mock.patch.object(reseau, "_dechiffrer_file", lambda v: None):
            file = reseau.FileAttenteLocale(self.chemin)
        self.assertIn("illisible", file.erreur)
        file.ajouter("nouvelle")
        self.assertEqual(self.chemin.with_name("file_attente.json.illisible").read_bytes(), ancien)
        file.vider()
        self.assertEqual(self._fichiers(), [])

    def test_persistance_entre_deux_instances_et_borne(self):
        file = reseau.FileAttenteLocale(self.chemin, maximum=2)
        file.ajouter("question 1", [{"role": "user", "content": "question 1"}], raison="timeout")
        file.ajouter(
            "question 2",
            [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": [{"type": "image_url"}]},
                {"role": "user", "content": "x" * 5000},
            ],
        )
        troisieme = file.ajouter("question 3", raison="réseau coupé")
        self.assertEqual(file.taille(), 2)
        self.assertEqual([e["contenu"] for e in file.lister()], ["question 2", "question 3"])
        self.assertTrue(self.chemin.exists())
        rechargee = reseau.FileAttenteLocale(self.chemin, maximum=2)
        self.assertEqual([e["contenu"] for e in rechargee.lister()], ["question 2", "question 3"])
        entree2 = rechargee.lister()[0]
        self.assertEqual(len(entree2["messages"]), 2)
        self.assertEqual(entree2["messages"][0]["role"], "system")
        self.assertLessEqual(len(entree2["messages"][1]["content"]), 4000)
        self.assertTrue(rechargee.retirer(troisieme["id"]))
        self.assertEqual(rechargee.taille(), 1)
        self.assertEqual(reseau.FileAttenteLocale(self.chemin).taille(), 1)
        self.assertEqual(rechargee.vider(), 1)
        self.assertEqual(reseau.FileAttenteLocale(self.chemin).taille(), 0)

    def test_fichier_corrompu_ignore(self):
        self.chemin.write_text("{pas du json", encoding="utf-8")
        self.assertEqual(reseau.FileAttenteLocale(self.chemin).taille(), 0)
        self.chemin.write_text('{"entrees": [{"id": "a"}]}', encoding="utf-8")
        self.assertEqual(reseau.FileAttenteLocale(self.chemin).lister(), [])

    def test_file_chiffree_aucune_donnee_en_clair(self):
        if sys.platform != "win32":
            self.skipTest("DPAPI reserve a Windows")
        file = reseau.FileAttenteLocale(self.chemin)
        email = "alice.martin@example.com"
        numero = "06 12 34 56 78"
        file.ajouter(
            f"Contacte-moi : {email}",
            [{"role": "user", "content": f"Mon e-mail est {email} et mon numero {numero}"}],
            raison="timeout",
        )
        brut = self.chemin.read_text(encoding="utf-8")
        for secret in (email, numero, "Contacte-moi", "Mon e-mail"):
            self.assertNotIn(secret, brut)
        self.assertIn('"chiffrement": "dpapi"', brut)
        rechargee = reseau.FileAttenteLocale(self.chemin)
        self.assertEqual(rechargee.taille(), 1)
        entree = rechargee.lister()[0]
        self.assertEqual(entree["contenu"], f"Contacte-moi : {email}")
        self.assertIn(email, entree["messages"][0]["content"])
        self.assertEqual(rechargee.purger_perimees(), 0)

    def test_retention_et_migration_du_clair(self):
        if sys.platform != "win32":
            self.skipTest("DPAPI reserve a Windows")
        import datetime
        import json

        vieille = (
            datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)
        ).isoformat(timespec="seconds")
        recente = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        self.chemin.write_text(
            json.dumps(
                {
                    "version": 1,
                    "entrees": [
                        {"id": "a", "date": vieille, "contenu": "ancien@example.com"},
                        {"id": "b", "date": recente, "contenu": "recent@example.com"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        file = reseau.FileAttenteLocale(self.chemin)
        self.assertEqual([e["contenu"] for e in file.lister()], ["recent@example.com"])
        brut = self.chemin.read_text(encoding="utf-8")
        self.assertNotIn("recent@example.com", brut)
        self.assertNotIn("ancien@example.com", brut)
        self.assertIn('"chiffrement": "dpapi"', brut)


class TestEnLigneDegrade(unittest.TestCase):
    class Etat:
        disponible = True
        raison_blocage = ""

    def setUp(self):
        reseau.reinitialiser_circuit()

    def tearDown(self):
        reseau.reinitialiser_circuit()
        reseau.rouvrir()

    def test_circuit_ouvert_renvoie_local(self):
        for _ in range(reseau.SEUIL_TIMEOUTS):
            reseau.signaler_timeout()
        action, motif = en_ligne_58.decider(
            "écris un poème sur la mer et les vagues",
            mode="auto",
            cle=True,
            quota=self.Etat(),
        )
        self.assertEqual(action, "local")
        self.assertIn("mode dégradé", motif)
        self.assertIn("circuit ouvert", motif)

    def test_reseau_coupe_renvoie_local_degrade(self):
        reseau.couper()
        action, motif = en_ligne_58.decider(
            "écris un poème sur la mer et les vagues",
            mode="auto",
            cle=True,
            quota=self.Etat(),
        )
        self.assertEqual(action, "local")
        self.assertIn("mode dégradé", motif)
        self.assertIn("réseau coupé", motif)


class TestBasculeLocaleEtFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.sigma_mod = charger_sigma_module()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self._vraie_file = reseau.FILE_ATTENTE
        reseau.FILE_ATTENTE = reseau.FileAttenteLocale(self.base / "file_attente.json")
        reseau.reinitialiser_circuit()
        self._vrai_local = self.sigma_mod.demander

        def local(messages, stop, modele, temperature=0.4):
            yield "Réponse locale serveur_local. " + "z" * 70

        self.sigma_mod.demander = local

    def tearDown(self):
        reseau.FILE_ATTENTE = self._vraie_file
        reseau.reinitialiser_circuit()
        reseau.rouvrir()
        self.sigma_mod.demander = self._vrai_local
        self.tmp.cleanup()

    def _fenetre(self):
        fen, _ = _Isole.fenetre(self.sigma_mod, str(self.base), {"en_ligne": "auto"})
        fen.avis_en_ligne = True
        fen.afficher_apres = None
        return fen

    def test_timeout_api_bascule_locale_et_met_en_file(self):
        def faux_timeout(messages, stop, cle, modele=None, temperature=None, categorie=None):
            raise TimeoutError("timed out")
            yield ""

        with (
            mock.patch.object(routeur_nim, "demander_nim", faux_timeout),
            mock.patch.object(serveur_local, "demarrer_en_fond", return_value=None) as demarrage,
        ):
            fen = self._fenetre()
            try:
                fen.lancer(self.sigma_mod.SYSTEM, "explique la photosynthèse aux enfants", True)
                _pomper(self.app, fen)
                demarrage.assert_called()
                self.assertIn("Réponse locale serveur_local", fen.recu)
                self.assertIn("reprise en local", fen._note_routage)
                self.assertIn("Mode dégradé", fen._note_routage)
                self.assertEqual(
                    reseau.FILE_ATTENTE.taille(), 1, "la demande en échec est mise en file"
                )
                entree = reseau.FILE_ATTENTE.lister()[0]
                self.assertIn("photosynthèse", entree["contenu"])
                self.assertTrue(entree["messages"])
                self.assertGreaterEqual(reseau._CIRCUIT.echecs, 1)
            finally:
                fen.close()

    def test_sigma_mini_4_sature_message_clair_sans_repli_local(self):
        import routeur_libre

        appels = []

        def sature(messages, stop, temperature, rein, envoyer, via_tor=False, niveau="medium"):
            appels.append(niveau)
            raise RuntimeError(
                "Le service gratuit OVHcloud est saturé ou injoignable : réessaie dans une minute."
            )

        with (
            mock.patch.object(routeur_libre, "repondre", sature),
            mock.patch.object(serveur_local, "demarrer_en_fond", return_value=None) as demarrage,
        ):
            fen = self._fenetre()
            fen.modele_sigma = "mini_4"
            vus = []
            vrai = fen.afficher
            fen.afficher = lambda texte, *a, **k: (vus.append(str(texte)), vrai(texte, *a, **k))
            try:
                fen.lancer(self.sigma_mod.SYSTEM, "explique la photosynthèse aux enfants", True)
                _pomper(self.app, fen)
                self.assertEqual(appels, ["medium"])
                self.assertIn("Sigma Mini 4 saturé, réessaie dans une minute", " ".join(vus))
                self.assertNotIn("Réponse locale serveur_local", fen.recu)
                self.assertEqual(fen.statut, "Sigma Mini 4 saturé")
                demarrage.assert_not_called()
            finally:
                fen.close()

    def test_circuit_ouvert_depasse_l_api_et_utilise_le_local(self):
        for _ in range(reseau.SEUIL_TIMEOUTS):
            reseau.signaler_timeout()
        with (
            mock.patch.object(routeur_nim, "demander_nim") as appel_nim,
            mock.patch.object(serveur_local, "demarrer_en_fond", return_value=None) as demarrage,
        ):
            fen = self._fenetre()
            try:
                fen.lancer(self.sigma_mod.SYSTEM, "explique la photosynthèse aux enfants", True)
                _pomper(self.app, fen)
                appel_nim.assert_not_called()
                demarrage.assert_called()
                self.assertEqual(fen.quota_nim.etat().rpd_utilise, 0)
                self.assertIn("Réponse locale serveur_local", fen.recu)
                self.assertIn("mode dégradé", fen._note_routage.lower())
                self.assertEqual(reseau.FILE_ATTENTE.taille(), 1)
            finally:
                fen.close()

    def test_hors_ligne_reste_continu_et_alimente_la_file(self):
        reseau.couper()
        with (
            mock.patch.object(routeur_nim, "demander_nim") as appel_nim,
            mock.patch.object(serveur_local, "demarrer_en_fond", return_value=None) as demarrage,
        ):
            fen = self._fenetre()
            try:
                fen.lancer(self.sigma_mod.SYSTEM, "explique la photosynthèse aux enfants", True)
                _pomper(self.app, fen)
                appel_nim.assert_not_called()
                demarrage.assert_called()
                self.assertIn("Réponse locale serveur_local", fen.recu)
                self.assertIn("réseau coupé", fen._note_routage)
                self.assertEqual(reseau.FILE_ATTENTE.taille(), 1)
            finally:
                fen.close()

    def test_dialogue_statut_affiche_mode_degrade_et_file(self):
        import fenetre_dialogue

        for _ in range(reseau.SEUIL_TIMEOUTS):
            reseau.signaler_timeout()
        reseau.FILE_ATTENTE.ajouter("demande en attente 1", raison="timeout")
        reseau.FILE_ATTENTE.ajouter("demande en attente 2", raison="réseau")
        with mock.patch.object(
            routeur_nim,
            "tester_disponibilite_nim",
            return_value=(True, "API NVIDIA joignable et clé validée"),
        ):
            fen = self._fenetre()
            try:
                dlg = fenetre_dialogue.DialogueStatut(fen)
                dlg.show()
                limite = time.time() + 3
                while time.time() < limite and dlg.pastille.text() == "Vérification…":
                    self.app.processEvents()
                    time.sleep(0.02)
                for _ in range(10):
                    self.app.processEvents()
                    time.sleep(0.01)
                self.assertEqual(dlg.pastille_resilience.text(), "API dégradée")
                self.assertIn("Mode dégradé", dlg.texte_resilience.text())
                self.assertIn("circuit ouvert", dlg.texte_resilience.text())
                self.assertIn("2 demande(s)", dlg.label_file_attente.text())
                self.assertIn("serveur_local", dlg.label_file_attente.text())
                dlg.close()
            finally:
                fen.close()
