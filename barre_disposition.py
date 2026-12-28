"""Geometrie de la barre : tailles, positions, visibilite et transitions."""

import langue
import transitions
from PySide6.QtCore import (
    Qt,
)
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
)
from PySide6.QtWidgets import (
    QApplication,
)
from config import (
    EFFORTS_MINI4,
    MINI4_CLE,
    libelle_modele_sigma,
    modele_sigma_valide,
)
from interface import (
    BLEU,
    Bouton,
    TEXTE,
    ECART,
    FOND,
    GRIS,
    MenuChoix,
    H_BARRE,
    H_ECOUTE,
    H_IMAGE,
    H_MAX,
    H_MIN,
    H_PASTILLE,
    LARGEUR,
    LIGNES_MAX,
    MARGE,
    POLICE,
)
from theme import (
    c,
)


class Disposition:
    """Mixin de Sigma."""

    # ---------- mise en page ----------
    def ajuster_saisie(self, *_):
        ligne = self.champ.fontMetrics().lineSpacing()
        n = min(LIGNES_MAX, self.champ.lignes())
        h = H_BARRE + (n - 1) * ligne
        self.champ.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if self.champ.lignes() > LIGNES_MAX else Qt.ScrollBarAlwaysOff
        )
        self.h_barre = h
        self.placer()

    def _adapter_hauteur_reponse(self):
        if not self.ouvert:
            return
        h = self.reponse.hauteur() + 92 + self._ligne_colab()
        self.h_reponse = max(H_MIN, min(H_MAX, h))
        self.placer()

    def _ligne_colab(self) -> int:
        """Place du bouton Colab quand il a sa propre ligne (relais vers NVIDIA)."""
        attente = self.demande_en_attente
        relais = bool(attente) and attente.get("type") == "relais"
        return 44 if relais and self.colab_a_proposer() else 0

    def _texte_pastille_document(self):
        if self.document is None:
            return ""
        return self.document.nom + (langue.t(" · tronqué") if self.document.tronque else "")

    def _texte_pastille_skill(self):
        return f"Skill : {self.skill.titre}" if self.skill is not None else ""

    def _pastilles(self):
        return [t for t in (self._texte_pastille_document(), self._texte_pastille_skill()) if t]

    def en_ecoute(self) -> bool:
        return getattr(self, "voix", None) is not None and self.voix.ecoute

    def _placer_ecoute(self):
        """Pendant la dictee, la barre laisse place a l'ecran d'ecoute."""
        h = H_ECOUTE + 2 * MARGE
        self.setFixedSize(LARGEUR + 2 * MARGE, h)
        ecran = (
            QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        ).availableGeometry()
        self.move(self.px_x, max(ecran.top(), self.bas - h))
        for w in (
            self.champ,
            self.b_choix,
            self.b_effort,
            self.b_micro,
            self.b_envoi,
            self.b_fermer,
            self.reponse,
            self.b_copier,
            self.b_nouveau,
            self.b_refaire,
            self.b_etapes,
            self.b_lire,
            self.b_confirmer,
            self.b_annuler,
            self.b_voir,
            self.b_colab,
            self.p_document,
            self.p_skill,
        ):
            w.hide()
        milieu = MARGE + LARGEUR // 2
        bas = MARGE + H_ECOUTE
        self.b_pause.setGeometry(milieu - 78, bas - 92, 56, 56)
        self.b_fin.setGeometry(milieu + 22, bas - 92, 56, 56)
        self.b_pause.show()
        self.b_fin.show()
        self._transitions()
        self.update()

    def _transitions(self):
        """Fait apparaitre en fondu ce qui vient de devenir visible."""
        noms = (
            "champ",
            "reponse",
            "b_choix",
            "b_effort",
            "b_micro",
            "b_envoi",
            "b_fermer",
            "b_copier",
            "b_nouveau",
            "b_refaire",
            "b_etapes",
            "b_lire",
            "b_confirmer",
            "b_annuler",
            "b_voir",
            "b_colab",
            "p_document",
            "p_skill",
            "b_pause",
            "b_fin",
        )
        visibles = {n for n in noms if not getattr(self, n).isHidden()}
        nouveaux = visibles - self._visibles
        self._visibles = visibles
        if not self.isVisible():
            return
        for nom in nouveaux:
            transitions.apparaitre(getattr(self, nom))
        if nouveaux & {"reponse", "b_pause"}:

            def appliquer(v):
                self._apparition = v
                self.update()

            appliquer(0.0)
            transitions.animer(self, appliquer, duree=220)

    def _creer_selecteur_effort(self):
        """2e selecteur de la barre : niveau d'effort de Sigma Mini 4."""
        self.b_effort = Bouton(self, "choix", "Medium", fond=FOND, fond_survol=GRIS)
        self.b_effort.setToolTip("Niveau d'effort · Sigma Mini 4")
        self.b_effort.clicked.connect(lambda _=False: self.choisir_effort_menu())

    def choisir_effort_menu(self):
        courant = self.effort_libre()
        lignes = [
            (cle, titre, detail, cle == courant, False) for cle, titre, detail in EFFORTS_MINI4
        ]
        self.menu_effort = MenuChoix(self, lignes, self.choisir_effort)
        self.menu_effort.ferme.connect(lambda: self._chevron_effort(False))
        self._chevron_effort(True)
        self.menu_effort.ouvrir(self.b_effort)

    def _chevron_effort(self, ouvert):
        self.b_effort.tourner(ouvert)
        self.b_effort.couleurs = (c("#e2e6ec") if ouvert else FOND,) + tuple(
            self.b_effort.couleurs[1:]
        )
        self.b_effort.update()

    def placer(self):
        if self.en_ecoute():
            self._placer_ecoute()
            return
        if hasattr(self, "b_fin"):
            self.b_pause.hide()
            self.b_fin.hide()
            for w in (self.champ, self.b_choix, self.b_effort, self.b_envoi, self.b_fermer):
                w.show()
        larg = LARGEUR + 2 * MARGE
        ecran = (
            QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        ).availableGeometry()
        h = self.h_barre + 2 * MARGE
        if self.ouvert:
            if self._image_en_cours:
                self.h_reponse = H_IMAGE
            self.h_reponse = min(self.h_reponse, ecran.height() - self.h_barre - ECART - 2 * MARGE)
            h += self.h_reponse + ECART
        pastilles = self._pastilles()
        if pastilles:
            h += H_PASTILLE + ECART
        self.setFixedSize(larg, h)
        self.move(self.px_x, max(ecran.top(), self.bas - h))

        yb = h - MARGE - self.h_barre  # haut de la barre
        bas = yb + self.h_barre  # les boutons restent en bas
        interdit = self.en_ligne_interdit()
        choix_sigma = modele_sigma_valide(getattr(self, "modele_sigma", "auto"))
        if choix_sigma != "auto" and not interdit:
            texte_choix = libelle_modele_sigma(choix_sigma)
        else:
            texte_choix = (
                "Local"
                if interdit or self.mode_en_ligne == "jamais"
                else "Demander"
                if self.mode_en_ligne == "demander"
                else "Auto"
            )
        police_choix = QFont(POLICE)
        police_choix.setPixelSize(13)
        extra = max(0, QFontMetrics(police_choix).horizontalAdvance(texte_choix) + 50 - 100)
        ligne = self.champ.fontMetrics().lineSpacing()
        haut_champ = self.h_barre - H_BARRE + ligne + 6
        afficher_effort = choix_sigma == MINI4_CLE and not interdit
        largeur_effort = 0
        if afficher_effort:
            courant_effort = self.effort_libre()
            texte_effort = next(
                (titre for cle, titre, _d in EFFORTS_MINI4 if cle == courant_effort), "Medium"
            )
            police_effort = QFont(POLICE)
            police_effort.setPixelSize(13)
            largeur_effort = max(
                92, QFontMetrics(police_effort).horizontalAdvance(texte_effort) + 56
            )
            self.b_effort.setText(texte_effort)
        self.b_effort.setVisible(afficher_effort)
        retrait = largeur_effort + 6 if afficher_effort else 0
        self.champ.setGeometry(
            MARGE + 72,
            yb + (self.h_barre - haut_champ) // 2,
            LARGEUR - 330 - extra - retrait,
            haut_champ,
        )
        self.b_choix.setText(texte_choix)
        self.b_choix.setGeometry(MARGE + LARGEUR - 256 - extra, bas - 54, 100 + extra, 36)
        if afficher_effort:
            self.b_effort.setGeometry(
                MARGE + LARGEUR - 256 - extra - retrait, bas - 54, largeur_effort, 36
            )
        self.b_micro.setGeometry(MARGE + LARGEUR - 148, bas - 56, 40, 40)
        self.b_micro.setVisible(bool(self.dictee_active))
        x = MARGE + 14
        for bouton, texte in (
            (self.p_document, self._texte_pastille_document()),
            (self.p_skill, self._texte_pastille_skill()),
        ):
            bouton.setVisible(bool(texte))
            if texte:
                police = QFont(POLICE)
                police.setPixelSize(13)
                police.setBold(True)
                court = QFontMetrics(police).elidedText(texte, Qt.ElideMiddle, 250)
                bouton.setText(court)
                large = QFontMetrics(police).horizontalAdvance(court) + 50
                bouton.setGeometry(x, yb - ECART - H_PASTILLE, large, H_PASTILLE)
                x += large + 8
        self.b_envoi.setGeometry(MARGE + LARGEUR - 100, bas - 56, 40, 40)
        self.b_fermer.setGeometry(MARGE + LARGEUR - 52, bas - 56, 40, 40)

        en_confirm = self.ouvert and self.demande_en_attente is not None
        self.reponse.setVisible(self.ouvert)
        avec_colab = self.ouvert and self.colab_a_proposer()
        if avec_colab and en_confirm:  # seul le relais apres panne Colab garde le bouton
            avec_colab = self.demande_en_attente.get("type") == "relais"
        self.b_colab.setVisible(avec_colab)
        # Accent seulement quand c'est l'unique action mise en avant (regle 60-30-10).
        self.b_colab.couleurs = (
            (GRIS, c("#e2e6ec"), TEXTE, TEXTE)
            if en_confirm
            else (BLEU, c("#2f5fc0"), c("#ffffff"), c("#ffffff"))
        )
        self.b_copier.setVisible(self.ouvert and not en_confirm and not avec_colab)
        self.b_nouveau.setVisible(self.ouvert and not en_confirm and not avec_colab)
        self.b_refaire.setVisible(
            self.ouvert and not en_confirm and not self.busy and self.demande is not None
        )
        self.b_confirmer.setVisible(en_confirm)
        self.b_annuler.setVisible(en_confirm)
        self.b_voir.setVisible(
            en_confirm
            and self.demande_en_attente.get("type") not in ("app_fermeture", "maj", "mcp")
        )
        self.b_etapes.setVisible(
            self.ouvert and not en_confirm and not self.busy and bool(self._detail)
        )
        self.b_lire.setVisible(
            self.ouvert
            and not en_confirm
            and bool(self.recu)
            and (not self.busy or self.lecture_active)
        )
        if self.ouvert:
            ligne_colab = self._ligne_colab()
            self.reponse.setGeometry(
                MARGE + 24, MARGE + 24, LARGEUR - 40, self.h_reponse - 88 - ligne_colab
            )
            yf = MARGE + self.h_reponse - 52
            if en_confirm:
                if self.demande_en_attente.get("type") == "app_fermeture":
                    self.b_confirmer.setText("Confirmer la fermeture")
                    self.b_annuler.setText("Annuler")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 206, 36)
                    self.b_annuler.setGeometry(MARGE + 230, yf, 118, 36)
                elif self.demande_en_attente.get("type") == "maj":
                    self.b_confirmer.setText("Mettre à jour")
                    self.b_annuler.setText("Plus tard")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 176, 36)
                    self.b_annuler.setGeometry(MARGE + 200, yf, 128, 36)
                elif self.demande_en_attente.get("type") == "mcp":
                    self.b_confirmer.setText("Appeler l'outil")
                    self.b_annuler.setText("Annuler")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 190, 36)
                    self.b_annuler.setGeometry(MARGE + 214, yf, 118, 36)
                else:
                    self.b_confirmer.setText(
                        "Envoyer en ligne" if self.sans_cle() else "Utiliser NVIDIA"
                    )
                    self.b_annuler.setText("Mode standard")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 176, 36)
                    self.b_annuler.setGeometry(MARGE + 192, yf, 152, 36)
                    self.b_voir.setText(
                        "Masquer l'envoi"
                        if self.demande_en_attente.get("deplie")
                        else "Voir l'envoi"
                    )
                    self.b_voir.setGeometry(MARGE + 352, yf, 170, 36)
                    if avec_colab:  # sa propre ligne, au-dessus du choix NVIDIA
                        self._ranger_boutons((self.b_colab,), yf - 44, MARGE + LARGEUR - 16)
            else:
                self.b_etapes.setText("Réduire" if self._detail_ouvert else "Étapes")
                self._ranger_boutons(
                    (self.b_colab, self.b_copier, self.b_nouveau, self.b_refaire, self.b_etapes),
                    yf,
                    MARGE + LARGEUR - 52,
                )
                self.b_lire.setGeometry(MARGE + LARGEUR - 50, yf, 36, 36)
        langue.traduire_interface(self)
        self._transitions()
        self.update()

    def _ranger_boutons(self, liste, y, droite):
        """Pose les boutons cote a cote, a la largeur de leur libelle, sans depasser."""
        langue.traduire_interface(self)  # mesurer le libelle affiche
        police = QFont(POLICE)
        police.setPixelSize(13)
        police.setWeight(QFont.DemiBold)
        mesures = QFontMetrics(police)
        x = MARGE + 16
        boutons = [(b, mesures.horizontalAdvance(b.text()) + 52) for b in liste]
        visibles = [(b, large) for b, large in boutons if not b.isHidden()]
        total = sum(large for _, large in visibles) + 4 * max(0, len(visibles) - 1)
        echelle = min(1.0, (droite - x) / total) if total > 0 else 1.0
        for bouton, large in visibles:
            large = int(large * echelle)
            bouton.setGeometry(x, y, large, 36)
            x += large + 4
        for bouton, large in boutons:  # bouton masque : reste dans la zone libre
            if bouton.isHidden():
                large = max(0, min(int(large * echelle), droite - x))
                bouton.setGeometry(x, y, large, 36)
                x += large + 4

    def etat_bouton(self):
        if self.busy:
            self.b_envoi.icone = "stop"
            self.b_envoi.couleurs = (c("#d93025"), c("#b3261e"), c("#ffffff"), c("#ffffff"))
            actif, aide = True, "Arrêter (Échap)"
        else:
            # rien d'ecrit et rien de joint : Envoyer reste gris, meme si un mode est bleu
            actif = (
                bool(self.champ.text().strip())
                or self.document is not None
                or self.image is not None
            )
            self.b_envoi.icone = "envoyer"
            self.b_envoi.couleurs = (
                (BLEU, c("#2f5fc0"), c("#ffffff"), c("#ffffff"))
                if actif
                else (GRIS, GRIS, c("#a8adb4"), c("#a8adb4"))
            )
            aide = "Envoyer (Entrée)"
        self.b_envoi.setEnabled(actif)
        self.b_envoi.setToolTip(aide)
        self.b_envoi.update()

    # ---------- deplacement ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.glisse = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        self.champ.palette_commandes.hide()
        if self.glisse is not None:
            pos = e.globalPosition().toPoint() - self.glisse
            self.move(pos)
            self.px_x = pos.x()
            self.bas = pos.y() + self.height()

    def mouseReleaseEvent(self, e):
        self.glisse = None
        self.memoriser()

    def memoriser(self):
        self.reglages.setValue("x", self.px_x)
        self.reglages.setValue("bas", self.bas)
