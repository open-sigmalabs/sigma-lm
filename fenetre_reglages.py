"""Menu et reglages de la fenetre (cle, modeles, statut, demarrage)."""

import journal

import json
import sys
import urllib.request
from PySide6.QtGui import (
    QActionGroup,
    QCursor,
)
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QFileDialog,
    QMenu,
    QMessageBox,
)
from pathlib import (
    Path,
)

import colab_sigma
import en_fond
import en_ligne
import export_md
import filtre_sensible
import langue
import mcp
import modes
import memoire_obsidian
import messages_erreur
import routeur_nim
import sauvegarde_donnees
import securite
import skills
import tor_sigma
from config import (
    MODELES_SIGMA,
    URL,
    modele_sigma_valide,
)
from interface import (
    DOUX,
    ROUGE,
    arrondir,
)
from theme import (
    c,
)


def modeles_disponibles():
    """Modeles proposes par le serveur local (vide s'il est arrete)."""
    try:
        adresse = URL.rsplit("/chat/", 1)[0] + "/models"
        with urllib.request.urlopen(adresse, timeout=1.5) as r:
            return [m["id"] for m in json.load(r)["data"] if "embed" not in m["id"].lower()]
    except (OSError, ValueError, KeyError, TypeError):
        return []


_CLES_USAGE = (
    "x",
    "bas",
    "modele",
    "modele_nim",
    "modele_sigma",
    "web",
    "en_ligne",
    "niveau_contexte",
    "notes_en_ligne",
    "avis_en_ligne",
    "nim_api_key",
    "cloud_libre",
    "filtre_pii",
    "mots_prives",
    "dossier_notes",
    "maj_derniere",
    "maj_auto",
    "maj_ignoree",
)


class Reglages:
    """Menu, cle API, statut et diagnostics de la fenetre."""

    def _section(self, menu, titre):
        if menu.actions():
            menu.addSeparator()
        action = menu.addAction(titre)
        action.setEnabled(False)

    def ouvrir_reglages(self):
        from fenetre_dialogue import DialogueReglages

        self._dialogue_reglages = DialogueReglages(self)
        self._dialogue_reglages.show()
        self._dialogue_reglages.raise_()
        self._dialogue_reglages.activateWindow()

    def afficher_raccourcis(self):
        from fenetre_dialogue import DialogueAide

        self._dialogue_aide = DialogueAide(self)
        self._dialogue_aide.show()
        self._dialogue_aide.raise_()
        self._dialogue_aide.activateWindow()

    def ouvrir_mcp(self):
        from fenetre_dialogue import DialogueMcp

        self._dialogue_mcp = DialogueMcp(self)
        self._dialogue_mcp.show()
        self._dialogue_mcp.raise_()

    def ouvrir_colab(self):
        from fenetre_dialogue import DialogueColab

        ancien = getattr(self, "_dialogue_colab", None)
        if ancien is None or not ancien.en_attente:
            if ancien is not None:
                ancien._timer.stop()
            self._dialogue_colab = DialogueColab(self)
        self._dialogue_colab.show()
        self._dialogue_colab.raise_()
        self._dialogue_colab.activateWindow()

    def installation_existante(self) -> bool:
        """Vrai si Sigma a deja ete utilise (reglages deja enregistres)."""
        return any(self.reglages.contains(cle) for cle in _CLES_USAGE)

    def etapes_accueil_utiles(self) -> list[str]:
        """Etapes d'accueil dont l'information n'est pas deja connue."""
        reg = self.reglages
        etapes = []
        if not reg.contains("en_ligne"):
            etapes.append("Mode")
        if not securite.reveler(str(reg.value("nim_api_key", "") or "")):
            etapes.append("Clé API")
        notes_connues = bool(str(reg.value("dossier_notes", "") or "").strip())
        if not notes_connues:
            try:
                notes_connues = bool(
                    memoire_obsidian.VAULT.is_dir() and any(memoire_obsidian.VAULT.glob("*.md"))
                )
            except OSError:
                notes_connues = False
        if not notes_connues:
            etapes.append("Notes")
        try:
            serveurs = mcp.lire_config()
        except Exception:
            serveurs = {}
        if not serveurs:
            etapes.append("MCP")
        return etapes

    def verifier_accueil(self):
        """Au premier lancement seulement : ouvre l'accueil guide."""
        if str(self.reglages.value("accueil_fait", False)).lower() in ("true", "1"):
            return None
        existante = getattr(self, "_installation_avant", None)
        if existante is None:
            existante = self.installation_existante()
        if existante:
            # deja configure : ne pas redemander ces informations
            self.reglages.setValue("accueil_fait", True)
            self.reglages.sync()
            return None
        etapes = self.etapes_accueil_utiles()
        if not etapes:
            self.reglages.setValue("accueil_fait", True)
            self.reglages.sync()
            return None
        return self._ouvrir_accueil(etapes)

    def revoir_accueil(self):
        """Menu : rouvre l'accueil guide a la demande (toutes les etapes)."""
        return self._ouvrir_accueil(None)

    def _ouvrir_accueil(self, etapes=None):
        from fenetre_dialogue import DialogueAccueil

        self._dialogue_accueil = DialogueAccueil(self, etapes=etapes)
        self._dialogue_accueil.show()
        self._dialogue_accueil.raise_()
        return self._dialogue_accueil

    def basculer_filtre_pii(self, actif):
        self.reglages.setValue("filtre_pii", bool(actif))
        filtre_sensible.activer_modele_pii(bool(actif))

    def proposer_appel_mcp(self, serveur, outil, arguments):
        if self.busy:
            return
        apercu = json.dumps(arguments, ensure_ascii=False)
        cfg = mcp.lire_config().get(serveur) or {}
        if mcp.est_distant(cfg):
            hote = mcp.hote_serveur(cfg) or "hôte inconnu"
            texte = (
                "### Appeler un outil MCP ?\n\n"
                f"- Serveur distant : **{serveur}** (hôte `{hote}`)\n"
                f"- Outil : **{outil}**\n"
                f"- Arguments : `{apercu[:400]}`\n\n"
                "Les arguments seront envoyés à ce serveur distant par HTTPS. "
                "Confirme pour l'appeler ; aucun jeton n'est affiché ni journalisé."
            )
        else:
            texte = (
                "### Appeler un outil MCP ?\n\n"
                f"- Serveur : **{serveur}**\n"
                f"- Outil : **{outil}**\n"
                f"- Arguments : `{apercu[:400]}`\n\n"
                "L'outil s'exécute dans un processus local sur ta machine. "
                "Confirme pour l'appeler ; rien n'est envoyé par Sigma."
            )
        self.demande_en_attente = {
            "type": "mcp",
            "serveur": serveur,
            "outil": outil,
            "arguments": arguments,
            "texte": texte,
        }
        self.afficher(texte, statut="Accord MCP requis")

    def executer_mcp_confirme(self, attente):
        serveur, outil = attente["serveur"], attente["outil"]
        arguments = attente.get("arguments") or {}
        self.recu, self.sources, self._detail = "", [], ""
        self.afficher(f"### Outil MCP\n\nAppel de **{serveur} / {outil}**…", DOUX, statut="MCP")

        def revenir(resultat, erreur):
            if erreur is not None:
                detail = (
                    str(erreur)
                    if isinstance(erreur, mcp.ErreurMcp)
                    else messages_erreur.lisible(erreur)
                )
                self.recu = f"### Outil MCP\n\nÉchec : {detail}"
                self.afficher(self.recu, ROUGE, statut="MCP échoué")
                return
            self.recu = f"### Outil MCP — {serveur} / {outil}\n\n" + mcp.texte_resultat(resultat)
            self.afficher(self.recu, statut="MCP terminé")

        en_fond.lancer(
            lambda: mcp.appeler_outil(serveur, outil, arguments, consentement=True), revenir, self
        )

    # ---------- menu ----------
    def menu(self):
        menu = QMenu(self)
        arrondir(menu)
        menu.setStyleSheet(
            c(
                "QMenu { background: #ffffff; color: #1f1f1f; "
                "font-size: 13px; "
                "border: 1px solid #e3e6ea; border-radius: 16px; padding: 8px; }"
                "QMenu::item { padding: 8px 16px; border-radius: 8px; }"
                "QMenu::item:selected { background: #f0f2f5; color: #1f1f1f; }"
                "QMenu::item:disabled { color: #a8adb4; }"
                "QMenu::separator { height: 1px; background: #e3e6ea; margin: 4px 8px; }"
            )
        )
        # Conversation
        self._section(menu, "Conversation")
        menu.addAction("Nouvelle discussion  (Ctrl+N)", self.nouveau)
        menu.addAction("Montrer la barre", self.montrer)
        menu.addAction("Joindre une image ou un document…  (Ctrl+O)", self.importer_fichier)
        menu.addAction("Créer une image…", self.creer_image)
        menu.addAction("Rechercher sur le web", self.recherche_web)
        sous_skill = menu.addMenu("Skill pour la prochaine question")
        arrondir(sous_skill)
        trouvees, problemes = skills.lister()
        for s in trouvees:
            action = sous_skill.addAction(s.titre)
            action.setCheckable(True)
            action.setChecked(self.skill is not None and self.skill.nom == s.nom)
            action.triggered.connect(lambda _=False, n=s.nom: self.choisir_skill(n))
        if not trouvees:
            sous_skill.addAction("Aucune skill (modèles : skills.exemple/)").setEnabled(False)
        if problemes:
            sous_skill.addAction(
                f"{len(problemes)} fichier(s) illisible(s) : /skill liste"
            ).setEnabled(False)
        sous_skill.addSeparator()
        sous_skill.addAction("Lister les skills", lambda: self.commande_skill("/skill liste"))
        sous_skill.addAction("Aucune skill", lambda: self.commande_skill("/skill aucune"))
        menu.addAction("Capturer une zone de l'écran…  (Ctrl+Maj+S)", self.capturer)
        menu.addAction("Exporter la conversation…", self.exporter)
        menu.addAction("Aide et raccourcis clavier…  (?)", self.afficher_raccourcis)
        menu.addAction("Revoir l'accueil guidé…", self.revoir_accueil)
        # Mode
        self._section(menu, "Mode")
        sous_mode = menu.addMenu("Choisir le mode")
        arrondir(sous_mode)
        for m in modes.MODES:
            action = sous_mode.addAction(
                modes.LIBELLES[m] + ("  (verrouillé)" if self.verrou("mode") else "")
            )
            action.setCheckable(True)
            action.setChecked(self.mode == m)
            action.setEnabled(not self.verrou("mode") and self.mode_disponible(m))
            action.triggered.connect(lambda _=False, x=m: self.changer_mode(x))
        sous_lecons = menu.addMenu("Leçons (Apprentissage)")
        arrondir(sous_lecons)
        sous_lecons.setEnabled(self.mode == "apprentissage")
        sous_lecons.addAction(
            "Enregistrer la dernière réponse comme leçon…", lambda: self.commande_lecon("/lecon")
        )
        sous_lecons.addAction("Lister les leçons", lambda: self.commande_lecons("/lecons liste"))
        # Modele
        self._section(menu, "Modèle")
        sous_sigma = menu.addMenu("Modèle Sigma")
        arrondir(sous_sigma)
        groupe_sigma = QActionGroup(sous_sigma)
        courant_sigma = modele_sigma_valide(getattr(self, "modele_sigma", "auto"))
        for cle, titre, _detail in MODELES_SIGMA:
            action = sous_sigma.addAction(titre)
            action.setCheckable(True)
            action.setChecked(cle == courant_sigma)
            groupe_sigma.addAction(action)
            action.triggered.connect(lambda _=False, c=cle: self.choisir_modele_sigma(c))
        sous = menu.addMenu("Modèle local")
        arrondir(sous)
        groupe = QActionGroup(sous)
        noms = self._modeles
        self.actualiser_modeles()
        for nom in noms:
            action = sous.addAction(nom)
            action.setCheckable(True)
            action.setChecked(nom == self.modele)
            groupe.addAction(action)
            action.triggered.connect(lambda _=False, n=nom: self.choisir_modele(n))
        if not noms:
            sous.addAction("Aucun modèle local trouvé").setEnabled(False)
        sous_ligne = menu.addMenu("Modèle en ligne")
        arrondir(sous_ligne)
        groupe_ligne = QActionGroup(sous_ligne)
        for mode in en_ligne.MODES:
            action = sous_ligne.addAction(en_ligne.LIBELLES[mode])
            action.setCheckable(True)
            action.setChecked(mode == self.mode_en_ligne)
            groupe_ligne.addAction(action)
            action.triggered.connect(lambda _=False, m=mode: self.choisir_en_ligne(m))
        sous_niveau = menu.addMenu("Contexte en ligne")
        arrondir(sous_niveau)
        groupe_niveau = QActionGroup(sous_niveau)
        descriptions = {
            "small": "Small : rapide et économe",
            "medium": "Medium : équilibré",
            "high": "High : approfondi",
        }
        for cle, texte in descriptions.items():
            action = sous_niveau.addAction(texte)
            action.setCheckable(True)
            action.setChecked(cle == self.niveau_contexte)
            groupe_niveau.addAction(action)
            action.triggered.connect(lambda _=False, c=cle: self.choisir_niveau(c))
        sous_niveau.addSeparator()
        notes = sous_niveau.addAction("Joindre mes notes pertinentes (Medium et High)")
        notes.setCheckable(True)
        notes.setChecked(self.notes_en_ligne)
        notes.triggered.connect(lambda on: self.basculer_notes_en_ligne(bool(on)))
        hors_ligne = menu.addAction("Mode hors-ligne (secours local ~850 Mo)")
        hors_ligne.setCheckable(True)
        hors_ligne.setChecked(bool(getattr(self, "mode_hors_ligne", False)))
        hors_ligne.triggered.connect(lambda on: self.activer_hors_ligne(bool(on)))
        menu.addAction(
            "Installer le secours local (hors-ligne, ~850 Mo)…",
            lambda: self.lancer_pack("hors_ligne"),
        )
        menu.addAction("Modèle Colab (gratuit)…", self.ouvrir_colab)
        menu.addAction("Réglages…", self.ouvrir_reglages)
        # Web et outils
        self._section(menu, "Web et outils")
        sous_web = menu.addMenu("Recherche web")
        arrondir(sous_web)
        groupe_web = QActionGroup(sous_web)
        for mode, libelle in (
            ("auto", "Automatique"),
            ("toujours", "Toujours"),
            ("jamais", "Jamais"),
        ):
            action = sous_web.addAction(libelle)
            action.setCheckable(True)
            action.setChecked(mode == self.mode_web)
            groupe_web.addAction(action)
            action.triggered.connect(lambda _=False, m=mode: self.choisir_web(m))
        menu.addAction("Appeler un outil MCP…  (/mcp)", self.ouvrir_mcp)
        # Systeme
        sous_systeme = menu.addMenu("Système")
        arrondir(sous_systeme)
        if self._maj_info:
            sous_systeme.addAction(
                f"Mettre à jour vers {self._maj_info['version']}…", lambda: self._proposer_maj(True)
            )
        else:
            sous_systeme.addAction("Rechercher une mise à jour…", self.verifier_maj)
        auto = sous_systeme.addAction("Vérifier les mises à jour au démarrage")
        auto.setCheckable(True)
        auto.setChecked(str(self.reglages.value("maj_auto", True)).lower() in ("true", "1"))
        auto.triggered.connect(lambda on: self.reglages.setValue("maj_auto", bool(on)))
        sous_systeme.addAction("Quota et statut NVIDIA…", self.afficher_statut_nim)
        sous_systeme.addAction("Configurer la clé API NVIDIA…", self.configurer_cle_nim)
        menu.addSeparator()
        menu.addAction("Quitter", self.close)
        langue.traduire_interface(menu)
        return menu

    def _migrer_cle(self):
        """Passe la cle deja stockee en enveloppe post-quantique (ML-KEM-1024)."""
        enregistree = str(self.reglages.value("nim_api_key", "") or "")
        if not enregistree or sys.platform != "win32":
            return
        if enregistree.startswith(securite.PREFIXE_PQ):
            return
        cle = securite.reveler(enregistree)
        if cle:
            self.reglages.setValue("nim_api_key", securite.proteger(cle))
            self.reglages.sync()

    def tor_actif(self) -> bool:
        """Le modele gratuit OVHcloud passe-t-il par Tor ? (reglage « tor_ovh »)"""
        return str(self.reglages.value("tor_ovh", False)).lower() in ("true", "1")

    def basculer_tor(self, actif) -> None:
        self.reglages.setValue("tor_ovh", bool(actif))
        self.reglages.sync()
        if actif:
            tor_sigma.demarrer()
        else:
            tor_sigma.arreter()

    def effort_libre(self) -> str:
        """Niveau d'effort de Sigma Mini 4 : small, medium ou high (cle « effort_libre »)."""
        valeur = str(self.reglages.value("effort_libre", "") or "").lower()
        return valeur if valeur in ("small", "medium", "high") else "medium"

    def choisir_effort(self, niveau) -> None:
        self.reglages.setValue(
            "effort_libre", niveau if niveau in ("small", "medium", "high") else "medium"
        )
        self.reglages.sync()
        self.placer()

    def cloud_libre_coche(self) -> bool:
        return str(self.reglages.value("cloud_libre", True)).lower() in ("true", "1")

    def cloud_libre(self) -> bool:
        """Modele en ligne gratuit, sans cle. Une session Colab ouverte reste prioritaire."""
        return self.cloud_libre_coche() and not self.en_ligne_interdit() and not colab_sigma.actif()

    def sans_cle(self) -> bool:
        """Vrai quand l'envoi en ligne passera par le service gratuit."""
        return self.cloud_libre() and not self.cle_nim()

    def cle_nim(self):
        self._migrer_cle()
        cle = securite.reveler(str(self.reglages.value("nim_api_key", "") or ""))
        return routeur_nim.lire_cle_nim(cle)

    def configurer_cle_nim(self):
        from fenetre_dialogue import DialogueCle

        self._dialogue_cle = DialogueCle(self)
        self._dialogue_cle.show()
        self._dialogue_cle.raise_()
        self._dialogue_cle.activateWindow()

    def _en_fond_affiche(self, titre, statut, fonction, rediger):
        """Montre tout de suite un message d'attente, puis le resultat du reseau."""
        attente = f"### {titre}\n\nVérification en cours…"
        self.recu, self.sources, self._detail = attente, [], ""
        self.afficher(attente, statut=statut)

        def revenir(resultat, erreur):
            # l'utilisateur est peut-etre deja passe a autre chose
            if self.busy or self.recu != attente or not self.ouvert:
                return
            self.recu = f"### {titre}\n\nÉchec : {erreur}" if erreur else rediger(resultat)
            self.afficher(self.recu, statut=statut)

        en_fond.lancer(fonction, revenir, self)

    def afficher_statut_nim(self):
        from fenetre_dialogue import DialogueStatut

        self._dialogue_statut = DialogueStatut(self)
        self._dialogue_statut.show()
        self._dialogue_statut.raise_()
        self._dialogue_statut.activateWindow()

    def verifier_installation(self):
        """Meme controle que `sigma --verif`, lu dans la conversation (lecture seule)."""
        import diagnostic

        lg = langue.langue()
        titre = langue.t("Vérifier l'installation")
        self._en_fond_affiche(
            titre,
            titre,
            lambda: diagnostic.controler(lg),
            lambda lignes: f"### {titre}\n\n```\n{diagnostic.rediger(lignes, lg)}\n```",
        )

    def actualiser_modeles(self):
        """Liste des modeles locaux, gardee en memoire : le menu s'ouvre sans attendre."""
        en_fond.lancer(
            modeles_disponibles, lambda noms, _err: setattr(self, "_modeles", noms or []), self
        )

    def demarrer_apres_animation(self):
        try:
            self.verifier_donnees()
        except Exception as exc:  # la sauvegarde ne doit jamais empecher Sigma de demarrer
            journal.exception("fenetre_reglages_verification", exc)
        if self.tor_actif():
            tor_sigma.demarrer()
        self.montrer()

    def recevoir_diagnostics(self, rapport):
        """Resultat des controles de fond : on ne derange que pour un vrai probleme."""
        self.rapport_demarrage = rapport
        echecs = {r.id: r.detail for r in rapport if r.statut != "ok"}
        for ident, detail in echecs.items():
            journal.evenement("controle_echoue", module=ident, erreur=detail[:200])
        if self.busy or self.statut:
            return
        if "maths" in echecs or "apps_maps" in echecs:
            self.statut = "Un contrôle a échoué : certaines fonctions peuvent ne pas répondre."
        elif "nvidia" in echecs and self.reglages.value("nim_api_key", ""):
            self.statut = "NVIDIA inaccessible : Sigma reste utilisable en local."
        else:
            return
        self.update()

    # --- repli verifie des donnees (0.0.4) ---------------------------------------------
    def dossier_sauvegarde(self) -> Path:
        from chemins import DOSSIER_APP

        return DOSSIER_APP / ".sauvegarde"

    def _suivis_donnees(self):
        from chemins import DOSSIER_APP

        return sauvegarde_donnees.fichiers_suivis(
            memoire_obsidian.VAULT, routeur_nim.chemin_quota_defaut(), DOSSIER_APP / "modeles"
        )

    def _etat_reglages(self) -> str:
        self.reglages.sync()
        if self.reglages.status() != QSettings.NoError:
            return "corrompu"
        return "ok" if self.reglages.allKeys() else "absent"

    def _valeurs_reglages(self) -> dict:
        valeurs = {}
        for cle in self.reglages.allKeys():
            if sauvegarde_donnees.est_secret(cle):
                continue
            valeurs[cle] = self.reglages.value(cle)
        return valeurs

    def demander_restauration(self, problemes) -> bool:
        boite = QMessageBox(self)
        boite.setWindowTitle(langue.t("Restaurer la sauvegarde ?"))
        boite.setText(
            langue.t(
                "Restaurer la dernière sauvegarde saine ? Le fichier abîmé est "
                "mis de côté, jamais supprimé."
            )
        )
        boite.setInformativeText(sauvegarde_donnees.resume(problemes, langue.t))
        boite.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        boite.setDefaultButton(QMessageBox.No)
        return boite.exec() == QMessageBox.Yes

    def verifier_donnees(self):
        suivis = self._suivis_donnees()
        racine = self.dossier_sauvegarde()
        etat = self._etat_reglages()
        valeurs = self._valeurs_reglages()
        if etat == "ok":
            sauvegarde_donnees.creer_instantane(racine, suivis, valeurs)
            return []
        problemes = sauvegarde_donnees.problemes(racine, suivis, etat)
        if not problemes:
            return []
        if self.demander_restauration(problemes):
            sauvegarde_donnees.restaurer(
                racine, problemes, suivis, accord=True, valeurs_reglages=valeurs
            )
            for nom, valeur in valeurs.items():
                self.reglages.setValue(nom, valeur)
            self.reglages.sync()
            self.montrer()
        return problemes

    def choisir_modele(self, nom):
        self.modele = nom
        self.reglages.setValue("modele", nom)

    def choisir_modele_sigma(self, cle):
        """Modele public choisi : Auto, Sigma Nano 3, Flex 4, Lite, Super, Ultra ou Mini 4."""
        self.modele_sigma = modele_sigma_valide(cle)
        self.reglages.setValue("modele_sigma", self.modele_sigma)
        self.reglages.sync()
        self.placer()

    def choisir_en_ligne(self, mode):
        self.mode_en_ligne = mode
        self.reglages.setValue("en_ligne", mode)
        self.placer()  # le selecteur de la barre suit le reglage

    def choisir_niveau(self, niveau):
        self.niveau_contexte = niveau
        self.reglages.setValue("niveau_contexte", niveau)

    def basculer_notes_en_ligne(self, actif):
        self.notes_en_ligne = actif
        self.reglages.setValue("notes_en_ligne", actif)

    def exporter(self):
        if not self.historique:
            self.afficher("Rien à exporter : la conversation est vide.", DOUX, statut="Export")
            return
        chemin, _ = QFileDialog.getSaveFileName(
            self, "Exporter la conversation", export_md.nom_fichier(), "Markdown (*.md)"
        )
        if not chemin:
            return
        try:
            Path(chemin).write_text(export_md.rediger(self.historique), encoding="utf-8")
        except OSError as exc:
            self.afficher(f"Export impossible : {exc}", statut="Export")
            return
        self.afficher(
            f"Conversation exportée : **{Path(chemin).name}**", DOUX, statut="Export terminé"
        )

    def choisir_web(self, mode):
        self.mode_web = mode
        self.reglages.setValue("web", mode)

    def ouvrir_menu(self):
        from fenetre_menu import PanneauMenu

        self.actualiser_modeles()
        self.menu_actif = PanneauMenu(self, self.menu())
        self.menu_actif.popup(QCursor.pos())

    def contextMenuEvent(self, e):
        self.ouvrir_menu()
