"""Dialogues secondaires : aide, cle NVIDIA, MCP, confirmation, lecon."""

from __future__ import annotations

import json

from dialogue_base import (
    _DialogueCarte,
    _STYLE_MCP,
    _STYLE_REGLAGES,
)
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

import langue
import mcp
import raccourcis
import securite
from config import VERSION
from interface import MARGE
from theme import c


_STYLE_AIDE = _STYLE_REGLAGES + c(
    "QListWidget { padding: 8px; }"
    "QListWidget::item { padding: 0px; border-radius: 12px; }"
    "QWidget#ligne { background: transparent; }"
    "QLabel#touche { background: #f1f4f9; color: #1f1f1f; border: 1px solid #e3e6ea; "
    "border-radius: 10px; padding: 4px 12px; font-family: Consolas, monospace; "
    "font-size: 12px; font-weight: 600; }"
)


_STYLE_CLE = _STYLE_REGLAGES + c(
    "QLabel#alerte { color: #b3261e; background: #fce8e6; border-radius: 10px; "
    "padding: 8px 12px; font-size: 13px; }"
)


class DialogueAide(_DialogueCarte):
    """Liste des raccourcis clavier (touche ? dans le champ vide, ou menu)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Sigma {VERSION} — Raccourcis clavier")
        self.setStyleSheet(_STYLE_AIDE)
        self.resize(600, 620)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        self._entete(racine, "Aide et raccourcis clavier")
        intro = QLabel("Touche ? dans le champ vide pour ouvrir cette liste.")
        intro.setWordWrap(True)
        racine.addWidget(intro)
        self.tableau = QListWidget()
        for touche, effet in raccourcis.RACCOURCIS:
            self.tableau.addItem("")
            element = self.tableau.item(self.tableau.count() - 1)
            element.setData(Qt.UserRole, f"{touche}  —  {effet}")
            element.setSizeHint(QSize(0, 40))
            self.tableau.setItemWidget(element, self._ligne_raccourci(touche, effet))
        racine.addWidget(self.tableau, 1)
        ligne = QHBoxLayout()
        ligne.addStretch(1)
        bouton = self._bouton("Fermer", "secondaire")
        bouton.clicked.connect(self.accept)
        ligne.addWidget(bouton)
        racine.addLayout(ligne)

    def _ligne_raccourci(self, touche, effet):
        ligne = QWidget()
        ligne.setObjectName("ligne")
        rangee = QHBoxLayout(ligne)
        rangee.setContentsMargins(8, 4, 8, 4)
        rangee.setSpacing(12)
        cle = QLabel(touche)
        cle.setObjectName("touche")
        cle.setAlignment(Qt.AlignCenter)
        cle.setMinimumWidth(112)
        texte = QLabel(effet)
        texte.setWordWrap(True)
        rangee.addWidget(cle)
        rangee.addWidget(texte, 1)
        for widget in (ligne, cle, texte):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        return ligne

    def textes(self) -> list[str]:
        return [self.tableau.item(i).data(Qt.UserRole) or "" for i in range(self.tableau.count())]


class DialogueCle(_DialogueCarte):
    """Saisie de la cle API NVIDIA, dans le style de la barre flottante."""

    def __init__(self, fen, apres=None):
        super().__init__(fen)
        self.fen = fen
        self.apres = apres
        self.setWindowTitle(f"Sigma {VERSION} — Clé API NVIDIA")
        self.setStyleSheet(_STYLE_CLE)
        self.resize(560, 400)
        actuelle = securite.reveler(str(fen.reglages.value("nim_api_key", "") or ""))
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        self._entete(racine, "Clé API NVIDIA")
        intro = QLabel(
            "Crée une clé sur build.nvidia.com, puis colle-la ici. "
            "Elle est chiffrée sur cet ordinateur et n'apparaît jamais dans les journaux."
        )
        intro.setWordWrap(True)
        racine.addWidget(intro)
        if getattr(fen, "_cle_nim_invalide", False):
            alerte = QLabel("La clé enregistrée a été refusée. Colle une nouvelle clé.")
            alerte.setObjectName("alerte")
            alerte.setWordWrap(True)
            racine.addWidget(alerte)
        racine.addWidget(QLabel("Clé API NVIDIA :"))
        self.champ_cle = QLineEdit()
        self.champ_cle.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.champ_cle.setPlaceholderText("nvapi-…")
        self.champ_cle.setText(actuelle)
        self.champ_cle.returnPressed.connect(self._enregistrer)
        racine.addWidget(self.champ_cle)
        aide = QLabel("Laisse le champ vide puis enregistre pour effacer la clé.")
        aide.setWordWrap(True)
        racine.addWidget(aide)
        racine.addStretch(1)
        ligne = QHBoxLayout()
        ligne.addStretch(1)
        self.bouton_annuler = self._bouton("Annuler", "secondaire")
        self.bouton_annuler.clicked.connect(self.reject)
        self.bouton_enregistrer = self._bouton("Enregistrer la clé", "primaire")
        self.bouton_enregistrer.clicked.connect(self._enregistrer)
        ligne.addWidget(self.bouton_annuler)
        ligne.addWidget(self.bouton_enregistrer)
        racine.addLayout(ligne)
        self.champ_cle.setFocus()

    def _enregistrer(self):
        cle = self.champ_cle.text().strip()
        self.fen.reglages.setValue("nim_api_key", securite.proteger(cle))
        if hasattr(self.fen, "_cle_nim_invalide"):
            self.fen._cle_nim_invalide = False
        self.accept()
        if self.apres is not None:
            self.apres()
        elif hasattr(self.fen, "afficher_statut_nim"):
            self.fen.afficher_statut_nim()


class DialogueMcp(_DialogueCarte):
    """Choisit un serveur MCP local ou distant, un outil et des arguments JSON."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.serveurs = mcp.lire_config()
        self.outils: list[dict] = []
        self.setWindowTitle(f"Sigma {VERSION} — Outil MCP")
        self.setStyleSheet(_STYLE_MCP)
        self.resize(560, 500)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        self._entete(racine, "Outil MCP")
        intro = QLabel(
            "Choisis un serveur MCP local ou distant et un outil. "
            "L'appel ne part qu'après ta confirmation."
        )
        intro.setWordWrap(True)
        racine.addWidget(intro)
        racine.addWidget(QLabel("Serveur :"))
        self.combo_serveur = QComboBox()
        self.combo_serveur.addItems(list(self.serveurs))
        racine.addWidget(self.combo_serveur)
        racine.addWidget(QLabel("Outil :"))
        self.liste_outils = QListWidget()
        self.liste_outils.setMinimumHeight(90)
        racine.addWidget(self.liste_outils, 1)
        racine.addWidget(QLabel("Arguments (objet JSON) :"))
        self.champ_args = QPlainTextEdit("{}")
        self.champ_args.setMaximumHeight(90)
        racine.addWidget(self.champ_args)
        self.label_etat = QLabel("")
        self.label_etat.setWordWrap(True)
        racine.addWidget(self.label_etat)
        ligne = QHBoxLayout()
        self.bouton_appeler = self._bouton("Demander l'accord pour appeler", "primaire")
        self.bouton_appeler.clicked.connect(self._proposer)
        self.bouton_annuler = self._bouton("Annuler", "secondaire")
        self.bouton_annuler.clicked.connect(self.reject)
        ligne.addWidget(self.bouton_annuler)
        ligne.addWidget(self.bouton_appeler)
        ligne.addStretch(1)
        racine.addLayout(ligne)
        self.combo_serveur.currentTextChanged.connect(self._charger_outils)
        if self.serveurs:
            self._charger_outils(self.combo_serveur.currentText())
        else:
            self.bouton_appeler.setEnabled(False)
            self.label_etat.setText(
                "Aucun serveur dans mcp.json. Copie mcp.exemple.json vers mcp.json."
            )

    def _charger_outils(self, nom):
        self.liste_outils.clear()
        self.outils = []
        self.bouton_appeler.setEnabled(False)
        if not nom:
            return
        self.label_etat.setText("Lecture des outils…")
        try:
            self.outils = mcp.lister_outils(nom, self.serveurs, delai=5.0)
        except Exception as exc:
            self.label_etat.setText(f"Impossible de lire les outils : {exc}")
            return
        for outil in self.outils:
            self.liste_outils.addItem(outil["nom"])
            if outil.get("description"):
                self.liste_outils.item(self.liste_outils.count() - 1).setToolTip(
                    outil["description"]
                )
        self.bouton_appeler.setEnabled(bool(self.outils))
        self.label_etat.setText(
            f"{len(self.outils)} outil(s) disponible(s)."
            if self.outils
            else "Ce serveur ne propose aucun outil autorisé."
        )
        langue.traduire_interface(self)

    def _proposer(self):
        serveur = self.combo_serveur.currentText()
        element = self.liste_outils.currentItem()
        if not serveur or element is None:
            self.label_etat.setText("Choisis un outil dans la liste.")
            return
        try:
            arguments = json.loads(self.champ_args.toPlainText() or "{}")
        except ValueError:
            self.label_etat.setText("Arguments invalides : écris un objet JSON, par exemple {}.")
            return
        if not isinstance(arguments, dict):
            self.label_etat.setText("Arguments invalides : un objet JSON est attendu.")
            return
        self.accept()
        self.fen.proposer_appel_mcp(serveur, element.text(), arguments)


class DialogueConfirmer(_DialogueCarte):
    """Montre exactement ce qui va se passer (outil, diff, contenu) et attend un clic."""

    def __init__(self, fen, titre: str, corps: str, oui: str = "Autoriser", non: str = "Refuser"):
        super().__init__(fen)
        self.setWindowTitle(f"Sigma {VERSION} — {titre}")
        self.setStyleSheet(_STYLE_REGLAGES)
        self.resize(560, 420)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        self._entete(racine, titre)
        self.corps = QPlainTextEdit(corps)
        self.corps.setReadOnly(True)
        racine.addWidget(self.corps, 1)
        ligne = QHBoxLayout()
        self.bouton_non = self._bouton(non, "secondaire")
        self.bouton_non.clicked.connect(self.reject)
        self.bouton_oui = self._bouton(oui, "primaire")
        self.bouton_oui.clicked.connect(self.accept)
        ligne.addStretch(1)
        ligne.addWidget(self.bouton_non)
        ligne.addWidget(self.bouton_oui)
        racine.addLayout(ligne)


class DialogueLecon(_DialogueCarte):
    """Titre et contenu exacts d'une leçon, modifiables, avant tout enregistrement."""

    def __init__(self, fen, titre: str, contenu: str):
        super().__init__(fen)
        self.setWindowTitle(f"Sigma {VERSION} — Leçon")
        self.setStyleSheet(_STYLE_REGLAGES)
        self.resize(560, 460)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        self._entete(racine, "Enregistrer une leçon ?")
        racine.addWidget(QLabel("Titre proposé :"))
        self.champ_titre = QLineEdit(titre)
        racine.addWidget(self.champ_titre)
        racine.addWidget(QLabel("Contenu exact enregistré :"))
        self.champ_contenu = QPlainTextEdit(contenu)
        racine.addWidget(self.champ_contenu, 1)
        racine.addWidget(QLabel("Rien n'est écrit tant que tu n'as pas cliqué sur Enregistrer."))
        ligne = QHBoxLayout()
        self.bouton_non = self._bouton("Ne pas enregistrer", "secondaire")
        self.bouton_non.clicked.connect(self.reject)
        self.bouton_oui = self._bouton("Enregistrer", "primaire")
        self.bouton_oui.clicked.connect(self.accept)
        ligne.addStretch(1)
        ligne.addWidget(self.bouton_non)
        ligne.addWidget(self.bouton_oui)
        racine.addLayout(ligne)

    def resultat(self) -> tuple[str, str]:
        return self.champ_titre.text(), self.champ_contenu.toPlainText()
