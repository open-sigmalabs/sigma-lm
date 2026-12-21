"""Panneau de menu en grille 2x2 (barre d'entete, badges clavier, segments Mode & Contexte).

Il n'ajoute aucune fonction : chaque ligne declenche une action du menu classique
(`Sigma.menu()`), qui reste la source unique des actions et de leur etat.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

import icones
import langue
import modes
import theme
from fenetre_dialogue import _STYLE_REGLAGES


def _style_menu() -> str:
    sombre = theme.SOMBRE
    bord = "#32353a" if sombre else "#e3e6ea"
    bg_carte = "#222428" if sombre else "#ffffff"
    bg_piste = "#16181b" if sombre else "#f1f4f9"
    fg = "#e8eaed" if sombre else "#1f1f1f"
    fg_doux = "#9aa0a6" if sombre else "#686b6e"
    survol = "#2d3036" if sombre else "#f1f4f9"
    seg_actif_bg = "#124367" if sombre else "#e4ecfb"
    seg_actif_fg = "#d2e8ff" if sombre else "#1f4fb4"
    seg_actif_bd = "#1d5b88" if sombre else "#c9d8f5"
    pri_bg = "#1a73e8" if sombre else "#3a6fd8"
    pri_hov = "#1967d2" if sombre else "#2f5fc0"
    quitter_fg = "#f28b82" if sombre else "#b3261e"
    quitter_bg = "#352021" if sombre else "#fce8e6"
    quitter_bd = "#573031" if sombre else "#f3c7c3"
    quitter_hov = "#47292a" if sombre else "#f8d7d4"
    disabled_fg = "#6f7378" if sombre else "#a8adb4"
    touche_bg = "#2b2e34" if sombre else "#eef2f8"
    touche_bd = "#43474f" if sombre else "#d5d9de"

    return _STYLE_REGLAGES + f"""
        QFrame#panneau_menu {{
            background: transparent;
            border: none;
        }}
        QFrame#carte_menu {{
            background: {bg_carte};
            border: 1px solid {bord};
            border-radius: 14px;
        }}
        QFrame#separateur_menu {{
            background: {bord};
            border: none;
            max-height: 1px;
            min-height: 1px;
        }}
        QLabel#titre_carte {{
            font-size: 13px;
            font-weight: 600;
            color: {fg};
        }}
        QLabel#section {{
            font-size: 12px;
            font-weight: 500;
            color: {fg_doux};
        }}
        QLabel#section_mode {{
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.7px;
            color: {fg_doux};
        }}
        QLabel#texte_ligne {{
            font-size: 13px;
            color: {fg};
        }}
        QLabel#touche_menu {{
            background: {touche_bg};
            color: {fg_doux};
            border: 1px solid {touche_bd};
            border-radius: 5px;
            padding: 0px 6px;
            font-size: 11px;
            font-weight: 500;
        }}
        QLabel#touche_pri {{
            background: rgba(255, 255, 255, 0.14);
            color: rgba(255, 255, 255, 0.92);
            border: 1px solid rgba(255, 255, 255, 0.28);
            border-radius: 5px;
            padding: 0px 6px;
            font-size: 11px;
            font-weight: 600;
        }}
        QFrame#nouvelle_pilule {{
            background: {pri_bg};
            border: 1px solid {pri_bg};
            border-radius: 13px;
        }}
        QFrame#nouvelle_pilule:hover {{
            background: {pri_hov};
            border-color: {pri_hov};
        }}
        QPushButton#nouvelle_discussion {{
            background: transparent;
            color: #ffffff;
            border: none;
            padding: 5px 4px 5px 8px;
            font-size: 13px;
            font-weight: 600;
            text-align: left;
        }}
        QPushButton#entete_action {{
            background: transparent;
            color: {fg};
            border: 1px solid transparent;
            border-radius: 11px;
            padding: 5px 7px;
            font-size: 12px;
            font-weight: 500;
        }}
        QPushButton#entete_action:hover {{
            background: {survol};
        }}
        QPushButton#ligne_menu {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: 9px;
            text-align: left;
            padding: 6px 26px 6px 8px;
            font-weight: 400;
            font-size: 13px;
            color: {fg};
        }}
        QPushButton#ligne_menu_touche {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: 9px;
            text-align: left;
            padding: 6px 96px 6px 8px;
            font-weight: 400;
            font-size: 13px;
            color: {fg};
        }}
        QPushButton#ligne_menu:hover, QPushButton#ligne_menu_touche:hover {{
            background: {survol};
        }}
        QPushButton#ligne_menu:focus, QPushButton#ligne_menu_touche:focus {{
            border: 1.5px solid #3a6fd8;
        }}
        QPushButton#ligne_menu:disabled, QPushButton#ligne_menu_touche:disabled {{
            color: {disabled_fg};
        }}
        QPushButton#pied_reglages {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: 10px;
            padding: 6px 10px;
            font-size: 13px;
            font-weight: 500;
            color: {fg};
            text-align: left;
        }}
        QPushButton#pied_reglages:hover {{
            background: {survol};
        }}
        QPushButton#quitter {{
            background: {quitter_bg};
            color: {quitter_fg};
            border: 1px solid {quitter_bd};
            border-radius: 14px;
            min-height: 20px;
            padding: 5px 14px;
            font-size: 13px;
            font-weight: 600;
        }}
        QPushButton#quitter:hover {{
            background: {quitter_hov};
        }}
        QPushButton#quitter:focus {{
            border: 1.5px solid {quitter_fg};
        }}
        QFrame#segments {{
            background: {bg_piste};
            border: 1px solid {bord};
            border-radius: 16px;
        }}
        QFrame#segments_ctx {{
            background: {bg_piste};
            border: 1px solid {bord};
            border-radius: 12px;
        }}
        QPushButton#segment {{
            background: transparent;
            color: {fg_doux};
            border: 1px solid transparent;
            border-radius: 12px;
            padding: 5px 10px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton#segment:hover {{
            color: {fg};
        }}
        QPushButton#segment:checked {{
            background: {seg_actif_bg};
            color: {seg_actif_fg};
            border-color: {seg_actif_bd};
        }}
        QPushButton#segment:disabled {{
            color: {disabled_fg};
        }}
        QPushButton#segment_ctx {{
            background: transparent;
            color: {fg_doux};
            border: 1px solid transparent;
            border-radius: 9px;
            padding: 4px 8px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton#segment_ctx:hover {{
            color: {fg};
        }}
        QPushButton#segment_ctx:checked {{
            background: {seg_actif_bg};
            color: {seg_actif_fg};
            border-color: {seg_actif_bd};
        }}
    """


def _sans_esperluette(texte: str) -> str:
    return texte.replace("&&", "\x00").replace("&", "").replace("\x00", "&")


class PanneauMenu(QFrame):
    """Menu de la barre en grille 2x2 : le `QMenu` fourni reste la source des actions."""

    def __init__(self, fen, menu):
        super().__init__(fen, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.fen = fen
        self._menu = menu
        self.segments_mode = []
        self.segments_contexte = []
        self.interrupteurs = []

        self._couleur_texte = "#e8eaed" if theme.SOMBRE else "#1f1f1f"
        self._couleur_doux = "#9aa0a6" if theme.SOMBRE else "#686b6e"
        self._couleur_accent = "#d2e8ff" if theme.SOMBRE else "#1f4fb4"
        self._couleur_quitter = "#f28b82" if theme.SOMBRE else "#b3261e"
        self._bg_panneau = "#1b1d20" if theme.SOMBRE else "#f8f9fb"
        self._bord_panneau = "#32353a" if theme.SOMBRE else "#e3e6ea"

        self.setObjectName("panneau_menu")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(_style_menu())
        self.setFixedWidth(696)

        racine = QVBoxLayout(self)
        racine.setContentsMargins(18, 16, 18, 14)
        racine.setSpacing(12)

        # --- 1. Barre d'entete : + Nouvelle discussion [Ctrl+N] | Exporter | Aide ? | Accueil guide
        entete = QHBoxLayout()
        entete.setSpacing(6)
        act_nouv = self._action("Nouvelle discussion  (Ctrl+N)")
        pilule_nouv = QFrame()
        pilule_nouv.setObjectName("nouvelle_pilule")
        pilule_nouv.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        pilule_nouv.setCursor(Qt.PointingHandCursor)
        lay_nouv = QHBoxLayout(pilule_nouv)
        lay_nouv.setContentsMargins(6, 1, 10, 1)
        lay_nouv.setSpacing(8)
        btn_nouv = QPushButton("Nouvelle discussion")
        btn_nouv.setObjectName("nouvelle_discussion")
        btn_nouv.setIcon(icones.icone("plus", "#ffffff", 15))
        btn_nouv.setIconSize(QSize(15, 15))
        btn_nouv.setCursor(Qt.PointingHandCursor)
        btn_nouv.setFocusPolicy(Qt.StrongFocus)
        btn_nouv.setAccessibleName("Nouvelle discussion")
        btn_nouv.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lay_nouv.addWidget(btn_nouv)
        badge_n = QLabel("Ctrl+N")
        badge_n.setObjectName("touche_pri")
        badge_n.setFixedHeight(20)
        badge_n.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay_nouv.addWidget(badge_n, 0, Qt.AlignVCenter)
        if act_nouv is not None:
            btn_nouv.clicked.connect(lambda: self._declencher(act_nouv))
            pilule_nouv.mousePressEvent = lambda _e, a=act_nouv: self._declencher(a)
        else:
            btn_nouv.setEnabled(False)
        entete.addWidget(pilule_nouv)
        entete.addStretch(1)

        for debut, texte, ic in (
            ("Exporter la conversation…", "Exporter", "export"),
            ("Aide et raccourcis clavier…  (?)", "Aide ?", "aide"),
            ("Revoir l'accueil guidé…", "Accueil guidé", "boussole"),
        ):
            act = self._action(debut)
            b = QPushButton(texte)
            b.setObjectName("entete_action")
            b.setIcon(icones.icone(ic, self._couleur_doux, 15))
            b.setIconSize(QSize(15, 15))
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.StrongFocus)
            b.setAccessibleName(texte)
            if act is not None:
                b.setEnabled(act.isEnabled())
                b.clicked.connect(lambda _=False, a=act: self._declencher(a))
            else:
                b.setEnabled(False)
            entete.addWidget(b)
        racine.addLayout(entete)

        # --- 2. Barre segmentee MODE
        bloc_mode = QVBoxLayout()
        bloc_mode.setSpacing(6)
        lbl_mode = QLabel("MODE")
        lbl_mode.setObjectName("section_mode")
        bloc_mode.addWidget(lbl_mode)

        segments = QFrame()
        segments.setObjectName("segments")
        rangee = QHBoxLayout(segments)
        rangee.setContentsMargins(4, 4, 4, 4)
        rangee.setSpacing(4)
        groupe = QButtonGroup(segments)
        groupe.setExclusive(True)
        sous_mode = self._sous_menu("Choisir le mode")
        actions_mode = sous_mode.actions() if sous_mode is not None else []
        for m in modes.MODES:
            lib_court = modes.pastille(m)
            bouton = QPushButton(lib_court)
            bouton.setObjectName("segment")
            bouton.setCheckable(True)
            bouton.setCursor(Qt.PointingHandCursor)
            bouton.setFocusPolicy(Qt.StrongFocus)
            bouton.setAccessibleName(lib_court)
            action = next((a for a in actions_mode
                           if self._source(a).startswith(modes.LIBELLES[m])), None)
            actif = getattr(fen, "mode", "standard") == m
            bouton.setChecked(actif)
            if actif:
                bouton.setIcon(icones.icone("ok", self._couleur_accent, 13))
                bouton.setIconSize(QSize(13, 13))
            if action is None:
                bouton.setEnabled(False)
            else:
                bouton.setEnabled(action.isEnabled())
                bouton.setToolTip(self._source(action))
                bouton.clicked.connect(lambda _=False, a=action: self._declencher(a))
            groupe.addButton(bouton)
            rangee.addWidget(bouton, 1)
            self.segments_mode.append(bouton)
        bloc_mode.addWidget(segments)
        racine.addLayout(bloc_mode)

        # --- 3. Grille 2x2 de cartes
        grille_cartes = QGridLayout()
        grille_cartes.setSpacing(12)
        grille_cartes.setColumnStretch(0, 1)
        grille_cartes.setColumnStretch(1, 1)

        # Carte (0, 0) : Actions & Medias
        c_act = self._carte_grille(grille_cartes, 0, 0, "Actions & Médias", "media")
        for debut, texte, ic, raccourci in (
            ("Joindre une image…", "Joindre une image…", "image", None),
            ("Joindre un document…  (Ctrl+O)", "Joindre un document…", "document", "Ctrl+O"),
            ("Capturer une zone de l'écran…  (Ctrl+Maj+S)", "Capturer l'écran…", "capture", "Ctrl+Maj+S"),
            ("Actions rapides", "Actions rapides", "eclair", None),
            ("Skill pour la prochaine question", "Skill pour la prochaine question", "ampoule", None),
            ("Montrer la barre", "Montrer la barre", "barre", None),
        ):
            self._ajouter_ligne(c_act, self._action(debut), texte, ic, raccourci=raccourci)
        c_act.addStretch(1)

        # Carte (0, 1) : Modele & Contexte
        c_mod = self._carte_grille(grille_cartes, 0, 1, "Modèle & Contexte", "modele")
        self._ajouter_ligne(c_mod, self._action("Modèle local"), "Modèle local", "ecran_local")
        self._ajouter_ligne(c_mod, self._action("Modèle en ligne"), "Modèle en ligne", "nuage")

        lbl_ctx = QLabel("Contexte en ligne")
        lbl_ctx.setObjectName("section")
        lbl_ctx.setContentsMargins(6, 6, 0, 2)
        c_mod.addWidget(lbl_ctx)

        seg_ctx = QFrame()
        seg_ctx.setObjectName("segments_ctx")
        row_ctx = QHBoxLayout(seg_ctx)
        row_ctx.setContentsMargins(3, 3, 3, 3)
        row_ctx.setSpacing(3)
        grp_ctx = QButtonGroup(seg_ctx)
        grp_ctx.setExclusive(True)
        sous_ctx = self._sous_menu("Contexte en ligne")
        actions_ctx = sous_ctx.actions() if sous_ctx is not None else []
        for cle, lib in (("small", "Small"), ("medium", "Medium"), ("high", "High")):
            b_ctx = QPushButton(lib)
            b_ctx.setObjectName("segment_ctx")
            b_ctx.setCheckable(True)
            b_ctx.setCursor(Qt.PointingHandCursor)
            b_ctx.setFocusPolicy(Qt.StrongFocus)
            b_ctx.setAccessibleName(lib)
            b_ctx.setChecked(getattr(fen, "niveau_contexte", "medium") == cle)
            act_c = next((a for a in actions_ctx if self._source(a).startswith(lib)), None)
            if act_c is not None:
                b_ctx.setToolTip(self._source(act_c))
                b_ctx.clicked.connect(lambda _=False, a=act_c: self._declencher(a))
            else:
                b_ctx.setEnabled(False)
            grp_ctx.addButton(b_ctx)
            row_ctx.addWidget(b_ctx, 1)
            self.segments_contexte.append(b_ctx)
        c_mod.addWidget(seg_ctx)

        self._ajouter_ligne(
            c_mod,
            self._action("Mots privés (toujours en local)…"),
            "Mots privés (toujours en local)…",
            "confidentialite",
        )
        c_mod.addStretch(1)

        # Carte (1, 0) : Web & Outils
        c_web = self._carte_grille(grille_cartes, 1, 0, "Web & Outils", "globe")
        self._ajouter_ligne(c_web, self._action("Recherche web"), "Recherche web", "globe")
        self._ajouter_ligne(
            c_web,
            self._action("Appeler un outil MCP…  (/mcp)"),
            "Appeler un outil MCP…  (/mcp)",
            "mcp",
        )
        self._ajouter_ligne(
            c_web,
            self._action("Leçons (Apprentissage)"),
            "Leçons (Apprentissage)",
            "lecon",
        )
        c_web.addStretch(1)

        # Carte (1, 1) : Systeme
        c_sys = self._carte_grille(grille_cartes, 1, 1, "Système", "systeme")
        sous_systeme = self._sous_menu("Système")
        actions_sys = sous_systeme.actions() if sous_systeme is not None else []
        for debut, ic in (
            ("Lancer au démarrage de Windows", "barre"),
            ("Vérifier les mises à jour au démarrage", "actualiser"),
        ):
            act_sw = next((a for a in actions_sys if self._source(a).startswith(debut)), None)
            if act_sw is not None:
                self._ajouter_interrupteur(c_sys, act_sw, self._source(act_sw), ic)
        for debut, ic in (
            ("Mettre à jour vers", "actualiser"),
            ("Rechercher une mise à jour…", "actualiser"),
            ("Quota", "modele"),
            ("Configurer la clé API NVIDIA", "cle"),
            ("Relancer les tests de démarrage", "ok_cercle"),
        ):
            act_s = next((a for a in actions_sys if self._source(a).startswith(debut)), None)
            if act_s is not None:
                self._ajouter_ligne(c_sys, act_s, icone_nom=ic)
        c_sys.addStretch(1)

        racine.addLayout(grille_cartes)

        # --- 4. Pied de page : Reglages... (gauche) | Quitter (droite)
        sep = QFrame()
        sep.setObjectName("separateur_menu")
        sep.setFrameShape(QFrame.HLine)
        racine.addWidget(sep)

        pied = QHBoxLayout()
        pied.setContentsMargins(2, 2, 2, 0)
        act_reg = self._action("Réglages…")
        if act_reg is not None:
            b_reg = QPushButton(_sans_esperluette(self._source(act_reg)))
            b_reg.setObjectName("pied_reglages")
            b_reg.setIcon(icones.icone("systeme", self._couleur_doux, 15))
            b_reg.setIconSize(QSize(15, 15))
            b_reg.setCursor(Qt.PointingHandCursor)
            b_reg.setFocusPolicy(Qt.StrongFocus)
            b_reg.setAccessibleName("Réglages")
            b_reg.clicked.connect(lambda: self._declencher(act_reg))
            pied.addWidget(b_reg)
        pied.addStretch(1)

        quitter = self._action("Quitter")
        if quitter is not None:
            b_quit = QPushButton(_sans_esperluette(self._source(quitter)))
            b_quit.setObjectName("quitter")
            b_quit.setIcon(icones.icone("quitter", self._couleur_quitter, 15))
            b_quit.setIconSize(QSize(15, 15))
            b_quit.setCursor(Qt.PointingHandCursor)
            b_quit.setFocusPolicy(Qt.StrongFocus)
            b_quit.setAccessibleName("Quitter")
            b_quit.clicked.connect(lambda: self._declencher(quitter))
            pied.addWidget(b_quit)
        racine.addLayout(pied)

        langue.traduire_interface(self)

    # ---------- construction
    def _carte_grille(self, grille: QGridLayout, ligne: int, col: int, titre: str, icone_nom: str) -> QVBoxLayout:
        carte = QFrame()
        carte.setObjectName("carte_menu")
        page = QVBoxLayout(carte)
        page.setContentsMargins(12, 12, 12, 12)
        page.setSpacing(3)

        entete = QHBoxLayout()
        entete.setContentsMargins(4, 0, 0, 6)
        entete.setSpacing(7)
        lbl_ic = QLabel()
        lbl_ic.setPixmap(icones.icone(icone_nom, self._couleur_doux, 16).pixmap(16, 16))
        lbl_ic.setFixedSize(16, 16)
        entete.addWidget(lbl_ic)

        label = QLabel(titre)
        label.setObjectName("titre_carte")
        entete.addWidget(label, 1)
        page.addLayout(entete)

        grille.addWidget(carte, ligne, col)
        return page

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

    def _ajouter_ligne(
        self,
        conteneur: QVBoxLayout,
        action,
        texte: str | None = None,
        icone_nom: str | None = None,
        raccourci: str | None = None,
    ):
        if action is None:
            return None
        libelle = _sans_esperluette(texte if texte is not None else action.text())
        bouton = QPushButton(libelle)
        bouton.setObjectName("ligne_menu_touche" if raccourci else "ligne_menu")
        bouton.setCursor(Qt.PointingHandCursor)
        bouton.setFocusPolicy(Qt.StrongFocus)
        bouton.setEnabled(action.isEnabled())
        bouton.setAccessibleName(libelle)
        bouton.setToolTip(libelle + (f" ({raccourci})" if raccourci else ""))
        if icone_nom:
            bouton.setIcon(icones.icone(icone_nom, self._couleur_doux, 15))
            bouton.setIconSize(QSize(15, 15))

        sous = action.menu()
        if sous is not None or raccourci:
            row = QHBoxLayout(bouton)
            row.setContentsMargins(0, 0, 8, 0)
            row.addStretch(1)
            if raccourci:
                badge = QLabel(raccourci)
                badge.setObjectName("touche_menu")
                badge.setFixedHeight(20)
                badge.setAttribute(Qt.WA_TransparentForMouseEvents)
                row.addWidget(badge, 0, Qt.AlignVCenter)
            if sous is not None:
                chev = QLabel()
                chev.setAttribute(Qt.WA_TransparentForMouseEvents)
                chev.setPixmap(icones.icone("chevron", self._couleur_doux, 13).pixmap(13, 13))
                row.addWidget(chev)
        if sous is not None:
            bouton.clicked.connect(lambda _=False, b=bouton, s=sous: self._ouvrir_sous(b, s))
        else:
            bouton.clicked.connect(lambda _=False, a=action: self._declencher(a))
        conteneur.addWidget(bouton)
        return bouton

    def _ajouter_interrupteur(
        self, conteneur: QVBoxLayout, action, texte: str, icone_nom: str | None = None
    ):
        if action is None:
            return None
        from widgets_ui import Interrupteur

        cadre = QHBoxLayout()
        cadre.setContentsMargins(8, 3, 4, 3)
        cadre.setSpacing(8)
        if icone_nom:
            lbl_ic = QLabel()
            lbl_ic.setPixmap(icones.icone(icone_nom, self._couleur_doux, 15).pixmap(15, 15))
            lbl_ic.setFixedSize(15, 15)
            cadre.addWidget(lbl_ic)
        label = QLabel(_sans_esperluette(texte))
        label.setObjectName("texte_ligne")
        label.setWordWrap(True)
        interrupteur = Interrupteur()
        interrupteur.setChecked(action.isChecked())
        interrupteur.setEnabled(action.isEnabled())
        interrupteur.setAccessibleName(label.text())
        interrupteur.setToolTip(label.text())
        interrupteur.toggled.connect(
            lambda actif, a=action: a.trigger() if a.isChecked() != actif else None)
        cadre.addWidget(label, 1)
        cadre.addWidget(interrupteur)
        conteneur.addLayout(cadre)
        self.interrupteurs.append((interrupteur, action))
        return interrupteur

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
        p.setBrush(QColor(self._bg_panneau))
        p.setPen(QPen(QColor(self._bord_panneau), 1))
        p.drawRoundedRect(r, 18, 18)

    def popup(self, pos):
        self.adjustSize()
        ecran = QApplication.screenAt(pos) or QApplication.primaryScreen()
        if ecran is not None:
            zone = ecran.availableGeometry()
            x = min(max(pos.x(), zone.left() + 8), zone.right() - self.width() - 8)
            y = min(max(pos.y(), zone.top() + 8), zone.bottom() - self.height() - 8)
            self.move(x, max(zone.top() + 8, y))
        else:
            self.move(pos)
        self.show()
        self.raise_()
        if self.segments_mode:
            self.segments_mode[0].setFocus()
