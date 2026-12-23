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
from dialogue_colab import DialogueColab
from dialogue_accueil import DialogueAccueil
from dialogue_statut import DialogueStatut
from dialogue_base import (
    _BOUTONS,
    _CHAMPS,
    _COCHE,
    _DialogueCarte,
    _FICHIER_COCHE,
    _STYLE_ACCUEIL,
    _STYLE_COLAB,
    _STYLE_MCP,
    _STYLE_REGLAGES,
    _STYLE_STATUT,
    _onglet,
)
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
import journal
import rapport_support
from pathlib import Path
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
from design import ombre_portee
from interface import DOSSIER, FOND_PAGE, MARGE, RAYON, contour
import theme
from theme import c
from widgets_ui import Interrupteur, Jauge


_STYLE = c(
    "QDialog { background: #f8f9fb; color: #1f1f1f; }"
    "QLabel { color: #1f1f1f; }" + _BOUTONS + _CHAMPS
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
        return [self.tableau.item(i).data(Qt.UserRole) or "" for i in range(self.tableau.count())]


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
            (
                self._page_modele(),
                "Modèle et envoi",
                "Configurez les modèles d'IA, le contexte et la recherche web.",
            ),
            (
                self._page_confidentialite(),
                "Confidentialité",
                "Ce qui reste sur cet ordinateur et ce qui peut partir en ligne.",
            ),
            (self._page_systeme(), "Système", "Langue, thème, démarrage et mises à jour."),
            (self._page_mcp(), "MCP", "Outils externes, appelés seulement après ton accord."),
            (self._page_mode(), "Mode", "Choisis la façon dont Sigma travaille."),
            (self._page_voix(), "Voix", "Dictée et lecture à voix haute, en local."),
        )
        for page, titre, description in pages:
            onglets.addTab(_onglet(page, titre, description), titre)
        onglets.tabBar().hide()  # la navigation est la barre laterale (icones + texte)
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
                    "QLineEdit",
                    "QPlainTextEdit",
                    "QComboBox",
                    "QCheckBox",
                    "QPushButton",
                    "QListWidget",
                    "QSpinBox",
                ):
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
            item.setIcon(
                icones.icone(
                    icones.NOMS[i],
                    c("#1f4fb4") if i == self.onglets.currentIndex() else c("#686b6e"),
                )
            )
            item.setToolTip(self.onglets.tabText(i))
            item.setSizeHint(QSize(150, 42))
        self.barre_laterale.setAccessibleDescription(
            f"{self.onglets.count()} pages : "
            + ", ".join(self.onglets.tabText(i) for i in range(self.onglets.count()))
        )

    def showEvent(self, e):
        super().showEvent(e)
        self._synchroniser_barre()  # apres la traduction de l'interface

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
            lambda nom: nom and self.fen.choisir_modele(nom)
        )
        form.addRow("Modèle local :", self.combo_local)

        self.combo_en_ligne = QComboBox()
        for mode in MODES:
            self.combo_en_ligne.addItem(LIBELLES_EN_LIGNE[mode], mode)
        idx = self.combo_en_ligne.findData(getattr(self.fen, "mode_en_ligne", "auto"))
        if idx >= 0:
            self.combo_en_ligne.setCurrentIndex(idx)
        self.combo_en_ligne.currentIndexChanged.connect(
            lambda _i: self.fen.choisir_en_ligne(self.combo_en_ligne.currentData())
        )
        form.addRow("Modèle en ligne :", self.combo_en_ligne)

        self.combo_niveau = QComboBox()
        for cle, cfg in NIVEAUX.items():
            self.combo_niveau.addItem(cfg["libelle"], cle)
        idx = self.combo_niveau.findData(getattr(self.fen, "niveau_contexte", NIVEAU_DEFAUT))
        if idx >= 0:
            self.combo_niveau.setCurrentIndex(idx)
        self.combo_niveau.currentIndexChanged.connect(
            lambda _i: self.fen.choisir_niveau(self.combo_niveau.currentData())
        )
        form.addRow("Contexte en ligne :", self.combo_niveau)

        self.case_notes = QCheckBox("Joindre mes notes pertinentes (Medium et High)")
        self.case_notes.setChecked(bool(getattr(self.fen, "notes_en_ligne", False)))
        self.case_notes.toggled.connect(lambda actif: self.fen.basculer_notes_en_ligne(bool(actif)))
        form.addRow("", self.case_notes)

        self.combo_web = QComboBox()
        for mode, libelle in (
            ("auto", "Automatique"),
            ("toujours", "Toujours"),
            ("jamais", "Jamais"),
        ):
            self.combo_web.addItem(libelle, mode)
        idx = self.combo_web.findData(getattr(self.fen, "mode_web", "auto"))
        if idx >= 0:
            self.combo_web.setCurrentIndex(idx)
        self.combo_web.currentIndexChanged.connect(
            lambda _i: self.fen.choisir_web(self.combo_web.currentData())
        )
        form.addRow("Recherche web :", self.combo_web)
        page.addLayout(form)

        packs_titre = QLabel("Packs optionnels (téléchargés seulement à la demande)")
        packs_titre.setStyleSheet("font-weight: 600; margin-top: 8px;")
        page.addWidget(packs_titre)
        self.case_hors_ligne = QCheckBox(
            "Mode hors-ligne (secours local : llama.cpp + gemma-3-1b-it, ~850 Mo)"
        )
        self.case_hors_ligne.setChecked(bool(getattr(self.fen, "mode_hors_ligne", False)))
        self.case_hors_ligne.toggled.connect(lambda actif: self.fen.activer_hors_ligne(bool(actif)))
        page.addWidget(self.case_hors_ligne)
        self.etat_pack_hors_ligne = QLabel(
            "Secours local : installé."
            if packs.hors_ligne_installe()
            else "Secours local : non installé (Colab et NVIDIA NIM fonctionnent sans lui)."
        )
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
        etat = (
            "regex + pack renforcé piily-small"
            if filtre_pii.disponible()
            else "regex seule (zéro Mo, toujours active)"
        )
        info = QLabel(
            f"Filtre de données personnelles : {etat}.\n"
            "La regex ne demande aucun téléchargement. Le pack renforcé "
            "est facultatif et se trouve ci-dessous, dans les réglages avancés."
        )
        info.setWordWrap(True)
        page.addWidget(info)
        self.case_filtre_pii = QCheckBox(
            "Utiliser le pack renforcé en plus de la regex (noms, adresses, numéros)"
        )
        self.case_filtre_pii.setChecked(
            str(self.fen.reglages.value("filtre_pii", True)).lower() in ("true", "1")
        )
        self.case_filtre_pii.toggled.connect(lambda actif: self._basculer_filtre(bool(actif)))
        page.addWidget(self.case_filtre_pii)

        avance = QLabel("Réglages avancés — pack Confidentialité renforcée (~107 Mo)")
        avance.setStyleSheet("font-weight: 600; margin-top: 8px;")
        page.addWidget(avance)
        self.label_pack_pii = QLabel(
            "Pack installé."
            if packs.confidentialite_installe()
            else "Non installé : installe-le seulement si tu veux détecter les noms "
            "et adresses sans format (piily-small ONNX, ~107 Mo)."
        )
        self.label_pack_pii.setWordWrap(True)
        page.addWidget(self.label_pack_pii)
        self.btn_pack_pii = self._bouton(
            "Installer le pack Confidentialité renforcée (~107 Mo)", "secondaire"
        )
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
        filtre_sensible.activer_modele_pii(bool(actif))

    def _installer_secours(self):
        self.btn_secours.setEnabled(False)
        self.etat_pack_hors_ligne.setText(
            "Téléchargement lancé — suivi dans la barre d'état de Sigma."
        )

        def fin(ok, message):
            self.etat_pack_hors_ligne.setText(
                "Secours local : installé." if ok else f"Échec : {message}"
            )
            self.btn_secours.setEnabled(not ok)

        self.fen.lancer_pack("hors_ligne", suite=fin)

    def _installer_modele_local(self):
        cle = self.combo_pack_modele.currentData()
        if not cle:
            return
        self.btn_pack_modele.setEnabled(False)
        self.etat_pack_hors_ligne.setText(
            "Téléchargement lancé — suivi dans la barre d'état de Sigma."
        )

        def fin(ok, message):
            self.etat_pack_hors_ligne.setText(
                "Modèle local et llama.cpp installés." if ok else f"Échec : {message}"
            )
            self.btn_pack_modele.setEnabled(not ok)
            self.btn_secours.setEnabled(not packs.hors_ligne_installe())

        self.fen.lancer_pack("hors_ligne", suite=fin, modele=cle)

    def _installer_pack_pii(self):
        self.btn_pack_pii.setEnabled(False)
        self.label_pack_pii.setText("Téléchargement lancé — suivi dans la barre d'état de Sigma.")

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
            str(self.fen.reglages.value("maj_auto", True)).lower() in ("true", "1")
        )
        self.case_maj_auto.toggled.connect(
            lambda actif: self.fen.reglages.setValue("maj_auto", bool(actif))
        )
        form.addRow("", self.case_maj_auto)
        page.addLayout(form)
        self.btn_maj = self._bouton("Rechercher une mise à jour…", "secondaire")
        self.btn_maj.clicked.connect(self._verifier_maj)
        page.addWidget(self.btn_maj, alignment=Qt.AlignLeft)
        self.btn_verif = self._bouton("Vérifier l'installation…", "secondaire")
        self.btn_verif.setToolTip("Même contrôle que « sigma --verif » : lecture seule.")
        self.btn_verif.clicked.connect(self._verifier_installation)
        page.addWidget(self.btn_verif, alignment=Qt.AlignLeft)
        self.btn_rapport = self._bouton("Exporter le rapport de support…", "secondaire")
        self.btn_rapport.setToolTip(
            "Contrôle d'installation et journal. Ni questions, ni réponses, ni clés."
        )
        self.btn_rapport.clicked.connect(self._exporter_rapport)
        page.addWidget(self.btn_rapport, alignment=Qt.AlignLeft)
        page.addWidget(QLabel(f"Version {VERSION} {langue.t('— dossier :')} {DOSSIER_APP}"))
        page.addStretch(1)
        return page

    def _exporter_rapport(self):
        chemin, _ = QFileDialog.getSaveFileName(
            self,
            langue.t("Exporter le rapport de support…"),
            str(Path.home() / "sigma-rapport.txt"),
            "Texte (*.txt)",
        )
        if not chemin:
            return
        lg = langue.langue()

        def travail():
            Path(chemin).write_text(rapport_support.composer(lg), encoding="utf-8")

        def fini(_resultat, erreur):
            if erreur:
                journal.evenement("rapport_support_echec")
            self.btn_rapport.setText(
                langue.t("Écriture impossible" if erreur else "Rapport enregistré")
            )

        en_fond.lancer(travail, fini, self)

    def _page_voix(self):
        """Dictee et lecture : tout reste sur la machine, aucun audio n'est ecrit sur le disque."""
        import voix

        page = QVBoxLayout()
        note = QLabel(
            "La voix reste sur cet ordinateur : aucun son n'est enregistré dans un "
            "fichier ni envoyé en ligne, même si le mode en ligne est actif."
        )
        note.setWordWrap(True)
        page.addWidget(note)
        self.case_dictee = QCheckBox("Dictée vocale (micro, Ctrl+Maj+Espace)")
        self.case_dictee.setChecked(
            str(self.fen.reglages.value("voix_dictee", True)).lower() in ("true", "1")
        )
        self.case_lecture = QCheckBox("Lecture à voix haute de la réponse (voix neuronale locale)")
        self.case_lecture.setChecked(
            str(self.fen.reglages.value("voix_lecture", False)).lower() in ("true", "1")
        )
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
        etat_pack = (
            "Pack Voix : installé."
            if packs.voix_installe()
            else "Pack Voix (~300 Mo) : non installé. Il se télécharge "
            "automatiquement au premier clic sur Lire ou le micro."
        )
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
            "règle local/en ligne et confirmations restent obligatoires."
        )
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
        dossier = QFileDialog.getExistingDirectory(
            self, "Dossier de travail du mode coding", self.fen.dossier_coding or ""
        )
        if dossier and self.fen.choisir_dossier_coding(dossier):
            self.champ_coding.setText(self.fen.dossier_coding)

    # ---------- onglet 4 ----------
    def _page_mcp(self):
        page = QVBoxLayout()
        intro = QLabel(
            "Serveurs MCP locaux (stdio) ou distants (HTTPS, liste blanche d'hôtes). "
            "Aucun serveur n'est lancé au démarrage.\n"
            "Chaque appel d'outil demande ta confirmation et est noté dans le journal local."
        )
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
            self.liste_mcp.addItem(
                "Aucun serveur configuré (copie mcp.exemple.json vers mcp.json)."
            )
            langue.traduire_interface(self)
            return
        for nom, cfg in serveurs.items():
            outils = cfg.get("outils")
            detail = (
                f"outils autorisés : {', '.join(outils)}"
                if outils
                else "tous les outils (avec accord)"
            )
            if mcp.est_distant(cfg):
                hote = mcp.hote_serveur(cfg) or "hôte inconnu"
                self.liste_mcp.addItem(f"{nom} — HTTPS {hote} ({detail})")
            else:
                arguments = " ".join(cfg.get("arguments") or [])
                self.liste_mcp.addItem(f"{nom} — {cfg.get('commande', '?')} {arguments} ({detail})")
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
        actuelle = securite.reveler(str(fen.reglages.value("nim_api_key", "") or ""))
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(10)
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
        racine.setContentsMargins(MARGE + 24, MARGE + 18, MARGE + 24, MARGE + 16)
        racine.setSpacing(8)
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
