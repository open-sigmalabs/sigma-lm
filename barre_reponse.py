"""Lecture du flux, arret, finalisation et actions sur la reponse."""

import journal

import colab_sigma
import etapes
import langue
import memoire_obsidian
import messages_erreur
import re
import reseau
import securite
import verificateur
from barre_texte import texte_a_copier
from PySide6.QtCore import (
    QTimer,
)
from PySide6.QtWidgets import (
    QApplication,
)
from config import (
    MEMOIRE_LOCALE,
    modele_sigma_valide,
    systeme as systeme_config,
)
from interface import (
    DOUX,
    H_MAX,
    H_MIN,
    LARGEUR,
    ROUGE,
    TEXTE,
)


class Reponses:
    """Mixin de Sigma."""

    def copier(self):
        texte = texte_a_copier(self.recu.strip())
        if not texte:
            return False
        self._ignore_clipboard = True
        QApplication.clipboard().setText(texte)
        self.b_copier.icone = "ok"
        self.b_copier.update()
        QTimer.singleShot(1500, self.reset_copier)
        return True

    def reset_copier(self):
        self.b_copier.icone = "copier"
        self.b_copier.update()

    def echap(self):
        """Echap : arrete, puis annule confirmation ou referme la reponse, puis quitte."""
        if self.champ.palette_commandes.isVisible():
            self.champ.palette_commandes.hide()
            return
        if self.voix.ecoute:
            self.arreter_dictee()
            return
        if self.busy:
            self.arreter()
        elif self.demande_en_attente is not None:
            self.demande_en_attente = None
            self.ouvert = False
            self.placer()
        elif self.ouvert:
            self.ouvert = False
            self.placer()
        else:
            self.close()

    def nouveau(self):
        if self.voix.ecoute:
            self.arreter_dictee()
        self.arreter_lecture()
        if self.busy:
            self.arreter()
        if self.demande_en_attente:
            self._purger_table(self.demande_en_attente.get("table"))
        self._purger_table()
        self.demande_en_attente = None
        self.historique.clear()
        self.recu = ""
        self.sources = []
        self.question = ""
        self.ouvert = False
        self.demande = None
        self.image = None
        self.image_nom = ""
        self.document = None
        self.skill = None
        self._tour_document = None
        self._detail = ""
        self.champ.clear()
        self.champ.setFocus()
        self.etat_bouton()
        self.placer()

    def basculer_etapes(self):
        if not self._detail:
            return
        self._detail_ouvert = not self._detail_ouvert
        self.afficher(self._detail if self._detail_ouvert else self._court, statut=self.statut)

    def rappeler(self):
        """Fleche haut : reprend la derniere question."""
        if self.question:
            self.champ.setText(self.question)

    def colab_demarrable(self) -> bool:
        """Vrai si la session peut etre lancee d'un clic : compte et projet deja en place."""
        if reseau.coupe() or self._hors_ligne_force():
            return False
        return colab_sigma.connecte() and bool(colab_sigma.projet_id())

    def colab_a_proposer(self) -> bool:
        statuts = ("Colab non démarré", "Colab arrêté", "Confirmation requise")
        return (
            self._colab_a_demarrer
            and not self.busy
            and self.statut in [langue.t(s) for s in statuts]
        )

    def demarrer_colab(self):
        """Ouvre la fenetre Colab (progression, annulation) et lance le demarrage."""
        dialogue = getattr(self, "_dialogue_colab", None)
        if dialogue is not None and dialogue._occupe:
            dialogue.show()
            dialogue.raise_()
            dialogue.activateWindow()
            return
        self.ouvrir_colab()
        self._dialogue_colab._lancer_auto()

    def regenerer(self):
        if self.busy or not self.demande:
            return
        # on oublie l'echange precedent avant de reposer la question
        if (
            len(self.historique) >= 2
            and self.historique[-2]["content"] == re.sub(r"(?i)^/(web|local) ", "", self.demande[1])
            and self.historique[-1]["content"] == self.recu.strip()
        ):
            del self.historique[-2:]
        if self._tour_document:  # le contenu brut n'est pas garde : on rejoue avec le meme fichier
            document, question, local = self._tour_document
            self.document = document
            self.lancer(self.demande[0], ("/local " if local else "") + question, True)
            return
        self.lancer(*self.demande)

    def recherche_web(self):
        """Menu « Rechercher sur le web » : envoie la question saisie avec une recherche web."""
        if self.busy:
            return
        question = self.champ.text().strip()
        if not question:
            self.recu = ""
            self.sources = []
            self.afficher(
                langue.t(
                    "Écris ta question dans la barre, puis choisis « Rechercher sur le web » (clic droit)."
                ),
                DOUX,
                statut="Recherche web",
            )
            return
        self.question = question
        self.coupe = False
        self.lancer(systeme_config(), "/web " + question, True)

    def creer_image(self):
        """Menu « Créer une image » : image gratuite via le web (sans cle)."""
        if self.busy:
            return
        selection = (
            self.champ.textCursor().selectedText().replace("\u2029", "\n").strip()
            or self.reponse.texte_selectionne()
        )
        description = (selection or self.champ.text()).strip()
        if not description:
            self.recu = ""
            self.sources = []
            self.afficher(
                langue.t(
                    "Écris une description de l'image dans la barre, puis choisis "
                    "« Créer une image » (clic droit)."
                ),
                DOUX,
                statut="Créer une image",
            )
            return
        self.question = description
        self.coupe = False
        self.lancer(systeme_config(), "/image " + description, False)

    # ---------- question / reponse ----------
    def afficher(self, texte, couleur=TEXTE, statut="", suivre=False):
        barre = self.reponse.verticalScrollBar()
        position = barre.value()
        en_bas = position >= barre.maximum() - 4
        self.statut = langue.t(statut)
        texte = langue.t_message(texte)
        self.reponse.regler_largeur(LARGEUR - 54)
        self.reponse.rendre(texte, couleur, self.sources if self.recu else ())
        h = self.reponse.hauteur() + 90 + self._ligne_colab()
        self.ouvert = True
        self.h_reponse = max(H_MIN, min(H_MAX, h))
        self.placer()
        if suivre:
            QApplication.sendPostedEvents()  # met a jour la taille defilable
            barre.setValue(barre.maximum() if en_bas else position)

    def lire(self):
        nouveau, fin = False, None
        while not self.file.empty():
            genre, valeur = self.file.get()
            if genre == "texte":
                self.recu += valeur
                nouveau = True
            elif genre == "statut":
                self.statut = valeur
                self.update()
            elif genre == "sources":
                self.sources = valeur
            elif genre == "hors_ligne":
                self.hors_ligne = True
            elif genre == "pack_fini":
                self._pack_termine(valeur)
            elif genre == "agent_confirme":
                self.confirmer_etape_agent(valeur)
            elif genre == "image":
                self._image_creee = valeur
            elif genre == "erreur_image":
                self._erreur_image = valeur
            elif genre == "fin_image":
                self._fini_image()
                return
            else:
                fin = (genre, valeur)
        if fin:
            self.fini(erreur=fin[1])
        elif nouveau:
            self.afficher(
                securite.neutraliser_blocs(self.recu), statut="Échap pour arrêter", suivre=True
            )

    def arreter(self):
        if self._image_en_cours:
            self._image_en_cours = False
            self.stop.set()
            self.busy = False
            self.lecteur.stop()
            self.pulsation.stop()
            self.etat_bouton()
            self.afficher("Arrêté.", DOUX, statut="Arrêté")
            self.placer()
            return
        if self.calcul.en_cours or self.attente.en_cours:
            self._interrompu = True
            self.calcul.annuler()
            self.attente.annuler()
            self._liberer()
            self.afficher("Arrêté.", DOUX, statut="Arrêté")
            return
        self.stop.set()
        self.fini(arrete=True)

    def fini(self, erreur=None, arrete=False):
        """Fin d'un tour : la table de pseudonymisation est videe, succes, erreur ou arret."""
        try:
            self._fini(erreur, arrete)
        finally:
            self._purger_table()

    def _fini(self, erreur=None, arrete=False):
        self.busy = False
        self.lecteur.stop()
        self.pulsation.stop()
        self.etat_bouton()
        if not self._outil_exact:
            self.recu = securite.neutraliser_blocs(self.recu)
        rep = self.recu.strip()

        # Colab en echec : jamais d'appel NVIDIA automatique. Si un envoi en ligne
        # est possible, le filtre de donnees sensibles prepare l'apercu puis demande
        # l'accord de l'utilisateur (bouton Accepter / Refuser).
        if erreur is not None and isinstance(erreur, colab_sigma.ColabErreur):
            propose = (
                not self._colab_consentement_propose
                and self.demande
                and self.demande[2]
                and self._locaux
                and not self._image_utilisee
                and self.cle_nim()
                and self.mode_en_ligne != "jamais"
                and not self.en_ligne_interdit()
            )
            msg = (
                "**Session Colab indisponible.**\n\n"
                + str(erreur)
                + "\n\nTa demande n'a pas été envoyée à NVIDIA."
            )
            if propose:
                self._colab_consentement_propose = True
                msg += (
                    "\n\nLe filtre de données sensibles prépare un envoi en ligne "
                    "pseudonymisé : vérifie l'aperçu ci-dessous et donne ton accord."
                )
                QTimer.singleShot(0, self._proposer_consentement_colab)
            else:
                self._colab_consentement_propose = False
                if not self.colab_demarrable():
                    msg += (
                        "\n\nRelance la session Colab (menu « Modèle Colab (gratuit)… »), "
                        "puis renvoie ta demande."
                    )
            self._colab_a_demarrer = self.colab_demarrable()
            if rep:
                msg = rep + "\n\n" + msg
            self.afficher(msg, ROUGE, statut="Colab arrêté")
            return

        # Sigma Mini 4 choisi explicitement : pas de repli local silencieux.
        if (
            erreur is not None
            and self._cloud_utilise
            and self.demande
            and modele_sigma_valide(getattr(self, "modele_sigma", "auto")) == "mini_4"
        ):
            texte = str(erreur)
            if "saturé" in texte or "injoignable" in texte:
                msg = "**Sigma Mini 4 saturé, réessaie dans une minute.**"
                statut = "Sigma Mini 4 saturé"
            else:
                msg = "**Service indisponible.**\n\n" + messages_erreur.lisible(erreur)
                statut = "Sigma Mini 4"
            if rep:
                msg = rep + "\n\n" + msg
            self.afficher(msg, ROUGE, statut=statut)
            self.champ.selectAll()
            self.champ.setFocus()
            if not arrete:
                QApplication.beep()
            return

        # NVIDIA en echec (cle refusee, reseau) : on ne laisse pas l'utilisateur sans reponse
        if erreur is not None and self._cloud_utilise and self.demande:
            texte = str(erreur)
            if re.search(
                r"API key not valid|API_KEY_INVALID|401|403|PERMISSION_DENIED|"
                r"UNAUTHENTICATED|Autorisation NVIDIA",
                texte,
            ):
                self._cle_nim_invalide = True
            if (
                not self._reessai_local
                and (self._locaux or self._messages)
                and not self._image_utilisee
            ):
                self._reessai_local = True
                if not self._donnees_perso and (
                    reseau.est_erreur_reseau(erreur) or reseau.circuit_ouvert()
                ):
                    self._mettre_en_file_attente(raison="API indisponible (timeout ou réseau)")
                self._note_routage = (
                    "Mode dégradé · NVIDIA indisponible · reprise en local (serveur_local)"
                )
                self._demarrer_execution(
                    self._locaux or self._messages, self.demande[1], False, utiliser_cloud=False
                )
                return

        if erreur is not None:
            msg = "**Service indisponible.**\n\n" + messages_erreur.lisible(erreur)
            if rep:
                msg = rep + "\n\n" + msg
            self.afficher(msg, ROUGE)
        elif not rep:
            self.afficher("Arrêté." if arrete else "Réponse vide.", DOUX)
        else:
            if not self._image_utilisee:  # un tour avec image ne sert pas de fil
                self.historique += [
                    {
                        "role": "user",
                        "prive": self._prive,
                        "content": re.sub(r"(?i)^/(web|local) ", "", self.demande[1]),
                    },
                    {"role": "assistant", "prive": self._prive, "content": rep},
                ]
            del self.historique[: -2 * MEMOIRE_LOCALE]
            if (
                self.demande
                and self.demande[2]
                and not arrete
                and not self.coupe
                and not self._image_utilisee
                and self._outil != "devise"  # un taux perime ne sert pas de memoire
                and len(rep) >= 60
                and len(self.demande[1]) >= 6
            ):
                memoire_obsidian.enregistrer(
                    re.sub(r"(?i)^/(web|local)\s+", "", self.demande[1]),
                    rep,
                    source="prive" if self._prive or self._donnees_perso else "",
                )
            try:
                self.minuteur_memoire.start()
            except Exception as exc:
                journal.exception("barre_reponse_minuteur", exc)
            copie = not arrete and self.copier()
            statut = "Arrêté" if arrete else "Copié" if copie else ""
            if self._note_routage:
                statut = self._note_routage
            elif self._etiquette_source:
                statut = self._etiquette_source
            elif self._note_memoire:
                statut = self._note_memoire
            elif self._note_reprise:
                statut = self._note_reprise

            # garde-fou anti-invention : on recalcule ce qui est verifiable
            affichage = rep
            if not self._outil_exact:
                souci = verificateur.controler(affichage)
                if souci:
                    affichage = affichage + "\n\n" + verificateur.bloc_alerte(souci)
                    self._note_verif = verificateur.resume(souci)
                    statut = f"{statut} · vérification" if statut else "Calculs corrigés"
                elif not self._note_memoire and verificateur.contient_affirmations(affichage):
                    affichage = affichage + "\n\n" + verificateur.pied_non_verifie()

            if self._skill_utilisee:
                statut = (
                    f"{statut} · skill {self._skill_utilisee}"
                    if statut
                    else f"Skill {self._skill_utilisee}"
                )
            if self.coupe:
                statut = "Texte tronqué"
            if self.hors_ligne:
                statut = "Hors ligne · sans web"
            self._detail, self._detail_ouvert = "", False
            if self._outil == "maths":
                self._court = etapes.resumer(affichage)
                if self._court != affichage:
                    self._detail, affichage = affichage, self._court
            self.afficher(affichage, statut=statut, suivre=True)
            self.placer()
            self._proposer_reprise(arrete)

        self.champ.selectAll()
        self.champ.setFocus()
        if not arrete:
            QApplication.beep()
