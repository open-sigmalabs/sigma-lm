"""Menu de Sigma : feuille verticale dans le style du panneau de compte Google."""

from __future__ import annotations

import transitions
from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import icones
import langue
import modes
import theme
from config import VERSION
from fenetre_dialogue import _STYLE_REGLAGES
from interface import DOSSIER, G_BLEU, POLICE

LARGEUR_MENU = 424
RAYON_FEUILLE = 20


def _palette() -> dict:
    if theme.SOMBRE:
        return {
            "feuille": "#2f3033",
            "carte": "#202124",
            "survol": "#3a3b3f",
            "bord": "#47494d",
            "texte": "#e3e3e3",
            "doux": "#aeb1b6",
            "accent": "#a8c7fa",
            "choix": "#1f2f4d",
            "quitter": "#f28b82",
            "eteint": "#76797e",
        }
    return {
        "feuille": "#e9eef6",
        "carte": "#ffffff",
        "survol": "#dde3ee",
        "bord": "#c4c7c5",
        "texte": "#1f1f1f",
        "doux": "#5f6368",
        "accent": "#0842a0",
        "choix": "#d3e3fd",
        "quitter": "#b3261e",
        "eteint": "#a8adb4",
    }


def _style_menu() -> str:
    k = _palette()
    return (
        _STYLE_REGLAGES
        + f"""
        QFrame#panneau_menu, QWidget#corps_menu {{ background: transparent; border: none; }}
        QScrollArea {{ background: transparent; border: none; }}
        QScrollBar:vertical {{ background: transparent; width: 6px; margin: 0; border: none; }}
        QScrollBar::handle:vertical {{ background: {k["bord"]}; border-radius: 3px; min-height: 32px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QFrame#carte_menu {{ background: {k["carte"]}; border: none; border-radius: 22px; }}
        QFrame#separateur_menu {{ background: {k["bord"]}; border: none; min-height: 1px; max-height: 1px; }}
        QLabel#titre_menu {{ font-size: 22px; font-weight: 500; color: {k["texte"]}; }}
        QLabel#nom {{ font-size: 14px; font-weight: 600; color: {k["texte"]}; }}
        QLabel#detail, QLabel#section {{ font-size: 12px; color: {k["doux"]}; }}
        QLabel#texte_ligne {{ font-size: 13px; color: {k["texte"]}; }}
        QPushButton#fermer_menu {{ background: transparent; border: 1px solid transparent;
            border-radius: 18px; padding: 0; }}
        QPushButton#fermer_menu:hover {{ background: {k["survol"]}; }}
        QPushButton#contour {{ background: transparent; color: {k["texte"]};
            border: 1px solid {k["bord"]}; border-radius: 12px; padding: 9px 18px;
            font-size: 13px; font-weight: 600; }}
        QPushButton#contour:hover {{ background: {k["survol"]}; }}
        QPushButton#contour:focus {{ border: 2px solid #4285f4; padding: 8px 17px; }}
        QPushButton#segment, QPushButton#segment_ctx {{ background: transparent; color: {k["doux"]};
            border: 1px solid {k["bord"]}; border-radius: 13px; min-height: 16px; padding: 6px 10px;
            font-size: 12px; font-weight: 600; }}
        QPushButton#segment:hover, QPushButton#segment_ctx:hover {{ background: {k["survol"]}; }}
        QPushButton#segment:checked, QPushButton#segment_ctx:checked {{ background: {k["choix"]};
            color: {k["accent"]}; border-color: {k["choix"]}; }}
        QPushButton#segment:focus, QPushButton#segment_ctx:focus {{ border: 2px solid #4285f4; padding: 5px 9px; }}
        QPushButton#segment:disabled, QPushButton#segment_ctx:disabled {{ color: {k["eteint"]}; }}
        QPushButton#pied, QPushButton#quitter {{ background: transparent; border: 1px solid transparent;
            border-radius: 14px; padding: 6px 12px; font-size: 12px; font-weight: 500; color: {k["doux"]}; }}
        QPushButton#quitter {{ color: {k["quitter"]}; }}
        QPushButton#pied:hover, QPushButton#quitter:hover {{ background: {k["survol"]}; }}
        QPushButton#pied:focus, QPushButton#quitter:focus {{ border-color: #4285f4; }}
    """
    )


def _sans_esperluette(texte: str) -> str:
    return texte.replace("&&", "\x00").replace("&", "").replace("\x00", "&")


class Rangee(QPushButton):
    """Ligne du menu : icone, titre, valeur en dessous, raccourci ou chevron a droite."""

    def __init__(self, titre, icone_nom, teinte=None, detail="", raccourci="", chevron=False):
        super().__init__(titre)
        self.icone_nom, self.teinte, self.detail = icone_nom, teinte, detail
        self.raccourci, self.chevron = raccourci, chevron
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setMinimumHeight(52 if detail else 44)

    def sizeHint(self):
        return QSize(LARGEUR_MENU - 60, 52 if self.detail else 44)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        k = _palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isEnabled() and (self.underMouse() or self.isDown()):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(k["survol"]))
            p.drawRoundedRect(r, 16, 16)
        if self.hasFocus():
            p.setPen(QPen(QColor("#4285f4"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 16, 16)
        texte = QColor(k["texte"] if self.isEnabled() else k["eteint"])
        doux = QColor(k["doux"] if self.isEnabled() else k["eteint"])
        milieu = self.height() / 2
        if self.icone_nom:
            teinte = self.teinte if self.teinte and self.isEnabled() else doux.name()
            icones.icone(self.icone_nom, teinte, 20).paint(p, 14, int(milieu - 10), 20, 20)
        droite = self.width() - 14
        if self.chevron:
            icones.icone("chevron", doux.name(), 13).paint(p, droite - 13, int(milieu - 7), 13, 13)
            droite -= 22
        police = QFont(POLICE)
        if self.raccourci:
            police.setPixelSize(11)
            p.setFont(police)
            p.setPen(doux)
            large = QFontMetrics(police).horizontalAdvance(self.raccourci)
            p.drawText(
                QRectF(droite - large, 0, large + 1, self.height()), Qt.AlignVCenter, self.raccourci
            )
            droite -= large + 10
        zone = max(20, droite - 50)
        police.setPixelSize(14)
        police.setWeight(QFont.Medium)
        p.setFont(police)
        p.setPen(texte)
        titre = QFontMetrics(police).elidedText(_sans_esperluette(self.text()), Qt.ElideRight, zone)
        if not self.detail:
            p.drawText(QRectF(50, 0, zone, self.height()), Qt.AlignVCenter, titre)
            return
        p.drawText(QRectF(50, milieu - 18, zone, 19), Qt.AlignVCenter, titre)
        police.setPixelSize(12)
        police.setWeight(QFont.Normal)
        p.setFont(police)
        p.setPen(doux)
        p.drawText(
            QRectF(50, milieu + 1, zone, 17),
            Qt.AlignVCenter,
            QFontMetrics(police).elidedText(self.detail, Qt.ElideRight, zone),
        )


class PanneauMenu(QFrame):
    """Menu de la barre : le `QMenu` fourni reste la source des actions."""

    def __init__(self, fen, menu):
        super().__init__(fen, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.fen = fen
        self._menu = menu
        self.segments_mode = []
        self.segments_contexte = []
        self.interrupteurs = []
        k = self._k = _palette()

        self.setObjectName("panneau_menu")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(_style_menu())
        self.setFixedWidth(LARGEUR_MENU)
        QShortcut(QKeySequence("Escape"), self, self.close)

        racine = QVBoxLayout(self)
        racine.setContentsMargins(12, 14, 12, 10)
        racine.setSpacing(8)

        # --- en-tete : fermer a gauche, titre centre
        haut = QHBoxLayout()
        fermer = QPushButton()
        fermer.setObjectName("fermer_menu")
        fermer.setIcon(icones.icone("fermer", k["texte"], 18))
        fermer.setIconSize(QSize(18, 18))
        fermer.setFixedSize(36, 36)
        fermer.setCursor(Qt.PointingHandCursor)
        fermer.setAccessibleName("Fermer le menu")
        fermer.setToolTip("Fermer le menu")
        fermer.clicked.connect(self.close)
        titre = QLabel("Sigma")
        titre.setObjectName("titre_menu")
        titre.setAlignment(Qt.AlignCenter)
        haut.addWidget(fermer)
        haut.addWidget(titre, 1)
        haut.addSpacing(36)
        racine.addLayout(haut)

        self.corps = QWidget()
        self.corps.setObjectName("corps_menu")
        corps = QVBoxLayout(self.corps)
        corps.setContentsMargins(0, 0, 0, 0)
        corps.setSpacing(4)
        self.defilement = QScrollArea()
        self.defilement.setWidgetResizable(True)
        self.defilement.setFrameShape(QFrame.NoFrame)
        self.defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.defilement.viewport().setAutoFillBackground(False)
        self.defilement.setWidget(self.corps)
        self.corps.setAutoFillBackground(False)  # setWidget l'active
        racine.addWidget(self.defilement, 1)

        # --- carte principale : identite, nouvelle discussion, actions
        carte = QFrame()
        carte.setObjectName("carte_menu")
        dans = QVBoxLayout(carte)
        dans.setContentsMargins(8, 14, 8, 8)
        dans.setSpacing(2)

        identite = QHBoxLayout()
        identite.setContentsMargins(10, 0, 6, 0)
        identite.setSpacing(14)
        logo = QLabel()
        pix = QPixmap(str(DOSSIER / "logo_barre.png"))
        if not pix.isNull():
            dpr = self.devicePixelRatioF() or 1.0
            pix = pix.scaled(
                int(40 * dpr), int(40 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            pix.setDevicePixelRatio(dpr)
            logo.setPixmap(pix)
        identite.addWidget(logo)
        noms = QVBoxLayout()
        noms.setSpacing(1)
        nom = QLabel(f"Sigma {VERSION}")
        nom.setObjectName("nom")
        modele = QLabel(str(getattr(fen, "modele", "")))
        modele.setObjectName("detail")
        noms.addWidget(nom)
        noms.addWidget(modele)
        identite.addLayout(noms, 1)
        dans.addLayout(identite)

        nouvelle = QHBoxLayout()
        nouvelle.setContentsMargins(64, 6, 0, 8)
        act = self._action("Nouvelle discussion  (Ctrl+N)")
        bouton = QPushButton("Nouvelle discussion")
        bouton.setObjectName("contour")
        bouton.setCursor(Qt.PointingHandCursor)
        bouton.setToolTip("Nouvelle discussion  (Ctrl+N)")
        bouton.setAccessibleName("Nouvelle discussion")
        if act is not None:
            bouton.clicked.connect(lambda _=False, a=act: self._declencher(a))
        nouvelle.addWidget(bouton)
        act_reglages = self._action("Réglages…")
        reglages = QPushButton("Réglages…")
        reglages.setObjectName("contour")
        reglages.setCursor(Qt.PointingHandCursor)
        reglages.setAccessibleName("Réglages")
        if act_reglages is not None:
            reglages.clicked.connect(lambda _=False, a=act_reglages: self._declencher(a))
        nouvelle.addWidget(reglages)
        nouvelle.addStretch(1)
        dans.addLayout(nouvelle)
        dans.addWidget(self._separateur())

        self._rangee(
            dans,
            "Joindre une image ou un document…  (Ctrl+O)",
            "document",
            "Joindre une image ou un document…",
            teinte=G_BLEU,
            raccourci="Ctrl+O",
        )
        self._rangee(dans, "Créer une image…", "image", teinte=G_BLEU)
        self._rangee(dans, "Rechercher sur le web", "globe", teinte=G_BLEU)
        self._rangee(
            dans,
            "Capturer une zone de l'écran…  (Ctrl+Maj+S)",
            "capture",
            "Capturer l'écran…",
            raccourci="Ctrl+Maj+S",
        )
        self._rangee(dans, "Skill pour la prochaine question", "ampoule")
        self._rangee(dans, "Exporter la conversation…", "export", "Exporter")
        corps.addWidget(carte)

        # --- mode
        corps.addWidget(self._titre_section("Mode"))
        grille = QGridLayout()
        grille.setContentsMargins(6, 0, 6, 6)
        grille.setSpacing(6)
        groupe = QButtonGroup(self)
        sous_mode = self._sous_menu("Choisir le mode")
        actions_mode = sous_mode.actions() if sous_mode is not None else []
        for i, m in enumerate(modes.MODES):
            libelle = modes.pastille(m)
            b = self._segment(
                "segment",
                libelle,
                getattr(fen, "mode", "standard") == m,
                next(
                    (a for a in actions_mode if self._source(a).startswith(modes.LIBELLES[m])), None
                ),
            )
            groupe.addButton(b)
            grille.addWidget(b, i // 3, i % 3)
            self.segments_mode.append(b)
        corps.addLayout(grille)

        # --- modele
        self._rangee(corps, "Modèle local", "ecran_local", detail=str(getattr(fen, "modele", "")))
        self._rangee(corps, "Modèle en ligne", "nuage", detail=self._coche("Modèle en ligne"))
        corps.addWidget(self._titre_section("Contexte en ligne"))
        niveaux = QHBoxLayout()
        niveaux.setContentsMargins(6, 0, 6, 6)
        niveaux.setSpacing(6)
        groupe_ctx = QButtonGroup(self)
        sous_ctx = self._sous_menu("Contexte en ligne")
        actions_ctx = sous_ctx.actions() if sous_ctx is not None else []
        for cle, libelle in (("small", "Small"), ("medium", "Medium"), ("high", "High")):
            b = self._segment(
                "segment_ctx",
                libelle,
                getattr(fen, "niveau_contexte", "medium") == cle,
                next((a for a in actions_ctx if self._source(a).startswith(libelle)), None),
            )
            groupe_ctx.addButton(b)
            niveaux.addWidget(b, 1)
            self.segments_contexte.append(b)
        corps.addLayout(niveaux)
        corps.addWidget(self._separateur())

        # --- web et outils
        self._rangee(corps, "Recherche web", "globe", detail=self._coche("Recherche web"))
        self._rangee(corps, "Appeler un outil MCP…  (/mcp)", "mcp")
        self._rangee(corps, "Leçons (Apprentissage)", "lecon")
        corps.addWidget(self._separateur())

        # --- systeme
        sous_systeme = self._sous_menu("Système")
        actions_sys = sous_systeme.actions() if sous_systeme is not None else []
        auto = next(
            (
                a
                for a in actions_sys
                if self._source(a).startswith("Vérifier les mises à jour au démarrage")
            ),
            None,
        )
        if auto is not None:
            self._ajouter_interrupteur(corps, auto, self._source(auto))
        for debut, ic in (
            ("Mettre à jour vers", "actualiser"),
            ("Rechercher une mise à jour…", "actualiser"),
            ("Quota", "modele"),
            ("Configurer la clé API NVIDIA", "cle"),
        ):
            act = next((a for a in actions_sys if self._source(a).startswith(debut)), None)
            if act is not None:
                self._ajouter(corps, act, self._source(act), ic)
        self._rangee(corps, "Montrer la barre", "barre")
        corps.addStretch(1)

        # --- pied : liens discrets
        racine.addWidget(self._separateur())
        pied = QHBoxLayout()
        pied.addStretch(1)
        for debut, libelle, nom_objet in (
            ("Aide et raccourcis clavier…  (?)", "Aide ?", "pied"),
            ("Revoir l'accueil guidé…", "Accueil guidé", "pied"),
            ("Quitter", "Quitter", "quitter"),
        ):
            act = self._action(debut)
            b = QPushButton(libelle)
            b.setObjectName(nom_objet)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(libelle)
            b.setEnabled(act is not None and act.isEnabled())
            if act is not None:
                b.clicked.connect(lambda _=False, a=act: self._declencher(a))
            pied.addWidget(b)
        pied.addStretch(1)
        racine.addLayout(pied)

        langue.traduire_interface(self)

    # ---------- construction
    def _separateur(self):
        trait = QFrame()
        trait.setObjectName("separateur_menu")
        return trait

    def _titre_section(self, texte):
        etiquette = QLabel(texte)
        etiquette.setObjectName("section")
        etiquette.setContentsMargins(14, 8, 0, 4)
        return etiquette

    def _segment(self, nom_objet, libelle, actif, action):
        b = QPushButton(libelle)
        b.setObjectName(nom_objet)
        b.setCheckable(True)
        b.setChecked(actif)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.StrongFocus)
        b.setAccessibleName(libelle)
        b.setEnabled(action is not None and action.isEnabled())
        if action is not None:
            b.setToolTip(self._source(action))
            b.clicked.connect(lambda _=False, a=action: self._declencher(a))
        return b

    def _coche(self, titre):
        """Libelle du choix actif d'un sous-menu (valeur affichee sous le titre)."""
        sous = self._sous_menu(titre)
        actif = next((a for a in sous.actions() if a.isChecked()), None) if sous else None
        return langue.t(self._source(actif)) if actif else ""

    def _source(self, action) -> str:
        return str(action.property("fr_action") or action.text())

    def _action(self, debut: str):
        for action in self._menu.actions():
            if not action.isSeparator() and self._source(action).startswith(debut):
                return action
        return None

    def _sous_menu(self, titre: str):
        action = self._action(titre)
        return action.menu() if action is not None else None

    def _rangee(self, conteneur, debut, icone_nom, texte=None, **options):
        action = self._action(debut)
        if action is not None:
            self._ajouter(conteneur, action, texte or self._source(action), icone_nom, **options)

    def _ajouter(self, conteneur, action, texte, icone_nom, **options):
        sous = action.menu()
        libelle = _sans_esperluette(texte)
        b = Rangee(libelle, icone_nom, chevron=sous is not None, **options)
        b.setObjectName("rangee")
        b.setEnabled(action.isEnabled())
        b.setAccessibleName(libelle)
        raccourci = options.get("raccourci")
        b.setToolTip(libelle + (f" ({raccourci})" if raccourci else ""))
        if sous is not None:
            b.clicked.connect(lambda _=False, b=b, s=sous: self._ouvrir_sous(b, s))
        else:
            b.clicked.connect(lambda _=False, a=action: self._declencher(a))
        conteneur.addWidget(b)

    def _ajouter_interrupteur(self, conteneur, action, texte):
        from widgets_ui import Interrupteur

        cadre = QHBoxLayout()
        cadre.setContentsMargins(14, 4, 14, 4)
        cadre.setSpacing(16)
        picto = QLabel()
        picto.setPixmap(icones.icone("actualiser", self._k["doux"], 20).pixmap(20, 20))
        picto.setFixedSize(20, 20)
        etiquette = QLabel(_sans_esperluette(texte))
        etiquette.setObjectName("texte_ligne")
        etiquette.setWordWrap(True)
        inter = Interrupteur()
        inter.setChecked(action.isChecked())
        inter.setEnabled(action.isEnabled())
        inter.setAccessibleName(etiquette.text())
        inter.setToolTip(etiquette.text())
        inter.toggled.connect(
            lambda actif, a=action: a.trigger() if a.isChecked() != actif else None
        )
        cadre.addWidget(picto)
        cadre.addWidget(etiquette, 1)
        cadre.addWidget(inter)
        conteneur.addLayout(cadre)
        self.interrupteurs.append((inter, action))

    # ---------- actions
    def _declencher(self, action):
        self.close()
        action.trigger()

    def _ouvrir_sous(self, bouton, sous):
        pos = bouton.mapToGlobal(QPoint(bouton.width() - 8, 0))
        self.close()
        sous.popup(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(QColor(self._k["feuille"]))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, RAYON_FEUILLE, RAYON_FEUILLE)

    def popup(self, pos):
        ecran = QApplication.screenAt(pos) or QApplication.primaryScreen()
        zone = ecran.availableGeometry() if ecran is not None else None
        self.ensurePolished()
        self.corps.adjustSize()
        voulue = self.corps.sizeHint().height() + 120  # en-tete, pied et marges
        self.setFixedHeight(min(voulue, zone.height() - 24) if zone else voulue)
        if zone is not None:
            x = min(max(pos.x(), zone.left() + 8), zone.right() - self.width() - 8)
            y = min(max(pos.y(), zone.top() + 8), zone.bottom() - self.height() - 8)
            self.move(x, max(zone.top() + 8, y))
        else:
            self.move(pos)
        self.show()
        self.raise_()
        transitions.ouvrir_en_fondu(self)
        if self.segments_mode:
            self.segments_mode[0].setFocus(Qt.OtherFocusReason)
            self.defilement.verticalScrollBar().setValue(0)
