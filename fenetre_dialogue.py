"""Fenetres de dialogue : reglages, aide des raccourcis, choix d'un outil MCP."""
from __future__ import annotations

import html
import json
import queue
import re
import sys
import threading
import webbrowser

import transitions
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from barre_telechargement import BarreGoogle
import colab_sigma
import en_fond
import filtre_pii
import icones
import installer_filtre
import filtre_sensible
import langue
import mcp
import messages_erreur
import memoire_obsidian
import modeles_locaux
import packs
import raccourcis
import routeur_nim
import securite
import serveur_local
from chemins import DOSSIER_APP, est_fige
from config import NIVEAU_DEFAUT, NIVEAUX, VERSION
from en_ligne import LIBELLES as LIBELLES_EN_LIGNE, MODES
from interface import DOSSIER, FOND_PAGE, MARGE, RAYON, contour, lueur, ombre
import theme
from theme import c
from widgets_ui import Interrupteur, Jauge

# Jetons de style (clair -> sombre par c()) : fond de page #f8f9fb, surfaces blanches,
# texte gris fonce, un seul accent bleu doux (#3a6fd8). Bouton plein = action principale ;
# les autres sont des boutons a contour ou du texte seul. Focus clavier : contour accent.
_BOUTONS = (
    "QPushButton { background: #ffffff; color: #1f1f1f; border: 1px solid #d5d9de; "
    "border-radius: 16px; padding: 7px 16px; font-size: 13px; font-weight: 600; }"
    "QPushButton:hover { background: #f1f4f9; }"
    "QPushButton:pressed { background: #e2e6ec; }"
    "QPushButton:focus { border: 2px solid #3a6fd8; padding: 6px 15px; }"
    "QPushButton:disabled { color: #a8adb4; background: #f8f9fb; border-color: #e3e6ea; }"
    "QPushButton#primaire { background: #3a6fd8; color: #ffffff; border: 1px solid #3a6fd8; "
    "border-radius: 18px; padding: 8px 20px; }"
    "QPushButton#primaire:hover { background: #2f5fc0; border-color: #2f5fc0; }"
    "QPushButton#primaire:focus { border: 2px solid #1f4fb4; padding: 7px 19px; }"
    "QPushButton#primaire:disabled { background: #a9bfe9; border-color: #a9bfe9; color: #ffffff; }"
    "QPushButton#secondaire { border-radius: 18px; padding: 8px 18px; }"
    "QPushButton#texte { background: transparent; color: #1f4fb4; border: 1px solid transparent; }"
    "QPushButton#texte:hover { background: #e4ecfb; }"
)

# coche de la case : blanche en theme clair, couleur de fond en theme sombre (bleu clair dessous)
_FICHIER_COCHE = icones.fichier_coche("#131314" if theme.SOMBRE else "#ffffff")
_COCHE = f"image: url({_FICHIER_COCHE}); " if _FICHIER_COCHE else ""

_CHAMPS = (
    "QLineEdit, QPlainTextEdit, QListWidget, QComboBox { background: #ffffff; "
    "color: #1f1f1f; border: 1px solid #d5d9de; border-radius: 16px; padding: 8px 14px; "
    "font-size: 13px; selection-background-color: #e4ecfb; selection-color: #1f1f1f; }"
    "QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QListWidget:focus "
    "{ border: 2px solid #3a6fd8; padding: 7px 13px; }"
    "QLineEdit:disabled { color: #a8adb4; background: #f8f9fb; }"
    "QComboBox::drop-down { border: none; width: 24px; }"
    "QComboBox QAbstractItemView { background: #ffffff; color: #1f1f1f; "
    "selection-background-color: #e4ecfb; selection-color: #1f4fb4; "
    "border: 1px solid #e3e6ea; outline: 0; }"
    "QCheckBox { color: #1f1f1f; font-size: 13px; spacing: 8px; }"
    "QCheckBox:focus { color: #1f4fb4; }"
    "QCheckBox:disabled { color: #a8adb4; }"
    "QCheckBox::indicator { width: 16px; height: 16px; border: 1.5px solid #686b6e; "
    "border-radius: 5px; background: #ffffff; }"
    "QCheckBox::indicator:hover { border-color: #3a6fd8; background: #e4ecfb; }"
    "QCheckBox::indicator:focus { border: 2px solid #3a6fd8; }"
    "QCheckBox::indicator:disabled { border-color: #a8adb4; background: #f8f9fb; }"
    "QCheckBox::indicator:checked { background: #3a6fd8; border-color: #3a6fd8; "
    + _COCHE + "}"
    "QCheckBox::indicator:checked:hover { background: #2f5fc0; border-color: #2f5fc0; }"
    "QCheckBox::indicator:checked:disabled { background: #a9bfe9; border-color: #a9bfe9; }"
)

_STYLE = c(
    "QDialog { background: #f8f9fb; color: #1f1f1f; }"
    "QLabel { color: #1f1f1f; }"
    + _BOUTONS + _CHAMPS
)

_STYLE_ACCUEIL = c(
    "QDialog { background: transparent; }"
    "QStackedWidget { background: transparent; }"
    "QWidget#page { background: transparent; }"
    "QLabel { color: #1f1f1f; background: transparent; font-size: 13px; }"
    "QLabel#titre { font-size: 22px; font-weight: 600; }"
    "QLabel#sous_titre { color: #686b6e; font-size: 13px; }"
    "QLabel#etape { color: #686b6e; font-size: 12px; }"
    + _CHAMPS + _BOUTONS +
    "QLineEdit { border-radius: 16px; padding: 9px 14px; }"
    "QPushButton[choix=\"true\"] { text-align: left; border-radius: 16px; padding: 11px 16px; "
    "font-weight: 400; }"
    "QPushButton[choix=\"true\"]:checked { background: #e4ecfb; color: #1f4fb4; "
    "border: 1px solid #3a6fd8; font-weight: 600; }"
    "QProgressBar { background: #e3e6ea; border: none; border-radius: 5px; "
    "min-height: 10px; max-height: 10px; }"
    "QProgressBar::chunk { background: #3a6fd8; border-radius: 5px; }"
)

_STYLE_MCP = _STYLE_ACCUEIL + c(
    "QListWidget { border-radius: 16px; padding: 6px; outline: 0; }"
    "QListWidget::item { padding: 8px 10px; border-radius: 10px; }"
    "QListWidget::item:hover { background: #f1f4f9; }"
    "QListWidget::item:selected { background: #e4ecfb; color: #1f4fb4; }"
    "QPlainTextEdit { border-radius: 14px; padding: 8px 10px; }"
    "QComboBox { border-radius: 16px; padding: 8px 14px; }"
)

_STYLE_REGLAGES = _STYLE_MCP + c(
    "QTabWidget { background: transparent; }"
    "QTabWidget::pane { border: none; background: transparent; }"
    # barre laterale : icone + texte, element actif visible (fond pale, texte accent)
    "QListWidget#barre_laterale { background: transparent; border: none; padding: 0; "
    "outline: 0; font-size: 13px; }"
    "QListWidget#barre_laterale:focus { border: none; }"
    "QListWidget#barre_laterale::item { color: #444746; padding: 10px 12px; "
    "margin: 3px 0; border-radius: 18px; }"
    "QListWidget#barre_laterale::item:hover { background: #f1f4f9; }"
    "QListWidget#barre_laterale::item:selected { background: #e4ecfb; color: #1f4fb4; "
    "font-weight: 600; }"
    "QListWidget#barre_laterale::item:selected:!active { background: #e4ecfb; color: #1f4fb4; }"
    "QLabel#page_titre { font-size: 22px; font-weight: 600; color: #1f1f1f; }"
    "QLabel#page_desc { font-size: 13px; color: #686b6e; }"
)

_STYLE_AIDE = _STYLE_REGLAGES + c(
    "QListWidget { padding: 8px; }"
    "QListWidget::item { padding: 0px; border-radius: 12px; }"
    "QWidget#ligne { background: transparent; }"
    "QLabel#touche { background: #f1f4f9; color: #1f1f1f; border: 1px solid #e3e6ea; "
    "border-radius: 10px; padding: 4px 10px; font-family: Consolas, monospace; "
    "font-size: 12px; font-weight: 600; }"
)

_STYLE_CLE = _STYLE_REGLAGES + c(
    "QLabel#alerte { color: #b3261e; background: #fce8e6; border-radius: 10px; "
    "padding: 8px 10px; font-size: 13px; }"
)

_STYLE_STATUT = _STYLE_REGLAGES + c(
    # cartes au fond legerement plus clair que la page, bordure fine
    "QFrame#carte { background: #ffffff; border: 1px solid #e3e6ea; border-radius: 20px; }"
    "QLabel#section { color: #686b6e; font-size: 12px; }"
    "QLabel#carte_titre { color: #444746; font-size: 12px; }"
    "QLabel#grand { font-size: 30px; font-weight: 600; color: #1f1f1f; }"
    "QLabel#sous { color: #686b6e; font-size: 12px; }"
    "QLabel#modele_nom { color: #1f1f1f; font-size: 13px; font-weight: 600; }"
    "QLabel#modele_id { color: #686b6e; font-size: 10px; }"
    "QLabel#texte_acces { color: #1f1f1f; font-size: 13px; font-weight: 600; }"
    "QLabel#pastille_info { color: #444746; background: #f0f2f5; border: 1px solid #e3e6ea; "
    "border-radius: 11px; padding: 4px 10px; font-size: 12px; }"
    "QLabel#pastille_ok { color: #146c2e; background: #e6f4ea; border-radius: 11px; "
    "padding: 4px 10px; font-size: 12px; font-weight: 600; }"
    "QLabel#pastille_ko { color: #b3261e; background: #fce8e6; border-radius: 11px; "
    "padding: 4px 10px; font-size: 12px; font-weight: 600; }"
    "QLabel#pastille_attente { color: #8a5a00; background: #fef3d9; border-radius: 11px; "
    "padding: 4px 10px; font-size: 12px; font-weight: 600; }"
    "QLabel#acces_ok { color: #146c2e; font-size: 14px; font-weight: 700; }"
    "QLabel#acces_ko { color: #b3261e; font-size: 14px; font-weight: 700; }"
    "QLabel#acces_attente { color: #8a5a00; font-size: 14px; font-weight: 700; }"
    "QLabel#alerte { color: #b3261e; background: #fce8e6; border-radius: 12px; "
    "padding: 10px 12px; font-size: 13px; }"
    "QFrame#filet { background: #e3e6ea; border: none; }"
    "QProgressBar { background: #e3e6ea; border: none; border-radius: 3px; "
    "min-height: 5px; max-height: 5px; }"
    "QProgressBar::chunk { background: #3a6fd8; border-radius: 3px; }"
    "QProgressBar#moyen::chunk { background: #f9ab00; }"
    "QProgressBar#bas::chunk { background: #d93025; }"
)


def _onglet(layout, titre="", description=""):
    """Page de reglages : un titre et une phrase d'aide au-dessus du contenu."""
    page = QWidget()
    page.setObjectName("page")
    layout.setContentsMargins(4, 4, 4, 4)
    if titre:
        entete = QVBoxLayout()
        entete.setSpacing(2)
        t = QLabel(titre)
        t.setObjectName("page_titre")
        entete.addWidget(t)
        if description:
            d = QLabel(description)
            d.setObjectName("page_desc")
            d.setWordWrap(True)
            entete.addWidget(d)
        layout.insertLayout(0, entete)
        layout.insertSpacing(1, 6)
    else:
        layout.setContentsMargins(4, 12, 4, 4)
    page.setLayout(layout)
    return page


_STYLE_COLAB = _STYLE_REGLAGES + c(
    "QScrollArea, QScrollArea > QWidget#qt_scrollarea_viewport, QWidget#contenu "
    "{ background: transparent; border: none; }"
    "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
    "QScrollBar::handle:vertical { background: #d5d9de; border-radius: 4px; min-height: 32px; }"
    "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
    "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
    "QFrame#carte { background: #ffffff; border: 1px solid #e3e6ea; border-radius: 20px; }"
    "QFrame#carte QLabel { background: transparent; }"
    "QLabel#numero { background: #f0f2f5; color: #444746; border-radius: 13px; "
    "font-size: 13px; font-weight: 600; }"
    "QLabel#numero[etat=\"actif\"] { background: #3a6fd8; color: #ffffff; }"
    "QLabel#numero[etat=\"fait\"] { background: #e6f4ea; color: #146c2e; }"
    "QLabel#carte_titre { font-size: 15px; font-weight: 600; }"
    "QLabel#aide { color: #686b6e; font-size: 12px; }"
    "QLabel#pastille { color: #444746; background: #f0f2f5; border-radius: 12px; "
    "padding: 5px 12px; font-size: 12px; font-weight: 600; }"
    "QLabel#pastille[etat=\"actif\"] { color: #1f4fb4; background: #e4ecfb; }"
    "QLabel#pastille[etat=\"fait\"] { color: #146c2e; background: #e6f4ea; }"
    "QLabel#pastille[etat=\"erreur\"] { color: #b3261e; background: #fce8e6; }"
    "QLabel#statut[etat=\"erreur\"] { color: #b3261e; }"
    "QProgressBar { min-height: 8px; max-height: 8px; border-radius: 4px; }"
    "QProgressBar::chunk { border-radius: 4px; }"
    "QPlainTextEdit#journal { font-family: Consolas, monospace; font-size: 11px; "
    "border-radius: 12px; }"
)


class _DialogueCarte(QDialog):
    """Fenetre en carte arrondie, comme la barre flottante de Sigma."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._glisse = None
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def showEvent(self, e):
        super().showEvent(e)
        transitions.ouvrir_en_fondu(self, 0)
        langue.traduire_interface(self)
        self.raise_()
        self.activateWindow()

    def _bouton(self, texte, genre):
        bouton = QPushButton(texte)
        bouton.setObjectName(genre)
        bouton.setCursor(Qt.PointingHandCursor)
        bouton.setMinimumHeight(36 if genre == "secondaire" else 38)
        return bouton

    def _bouton_choix(self, texte):
        bouton = QPushButton(texte)
        bouton.setCheckable(True)
        bouton.setProperty("choix", "true")
        bouton.setCursor(Qt.PointingHandCursor)
        bouton.setMinimumHeight(44)
        return bouton

    def _entete(self, racine, sous_titre):
        entete = QHBoxLayout()
        entete.setSpacing(12)
        logo = QLabel()
        pix = QPixmap(str(DOSSIER / "logo.png"))
        if not pix.isNull():
            dpr = self.devicePixelRatioF() or 1.0
            cote = int(round(42 * dpr))
            pix = pix.scaled(cote, cote, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pix.setDevicePixelRatio(dpr)
            logo.setPixmap(pix)
        entete.addWidget(logo)
        titres = QVBoxLayout()
        titres.setSpacing(0)
        titre = QLabel("Sigma")
        titre.setObjectName("titre")
        sous = QLabel(sous_titre)
        sous.setObjectName("sous_titre")
        titres.addWidget(titre)
        titres.addWidget(sous)
        entete.addLayout(titres)
        entete.addStretch(1)
        racine.addLayout(entete)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(MARGE, MARGE, -MARGE, -MARGE)
        p.setPen(Qt.NoPen)
        for i in range(12, 0, -1):
            p.setBrush(ombre())
            p.drawRoundedRect(r.adjusted(-i, -i + 4, i, i + 4), RAYON + i, RAYON + i)
        p.setBrush(QColor(FOND_PAGE))
        p.setPen(QPen(contour(), 1))
        p.drawRoundedRect(r, RAYON, RAYON)
        lueur(p, r, RAYON)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._glisse = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._glisse is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._glisse)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._glisse = None
        super().mouseReleaseEvent(e)


class DialogueAide(_DialogueCarte):
    """Liste des raccourcis clavier (touche ? dans le champ vide, ou menu)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Sigma {VERSION} — Raccourcis clavier")
        self.setStyleSheet(_STYLE_AIDE)
        self.resize(600, 620)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(10)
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
        rangee.setContentsMargins(8, 2, 8, 2)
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
        return [self.tableau.item(i).data(Qt.UserRole) or ""
                for i in range(self.tableau.count())]


class DialogueReglages(_DialogueCarte):
    """Fenetre de reglages : modele, envoi en ligne, confidentialite, systeme, MCP."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.setWindowTitle(f"Sigma {VERSION} — Réglages")
        self.setStyleSheet(_STYLE_REGLAGES)
        self.resize(800, 580)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(10)
        self._entete(racine, "Réglages")
        onglets = QTabWidget()
        self.onglets = onglets
        pages = (
            (self._page_modele(), "Modèle et envoi",
             "Configurez les modèles d'IA, le contexte et la recherche web."),
            (self._page_confidentialite(), "Confidentialité",
             "Ce qui reste sur cet ordinateur et ce qui peut partir en ligne."),
            (self._page_systeme(), "Système",
             "Langue, thème, démarrage et mises à jour."),
            (self._page_mcp(), "MCP",
             "Outils externes, appelés seulement après ton accord."),
            (self._page_mode(), "Mode",
             "Choisis la façon dont Sigma travaille."),
            (self._page_voix(), "Voix",
             "Dictée et lecture à voix haute, en local."),
        )
        for page, titre, description in pages:
            onglets.addTab(_onglet(page, titre, description), titre)
        onglets.tabBar().hide()   # la navigation est la barre laterale (icones + texte)
        corps = QHBoxLayout()
        corps.setSpacing(14)
        corps.addWidget(self._construire_barre_laterale())
        corps.addWidget(onglets, 1)
        racine.addLayout(corps, 1)
        ligne = QHBoxLayout()
        ligne.addStretch(1)
        bouton = self._bouton("Fermer", "secondaire")
        bouton.clicked.connect(self.accept)
        ligne.addWidget(bouton)
        racine.addLayout(ligne)
        self._fixer_ordre_tabulation()

    def _fixer_ordre_tabulation(self):
        """Tab : la barre laterale, puis les champs de la page, puis retour a la barre."""
        focus = []
        for i in range(self.onglets.count()):
            page = self.onglets.widget(i)
            for widget in page.findChildren(QWidget):
                if widget.focusPolicy() == Qt.NoFocus:
                    continue
                if widget.__class__.__name__ in (
                        "QLineEdit", "QPlainTextEdit", "QComboBox", "QCheckBox",
                        "QPushButton", "QListWidget", "QSpinBox"):
                    focus.append(widget)
        focus.insert(0, self.barre_laterale)
        for a, b in zip(focus, focus[1:]):
            self.setTabOrder(a, b)

    def _construire_barre_laterale(self):
        """Liste verticale : une icone et un texte par page, la page active est surlignee."""
        barre = QListWidget()
        barre.setObjectName("barre_laterale")
        barre.setFixedWidth(176)
        barre.setIconSize(QSize(20, 20))
        barre.setFocusPolicy(Qt.StrongFocus)
        barre.setAccessibleName("Pages des réglages")
        barre.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for nom in icones.NOMS[: self.onglets.count()]:
            barre.addItem(QListWidgetItem())
        self.barre_laterale = barre
        barre.setCurrentRow(0)
        barre.currentRowChanged.connect(self._page_choisie)
        self.onglets.currentChanged.connect(barre.setCurrentRow)
        barre.currentRowChanged.connect(lambda _i: self._synchroniser_barre())
        self._synchroniser_barre()
        return barre

    def _page_choisie(self, i):
        if i >= 0:
            self.onglets.setCurrentIndex(i)

    def _synchroniser_barre(self):
        """Textes (traduits) et icones de la barre laterale, d'apres les onglets."""
        for i in range(self.onglets.count()):
            item = self.barre_laterale.item(i)
            item.setText(self.onglets.tabText(i))
            item.setIcon(icones.icone(icones.NOMS[i], c("#1f4fb4") if i == self.onglets.currentIndex()
                                      else c("#686b6e")))
            item.setToolTip(self.onglets.tabText(i))
            item.setSizeHint(QSize(150, 42))
        self.barre_laterale.setAccessibleDescription(
            f"{self.onglets.count()} pages : " + ", ".join(
                self.onglets.tabText(i) for i in range(self.onglets.count())))

    def showEvent(self, e):
        super().showEvent(e)
        self._synchroniser_barre()   # apres la traduction de l'interface

    # ---------- onglet 1 ----------
    def _page_modele(self):
        page = QVBoxLayout()
        form = QFormLayout()
        self.combo_local = QComboBox()
        noms = list(getattr(self.fen, "_modeles", []) or [])
        if self.fen.modele and self.fen.modele not in noms:
            noms.insert(0, self.fen.modele)
        self.combo_local.addItems(noms)
        self.combo_local.setCurrentText(str(self.fen.modele or ""))
        self.combo_local.currentTextChanged.connect(
            lambda nom: nom and self.fen.choisir_modele(nom))
        form.addRow("Modèle local :", self.combo_local)

        self.combo_en_ligne = QComboBox()
        for mode in MODES:
            self.combo_en_ligne.addItem(LIBELLES_EN_LIGNE[mode], mode)
        idx = self.combo_en_ligne.findData(getattr(self.fen, "mode_en_ligne", "auto"))
        if idx >= 0:
            self.combo_en_ligne.setCurrentIndex(idx)
        self.combo_en_ligne.currentIndexChanged.connect(
            lambda _i: self.fen.choisir_en_ligne(self.combo_en_ligne.currentData()))
        form.addRow("Modèle en ligne :", self.combo_en_ligne)

        self.combo_niveau = QComboBox()
        for cle, cfg in NIVEAUX.items():
            self.combo_niveau.addItem(cfg["libelle"], cle)
        idx = self.combo_niveau.findData(getattr(self.fen, "niveau_contexte", NIVEAU_DEFAUT))
        if idx >= 0:
            self.combo_niveau.setCurrentIndex(idx)
        self.combo_niveau.currentIndexChanged.connect(
            lambda _i: self.fen.choisir_niveau(self.combo_niveau.currentData()))
        form.addRow("Contexte en ligne :", self.combo_niveau)

        self.case_notes = QCheckBox("Joindre mes notes pertinentes (Medium et High)")
        self.case_notes.setChecked(bool(getattr(self.fen, "notes_en_ligne", False)))
        self.case_notes.toggled.connect(
            lambda actif: self.fen.basculer_notes_en_ligne(bool(actif)))
        form.addRow("", self.case_notes)

        self.combo_web = QComboBox()
        for mode, libelle in (("auto", "Automatique"), ("toujours", "Toujours"),
                              ("jamais", "Jamais")):
            self.combo_web.addItem(libelle, mode)
        idx = self.combo_web.findData(getattr(self.fen, "mode_web", "auto"))
        if idx >= 0:
            self.combo_web.setCurrentIndex(idx)
        self.combo_web.currentIndexChanged.connect(
            lambda _i: self.fen.choisir_web(self.combo_web.currentData()))
        form.addRow("Recherche web :", self.combo_web)
        page.addLayout(form)

        packs_titre = QLabel("Packs optionnels (téléchargés seulement à la demande)")
        packs_titre.setStyleSheet("font-weight: 600; margin-top: 8px;")
        page.addWidget(packs_titre)
        self.case_hors_ligne = QCheckBox(
            "Mode hors-ligne (secours local : llama.cpp + gemma-3-1b-it, ~850 Mo)")
        self.case_hors_ligne.setChecked(bool(getattr(self.fen, "mode_hors_ligne", False)))
        self.case_hors_ligne.toggled.connect(
            lambda actif: self.fen.activer_hors_ligne(bool(actif)))
        page.addWidget(self.case_hors_ligne)
        self.etat_pack_hors_ligne = QLabel(
            "Secours local : installé." if packs.hors_ligne_installe()
            else "Secours local : non installé (Colab et NVIDIA NIM fonctionnent sans lui).")
        self.etat_pack_hors_ligne.setWordWrap(True)
        page.addWidget(self.etat_pack_hors_ligne)
        ligne_secours = QHBoxLayout()
        self.btn_secours = self._bouton("Installer le secours local", "secondaire")
        self.btn_secours.setEnabled(not packs.hors_ligne_installe())
        self.btn_secours.clicked.connect(self._installer_secours)
        ligne_secours.addWidget(self.btn_secours)
        self.combo_pack_modele = QComboBox()
        for modele in modeles_locaux.MODELES:
            self.combo_pack_modele.addItem(f"{modele.nom} · {modele.taille}", modele.cle)
        ligne_secours.addWidget(self.combo_pack_modele)
        self.btn_pack_modele = self._bouton("Installer ce modèle local", "secondaire")
        self.btn_pack_modele.setToolTip("Télécharge llama.cpp si besoin, puis le modèle choisi.")
        self.btn_pack_modele.clicked.connect(self._installer_modele_local)
        ligne_secours.addWidget(self.btn_pack_modele)
        page.addLayout(ligne_secours)

        ligne = QHBoxLayout()
        self.btn_statut = self._bouton("Quota && statut NVIDIA…", "secondaire")
        self.btn_statut.clicked.connect(self._statut_nim)
        ligne.addWidget(self.btn_statut)
        ligne.addStretch(1)
        page.addLayout(ligne)
        page.addStretch(1)
        return page

    def _statut_nim(self):
        self.accept()
        self.fen.afficher_statut_nim()

    # ---------- onglet 2 ----------
    def _page_confidentialite(self):
        page = QVBoxLayout()
        etat = "regex + pack renforcé piily-small" if filtre_pii.disponible() \
            else "regex seule (zéro Mo, toujours active)"
        info = QLabel(f"Filtre de données personnelles : {etat}.\n"
                      "La regex ne demande aucun téléchargement. Le pack renforcé "
                      "est facultatif et se trouve ci-dessous, dans les réglages avancés.")
        info.setWordWrap(True)
        page.addWidget(info)
        self.case_filtre_pii = QCheckBox(
            "Utiliser le pack renforcé en plus de la regex (noms, adresses, numéros)")
        self.case_filtre_pii.setChecked(
            str(self.fen.reglages.value("filtre_pii", True)).lower() in ("true", "1"))
        self.case_filtre_pii.toggled.connect(
            lambda actif: self._basculer_filtre(bool(actif)))
        page.addWidget(self.case_filtre_pii)

        avance = QLabel("Réglages avancés — pack Confidentialité renforcée (~107 Mo)")
        avance.setStyleSheet("font-weight: 600; margin-top: 8px;")
        page.addWidget(avance)
        self.label_pack_pii = QLabel(
            "Pack installé." if packs.confidentialite_installe()
            else "Non installé : installe-le seulement si tu veux détecter les noms "
                 "et adresses sans format (piily-small ONNX, ~107 Mo).")
        self.label_pack_pii.setWordWrap(True)
        page.addWidget(self.label_pack_pii)
        self.btn_pack_pii = self._bouton(
            "Installer le pack Confidentialité renforcée (~107 Mo)", "secondaire")
        self.btn_pack_pii.setEnabled(not packs.confidentialite_installe())
        self.btn_pack_pii.clicked.connect(self._installer_pack_pii)
        page.addWidget(self.btn_pack_pii, alignment=Qt.AlignLeft)

        form = QFormLayout()
        self.champ_cle = QLineEdit()
        self.champ_cle.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        actuelle = securite.reveler(str(self.fen.reglages.value("nim_api_key", "") or ""))
        self.champ_cle.setPlaceholderText("vide pour effacer")
        self.champ_cle.setText(actuelle)
        form.addRow("Clé API NVIDIA :", self.champ_cle)
        page.addLayout(form)
        self.btn_enregistrer_cle = self._bouton("Enregistrer la clé", "primaire")
        self.btn_enregistrer_cle.clicked.connect(self._enregistrer_cle)
        page.addWidget(self.btn_enregistrer_cle, alignment=Qt.AlignLeft)
        self.label_cle = QLabel("")
        page.addWidget(self.label_cle)
        avert = QLabel(f"Confidentialité : {routeur_nim.AVERTISSEMENT}")
        avert.setWordWrap(True)
        page.addWidget(avert)
        page.addStretch(1)
        return page

    def _basculer_filtre(self, actif):
        self.fen.reglages.setValue("filtre_pii", bool(actif))
        import filtre_sensible
        filtre_sensible.activer_modele_pii(bool(actif))

    def _installer_secours(self):
        self.btn_secours.setEnabled(False)
        self.etat_pack_hors_ligne.setText(
            "Téléchargement lancé — suivi dans la barre d'état de Sigma.")
        def fin(ok, message):
            self.etat_pack_hors_ligne.setText(
                "Secours local : installé." if ok else f"Échec : {message}")
            self.btn_secours.setEnabled(not ok)
        self.fen.lancer_pack("hors_ligne", suite=fin)

    def _installer_modele_local(self):
        cle = self.combo_pack_modele.currentData()
        if not cle:
            return
        self.btn_pack_modele.setEnabled(False)
        self.etat_pack_hors_ligne.setText(
            "Téléchargement lancé — suivi dans la barre d'état de Sigma.")
        def fin(ok, message):
            self.etat_pack_hors_ligne.setText(
                "Modèle local et llama.cpp installés." if ok else f"Échec : {message}")
            self.btn_pack_modele.setEnabled(not ok)
            self.btn_secours.setEnabled(not packs.hors_ligne_installe())
        self.fen.lancer_pack("hors_ligne", suite=fin, modele=cle)

    def _installer_pack_pii(self):
        self.btn_pack_pii.setEnabled(False)
        self.label_pack_pii.setText(
            "Téléchargement lancé — suivi dans la barre d'état de Sigma.")
        def fin(ok, message):
            if ok:
                self.label_pack_pii.setText("Pack Confidentialité renforcée installé.")
                if self.case_filtre_pii.isChecked():
                    self._basculer_filtre(True)
            else:
                self.label_pack_pii.setText(f"Échec : {message}")
                self.btn_pack_pii.setEnabled(True)
        self.fen.lancer_pack("confidentialite", suite=fin)

    def _enregistrer_cle(self):
        cle = self.champ_cle.text().strip()
        self.fen.reglages.setValue("nim_api_key", securite.proteger(cle))
        self.fen._cle_nim_invalide = False
        self.champ_cle.setText(cle)
        self.label_cle.setText("Clé enregistrée." if cle else "Clé effacée.")

    # ---------- onglet 3 ----------
    def _page_systeme(self):
        page = QVBoxLayout()
        form = QFormLayout()
        self.combo_langue = QComboBox()
        for code, nom in langue.LANGUES:
            self.combo_langue.addItem(nom, code)
        index = self.combo_langue.findData(langue.langue())
        if index >= 0:
            self.combo_langue.setCurrentIndex(index)
        self.combo_langue.currentIndexChanged.connect(self._changer_langue)
        form.addRow("Langue / Language", self.combo_langue)
        self.combo_theme = QComboBox()
        for code, nom in theme.CHOIX:
            self.combo_theme.addItem(nom, code)
        choix_theme = str(self.fen.reglages.value("theme", "sombre") or "sombre").lower()
        index = self.combo_theme.findData(choix_theme)
        if index >= 0:
            self.combo_theme.setCurrentIndex(index)
        self.combo_theme.currentIndexChanged.connect(self._changer_theme)
        form.addRow("Thème / Theme", self.combo_theme)
        self.case_maj_auto = QCheckBox("Vérifier les mises à jour au démarrage")
        self.case_maj_auto.setChecked(
            str(self.fen.reglages.value("maj_auto", True)).lower() in ("true", "1"))
        self.case_maj_auto.toggled.connect(
            lambda actif: self.fen.reglages.setValue("maj_auto", bool(actif)))
        form.addRow("", self.case_maj_auto)
        page.addLayout(form)
        self.btn_maj = self._bouton("Rechercher une mise à jour…", "secondaire")
        self.btn_maj.clicked.connect(self._verifier_maj)
        page.addWidget(self.btn_maj, alignment=Qt.AlignLeft)
        self.btn_verif = self._bouton("Vérifier l'installation…", "secondaire")
        self.btn_verif.setToolTip("Même contrôle que « sigma --verif » : lecture seule.")
        self.btn_verif.clicked.connect(self._verifier_installation)
        page.addWidget(self.btn_verif, alignment=Qt.AlignLeft)
        page.addWidget(QLabel(f"Version {VERSION} {langue.t('— dossier :')} {DOSSIER_APP}"))
        page.addStretch(1)
        return page

    def _page_voix(self):
        """Dictee et lecture : tout reste sur la machine, aucun audio n'est ecrit sur le disque."""
        import voix
        page = QVBoxLayout()
        note = QLabel("La voix reste sur cet ordinateur : aucun son n'est enregistré dans un "
                      "fichier ni envoyé en ligne, même si le mode en ligne est actif.")
        note.setWordWrap(True)
        page.addWidget(note)
        self.case_dictee = QCheckBox("Dictée vocale (micro, Ctrl+Maj+Espace)")
        self.case_dictee.setChecked(
            str(self.fen.reglages.value("voix_dictee", True)).lower() in ("true", "1"))
        self.case_lecture = QCheckBox("Lecture à voix haute de la réponse (voix neuronale locale)")
        self.case_lecture.setChecked(
            str(self.fen.reglages.value("voix_lecture", False)).lower() in ("true", "1"))
        for case, cle in ((self.case_dictee, "voix_dictee"), (self.case_lecture, "voix_lecture")):
            case.toggled.connect(lambda actif, k=cle: self._regler_voix(k, actif))
            page.addWidget(case)
        ok, raison = voix.disponibilite()
        lecture_ok, raison_lecture = voix.lecture_disponible()
        self.etat_voix = QLabel("Dictée : prête." if ok else raison)
        self.etat_voix.setWordWrap(True)
        page.addWidget(self.etat_voix)
        self.etat_lecture = QLabel("Lecture : prête." if lecture_ok else raison_lecture)
        self.etat_lecture.setWordWrap(True)
        page.addWidget(self.etat_lecture)
        etat_pack = ("Pack Voix : installé." if packs.voix_installe()
                     else "Pack Voix (~300 Mo) : non installé. Il se télécharge "
                          "automatiquement au premier clic sur Lire ou le micro.")
        self.etat_pack_voix = QLabel(etat_pack)
        self.etat_pack_voix.setWordWrap(True)
        page.addWidget(self.etat_pack_voix)
        page.addStretch(1)
        return page

    def _regler_voix(self, cle, actif):
        self.fen.reglages.setValue(cle, bool(actif))
        self.fen.reglages.sync()
        if hasattr(self.fen, "maj_voix"):
            self.fen.maj_voix()

    def _changer_langue(self, _index=None):
        code = self.combo_langue.currentData()
        if not code or code == langue.langue():
            return
        langue.choisir(code, self.fen.reglages)
        self.accept()
        langue.relancer()

    def _changer_theme(self, _index=None):
        code = self.combo_theme.currentData()
        if not code:
            return
        actuel = str(self.fen.reglages.value("theme", "sombre") or "sombre").lower()
        if code == actuel:
            return
        self.fen.reglages.setValue("theme", code)
        self.fen.reglages.sync()
        self.accept()
        langue.relancer()

    def _verifier_installation(self):
        self.accept()
        self.fen.verifier_installation()

    def _verifier_maj(self):
        self.accept()
        self.fen.verifier_maj(True)

    # ---------- onglet Mode ----------
    def _page_mode(self):
        import modes
        fen = self.fen
        page = QVBoxLayout()
        intro = QLabel(
            "Chaque mode s'ajoute au comportement normal : filtre des données personnelles, "
            "règle local/en ligne et confirmations restent obligatoires.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        form = QFormLayout()
        self.choix_mode = QComboBox()
        for m in modes.MODES:
            self.choix_mode.addItem(modes.LIBELLES[m], m)
            if not fen.mode_disponible(m):
                self.choix_mode.model().item(self.choix_mode.count() - 1).setEnabled(False)
        self.choix_mode.setCurrentIndex(max(0, modes.MODES.index(fen.mode)))
        self.choix_mode.setEnabled(not fen.verrou("mode"))
        self.choix_mode.activated.connect(self._changer_mode)
        form.addRow("Mode", self.choix_mode)
        self.etiquette_mode = QLabel(modes.DESCRIPTIONS[fen.mode])
        self.etiquette_mode.setWordWrap(True)
        form.addRow("", self.etiquette_mode)
        ligne = QHBoxLayout()
        self.champ_coding = QLineEdit(fen.dossier_coding or "")
        self.champ_coding.setReadOnly(True)
        self.champ_coding.setPlaceholderText("Aucun dossier choisi")
        ligne.addWidget(self.champ_coding, 1)
        self.btn_coding = self._bouton("Choisir…", "secondaire")
        self.btn_coding.clicked.connect(self._choisir_coding)
        self.btn_coding.setEnabled(not fen.verrou("dossier_coding"))
        ligne.addWidget(self.btn_coding)
        form.addRow("Dossier coding", ligne)
        self.case_apprentissage = QCheckBox("Autoriser les leçons (Apprentissage)")
        self.case_apprentissage.setChecked(bool(fen.apprentissage_actif))
        self.case_apprentissage.setEnabled(not fen.verrou("apprentissage"))
        self.case_apprentissage.toggled.connect(lambda a: fen.basculer_apprentissage(bool(a)))
        form.addRow("", self.case_apprentissage)
        self.spin_etapes = QSpinBox()
        self.spin_etapes.setRange(modes.ETAPES_MIN, modes.ETAPES_MAX)
        self.spin_etapes.setValue(fen.etapes_agent)
        self.spin_etapes.valueChanged.connect(fen.regler_etapes_agent)
        form.addRow("Étapes de l'agent", self.spin_etapes)
        page.addLayout(form)
        if fen.verrouille_liste():
            note = QLabel("Verrouillé par l'entreprise : " + ", ".join(fen.verrouille_liste()))
            note.setWordWrap(True)
            page.addWidget(note)
        page.addStretch(1)
        return page

    def _changer_mode(self, _index):
        import modes
        voulu = self.choix_mode.currentData()
        if voulu != self.fen.mode and not self.fen.changer_mode(voulu):
            self.choix_mode.setCurrentIndex(modes.MODES.index(self.fen.mode))
        self.etiquette_mode.setText(modes.DESCRIPTIONS[self.fen.mode])
        langue.traduire_interface(self)

    def _choisir_coding(self):
        dossier = QFileDialog.getExistingDirectory(self, "Dossier de travail du mode coding",
                                                   self.fen.dossier_coding or "")
        if dossier and self.fen.choisir_dossier_coding(dossier):
            self.champ_coding.setText(self.fen.dossier_coding)

    # ---------- onglet 4 ----------
    def _page_mcp(self):
        page = QVBoxLayout()
        intro = QLabel(
            "Serveurs MCP locaux (stdio) ou distants (HTTPS, liste blanche d'hôtes). "
            "Aucun serveur n'est lancé au démarrage.\n"
            "Chaque appel d'outil demande ta confirmation et est noté dans le journal local.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.liste_mcp = QListWidget()
        self._remplir_mcp()
        page.addWidget(self.liste_mcp)
        config = QLabel(f"Configuration : {mcp.CONFIG}  (modèle : mcp.exemple.json)")
        config.setWordWrap(True)
        page.addWidget(config)
        ligne = QHBoxLayout()
        self.btn_mcp_recharger = self._bouton("Recharger", "secondaire")
        self.btn_mcp_recharger.clicked.connect(self._remplir_mcp)
        self.btn_mcp_appeler = self._bouton("Appeler un outil MCP…", "primaire")
        self.btn_mcp_appeler.clicked.connect(self._ouvrir_mcp)
        ligne.addWidget(self.btn_mcp_recharger)
        ligne.addWidget(self.btn_mcp_appeler)
        ligne.addStretch(1)
        page.addLayout(ligne)
        page.addStretch(1)
        return page

    def _remplir_mcp(self):
        self.liste_mcp.clear()
        serveurs = mcp.lire_config()
        if not serveurs:
            self.liste_mcp.addItem("Aucun serveur configuré (copie mcp.exemple.json vers mcp.json).")
            langue.traduire_interface(self)
            return
        for nom, cfg in serveurs.items():
            outils = cfg.get("outils")
            detail = (f"outils autorisés : {', '.join(outils)}" if outils
                      else "tous les outils (avec accord)")
            if mcp.est_distant(cfg):
                hote = mcp.hote_serveur(cfg) or "hôte inconnu"
                self.liste_mcp.addItem(f"{nom} — HTTPS {hote} ({detail})")
            else:
                arguments = " ".join(cfg.get("arguments") or [])
                self.liste_mcp.addItem(
                    f"{nom} — {cfg.get('commande', '?')} {arguments} ({detail})")
        langue.traduire_interface(self)

    def _ouvrir_mcp(self):
        self.accept()
        self.fen.ouvrir_mcp()


class DialogueCle(_DialogueCarte):
    """Saisie de la cle API NVIDIA, dans le style de la barre flottante."""

    def __init__(self, fen, apres=None):
        super().__init__(fen)
        self.fen = fen
        self.apres = apres
        self.setWindowTitle(f"Sigma {VERSION} — Clé API NVIDIA")
        self.setStyleSheet(_STYLE_CLE)
        self.resize(560, 400)
        actuelle = securite.reveler(
            str(fen.reglages.value("nim_api_key", "") or ""))
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(10)
        self._entete(racine, "Clé API NVIDIA")
        intro = QLabel(
            "Crée une clé sur build.nvidia.com, puis colle-la ici. "
            "Elle est chiffrée sur cet ordinateur et n'apparaît jamais dans les journaux.")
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


class DialogueStatut(_DialogueCarte):
    """Quota et statut NVIDIA : jauge de debit, compteur du jour, API et modeles."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self._etat = None
        self.setWindowTitle(f"Sigma {VERSION} — Quota et statut NVIDIA")
        self.setStyleSheet(_STYLE_STATUT)
        self.resize(760, 690)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 16, MARGE + 24, MARGE + 12)
        racine.setSpacing(12)
        self._entete(racine, "Quota et statut NVIDIA")

        # Corps : a gauche le debit par minute, a droite le jour et l'API
        corps = QHBoxLayout()
        corps.setSpacing(12)

        # Debit par minute : jauge circulaire
        carte_minute = QFrame()
        carte_minute.setObjectName("carte")
        gauche = QVBoxLayout(carte_minute)
        gauche.setContentsMargins(18, 16, 18, 16)
        gauche.setSpacing(8)
        titre_minute = QLabel("Débit par minute")
        titre_minute.setObjectName("carte_titre")
        gauche.addWidget(titre_minute)
        gauche.addStretch(1)
        self.barre_minute = Jauge()
        gauche.addWidget(self.barre_minute, 0, Qt.AlignHCenter)
        gauche.addStretch(1)
        self.dispo_minute = QLabel("—")
        self.dispo_minute.setObjectName("pastille_info")
        self.dispo_minute.setAlignment(Qt.AlignCenter)
        gauche.addWidget(self.dispo_minute, 0, Qt.AlignHCenter)
        self.valeur_minute = QLabel("—")
        self.valeur_minute.hide()
        self.sous_minute = QLabel("requêtes restantes")
        self.sous_minute.hide()
        corps.addWidget(carte_minute, 1)

        # Colonne droite : aujourd'hui, puis API NVIDIA
        droite = QVBoxLayout()
        droite.setSpacing(12)

        carte_jour = QFrame()
        carte_jour.setObjectName("carte")
        jour = QVBoxLayout(carte_jour)
        jour.setContentsMargins(18, 16, 18, 16)
        jour.setSpacing(6)
        titre_jour = QLabel("Aujourd'hui (heure du Pacifique)")
        titre_jour.setObjectName("carte_titre")
        jour.addWidget(titre_jour)
        self.valeur_jour = QLabel("—")
        self.valeur_jour.setObjectName("grand")
        jour.addWidget(self.valeur_jour)
        self.texte_jour = QLabel("appels effectués")
        self.texte_jour.setObjectName("sous")
        jour.addWidget(self.texte_jour)
        ligne_jour = QHBoxLayout()
        ligne_jour.setSpacing(8)
        self.sous_jour = QLabel("")
        self.sous_jour.setObjectName("pastille_info")
        self.sous_jour.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        ligne_jour.addWidget(self.sous_jour)
        self.barre_jour = QProgressBar()
        self.barre_jour.setTextVisible(False)
        self.barre_jour.setRange(0, 100)
        self.barre_jour.setValue(0)
        ligne_jour.addWidget(self.barre_jour, 1)
        jour.addLayout(ligne_jour)
        droite.addWidget(carte_jour)

        carte_api = QFrame()
        carte_api.setObjectName("carte")
        api = QVBoxLayout(carte_api)
        api.setContentsMargins(18, 14, 18, 14)
        api.setSpacing(8)
        ligne_api = QHBoxLayout()
        ligne_api.setSpacing(8)
        titre_api = QLabel("API NVIDIA")
        titre_api.setObjectName("carte_titre")
        ligne_api.addWidget(titre_api)
        ligne_api.addStretch(1)
        self.pastille = QLabel("Vérification…")
        self.pastille.setObjectName("pastille_attente")
        ligne_api.addWidget(self.pastille)
        api.addLayout(ligne_api)
        statut = QHBoxLayout()
        statut.setSpacing(8)
        self.icone_acces = QLabel("•")
        self.icone_acces.setObjectName("acces_attente")
        statut.addWidget(self.icone_acces)
        self.texte_acces = QLabel("Test de la clé API et de l'accès NVIDIA en cours…")
        self.texte_acces.setObjectName("texte_acces")
        self.texte_acces.setWordWrap(True)
        statut.addWidget(self.texte_acces, 1)
        api.addLayout(statut)
        self.label_verif = QLabel("")
        self.label_verif.setObjectName("sous")
        api.addWidget(self.label_verif)
        droite.addWidget(carte_api)
        droite.addStretch(1)
        corps.addLayout(droite, 1)
        racine.addLayout(corps, 1)

        self.alerte = QLabel()
        self.alerte.setObjectName("alerte")
        self.alerte.setWordWrap(True)
        self.alerte.hide()
        racine.addWidget(self.alerte)

        # Modeles en ligne : trois petites cartes cote a cote
        titre_modeles = QLabel("Modèles en ligne")
        titre_modeles.setObjectName("section")
        racine.addWidget(titre_modeles)
        rangee = QHBoxLayout()
        rangee.setSpacing(12)
        for categorie in ("profond", "generaliste", "rapide"):
            carte = QFrame()
            carte.setObjectName("carte")
            v = QVBoxLayout(carte)
            v.setContentsMargins(14, 10, 14, 10)
            v.setSpacing(2)
            nom = QLabel(routeur_nim.NOMS_COURTS.get(categorie, categorie))
            nom.setObjectName("modele_nom")
            v.addWidget(nom)
            identifiant = QLabel(routeur_nim.modele_pour(categorie))
            identifiant.setObjectName("modele_id")
            identifiant.setWordWrap(True)
            v.addWidget(identifiant)
            rangee.addWidget(carte, 1)
        racine.addLayout(rangee)

        # Pied : filet fin, Actualiser a gauche, Fermer a droite
        filet = QFrame()
        filet.setObjectName("filet")
        filet.setFixedHeight(1)
        racine.addWidget(filet)
        pied = QHBoxLayout()
        self.btn_actualiser = self._bouton("Actualiser", "secondaire")
        self.btn_actualiser.clicked.connect(self._charger)
        self.btn_fermer = self._bouton("Fermer", "primaire")
        self.btn_fermer.clicked.connect(self.accept)
        pied.addWidget(self.btn_actualiser)
        pied.addStretch(1)
        pied.addWidget(self.btn_fermer)
        racine.addLayout(pied)

    @staticmethod
    def _appliquer(widget, nom):
        widget.setObjectName(nom)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    @staticmethod
    def _regler_barre(barre, restant, limite):
        if isinstance(barre, Jauge):
            part = (restant / limite) if limite else 0
            barre.regler(f"{restant} / {limite}", langue.t("requêtes restantes"), part)
            return
        if limite >= 10**8:
            barre.hide()
            return
        barre.setRange(0, max(1, int(limite)))
        barre.setValue(max(0, min(int(limite), int(restant))))
        part = restant / limite if limite else 0
        nom = "bas" if restant <= 0 else ("moyen" if part <= 0.25 else "")
        DialogueStatut._appliquer(barre, nom)

    def showEvent(self, e):
        super().showEvent(e)
        self._charger()

    def _charger(self):
        etat = self.fen.quota_nim.etat()
        self._etat = etat
        self._afficher_etat(etat)
        self._appliquer(self.pastille, "pastille_attente")
        self.pastille.setText("Vérification…")
        self._appliquer(self.icone_acces, "acces_attente")
        self.icone_acces.setText("•")
        self.texte_acces.setText("Test de la clé API et de l'accès NVIDIA en cours…")
        self.label_verif.setText("Dernière vérification : en cours…")
        cle = self.fen.cle_nim()

        def fini(resultat, erreur):
            if erreur is not None:
                self._afficher_acces(False, messages_erreur.lisible(erreur))
            else:
                ok, message = resultat
                self._afficher_acces(bool(ok), str(message))

        en_fond.lancer(lambda: routeur_nim.tester_disponibilite_nim(cle), fini, self)

    def _afficher_etat(self, etat):
        self.valeur_minute.setText(f"{etat.rpm_restant} / {etat.rpm_limite}")
        part = (etat.rpm_restant / etat.rpm_limite) if etat.rpm_limite else 0
        self.barre_minute.regler(self.valeur_minute.text(), langue.t("requêtes restantes"), part)
        pourcentage = int(round(part * 100))
        self.dispo_minute.setText(f"✓  {pourcentage}% " + langue.t("disponible"))
        if etat.rpd_limite >= 10**8:
            self.valeur_jour.setText(str(etat.rpd_utilise))
            self.texte_jour.setText("appels effectués")
            self.sous_jour.setText("∞  " + langue.t("Plafond journalier illimité"))
        else:
            self.valeur_jour.setText(f"{etat.rpd_restant} / {etat.rpd_limite}")
            self.texte_jour.setText("appels restants aujourd'hui")
            self.sous_jour.setText("appels restants aujourd'hui")
        self._regler_barre(self.barre_jour, etat.rpd_restant, etat.rpd_limite)
        if etat.raison_blocage:
            self.alerte.setText(etat.raison_blocage)
            self.alerte.show()
        else:
            self.alerte.hide()
        langue.traduire_interface(self)

    def _afficher_acces(self, ok, message):
        self._appliquer(self.pastille, "pastille_ok" if ok else "pastille_ko")
        self.pastille.setText("Accès OK" if ok else "Indisponible")
        self._appliquer(self.icone_acces, "acces_ok" if ok else "acces_ko")
        self.icone_acces.setText("✓" if ok else "✕")
        self.texte_acces.setText(message)
        self.label_verif.setText("Dernière vérification : à l'instant")
        langue.traduire_interface(self)


class DialogueAccueil(_DialogueCarte):
    """Accueil guidé au premier lancement, dans le style de la barre flottante."""

    ETAPES = ("Mode", "Clé API", "Notes", "MCP")
    _PAGES = {
        "Mode": "_page_mode",
        "Modèle": "_page_modele_local",
        "Clé API": "_page_cle",
        "Confidentialité": "_page_filtre",
        "Notes": "_page_notes",
        "MCP": "_page_mcp",
    }

    def __init__(self, fen, etapes=None):
        super().__init__(fen)
        self.fen = fen
        self.etapes = list(etapes) if etapes is not None else list(self.ETAPES)
        if not self.etapes:
            self.etapes = list(self.ETAPES)
        self.setWindowTitle(f"Sigma {VERSION} — Accueil")
        self.setStyleSheet(_STYLE_ACCUEIL)
        self.resize(620, 570)
        self._dl = None
        self._arret_dl = None
        self._timer_dl = QTimer(self)
        self._timer_dl.setInterval(150)
        self._timer_dl.timeout.connect(self._suivre_telechargement)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(10)
        self._entete(racine, "Bienvenue — quelques réglages de départ")

        self.label_etape = QLabel("")
        self.label_etape.setObjectName("etape")
        racine.addWidget(self.label_etape)

        self.pages = QStackedWidget()
        for nom in self.etapes:
            page = _onglet(getattr(self, self._PAGES[nom])())
            page.setObjectName("page")
            page.setAttribute(Qt.WA_TranslucentBackground)
            self.pages.addWidget(page)
        racine.addWidget(self.pages, 1)

        ligne = QHBoxLayout()
        self.bouton_passer = self._bouton("Passer", "secondaire")
        self.bouton_passer.clicked.connect(self.passer)
        self.bouton_precedent = self._bouton("Précédent", "secondaire")
        self.bouton_precedent.clicked.connect(self._precedent)
        self.bouton_suivant = self._bouton("Suivant", "primaire")
        self.bouton_suivant.clicked.connect(self._suivant)
        ligne.addWidget(self.bouton_passer)
        ligne.addStretch(1)
        ligne.addWidget(self.bouton_precedent)
        ligne.addWidget(self.bouton_suivant)
        racine.addLayout(ligne)
        self._afficher_etape()

    def _page_mode(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        ligne_langue = QHBoxLayout()
        ligne_langue.addWidget(QLabel("Langue / Language"))
        self.combo_langue = QComboBox()
        for code, nom in langue.LANGUES:
            self.combo_langue.addItem(nom, code)
        index = self.combo_langue.findData(langue.langue())
        if index >= 0:
            self.combo_langue.setCurrentIndex(index)
        self.combo_langue.currentIndexChanged.connect(self._changer_langue)
        ligne_langue.addWidget(self.combo_langue)
        ligne_langue.addStretch(1)
        page.addLayout(ligne_langue)
        intro = QLabel(
            "Comment Sigma doit-il répondre ? Tu pourras changer ce choix dans "
            "le menu → Modèle en ligne.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.choix_auto = self._bouton_choix(
            "Colab gratuit (Gemma 4 26B) et NVIDIA NIM automatiquement (recommandé)")
        self.choix_demander = self._bouton_choix("Utiliser un modèle en ligne après mon accord")
        self.choix_local = self._bouton_choix(
            "Mode hors-ligne (installe le secours local ~850 Mo si besoin)")
        self._modes = {self.choix_local: "jamais", self.choix_demander: "demander",
                       self.choix_auto: "auto"}
        self._groupe_modes = QButtonGroup(self)
        self._groupe_modes.setExclusive(True)
        mode = str(self.fen.reglages.value("en_ligne", "auto"))
        if mode not in MODES:
            mode = "auto"
        for bouton, valeur in self._modes.items():
            self._groupe_modes.addButton(bouton)
            bouton.setChecked(valeur == mode)
            page.addWidget(bouton)
        lien_colab = self._bouton("Configurer Colab gratuit (Gemma 4 26B)…", "secondaire")
        lien_colab.clicked.connect(
            lambda: getattr(self.fen, "ouvrir_colab", lambda: None)())
        page.addWidget(lien_colab, alignment=Qt.AlignLeft)
        aide = QLabel("La base fonctionne tout de suite avec Colab gratuit et NVIDIA NIM, "
                      "sans modèle local. Le filtre de données personnelles regex est actif "
                      "(zéro Mo). En mode hors-ligne, le secours local est téléchargé.")
        aide.setWordWrap(True)
        page.addWidget(aide)
        page.addStretch(1)
        return page

    def _page_modele_local(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        intro = QLabel(
            "Secours local (optionnel). Aucun modèle local n'est nécessaire : Colab "
            "gratuit (Gemma 4 26B) et NVIDIA NIM fonctionnent tout de suite. Choisis un "
            "modèle pour le hors-ligne puis clique sur Installer le secours local : "
            "Sigma télécharge llama.cpp et le modèle, et vérifie les fichiers. Tu peux "
            "ignorer cette étape.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        choisi = modeles_locaux.lire_choix()
        self._groupe_modeles = QButtonGroup(self)
        self._groupe_modeles.setExclusive(True)
        self._choix_modeles = []
        for modele in modeles_locaux.MODELES:
            texte = f"{modele.nom} · {modele.taille}"
            if modele.note:
                texte += f" · {modele.note}"
            if modeles_locaux.est_present(modele):
                texte += " · installé"
            bouton = self._bouton_choix(texte)
            self._groupe_modeles.addButton(bouton)
            self._choix_modeles.append((bouton, modele))
            bouton.toggled.connect(lambda _actif: self._maj_modele())
            page.addWidget(bouton)
        if not any(b.isChecked() for b, _m in self._choix_modeles):
            for bouton, modele in self._choix_modeles:
                if modele.fichier == choisi:
                    bouton.setChecked(True)
                    break
            else:
                self._choix_modeles[0][0].setChecked(True)
        self.label_modele = QLabel("")
        self.label_modele.setWordWrap(True)
        page.addWidget(self.label_modele)
        self.barre_modele = BarreGoogle()
        self.barre_modele.setRange(0, 100)
        self.barre_modele.setValue(0)
        self.barre_modele.hide()
        page.addWidget(self.barre_modele)
        self.btn_telecharger = self._bouton("Installer le secours local", "secondaire")
        self.btn_telecharger.clicked.connect(self._telecharger_modele)
        page.addWidget(self.btn_telecharger, alignment=Qt.AlignLeft)
        note_colab = QLabel(
            "Autre choix : Gemma 4 26B A4B sur une session Colab gratuite, sans "
            "téléchargement sur ce PC (il faut Internet et un compte Google).")
        note_colab.setWordWrap(True)
        page.addWidget(note_colab)
        self.btn_colab = self._bouton("Utiliser Colab (gratuit)…", "secondaire")
        self.btn_colab.clicked.connect(
            lambda: getattr(self.fen, "ouvrir_colab", lambda: None)())
        page.addWidget(self.btn_colab, alignment=Qt.AlignLeft)
        page.addStretch(1)
        self._maj_modele()
        return page

    def _changer_langue(self, _index=None):
        if self._dl is not None:
            index = self.combo_langue.findData(langue.langue())
            if index >= 0:
                self.combo_langue.blockSignals(True)
                self.combo_langue.setCurrentIndex(index)
                self.combo_langue.blockSignals(False)
            return
        code = self.combo_langue.currentData()
        if not code or code == langue.langue():
            return
        langue.choisir(code, self.fen.reglages)
        self.reject()
        langue.relancer()

    def modele_selectionne(self):
        for bouton, modele in getattr(self, "_choix_modeles", []):
            if bouton.isChecked():
                return modele
        return None

    def _maj_modele(self):
        if not hasattr(self, "label_modele"):
            return
        modele = self.modele_selectionne()
        en_cours = self._dl is not None
        if modele is None:
            self.label_modele.setText("Choisis un modèle local.")
            self.btn_telecharger.setEnabled(False)
        elif modeles_locaux.est_present(modele):
            self.label_modele.setText(f"{modele.nom} est déjà installé et prêt.")
            self.btn_telecharger.setEnabled(False)
        else:
            self.label_modele.setText(
                f"{modele.nom} n'est pas encore téléchargé ({modele.taille}). "
                "Clique sur Télécharger : le fichier sera vérifié avant d'être utilisé.")
            self.btn_telecharger.setEnabled(not en_cours)
        if en_cours:
            self.btn_telecharger.setEnabled(False)
        langue.traduire_interface(self)

    def _bloquer_navigation(self, bloque):
        self.bouton_suivant.setEnabled(not bloque)
        self.bouton_passer.setEnabled(not bloque)
        self.bouton_precedent.setEnabled(not bloque and self.pages.currentIndex() > 0)

    def _telecharger_modele(self):
        modele = self.modele_selectionne()
        if modele is None or self._dl is not None:
            return
        if modeles_locaux.est_present(modele):
            self._maj_modele()
            return
        etat = {"recu": 0, "total": 0, "fini": False, "ok": False, "erreur": ""}
        self._dl = etat
        self._arret_dl = threading.Event()
        arret = self._arret_dl
        self.barre_modele.reinitialiser()
        self.barre_modele.setRange(0, 100)
        self.barre_modele.setValue(0)
        self.barre_modele.setLegende(
            langue.t("Téléchargement de ") + modele.nom + langue.t(" en cours…"))
        self.barre_modele.setActif(True)
        self.barre_modele.show()
        self.label_modele.setText(f"Téléchargement de {modele.nom} en cours…")
        self.btn_telecharger.setEnabled(False)
        self._bloquer_navigation(True)

        def progres(recu, total):
            etat["recu"], etat["total"] = recu, total

        def travail():
            try:
                ok = packs.installer_hors_ligne(
                    progres=progres, arret=arret, journal=lambda _m: None,
                    modele_cle=modele.cle)
                etat["ok"] = bool(ok)
                if not ok:
                    etat["erreur"] = "Installation incomplète."
            except Exception as exc:
                etat["erreur"] = str(exc) or "Téléchargement impossible."
            finally:
                etat["fini"] = True

        threading.Thread(target=travail, daemon=True).start()
        self._timer_dl.start()

    def _suivre_telechargement(self):
        etat = self._dl
        if etat is None:
            self._timer_dl.stop()
            return
        if etat.get("type") == "pii":
            self._suivre_pii(etat)
            return
        total = etat["total"]
        if total > 0 and not etat["fini"]:
            pourcentage = int(100 * etat["recu"] / total)
            self.barre_modele.setValue(max(0, min(100, pourcentage)))
            self.label_modele.setText(
                f"Téléchargement en cours : {pourcentage} % "
                f"({etat['recu'] / (1024 ** 2):.0f} Mo reçus)…")
        else:
            self.label_modele.setText("Téléchargement en cours : réception des données…")
        if not etat["fini"]:
            langue.traduire_interface(self)
            return
        self._timer_dl.stop()
        self._dl = None
        self._arret_dl = None
        self._bloquer_navigation(False)
        if etat["ok"]:
            self.barre_modele.setValue(100)
            self.barre_modele.setTermine(True)
            self.barre_modele.setLegende(langue.t(
                "Téléchargement terminé : le modèle est vérifié et prêt."))
            self.label_modele.setText(
                "Téléchargement terminé : le modèle est vérifié et prêt.")
            self.btn_telecharger.setEnabled(False)
            threading.Thread(target=serveur_local.demarrer_en_fond, daemon=True).start()
            modele = self.modele_selectionne()
            if modele is not None:
                texte = f"{modele.nom} · {modele.taille}"
                if modele.note:
                    texte += f" · {modele.note}"
                texte += " · installé"
                for bouton, choix in self._choix_modeles:
                    if choix is modele:
                        bouton.setText(texte)
        else:
            self.barre_modele.setErreur(True)
            self.barre_modele.setLegende(langue.t("Échec du téléchargement : ") + etat["erreur"])
            self.label_modele.setText(
                f"Échec du téléchargement : {etat['erreur']}")
            self.btn_telecharger.setEnabled(True)
        langue.traduire_interface(self)

    def _page_cle(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        intro = QLabel(
            "Clé API NVIDIA (facultatif). Sans clé, Sigma reste en local. "
            "La clé est chiffrée sur cet ordinateur et n'est jamais affichée ici.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.champ_cle = QLineEdit()
        self.champ_cle.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        actuelle = securite.reveler(str(self.fen.reglages.value("nim_api_key", "") or ""))
        self.champ_cle.setPlaceholderText(
            "Clé déjà enregistrée — laisse vide pour la garder" if actuelle
            else "Colle ta clé API NVIDIA (facultatif)")
        page.addWidget(self.champ_cle)
        note = QLabel("Clé gratuite sur build.nvidia.com. Elle sert seulement "
                      "aux modèles en ligne et à la vision.")
        note.setWordWrap(True)
        page.addWidget(note)
        page.addStretch(1)
        return page

    def _page_filtre(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        intro = QLabel(
            "Filtre de données personnelles. La regex repère les e-mails, téléphones, "
            "IBAN et adresses : elle est active tout de suite et ne prend aucun espace "
            "disque. Le pack Confidentialité renforcée (~107 Mo) est facultatif : "
            "installe-le seulement si tu veux, dans Réglages → Confidentialité "
            "(réglages avancés). Tout reste sur ta machine.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.case_filtre = self._bouton_choix(
            "Utiliser le pack renforcé s'il est installé (noms, adresses, numéros)")
        self.case_filtre.setChecked(
            str(self.fen.reglages.value("filtre_pii", True)).lower() in ("true", "1"))
        page.addWidget(self.case_filtre)
        page.addStretch(1)
        return page

    def _maj_pii(self):
        if not hasattr(self, "label_pii"):
            return
        if filtre_pii.modele_present():
            self.label_pii.setText("Le modèle local est installé.")
            self.btn_pii.hide()
        elif self._dl is not None and self._dl.get("type") == "pii":
            self.btn_pii.setEnabled(False)
            self.btn_pii.show()
        else:
            self.label_pii.setText(
                "Le modèle local n'est pas installé : la regex reste active. "
                "Tu peux l'installer maintenant (petit modèle PII, environ 107 Mo).")
            self.btn_pii.setEnabled(self._dl is None)
            self.btn_pii.show()
        langue.traduire_interface(self)

    def _installer_pii(self):
        if self._dl is not None or filtre_pii.modele_present():
            return
        etat = {"type": "pii", "recu": 0, "total": 0, "fini": False, "ok": False, "erreur": ""}
        self._dl = etat
        self._arret_dl = threading.Event()
        arret = self._arret_dl
        self.barre_pii.reinitialiser()
        self.barre_pii.setRange(0, 100)
        self.barre_pii.setValue(0)
        self.barre_pii.setLegende(langue.t("Téléchargement du petit modèle PII en cours…"))
        self.barre_pii.setActif(True)
        self.barre_pii.show()
        self.label_pii.setText("Téléchargement du petit modèle PII en cours…")
        self.btn_pii.setEnabled(False)
        self._bloquer_navigation(True)

        def progres(recu, total):
            etat["recu"], etat["total"] = recu, total

        def travail():
            messages = []
            try:
                ok = installer_filtre.installer(progres=progres, arret=arret, journal=messages.append)
                if ok:
                    etat["ok"] = True
                else:
                    etat["erreur"] = next(
                        (m for m in reversed(messages) if "ERREUR" in m),
                        "Téléchargement impossible.")
            except Exception as exc:
                etat["erreur"] = str(exc) or "Téléchargement impossible."
            finally:
                etat["fini"] = True

        threading.Thread(target=travail, daemon=True).start()
        self._timer_dl.start()

    def _suivre_pii(self, etat):
        total = etat["total"]
        if total > 0 and not etat["fini"]:
            pourcentage = int(100 * etat["recu"] / total)
            self.barre_pii.setValue(max(0, min(100, pourcentage)))
            self.label_pii.setText(
                f"Téléchargement en cours : {pourcentage} % "
                f"({etat['recu'] / (1024 ** 2):.1f} Mo reçus)…")
        if not etat["fini"]:
            langue.traduire_interface(self)
            return
        self._timer_dl.stop()
        self._dl = None
        self._arret_dl = None
        self._bloquer_navigation(False)
        if etat["ok"]:
            self.barre_pii.setValue(100)
            self.barre_pii.setTermine(True)
            self.barre_pii.setLegende(langue.t("Le modèle local est installé."))
            self.label_pii.setText("Le modèle local est installé.")
            self.btn_pii.setEnabled(False)
            self.btn_pii.hide()
            if hasattr(self, "case_filtre"):
                filtre_sensible.activer_modele_pii(bool(self.case_filtre.isChecked()))
        else:
            self.barre_pii.setErreur(True)
            self.barre_pii.setLegende(langue.t("Échec du téléchargement : ") + etat["erreur"])
            self.label_pii.setText(f"Échec du téléchargement : {etat['erreur']}")
            self.btn_pii.setEnabled(True)
        langue.traduire_interface(self)

    def _page_notes(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        intro = QLabel(
            "Dossier de notes (facultatif). Sigma garde ses notes Markdown dans ce "
            "dossier. Laisse vide pour utiliser `Memoire/` dans son dossier.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.champ_notes = QLineEdit(str(self.fen.reglages.value("dossier_notes", "") or ""))
        self.champ_notes.setPlaceholderText(str(DOSSIER_APP / "Memoire"))
        page.addWidget(self.champ_notes)
        self.btn_choisir_notes = self._bouton("Choisir un dossier…", "secondaire")
        self.btn_choisir_notes.clicked.connect(self._choisir_dossier_notes)
        page.addWidget(self.btn_choisir_notes, alignment=Qt.AlignLeft)
        page.addStretch(1)
        return page

    def _choisir_dossier_notes(self):
        depart = self.champ_notes.text().strip() or str(DOSSIER_APP)
        chemin = QFileDialog.getExistingDirectory(self, "Dossier de notes", depart)
        if chemin:
            self.champ_notes.setText(chemin)

    def _page_mcp(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        intro = QLabel(
            "Outils MCP (facultatif). Les serveurs se déclarent dans `mcp.json` "
            "(modèle `mcp.exemple.json`), en local (stdio) ou à distance (HTTPS avec "
            "liste blanche d'hôtes). Aucun serveur n'est lancé au démarrage ; chaque "
            "appel demande ta confirmation.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        serveurs = mcp.lire_config()
        etat = (f"{len(serveurs)} serveur(s) configuré(s)." if serveurs
                else "Aucun serveur configuré pour l'instant.")
        label = QLabel(etat)
        label.setWordWrap(True)
        page.addWidget(label)
        self.case_ouvrir_mcp = self._bouton_choix("Ouvrir la fenêtre MCP après l'accueil")
        page.addWidget(self.case_ouvrir_mcp)
        page.addStretch(1)
        return page

    def _afficher_etape(self):
        if not self.etapes:
            return
        index = self.pages.currentIndex()
        total = len(self.etapes)
        self.label_etape.setText(f"Étape {index + 1} / {total} — {self.etapes[index]}")
        self.bouton_precedent.setEnabled(index > 0)
        self.bouton_suivant.setText("Terminer" if index == total - 1 else "Suivant")
        langue.traduire_interface(self)

    def _precedent(self):
        if self._dl is not None:
            return
        if self.pages.currentIndex() > 0:
            self.pages.setCurrentIndex(self.pages.currentIndex() - 1)
            self._afficher_etape()

    def _suivant(self):
        if self._dl is not None:
            return
        if self.pages.currentIndex() < self.pages.count() - 1:
            self.pages.setCurrentIndex(self.pages.currentIndex() + 1)
            self._afficher_etape()
        else:
            self.terminer()

    def mode_choisi(self) -> str:
        for bouton, valeur in getattr(self, "_modes", {}).items():
            if bouton.isChecked():
                return valeur
        return "jamais"

    def _marquer_vu(self):
        self.fen.reglages.setValue("accueil_fait", True)
        self.fen.reglages.sync()

    def passer(self):
        """« Passer » : ferme l'accueil sans changer les réglages."""
        if self._dl is not None:
            return
        self._marquer_vu()
        self.accept()

    def terminer(self):
        if hasattr(self, "_modes"):
            mode = self.mode_choisi()
            if mode in MODES:
                if hasattr(self.fen, "choisir_en_ligne"):
                    self.fen.choisir_en_ligne(mode)
                else:
                    self.fen.reglages.setValue("en_ligne", mode)
                self.fen.mode_en_ligne = mode
                if (mode == "jamais" and not packs.hors_ligne_installe()
                        and hasattr(self.fen, "lancer_pack")):
                    self.fen.lancer_pack("hors_ligne")
        if hasattr(self, "champ_cle"):
            cle = self.champ_cle.text().strip()
            if cle:
                self.fen.reglages.setValue("nim_api_key", securite.proteger(cle))
                if hasattr(self.fen, "_cle_nim_invalide"):
                    self.fen._cle_nim_invalide = False
        if hasattr(self, "case_filtre"):
            filtre = bool(self.case_filtre.isChecked())
            self.fen.reglages.setValue("filtre_pii", filtre)
            filtre_sensible.activer_modele_pii(filtre)
        if hasattr(self, "champ_notes"):
            dossier = self.champ_notes.text().strip()
            existant = str(self.fen.reglages.value("dossier_notes", "") or "").strip()
            if dossier:
                self.fen.reglages.setValue("dossier_notes", dossier)
                memoire_obsidian.regler_dossier(dossier)
            elif existant:
                self.fen.reglages.remove("dossier_notes")
                memoire_obsidian.regler_dossier(None)
        modele = self.modele_selectionne() if hasattr(self, "modele_selectionne") else None
        if modele is not None and modeles_locaux.est_present(modele):
            try:
                modeles_locaux.ecrire_choix(modele.fichier)
            except OSError:
                pass
            threading.Thread(target=serveur_local.appliquer_choix, daemon=True).start()
        self._marquer_vu()
        if hasattr(self, "case_ouvrir_mcp") and self.case_ouvrir_mcp.isChecked():
            QTimer.singleShot(0, self.fen.ouvrir_mcp)
        self.accept()

    def reject(self):
        # Fermer la fenêtre (croix ou Échap) vaut « Passer ».
        if self._arret_dl is not None:
            self._arret_dl.set()
        if self._timer_dl.isActive():
            self._timer_dl.stop()
        self._dl = None
        self._marquer_vu()
        super().reject()


class DialogueColab(_DialogueCarte):
    """Modele Colab gratuit en trois etapes : compte Google, modele, session."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self._occupe = False
        self._annule = False
        self._auto_pending = False
        self._attente_code = False
        self._derniere_erreur_oauth = ""
        self._erreur = False
        self.setWindowTitle(f"Sigma {VERSION} — Modèle Colab (gratuit)")
        self.setStyleSheet(_STYLE_COLAB)
        palette = self.palette()
        palette.setColor(palette.ColorRole.Link, QColor(c("#1f4fb4")))
        self.setPalette(palette)
        ecran = QApplication.primaryScreen()
        haut = ecran.availableGeometry().height() if ecran else 900
        self.resize(640, min(780, haut - 40))

        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(12)
        entete = QHBoxLayout()
        self._entete(entete, "Modèle Colab (gratuit)")
        self.pastille = QLabel("")
        self.pastille.setObjectName("pastille")
        entete.addWidget(self.pastille, 0, Qt.AlignTop)
        racine.addLayout(entete)

        defilement = QScrollArea()
        defilement.setWidgetResizable(True)
        defilement.setFrameShape(QFrame.NoFrame)
        defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        contenu = QWidget()
        contenu.setObjectName("contenu")
        page = QVBoxLayout(contenu)
        page.setContentsMargins(0, 0, 6, 0)
        page.setSpacing(12)
        defilement.setWidget(contenu)
        racine.addWidget(defilement, 1)

        page.addWidget(self._aide(
            "Gemma 4 26B tourne sur un GPU T4 gratuit de Google : rien à télécharger sur ce PC. "
            "Il faut Internet. Google limite la durée et le quota des sessions gratuites."))

        # 1. Compte Google
        carte, self.num_compte = self._carte(page, "1", "Compte Google")
        self.label_compte = self._aide("")
        carte.addWidget(self.label_compte)
        ligne = QHBoxLayout()
        self.btn_google = self._bouton("Se connecter avec Google", "primaire")
        self.btn_google.clicked.connect(lambda: self._connexion_google(False))
        ligne.addWidget(self.btn_google)
        ligne.addStretch(1)
        carte.addLayout(ligne)
        self.zone_code = QWidget()
        bloc = QVBoxLayout(self.zone_code)
        bloc.setContentsMargins(0, 0, 0, 0)
        saisie = QHBoxLayout()
        self.champ_code = QLineEdit()
        self.champ_code.setPlaceholderText("Colle ici le code affiché par Google")
        self.champ_code.returnPressed.connect(self._valider_code)
        saisie.addWidget(self.champ_code, 1)
        self.btn_code = self._bouton("Valider", "primaire")
        self.btn_code.clicked.connect(self._valider_code)
        saisie.addWidget(self.btn_code)
        bloc.addLayout(saisie)
        self.label_lien = QLabel("")
        self.label_lien.setObjectName("aide")
        self.label_lien.setOpenExternalLinks(True)
        bloc.addWidget(self.label_lien)
        carte.addWidget(self.zone_code)

        # 2. Modele
        carte, self.num_modele = self._carte(page, "2", "Modèle")
        self.combo_modele = QComboBox()
        for cle, infos in colab_sigma.MODELES.items():
            self.combo_modele.addItem(infos["nom"], cle)
        idx = self.combo_modele.findData(colab_sigma.modele_choisi())
        if idx >= 0:
            self.combo_modele.setCurrentIndex(idx)
        self.combo_modele.currentIndexChanged.connect(
            lambda _i: self._choisir_modele(self.combo_modele.currentData()))
        carte.addWidget(self.combo_modele)
        self.label_note = self._aide(colab_sigma.MODELES[colab_sigma.modele_choisi()]["note"])
        carte.addWidget(self.label_note)
        ligne = QHBoxLayout()
        ligne.addWidget(self._aide(
            "Garder une copie sur mon Google Drive (11 à 14 Go d'espace) "
            "pour redémarrer plus vite"), 1)
        self.case_drive = Interrupteur()
        self.case_drive.setAccessibleName("Copie sur Google Drive")
        self.case_drive.setChecked(colab_sigma.cache_drive_actif())
        self.case_drive.toggled.connect(self._choisir_cache_drive)
        ligne.addWidget(self.case_drive)
        carte.addLayout(ligne)

        # 3. Session
        carte, self.num_session = self._carte(page, "3", "Session")
        self.label_statut = QLabel("")
        self.label_statut.setObjectName("statut")
        self.label_statut.setWordWrap(True)
        self.label_statut.setTextInteractionFlags(Qt.TextSelectableByMouse)
        carte.addWidget(self.label_statut)
        self.barre = QProgressBar()
        self.barre.setTextVisible(False)
        self.barre.hide()
        carte.addWidget(self.barre)
        ligne = QHBoxLayout()
        self.btn_demarrer = self._bouton("Démarrer la session", "primaire")
        self.btn_demarrer.clicked.connect(self._demarrer)
        ligne.addWidget(self.btn_demarrer)
        self.btn_annuler = self._bouton("Annuler", "secondaire")
        self.btn_annuler.clicked.connect(self._annuler)
        ligne.addWidget(self.btn_annuler)
        self.btn_arreter = self._bouton("Arrêter la session", "secondaire")
        self.btn_arreter.clicked.connect(self._arreter)
        ligne.addWidget(self.btn_arreter)
        ligne.addStretch(1)
        carte.addLayout(ligne)

        # Reglages avances et journal, replies par defaut
        liens = QHBoxLayout()
        self.btn_avance = self._bouton("Réglages avancés", "texte")
        self.btn_avance.setCheckable(True)
        liens.addWidget(self.btn_avance)
        self.btn_journal = self._bouton("Journal", "texte")
        self.btn_journal.setCheckable(True)
        liens.addWidget(self.btn_journal)
        liens.addStretch(1)
        self.btn_oublier = self._bouton("Oublier le compte", "texte")
        self.btn_oublier.clicked.connect(self._oublier_compte)
        liens.addWidget(self.btn_oublier)
        page.addLayout(liens)

        self.zone_avancee = QFrame()
        self.zone_avancee.setObjectName("carte")
        avance = QVBoxLayout(self.zone_avancee)
        avance.setContentsMargins(18, 14, 18, 16)
        avance.setSpacing(8)
        avance.addWidget(self._aide(
            "Sigma crée le projet Google Cloud tout seul. Si Google refuse, "
            "<a href=\"https://console.cloud.google.com/projectcreate\">crée-le</a>, "
            "<a href=\"https://console.cloud.google.com/apis/api/colaboratory.googleapis.com\">"
            "active l'API Colab</a> puis colle son identifiant ici."))
        ligne = QHBoxLayout()
        self.champ_projet = QLineEdit(colab_sigma.projet_id())
        self.champ_projet.setPlaceholderText("ID du projet Google Cloud")
        ligne.addWidget(self.champ_projet, 1)
        self.btn_projet = self._bouton("Enregistrer", "secondaire")
        self.btn_projet.clicked.connect(self._enregistrer_projet)
        ligne.addWidget(self.btn_projet)
        avance.addLayout(ligne)
        avance.addWidget(self._aide(
            "Connexion refusée ? Utilise ton propre client OAuth de type « Application de bureau » "
            "(<a href=\"https://console.cloud.google.com/apis/credentials\">Identifiants</a>)."))
        self.champ_client_id = QLineEdit(
            colab_sigma._client_oauth()[0] if colab_sigma.client_personnel() else "")
        self.champ_client_id.setPlaceholderText("Identifiant client OAuth")
        avance.addWidget(self.champ_client_id)
        ligne = QHBoxLayout()
        self.champ_client_secret = QLineEdit()
        self.champ_client_secret.setEchoMode(QLineEdit.Password)
        self.champ_client_secret.setPlaceholderText("Secret client OAuth")
        ligne.addWidget(self.champ_client_secret, 1)
        self.btn_client = self._bouton("Enregistrer", "secondaire")
        self.btn_client.clicked.connect(self._enregistrer_client)
        ligne.addWidget(self.btn_client)
        avance.addLayout(ligne)
        adresse = self._aide(
            "Client de type « Application Web » : ajoute exactement cette adresse dans "
            "« URI de redirection autorisés ».")
        avance.addWidget(adresse)
        self.champ_redirection = QLineEdit(colab_sigma.REDIRECTION_LOCALE)
        self.champ_redirection.setReadOnly(True)
        avance.addWidget(self.champ_redirection)
        self.btn_client_defaut = self._bouton(
            "Revenir au client Google par défaut (rien à configurer)", "secondaire")
        self.btn_client_defaut.setAutoDefault(False)
        self.btn_client_defaut.clicked.connect(self._client_par_defaut)
        avance.addWidget(self.btn_client_defaut)
        page.addWidget(self.zone_avancee)
        self.zone_avancee.hide()
        self.btn_avance.toggled.connect(self.zone_avancee.setVisible)

        self.journal = QPlainTextEdit()
        self.journal.setObjectName("journal")
        self.journal.setReadOnly(True)
        self.journal.setMaximumBlockCount(400)
        self.journal.setMinimumHeight(150)
        self.journal.hide()
        self.btn_journal.toggled.connect(self.journal.setVisible)
        page.addWidget(self.journal)
        page.addStretch(1)

        ligne = QHBoxLayout()
        ligne.addStretch(1)
        bouton = self._bouton("Fermer", "secondaire")
        bouton.clicked.connect(self.accept)
        ligne.addWidget(bouton)
        racine.addLayout(ligne)
        for b in (self.btn_google, self.btn_code, self.btn_projet, self.btn_client):
            b.setAutoDefault(False)

        self.champ_code.textChanged.connect(lambda _t: self.btn_code.setEnabled(
            not self._occupe and bool(self.champ_code.text().strip())))
        self._file = queue.Queue()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._lire_file)
        self._timer.start(350)
        self._rafraichir()

    # ---- construction
    def _aide(self, texte):
        lien = c("#1f4fb4")
        label = QLabel(texte.replace("<a href=", f"<a style=\"color:{lien}\" href="))
        label.setObjectName("aide")
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        return label

    def _carte(self, page, numero, titre):
        cadre = QFrame()
        cadre.setObjectName("carte")
        boite = QVBoxLayout(cadre)
        boite.setContentsMargins(18, 14, 18, 16)
        boite.setSpacing(8)
        entete = QHBoxLayout()
        entete.setSpacing(10)
        pastille = QLabel(numero)
        pastille.setObjectName("numero")
        pastille.setFixedSize(26, 26)
        pastille.setAlignment(Qt.AlignCenter)
        pastille.setProperty("numero", numero)
        entete.addWidget(pastille)
        nom = QLabel(titre)
        nom.setObjectName("carte_titre")
        entete.addWidget(nom)
        entete.addStretch(1)
        boite.addLayout(entete)
        page.addWidget(cadre)
        return boite, pastille

    # ---- etat
    @staticmethod
    def _etat(widget, etat, texte=None):
        if texte is not None:
            widget.setText(langue.t(texte))
        if widget.property("etat") != etat:
            widget.setProperty("etat", etat)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def _rafraichir(self):
        connecte = colab_sigma.connecte()
        complet = connecte and colab_sigma.scopes_etendus()
        pret = connecte and colab_sigma.session_prete()
        libre = not self._occupe
        for num, fait, actif in ((self.num_compte, complet, not complet),
                                 (self.num_modele, complet, False),
                                 (self.num_session, pret, complet and not pret)):
            self._etat(num, "fait" if fait else "actif" if actif else "")
            num.setText("✓" if fait else num.property("numero"))
        if pret:
            self._etat(self.pastille, "fait", "Prêt")
        elif self._occupe:
            self._etat(self.pastille, "actif", "En cours…")
        elif self._erreur:
            self._etat(self.pastille, "erreur", "Échec")
        else:
            self._etat(self.pastille, "", "Arrêté")
        self.label_compte.setText(langue.t(
            "Compte connecté." if complet else
            "Il manque des autorisations : reconnecte-toi et coche toutes les cases." if connecte
            else "Autorise Sigma dans ton navigateur (coche toutes les cases), "
                 "puis colle le code affiché."))
        self.btn_google.setVisible(not complet)
        self.btn_google.setEnabled(libre)
        self.zone_code.setVisible(self._attente_code)
        self.btn_code.setEnabled(libre and bool(self.champ_code.text().strip()))
        self.btn_oublier.setVisible(connecte)
        self.btn_oublier.setEnabled(libre)
        self.btn_demarrer.setVisible(not pret and not self._occupe)
        self.btn_demarrer.setEnabled(libre and connecte)
        self.btn_annuler.setVisible(self._occupe and self.barre.isVisibleTo(self))
        self.btn_annuler.setEnabled(not self._annule)
        self.btn_arreter.setVisible(pret)
        self.btn_arreter.setEnabled(libre)
        for w in (self.champ_projet, self.btn_projet, self.champ_client_id,
                  self.champ_client_secret, self.btn_client):
            w.setEnabled(libre)
        self.btn_client_defaut.setVisible(colab_sigma.client_personnel())
        self.btn_client_defaut.setEnabled(libre)
        self.combo_modele.setEnabled(libre and not pret)
        self.case_drive.setEnabled(libre and not pret)
        if not self.label_statut.text() or (pret and libre):
            self._etat(self.label_statut, "",
                       "La session est prête : Sigma répond avec Gemma 4 26B." if pret
                       else "Connecte ton compte, puis démarre la session." if not connecte
                       else "Premier démarrage : environ 5 à 10 minutes.")

    def _journal(self, texte, erreur=False):
        texte = str(texte)
        self.journal.appendPlainText(texte)
        self._etat(self.label_statut, "erreur" if erreur else "",
                   texte.splitlines()[0] if texte else "")
        avancement = re.search(r"\((\d+) %\)", texte)
        if avancement:
            self.barre.setRange(0, 100)
            self.barre.setValue(int(avancement.group(1)))
        else:
            self.barre.setRange(0, 0)

    def _lire_file(self):
        if not self._occupe:
            erreur = colab_sigma.erreur_oauth()
            if erreur and erreur != self._derniere_erreur_oauth:
                self._derniere_erreur_oauth = erreur
                self._attente_code = False
                self._erreur = True
                colab_sigma.effacer_code_oauth()
                self._auto_pending = False
                self._journal("Connexion Google impossible : " + erreur, True)
                self._rafraichir()
            else:
                code = colab_sigma.code_oauth()
                if code:
                    self._attente_code = False
                    colab_sigma.effacer_code_oauth()
                    self.champ_code.setText(code)
                    self._valider_code()
        while True:
            try:
                genre, valeur = self._file.get_nowait()
            except queue.Empty:
                break
            if genre == "log":
                self._journal(valeur)
            elif genre == "auto":
                self._occupe = False
                self._auto_pending = False
                self._lancer_auto()
            elif genre == "fini":
                ok, message = valeur
                self._occupe = False
                self._erreur = not ok
                self.barre.hide()
                self.champ_projet.setText(colab_sigma.projet_id())
                self._journal(message, not ok)
                if not ok and "\n" in message:
                    self.btn_journal.setChecked(True)
                self._rafraichir()

    # ---- actions
    def _enregistrer_projet(self):
        colab_sigma.definir_projet(self.champ_projet.text())
        self._journal("Projet Google Cloud enregistré.")
        self._rafraichir()

    def _enregistrer_client(self):
        try:
            colab_sigma.definir_client_oauth(
                self.champ_client_id.text(), self.champ_client_secret.text())
        except Exception as exc:
            self._journal(str(exc), True)
            return
        self.champ_client_secret.setText("")
        if colab_sigma.client_personnel():
            self._journal("Client OAuth personnel enregistré. Reconnecte-toi avec Google.")
        else:
            self._journal("Client OAuth personnel effacé : client Google par défaut utilisé.")
        self._rafraichir()

    def _client_par_defaut(self):
        colab_sigma.arreter_attente_oauth()
        self._attente_code = False
        self.champ_client_id.clear()
        self.champ_client_secret.clear()
        self._enregistrer_client()

    def _choisir_cache_drive(self, actif):
        colab_sigma.definir_cache_drive(bool(actif))

    def _connexion_google(self, auto=False):
        self._auto_pending = bool(auto)
        self._attente_code = True
        self._erreur = False
        self._derniere_erreur_oauth = ""
        try:
            url = colab_sigma.url_connexion()
        except colab_sigma.ColabErreur as exc:
            self._attente_code = False
            self._auto_pending = False
            self._erreur = True
            self._journal(str(exc), True)
            self._rafraichir()
            return
        self.label_lien.setText(
            f"<a style=\"color:{c('#1f4fb4')}\" href=\"{html.escape(url)}\">" + langue.t("Rouvrir la page Google") + "</a>")
        try:
            webbrowser.open(url)
        except Exception:
            pass
        self.champ_code.clear()
        self._journal("Autorise Sigma dans le navigateur, puis colle le code ci-dessus.")
        self._rafraichir()
        self.champ_code.setFocus()

    def _valider_code(self):
        if self._occupe:
            return
        code = self.champ_code.text().strip()
        if not code:
            return
        auto = self._auto_pending
        self._occupe = True
        self._rafraichir()

        def travail():
            try:
                colab_sigma.terminer_connexion(code)
                self._file.put(("log", "Compte Google connecté."))
                self._attente_code = False
                if auto:
                    self._file.put(("auto", None))
                else:
                    self._file.put(("fini", (True, "Compte Google connecté.")))
            except Exception as exc:
                self._attente_code = True
                self._file.put(("fini", (False, f"Connexion impossible : {exc}")))

        threading.Thread(target=travail, daemon=True).start()

    def _demarrer(self):
        if self._occupe:
            return
        if not colab_sigma.connecte() or not colab_sigma.scopes_etendus():
            self._connexion_google(True)
            return
        self._lancer_auto()

    def _lancer_auto(self):
        self._occupe = True
        self._annule = False
        self._erreur = False
        self.barre.setRange(0, 0)
        self.barre.show()
        self._journal("Préparation…")
        self._rafraichir()

        def progres(texte):
            self._file.put(("log", texte))

        def travail():
            try:
                if not colab_sigma.projet_id():
                    colab_sigma.configurer_automatiquement(progression=progres)
                colab_sigma.demarrer(progression=progres,
                                     session_attendue=lambda: not self._annule)
                self._file.put(("fini", (True,
                    "Tout est prêt : Sigma répond avec Gemma 4 26B sur Colab.")))
            except Exception as exc:
                self._file.put(("fini", (False, f"Échec : {exc}")))

        threading.Thread(target=travail, daemon=True).start()

    def _annuler(self):
        self._annule = True
        self.btn_annuler.setEnabled(False)
        self._journal("Annulation en cours…")

    def _oublier_compte(self):
        colab_sigma.arreter_attente_oauth()
        self._attente_code = False
        colab_sigma.deconnecter()
        self.champ_code.clear()
        self._journal("Compte Google oublié sur ce PC.")
        self._rafraichir()

    def _choisir_modele(self, cle):
        if not cle:
            return
        try:
            colab_sigma.definir_modele(cle)
            self.label_note.setText(langue.t(colab_sigma.MODELES[cle]["note"]))
        except Exception as exc:
            self._journal(str(exc), True)

    def _arreter(self):
        if self._occupe:
            return
        self._occupe = True
        self._rafraichir()

        def travail():
            colab_sigma.arreter()
            self._file.put(("fini", (True, "Session Colab arrêtée et libérée.")))

        threading.Thread(target=travail, daemon=True).start()

    def closeEvent(self, e):
        self._timer.stop()
        super().closeEvent(e)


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
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(8)
        self._entete(racine, "Outil MCP")
        intro = QLabel(
            "Choisis un serveur MCP local ou distant et un outil. "
            "L'appel ne part qu'après ta confirmation.")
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
                "Aucun serveur dans mcp.json. Copie mcp.exemple.json vers mcp.json.")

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
                self.liste_outils.item(self.liste_outils.count() - 1).setToolTip(outil["description"])
        self.bouton_appeler.setEnabled(bool(self.outils))
        self.label_etat.setText(
            f"{len(self.outils)} outil(s) disponible(s)." if self.outils
            else "Ce serveur ne propose aucun outil autorisé.")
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
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(8)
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
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(8)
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
