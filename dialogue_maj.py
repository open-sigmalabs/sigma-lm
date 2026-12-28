"""Fenetre « Recherche de mise a jour » : une animation, puis un resultat clair."""

import math
import time

import langue
from config import VERSION
from dialogue_base import _STYLE_REGLAGES, _DialogueCarte
from interface import DOSSIER
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from theme import c

_STYLE = _STYLE_REGLAGES + c(
    "QLabel#maj_titre { font-size: 18px; font-weight: 600; }"
    "QLabel#maj_detail { color: #686b6e; font-size: 13px; }"
    "QLabel#maj_versions { color: #1f4fb4; background: #e4ecfb; border-radius: 11px; "
    "padding: 5px 14px; font-size: 12px; font-weight: 600; }"
    "QLabel#maj_notes { color: #444746; font-size: 12px; background: transparent; }"
    "QScrollArea { background: #f0f2f5; border: none; border-radius: 12px; }"
    "QWidget#maj_fond_notes { background: transparent; }"
)


class Indicateur(QWidget):
    """Le logo entoure d'un anneau : il tourne pendant le travail, puis se fige."""

    COULEURS = {"ok": "#34a853", "erreur": "#d93025", "nouveau": "#3a6fd8"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(112, 112)
        self.etat = "travail"
        self.logo = QPixmap(str(DOSSIER / "logo.png"))
        self.minuteur = QTimer(self, interval=16, timeout=self.update)

    def definir(self, etat):
        self.etat = etat
        if etat == "travail":
            self.minuteur.start()
        else:
            self.minuteur.stop()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        anneau = QRectF(6, 6, 100, 100)
        p.setPen(QPen(QColor(c("#e3e6ea")), 4))
        p.drawEllipse(anneau)
        couleur = QColor(self.COULEURS.get(self.etat, "#3a6fd8"))
        p.setPen(QPen(couleur, 4, Qt.SolidLine, Qt.RoundCap))
        if self.etat == "travail":
            t = time.monotonic()
            angle = -(t * 280) % 360
            ouverture = 90 + 50 * math.sin(t * 2.6)
            p.drawArc(anneau, int(angle * 16), int(ouverture * 16))
        else:
            p.drawEllipse(anneau)
        if not self.logo.isNull():
            p.drawPixmap(QRectF(28, 28, 56, 56), self.logo, QRectF(self.logo.rect()))


class DialogueMaj(_DialogueCarte):
    """Vue seulement : les controles et l'installation restent dans fenetre_maj."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.info = None
        self.setWindowTitle("Mise à jour")
        self.setStyleSheet(_STYLE)

        fond = QVBoxLayout(self)
        fond.setContentsMargins(16, 16, 16, 16)
        carte = QFrame()
        carte.setObjectName("carte")
        carte.setFixedWidth(408)
        fond.setSizeConstraint(QLayout.SetFixedSize)  # la hauteur suit chaque etat
        fond.addWidget(carte)
        racine = QVBoxLayout(carte)
        racine.setContentsMargins(32, 32, 32, 24)
        racine.setSpacing(12)

        self.indicateur = Indicateur()
        racine.addWidget(self.indicateur, alignment=Qt.AlignHCenter)
        self.titre = self._ligne(racine, "maj_titre")
        self.detail = self._ligne(racine, "maj_detail")
        self.versions = QLabel()
        self.versions.setObjectName("maj_versions")
        racine.addWidget(self.versions, alignment=Qt.AlignHCenter)

        self.notes = QScrollArea()
        self.notes.setWidgetResizable(True)
        self.notes.setFixedHeight(120)
        dedans = QWidget()
        dedans.setObjectName("maj_fond_notes")
        pile = QVBoxLayout(dedans)
        self.texte_notes = QLabel()
        self.texte_notes.setObjectName("maj_notes")
        self.texte_notes.setTextFormat(Qt.PlainText)  # texte distant : jamais interprete
        self.texte_notes.setWordWrap(True)
        self.texte_notes.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        pile.addWidget(self.texte_notes)
        self.notes.setWidget(dedans)
        racine.addWidget(self.notes)

        boutons = QHBoxLayout()
        boutons.setSpacing(8)
        boutons.addStretch(1)
        self.b_secondaire = self._bouton("Fermer", "secondaire")
        self.b_secondaire.clicked.connect(self._secondaire)
        boutons.addWidget(self.b_secondaire)
        self.b_principal = self._bouton("Mettre à jour", "primaire")
        self.b_principal.clicked.connect(self._principal)
        boutons.addWidget(self.b_principal)
        boutons.addStretch(1)
        racine.addSpacing(8)
        racine.addLayout(boutons)
        self._action = None
        self.recherche()

    def _ligne(self, racine, nom):
        ligne = QLabel()
        ligne.setObjectName(nom)
        ligne.setTextFormat(Qt.PlainText)
        ligne.setWordWrap(True)
        ligne.setAlignment(Qt.AlignCenter)
        racine.addWidget(ligne)
        return ligne

    def _montrer(
        self,
        etat,
        indicateur,
        titre,
        detail="",
        versions="",
        notes="",
        principal="",
        action=None,
        secondaire="Fermer",
    ):
        self.etat = etat
        self.indicateur.definir(indicateur)
        self.titre.setText(langue.t(titre))
        for widget, texte in ((self.detail, detail), (self.versions, versions)):
            widget.setText(langue.t(texte) if texte else "")
            widget.setVisible(bool(texte))
        self.texte_notes.setText(notes)
        self.notes.setVisible(bool(notes))
        self.b_principal.setText(langue.t(principal))
        self.b_principal.setVisible(bool(principal))
        self._action = action
        self.b_secondaire.setText(langue.t(secondaire))
        self.adjustSize()

    # ---------- etats ----------
    def recherche(self):
        self._montrer(
            "recherche",
            "travail",
            "Recherche de mise à jour…",
            f"{langue.t('Version installée')} : {VERSION}",
        )

    def a_jour(self):
        self._montrer("a_jour", "ok", "Sigma est à jour", f"Version {VERSION}")

    def manuelle(self, ouvrir, version=""):
        self._montrer(
            "manuelle",
            "nouveau",
            "Mise à jour manuelle",
            "La version .exe ne se remplace pas toute seule : télécharge la nouvelle "
            "version sur la page officielle.",
            versions=f"{VERSION}  →  {version}" if version else "",
            principal="Ouvrir la page",
            action=ouvrir,
        )

    def disponible(self, info, notes):
        self.info = info
        self._montrer(
            "disponible",
            "nouveau",
            "Nouvelle version disponible",
            "Tes notes, ta clé et tes réglages ne sont pas touchés. "
            "L'ancienne version est gardée dans .sauvegarde.",
            versions=f"{VERSION}  →  {info['version']}",
            notes=notes,
            principal="Mettre à jour",
            action=self._installer,
            secondaire="Plus tard",
        )

    def refusee(self, version, motif):
        self._montrer("refusee", "erreur", "Mise à jour refusée", motif, versions=version)

    def installation(self, version):
        self._montrer(
            "installation",
            "travail",
            "Installation en cours…",
            "Téléchargement, vérification de la signature, puis remplacement.",
            versions=version,
            secondaire="Continuer en arrière-plan",
        )

    def installee(self, resultat):
        detail = "Relance Sigma pour l'utiliser."
        if resultat.get("dependances"):
            detail = "Les dépendances ont changé : lance installer.ps1 avant de rouvrir Sigma."
        self._montrer("installee", "ok", "Mise à jour installée", detail, resultat["version"])

    def echec(self, message, reessayer):
        self._montrer(
            "echec",
            "erreur",
            "La mise à jour a échoué",
            message,
            principal="Réessayer",
            action=reessayer,
        )

    # ---------- boutons ----------
    def _principal(self):
        if self._action:
            self._action()

    def _installer(self):
        self.installation(self.info["version"])
        self.fen.installer_maj(self.info)

    def _secondaire(self):
        if self.etat == "disponible":
            self.fen.reglages.setValue("maj_ignoree", self.info["version"])
        self.close()
