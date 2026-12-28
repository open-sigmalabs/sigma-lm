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
import dialogue_tor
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
from design import COLONNE, E1, E2, E3, E4, E6
from theme import SECONDAIRE
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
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
from dialogue_extras import (  # noqa: E402,F401
    DialogueAide,
    DialogueCle,
    DialogueMcp,
    DialogueConfirmer,
    DialogueLecon,
)
from dialogue_extras import _STYLE_AIDE, _STYLE_CLE  # noqa: E402,F401


class DialogueReglages(_DialogueCarte):
    """Fenetre de reglages : modele, envoi en ligne, confidentialite, systeme, MCP."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.setWindowTitle(f"Sigma {VERSION} — Réglages")
        self.setStyleSheet(_STYLE_REGLAGES)
        self.resize(880, 600)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + E6, MARGE + E6, MARGE + E6, MARGE + E6)
        racine.setSpacing(E4)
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
            (self._page_voix(), "Voix", "Dictée et lecture à voix haute, gratuites par défaut."),
        )
        for page, titre, description in pages:
            defilement = QScrollArea()
            defilement.setWidgetResizable(True)
            defilement.setFrameShape(QFrame.NoFrame)
            defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            contenu = _onglet(page, titre, description)
            page.setContentsMargins(0, 0, E2, 0)
            defilement.setWidget(contenu)
            contenu.setAutoFillBackground(False)
            onglets.addTab(defilement, titre)
        onglets.tabBar().hide()  # la navigation est la barre laterale (icones + texte)
        # colonne secondaire (30 %) : identite et navigation ; le reste est la page
        colonne = QVBoxLayout()
        colonne.setSpacing(E6)
        self._entete(colonne, "Réglages")
        navigation = self._construire_barre_laterale()
        colonne.addWidget(navigation, 1)
        page = QVBoxLayout()
        page.setSpacing(E4)
        page.addWidget(onglets, 1)
        corps = QHBoxLayout()
        corps.setSpacing(2 * E6)  # E6 de chaque cote de la limite
        corps.addLayout(colonne)
        corps.addLayout(page, 1)
        racine.addLayout(corps, 1)
        ligne = QHBoxLayout()
        ligne.addStretch(1)
        bouton = self._bouton("Fermer", "secondaire")
        bouton.clicked.connect(self.accept)
        ligne.addWidget(bouton)
        page.addLayout(ligne)
        self._fixer_ordre_tabulation()

    def paintEvent(self, evenement):
        super().paintEvent(evenement)
        carte = QRectF(self.rect()).adjusted(MARGE, MARGE, -MARGE, -MARGE)
        forme = QPainterPath()
        forme.addRoundedRect(carte.adjusted(1, 1, -1, -1), RAYON - 1, RAYON - 1)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(forme)
        p.fillRect(
            QRectF(carte.left(), carte.top(), COLONNE, carte.height()), QColor(c(SECONDAIRE))
        )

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
        barre.setFixedWidth(COLONNE - 2 * E6)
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
        page.setSpacing(E3)
        modeles = self._bloc(page, "Modèles")
        form = self._formulaire(modeles)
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
        reponses = self._bloc(page, "Réponses")

        self.case_notes = QCheckBox("Joindre mes notes pertinentes (Medium et High)")
        self.case_notes.setChecked(bool(getattr(self.fen, "notes_en_ligne", False)))
        self.case_notes.toggled.connect(lambda actif: self.fen.basculer_notes_en_ligne(bool(actif)))
        reponses.addWidget(self.case_notes)
        form = self._formulaire(reponses)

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

        local = self._bloc(page, "Packs optionnels (téléchargés seulement à la demande)")
        self.case_hors_ligne = QCheckBox(
            "Mode hors-ligne (secours local : llama.cpp + gemma-3-1b-it, ~850 Mo)"
        )
        self.case_hors_ligne.setChecked(bool(getattr(self.fen, "mode_hors_ligne", False)))
        self.case_hors_ligne.toggled.connect(lambda actif: self.fen.activer_hors_ligne(bool(actif)))
        local.addWidget(self.case_hors_ligne)
        self.etat_pack_hors_ligne = QLabel(
            "Secours local : installé."
            if packs.hors_ligne_installe()
            else "Secours local : non installé (Colab et NVIDIA NIM fonctionnent sans lui)."
        )
        self.etat_pack_hors_ligne.setWordWrap(True)
        local.addWidget(self.etat_pack_hors_ligne)
        self.btn_secours = self._bouton("Installer le secours local", "secondaire")
        self.btn_secours.setEnabled(not packs.hors_ligne_installe())
        self.btn_secours.clicked.connect(self._installer_secours)
        self.combo_pack_modele = QComboBox()
        for modele in modeles_locaux.MODELES:
            self.combo_pack_modele.addItem(f"{modele.nom} · {modele.taille}", modele.cle)
        self.btn_pack_modele = self._bouton("Installer ce modèle local", "secondaire")
        self.btn_pack_modele.setToolTip("Télécharge llama.cpp si besoin, puis le modèle choisi.")
        self.btn_pack_modele.clicked.connect(self._installer_modele_local)
        local.addWidget(self.combo_pack_modele)
        self._boutons(local, self.btn_pack_modele)
        self.btn_statut = self._bouton("Quota && statut NVIDIA…", "secondaire")
        self.btn_statut.clicked.connect(self._statut_nim)
        self._boutons(local, self.btn_secours, self.btn_statut)
        page.addStretch(1)
        return page

    def _statut_nim(self):
        self.accept()
        self.fen.afficher_statut_nim()

    # ---------- onglet 2 ----------
    def _page_confidentialite(self):
        page = QVBoxLayout()
        page.setSpacing(E3)
        filtre = self._bloc(page, "Filtre de données personnelles")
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
        filtre.addWidget(info)
        self.case_filtre_pii = QCheckBox(
            "Utiliser le pack renforcé en plus de la regex (noms, adresses, numéros)"
        )
        self.case_filtre_pii.setChecked(
            str(self.fen.reglages.value("filtre_pii", True)).lower() in ("true", "1")
        )
        self.case_filtre_pii.toggled.connect(lambda actif: self._basculer_filtre(bool(actif)))
        filtre.addWidget(self.case_filtre_pii)

        pack = self._bloc(page, "Réglages avancés — pack Confidentialité renforcée (~107 Mo)")
        self.label_pack_pii = QLabel(
            "Pack installé."
            if packs.confidentialite_installe()
            else "Non installé : installe-le seulement si tu veux détecter les noms "
            "et adresses sans format (piily-small ONNX, ~107 Mo)."
        )
        self.label_pack_pii.setWordWrap(True)
        pack.addWidget(self.label_pack_pii)
        self.btn_pack_pii = self._bouton(
            "Installer le pack Confidentialité renforcée (~107 Mo)", "secondaire"
        )
        self.btn_pack_pii.setEnabled(not packs.confidentialite_installe())
        self.btn_pack_pii.clicked.connect(self._installer_pack_pii)
        pack.addWidget(self.btn_pack_pii, alignment=Qt.AlignLeft)

        cles = self._bloc(page, "Accès en ligne")
        form = self._formulaire(cles)
        self.champ_cle = QLineEdit()
        self.champ_cle.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        actuelle = securite.reveler(str(self.fen.reglages.value("nim_api_key", "") or ""))
        self.champ_cle.setPlaceholderText("vide pour effacer")
        self.champ_cle.setText(actuelle)
        form.addRow("Clé API NVIDIA :", self.champ_cle)
        self.btn_enregistrer_cle = self._bouton("Enregistrer la clé", "primaire")
        self.btn_enregistrer_cle.clicked.connect(self._enregistrer_cle)
        cles.addWidget(self.btn_enregistrer_cle, alignment=Qt.AlignLeft)
        self.label_cle = QLabel("")
        cles.addWidget(self.label_cle)
        avert = QLabel(f"Confidentialité : {routeur_nim.AVERTISSEMENT}")
        avert.setWordWrap(True)
        cles.addWidget(avert)
        dialogue_tor.ajouter_bloc(self, page)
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
        page.setSpacing(E3)
        affichage = self._bloc(page, "Affichage")
        form = self._formulaire(affichage)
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
        entretien = self._bloc(page, "Mises à jour et support")
        case_libre = QCheckBox("Modèle en ligne gratuit sans clé (OVHcloud, Europe)")
        case_libre.setToolTip(
            "Sans clé NVIDIA, les demandes non personnelles partent chez OVHcloud."
        )
        case_libre.setChecked(self.fen.cloud_libre_coche())
        case_libre.toggled.connect(
            lambda actif: self.fen.reglages.setValue("cloud_libre", bool(actif))
        )
        entretien.addWidget(case_libre)
        self.case_maj_auto = QCheckBox("Vérifier les mises à jour au démarrage")
        self.case_maj_auto.setChecked(
            str(self.fen.reglages.value("maj_auto", True)).lower() in ("true", "1")
        )
        self.case_maj_auto.toggled.connect(
            lambda actif: self.fen.reglages.setValue("maj_auto", bool(actif))
        )
        entretien.addWidget(self.case_maj_auto)
        self.btn_maj = self._bouton("Rechercher une mise à jour…", "secondaire")
        self.btn_maj.clicked.connect(self._verifier_maj)
        entretien.addWidget(self.btn_maj, alignment=Qt.AlignLeft)
        self.btn_verif = self._bouton("Vérifier l'installation…", "secondaire")
        self.btn_verif.setToolTip("Même contrôle que « sigma --verif » : lecture seule.")
        self.btn_verif.clicked.connect(self._verifier_installation)
        entretien.addWidget(self.btn_verif, alignment=Qt.AlignLeft)
        self.btn_rapport = self._bouton("Exporter le rapport de support…", "secondaire")
        self.btn_rapport.setToolTip(
            "Contrôle d'installation et journal. Ni questions, ni réponses, ni clés."
        )
        self.btn_rapport.clicked.connect(self._exporter_rapport)
        entretien.addWidget(self.btn_rapport, alignment=Qt.AlignLeft)
        version = QLabel(f"Version {VERSION} {langue.t('— dossier :')} {DOSSIER_APP}")
        version.setObjectName("aide")
        version.setWordWrap(True)  # un long chemin ne doit pas elargir la fenetre
        page.addWidget(version)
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
        """Dictee et lecture par le cloud : la cle, puis un bloc par fonction."""
        import voix

        page = QVBoxLayout()
        page.setSpacing(E3)

        service = self._bloc(page, "Voix plus naturelle (facultatif)")
        service.addWidget(
            self._texte(
                "Sans clé, Sigma utilise la voix de Windows : gratuite et sans limite. "
                "Avec une clé Gemini (offre payante en Europe), la voix est plus naturelle "
                "et l'audio est envoyé à Google."
            )
        )
        form = self._formulaire(service)
        self.champ_cle_voix = QLineEdit()
        self.champ_cle_voix.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.champ_cle_voix.setPlaceholderText("vide pour effacer")
        self.champ_cle_voix.setText(
            securite.reveler(str(self.fen.reglages.value("gemini_api_key", "") or ""))
        )
        form.addRow("Clé API Gemini :", self.champ_cle_voix)
        enregistrer = self._bouton("Enregistrer la clé", "primaire")
        enregistrer.clicked.connect(self._enregistrer_cle_voix)
        self.label_cle_voix = self._texte("")
        self._boutons(service, enregistrer, self.label_cle_voix)

        dictee = self._bloc(page, "Dictée")
        self.case_dictee = QCheckBox("Dictée vocale (micro, Ctrl+Maj+Espace)")
        self.case_dictee.setChecked(
            str(self.fen.reglages.value("voix_dictee", True)).lower() in ("true", "1")
        )
        dictee.addWidget(self.case_dictee)
        ok, raison = voix.disponibilite()
        self.etat_voix = self._texte(
            "Sans clé : saisie vocale de Windows (Win+H), en ligne chez Microsoft."
            if ok
            else raison
        )
        dictee.addWidget(self.etat_voix)

        lecture = self._bloc(page, "Lecture à voix haute")
        self.case_lecture = QCheckBox("Lecture à voix haute de la réponse")
        self.case_lecture.setChecked(
            str(self.fen.reglages.value("voix_lecture", False)).lower() in ("true", "1")
        )
        lecture.addWidget(self.case_lecture)
        form = self._formulaire(lecture)
        self.combo_voix = QComboBox()
        self.combo_voix.addItems(voix.VOIX)
        self.combo_voix.setCurrentText(str(self.fen.reglages.value("voix_nom", voix.VOIX[0])))
        self.combo_voix.currentTextChanged.connect(
            lambda nom: self.fen.reglages.setValue("voix_nom", nom)
        )
        form.addRow("Voix :", self.combo_voix)
        lecture_ok, raison_lecture = voix.lecture_disponible()
        self.etat_lecture = self._texte("" if lecture_ok else raison_lecture)
        self.etat_lecture.setVisible(not lecture_ok)
        lecture.addWidget(self.etat_lecture)

        for case, cle in ((self.case_dictee, "voix_dictee"), (self.case_lecture, "voix_lecture")):
            case.toggled.connect(lambda actif, k=cle: self._regler_voix(k, actif))
        page.addStretch(1)
        return page

    def _enregistrer_cle_voix(self):
        cle = self.champ_cle_voix.text().strip()
        self.fen.reglages.setValue("gemini_api_key", securite.proteger(cle))
        self.fen.reglages.sync()
        self.label_cle_voix.setText("Clé enregistrée." if cle else "Clé effacée.")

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
        page.setSpacing(E3)
        bloc = self._bloc(page, "Mode de travail")
        intro = QLabel(
            "Chaque mode s'ajoute au comportement normal : filtre des données personnelles, "
            "règle local/en ligne et confirmations restent obligatoires."
        )
        intro.setWordWrap(True)
        intro.setObjectName("aide")
        bloc.addWidget(intro)
        form = self._formulaire(bloc)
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
        if fen.verrouille_liste():
            note = QLabel("Verrouillé par l'entreprise : " + ", ".join(fen.verrouille_liste()))
            note.setWordWrap(True)
            bloc.addWidget(note)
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
        page.setSpacing(E3)
        bloc = self._bloc(page, "Serveurs")
        intro = QLabel(
            "Serveurs MCP locaux (stdio) ou distants (HTTPS, liste blanche d'hôtes). "
            "Aucun serveur n'est lancé au démarrage.\n"
            "Chaque appel d'outil demande ta confirmation et est noté dans le journal local."
        )
        intro.setWordWrap(True)
        intro.setObjectName("aide")
        bloc.addWidget(intro)
        self.liste_mcp = QListWidget()
        self._remplir_mcp()
        self.liste_mcp.setMinimumHeight(120)
        bloc.addWidget(self.liste_mcp)
        config = QLabel(f"Configuration : {mcp.CONFIG}  (modèle : mcp.exemple.json)")
        config.setWordWrap(True)
        config.setObjectName("aide")
        bloc.addWidget(config)
        ligne = QHBoxLayout()
        self.btn_mcp_recharger = self._bouton("Recharger", "secondaire")
        self.btn_mcp_recharger.clicked.connect(self._remplir_mcp)
        self.btn_mcp_appeler = self._bouton("Appeler un outil MCP…", "primaire")
        self.btn_mcp_appeler.clicked.connect(self._ouvrir_mcp)
        ligne.addWidget(self.btn_mcp_recharger)
        ligne.addWidget(self.btn_mcp_appeler)
        ligne.addStretch(1)
        bloc.addLayout(ligne)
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
