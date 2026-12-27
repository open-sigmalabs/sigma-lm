"""Carte commune des fenetres de dialogue : styles et cadre."""

import icones
import langue
import theme
import transitions
from PySide6.QtCore import (
    QRectF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from design import (
    E2,
    E3,
    E4,
    ombre_portee,
)
from interface import (
    DOSSIER,
    FOND_PAGE,
    MARGE,
    RAYON,
    contour,
)
from theme import (
    c,
)


# Jetons de style (clair -> sombre par c()) : fond de page #f8f9fb, surfaces blanches,
# texte gris fonce, un seul accent bleu doux (#3a6fd8). Bouton plein = action principale ;
# les autres sont des boutons a contour ou du texte seul. Focus clavier : contour accent.
_BOUTONS = (
    "QPushButton { background: #ffffff; color: #1f1f1f; border: 1px solid #d5d9de; "
    "border-radius: 18px; min-height: 20px; padding: 7px 15px; font-size: 13px; "
    "font-weight: 600; }"
    "QPushButton:hover { background: #f1f4f9; }"
    "QPushButton:pressed { background: #e2e6ec; }"
    "QPushButton:focus { border: 2px solid #3a6fd8; padding: 6px 14px; }"
    "QPushButton:disabled { color: #a8adb4; background: #f8f9fb; border-color: #e3e6ea; }"
    "QPushButton#primaire { background: #3a6fd8; color: #ffffff; border: 1px solid #3a6fd8; "
    "}"
    "QPushButton#primaire:hover { background: #2f5fc0; border-color: #2f5fc0; }"
    "QPushButton#primaire:focus { border: 2px solid #1f4fb4; }"
    "QPushButton#primaire:disabled { background: #a9bfe9; border-color: #a9bfe9; color: #ffffff; }"
    "QPushButton#texte { background: transparent; color: #1f4fb4; border: 1px solid transparent; }"
    "QPushButton#texte:hover { background: #e4ecfb; }"
)


# coche de la case : blanche en theme clair, couleur de fond en theme sombre (bleu clair dessous)
_FICHIER_COCHE = icones.fichier_coche("#131314" if theme.SOMBRE else "#ffffff")


_COCHE = f"image: url({_FICHIER_COCHE}); " if _FICHIER_COCHE else ""


_CHAMPS = (
    "QLineEdit, QPlainTextEdit, QListWidget, QComboBox { background: #ffffff; "
    "color: #1f1f1f; border: 1px solid #d5d9de; border-radius: 18px; min-height: 20px; padding: 7px 15px; "
    "font-size: 13px; selection-background-color: #e4ecfb; selection-color: #1f1f1f; }"
    "QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QListWidget:focus "
    "{ border: 2px solid #3a6fd8; padding: 6px 14px; }"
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
    "QCheckBox::indicator:checked { background: #3a6fd8; border-color: #3a6fd8; " + _COCHE + "}"
    "QCheckBox::indicator:checked:hover { background: #2f5fc0; border-color: #2f5fc0; }"
    "QCheckBox::indicator:checked:disabled { background: #a9bfe9; border-color: #a9bfe9; }"
)


_STYLE_ACCUEIL = c(
    "QDialog { background: transparent; }"
    "QStackedWidget { background: transparent; }"
    "QWidget#page { background: transparent; }"
    "QLabel { color: #1f1f1f; background: transparent; font-size: 13px; }"
    "QLabel#titre { font-size: 22px; font-weight: 600; }"
    "QLabel#sous_titre { color: #686b6e; font-size: 13px; }"
    "QLabel#etape { color: #686b6e; font-size: 12px; }"
    + _CHAMPS
    + _BOUTONS
    + 'QPushButton[choix="true"] { text-align: left; border-radius: 16px; padding: 11px 15px; '
    "font-weight: 400; }"
    'QPushButton[choix="true"]:checked { background: #e4ecfb; color: #1f4fb4; '
    "border: 1px solid #3a6fd8; font-weight: 600; }"
    "QProgressBar { background: #e3e6ea; border: none; border-radius: 5px; "
    "min-height: 10px; max-height: 10px; }"
    "QProgressBar::chunk { background: #3a6fd8; border-radius: 5px; }"
)


_STYLE_MCP = _STYLE_ACCUEIL + c(
    "QListWidget { border-radius: 16px; padding: 7px; outline: 0; }"
    "QListWidget::item { padding: 8px 12px; border-radius: 10px; }"
    "QListWidget::item:hover { background: #f1f4f9; }"
    "QListWidget::item:selected { background: #e4ecfb; color: #1f4fb4; }"
    "QPlainTextEdit { border-radius: 16px; padding: 7px 11px; }"
)


_STYLE_REGLAGES = _STYLE_MCP + c(
    "QTabWidget { background: transparent; }"
    "QTabWidget::pane { border: none; background: transparent; }"
    # barre laterale : icone + texte, element actif visible (fond pale, texte accent)
    "QListWidget#barre_laterale { background: transparent; border: none; padding: 0; "
    "outline: 0; font-size: 13px; }"
    "QListWidget#barre_laterale:focus { border: none; }"
    "QListWidget#barre_laterale::item { color: #444746; padding: 8px 12px; "
    "margin: 4px 0; border-radius: 16px; }"
    "QListWidget#barre_laterale::item:hover { background: #e2e6ec; }"
    "QListWidget#barre_laterale::item:selected { background: #ffffff; color: #1f4fb4; "
    "font-weight: 600; }"
    "QListWidget#barre_laterale::item:selected:!active { background: #ffffff; color: #1f4fb4; }"
    "QLabel#page_titre { font-size: 22px; font-weight: 600; color: #1f1f1f; }"
    "QLabel#page_desc { font-size: 13px; color: #686b6e; }"
    "QScrollArea, QScrollArea > QWidget#qt_scrollarea_viewport { background: transparent; "
    "border: none; }"
    "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
    "QScrollBar::handle:vertical { background: #d5d9de; border-radius: 4px; min-height: 32px; }"
    "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
    "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
    "QFrame#bloc { background: #ffffff; border: 1px solid #e3e6ea; border-radius: 16px; }"
    "QLabel#bloc_titre { font-size: 14px; font-weight: 600; }"
    "QLabel#aide { font-size: 12px; color: #686b6e; }"
)


_STYLE_STATUT = _STYLE_REGLAGES + c(
    # cartes au fond legerement plus clair que la page, bordure fine
    "QFrame#carte { background: #f0f2f5; border: none; border-radius: 20px; }"
    "QLabel#section { color: #686b6e; font-size: 12px; }"
    "QLabel#carte_titre { color: #444746; font-size: 12px; }"
    "QLabel#grand { font-size: 30px; font-weight: 600; color: #1f1f1f; }"
    "QLabel#sous { color: #686b6e; font-size: 12px; }"
    "QLabel#modele_nom { color: #1f1f1f; font-size: 13px; font-weight: 600; }"
    "QLabel#modele_id { color: #686b6e; font-size: 10px; }"
    "QLabel#texte_acces { color: #1f1f1f; font-size: 13px; font-weight: 600; }"
    "QLabel#pastille_info { color: #444746; background: #ffffff; border: 1px solid #e3e6ea; "
    "border-radius: 11px; padding: 3px 11px; font-size: 12px; }"
    "QLabel#pastille_ok { color: #146c2e; background: #e6f4ea; border-radius: 11px; "
    "padding: 4px 12px; font-size: 12px; font-weight: 600; }"
    "QLabel#pastille_ko { color: #b3261e; background: #fce8e6; border-radius: 11px; "
    "padding: 4px 12px; font-size: 12px; font-weight: 600; }"
    "QLabel#pastille_attente { color: #8a5a00; background: #fef3d9; border-radius: 11px; "
    "padding: 4px 12px; font-size: 12px; font-weight: 600; }"
    "QLabel#acces_ok { color: #146c2e; font-size: 14px; font-weight: 700; }"
    "QLabel#acces_ko { color: #b3261e; font-size: 14px; font-weight: 700; }"
    "QLabel#acces_attente { color: #8a5a00; font-size: 14px; font-weight: 700; }"
    "QLabel#alerte { color: #b3261e; background: #fce8e6; border-radius: 12px; "
    "padding: 8px 12px; font-size: 13px; }"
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
        entete.setSpacing(4)
        t = QLabel(titre)
        t.setObjectName("page_titre")
        entete.addWidget(t)
        if description:
            d = QLabel(description)
            d.setObjectName("page_desc")
            d.setWordWrap(True)
            entete.addWidget(d)
        layout.insertLayout(0, entete)
        layout.insertSpacing(1, 8)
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
    "QFrame#carte { background: #f0f2f5; border: none; border-radius: 20px; }"
    "QFrame#carte QLabel { background: transparent; }"
    "QFrame#carte QLabel#numero { background: #ffffff; color: #444746; border-radius: 13px; "
    "font-size: 13px; font-weight: 600; }"
    'QFrame#carte QLabel#numero[etat="actif"] { background: #3a6fd8; color: #ffffff; }'
    'QFrame#carte QLabel#numero[etat="fait"] { background: #e6f4ea; color: #146c2e; }'
    "QLabel#carte_titre { font-size: 15px; font-weight: 600; }"
    "QLabel#aide { color: #686b6e; font-size: 12px; }"
    "QLabel#pastille { color: #444746; background: #f0f2f5; border-radius: 11px; "
    "padding: 4px 12px; font-size: 12px; font-weight: 600; }"
    'QLabel#pastille[etat="actif"] { color: #1f4fb4; background: #e4ecfb; }'
    'QLabel#pastille[etat="fait"] { color: #146c2e; background: #e6f4ea; }'
    'QLabel#pastille[etat="erreur"] { color: #b3261e; background: #fce8e6; }'
    'QLabel#statut[etat="erreur"] { color: #b3261e; }'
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
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint)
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
        titres.setSpacing(4)
        titre = QLabel("Sigma")
        titre.setObjectName("titre")
        sous = QLabel(sous_titre)
        sous.setObjectName("sous_titre")
        titres.addWidget(titre)
        titres.addWidget(sous)
        entete.addLayout(titres)
        entete.addStretch(1)
        racine.addLayout(entete)

    def _bloc(self, page, titre):
        cadre = QFrame()
        cadre.setObjectName("bloc")
        dedans = QVBoxLayout(cadre)
        dedans.setContentsMargins(E4, E4, E4, E4)
        dedans.setSpacing(E2)
        dedans.addWidget(self._texte(titre, "bloc_titre"))
        page.addWidget(cadre)
        return dedans

    @staticmethod
    def _texte(texte, nom="aide"):
        etiquette = QLabel(texte)
        etiquette.setObjectName(nom)
        etiquette.setWordWrap(True)
        return etiquette

    @staticmethod
    def _formulaire(bloc):
        form = QFormLayout()
        form.setHorizontalSpacing(E3)
        form.setVerticalSpacing(E2)
        bloc.addLayout(form)
        return form

    def _boutons(self, bloc, *boutons):
        ligne = QHBoxLayout()
        ligne.setSpacing(E2)
        for bouton in boutons:
            ligne.addWidget(bouton)
        ligne.addStretch(1)
        bloc.addLayout(ligne)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(MARGE, MARGE, -MARGE, -MARGE)
        p.setPen(Qt.NoPen)
        ombre_portee(p, r, RAYON)
        p.setBrush(QColor(FOND_PAGE))
        p.setPen(QPen(contour(), 1))
        p.drawRoundedRect(r, RAYON, RAYON)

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
