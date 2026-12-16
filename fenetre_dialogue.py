"""Fenetres de dialogue : reglages, aide des raccourcis, choix d'un outil MCP."""
from __future__ import annotations

import json
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import filtre_pii
import mcp
import raccourcis
import routeur_nim
import securite
from config import NIVEAU_DEFAUT, NIVEAUX, VERSION
from en_ligne import LIBELLES as LIBELLES_EN_LIGNE, MODES
from interface import DOSSIER
from theme import c

_STYLE = c(
    "QDialog { background: #ffffff; color: #1f1f1f; }"
    "QLabel { color: #1f1f1f; }"
    "QTabWidget::pane { border: 1px solid #e3e6ea; border-radius: 8px; }"
    "QTabBar::tab { padding: 7px 14px; }"
    "QTabBar::tab:selected { color: #0b57d0; }"
    "QLineEdit, QPlainTextEdit, QListWidget, QComboBox { background: #ffffff; "
    "color: #1f1f1f; border: 1px solid #d5d9de; border-radius: 8px; padding: 5px; }"
    "QPushButton { background: #f0f2f5; color: #1f1f1f; border: 1px solid #e3e6ea; "
    "border-radius: 8px; padding: 7px 14px; }"
    "QPushButton:hover { background: #e2e6ec; }"
    "QPushButton:disabled { color: #a8adb4; }"
)


def _onglet(layout):
    page = QWidget()
    page.setLayout(layout)
    return page


class DialogueAide(QDialog):
    """Liste des raccourcis clavier (touche ? dans le champ vide, ou menu)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Gemma {VERSION} — Raccourcis clavier")
        self.setStyleSheet(_STYLE)
        self.resize(420, 420)
        layout = QVBoxLayout(self)
        titre = QLabel("Raccourcis clavier")
        titre.setStyleSheet("font-size: 17px; font-weight: 600;")
        layout.addWidget(titre)
        self.tableau = QListWidget()
        for touche, effet in raccourcis.RACCOURCIS:
            self.tableau.addItem(f"{touche}  —  {effet}")
        layout.addWidget(self.tableau)
        bouton = QPushButton("Fermer")
        bouton.clicked.connect(self.accept)
        layout.addWidget(bouton, alignment=Qt.AlignRight)

    def textes(self) -> list[str]:
        return [self.tableau.item(i).text() for i in range(self.tableau.count())]


class DialogueReglages(QDialog):
    """Fenetre de reglages : modele, envoi en ligne, confidentialite, systeme, MCP."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.setWindowTitle(f"Gemma {VERSION} — Réglages")
        self.setStyleSheet(_STYLE)
        self.resize(540, 470)
        layout = QVBoxLayout(self)
        onglets = QTabWidget()
        self.onglets = onglets
        onglets.addTab(_onglet(self._page_modele()), "Modèle et envoi")
        onglets.addTab(_onglet(self._page_confidentialite()), "Confidentialité")
        onglets.addTab(_onglet(self._page_systeme()), "Système")
        onglets.addTab(_onglet(self._page_mcp()), "MCP")
        layout.addWidget(onglets)
        bouton = QPushButton("Fermer")
        bouton.clicked.connect(self.accept)
        layout.addWidget(bouton, alignment=Qt.AlignRight)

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

        self.champ_mots = QLineEdit(str(self.fen.reglages.value("mots_prives", "") or ""))
        self.champ_mots.setPlaceholderText("séparés par des points-virgules")
        self.champ_mots.editingFinished.connect(self._enregistrer_mots)
        form.addRow("Mots privés :", self.champ_mots)
        page.addLayout(form)

        ligne = QHBoxLayout()
        self.btn_statut = QPushButton("Quota & statut NVIDIA…")
        self.btn_statut.clicked.connect(self._statut_nim)
        self.btn_diag = QPushButton("Diagnostics de démarrage")
        self.btn_diag.clicked.connect(self._diagnostics)
        ligne.addWidget(self.btn_statut)
        ligne.addWidget(self.btn_diag)
        ligne.addStretch(1)
        page.addLayout(ligne)
        page.addStretch(1)
        return page

    def _enregistrer_mots(self):
        mots = [m.strip() for m in self.champ_mots.text().split(";") if m.strip()]
        self.fen.reglages.setValue("mots_prives", ";".join(mots))
        import filtre_sensible
        filtre_sensible.regler_mots_prives(mots)

    def _statut_nim(self):
        self.accept()
        self.fen.afficher_statut_nim()

    def _diagnostics(self):
        self.accept()
        self.fen.afficher_diagnostics()

    # ---------- onglet 2 ----------
    def _page_confidentialite(self):
        page = QVBoxLayout()
        etat = "actif (regex + modèle local piily-small)" if filtre_pii.disponible() \
            else "regex seule (modèle local absent ou désactivé)"
        info = QLabel(f"Filtre de données personnelles : {etat}.\n"
                      "Le modèle est facultatif : lance `python installer_filtre.py` "
                      "pour l'installer dans `modele_pii/`.")
        info.setWordWrap(True)
        page.addWidget(info)
        self.case_filtre_pii = QCheckBox(
            "Utiliser le modèle local en plus de la regex (noms, adresses, numéros)")
        self.case_filtre_pii.setChecked(
            str(self.fen.reglages.value("filtre_pii", True)).lower() in ("true", "1"))
        self.case_filtre_pii.toggled.connect(
            lambda actif: self._basculer_filtre(bool(actif)))
        page.addWidget(self.case_filtre_pii)

        form = QFormLayout()
        self.champ_cle = QLineEdit()
        self.champ_cle.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        actuelle = securite.reveler(str(self.fen.reglages.value("nim_api_key", "") or ""))
        self.champ_cle.setPlaceholderText("vide pour effacer")
        self.champ_cle.setText(actuelle)
        form.addRow("Clé API NVIDIA :", self.champ_cle)
        page.addLayout(form)
        self.btn_enregistrer_cle = QPushButton("Enregistrer la clé")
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
        if sys.platform == "win32":
            from fenetre_reglages import demarrage_actif, regler_demarrage
            self.case_demarrage = QCheckBox("Lancer au démarrage de Windows")
            self.case_demarrage.setChecked(demarrage_actif())
            self.case_demarrage.toggled.connect(
                lambda actif: regler_demarrage(bool(actif)))
            form.addRow("", self.case_demarrage)
        self.case_maj_auto = QCheckBox("Vérifier les mises à jour au démarrage")
        self.case_maj_auto.setChecked(
            str(self.fen.reglages.value("maj_auto", True)).lower() in ("true", "1"))
        self.case_maj_auto.toggled.connect(
            lambda actif: self.fen.reglages.setValue("maj_auto", bool(actif)))
        form.addRow("", self.case_maj_auto)
        page.addLayout(form)
        self.btn_maj = QPushButton("Rechercher une mise à jour…")
        self.btn_maj.clicked.connect(self._verifier_maj)
        page.addWidget(self.btn_maj, alignment=Qt.AlignLeft)
        page.addWidget(QLabel(f"Version {VERSION} — dossier : {DOSSIER}"))
        page.addStretch(1)
        return page

    def _verifier_maj(self):
        self.accept()
        self.fen.verifier_maj(True)

    # ---------- onglet 4 ----------
    def _page_mcp(self):
        page = QVBoxLayout()
        intro = QLabel(
            "Serveurs MCP locaux (stdio). Aucun serveur n'est lancé au démarrage.\n"
            "Chaque appel d'outil demande ta confirmation et est noté dans le journal local.")
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.liste_mcp = QListWidget()
        self._remplir_mcp()
        page.addWidget(self.liste_mcp)
        page.addWidget(QLabel(f"Configuration : {mcp.CONFIG}  (modèle : mcp.exemple.json)"))
        ligne = QHBoxLayout()
        self.btn_mcp_recharger = QPushButton("Recharger")
        self.btn_mcp_recharger.clicked.connect(self._remplir_mcp)
        self.btn_mcp_appeler = QPushButton("Appeler un outil MCP…")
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
            return
        for nom, cfg in serveurs.items():
            outils = cfg.get("outils")
            detail = f"outils autorisés : {', '.join(outils)}" if outils else "tous les outils (avec accord)"
            self.liste_mcp.addItem(f"{nom} — {cfg['commande']} {' '.join(cfg['arguments'])} ({detail})")

    def _ouvrir_mcp(self):
        self.accept()
        self.fen.ouvrir_mcp()


class DialogueMcp(QDialog):
    """Choisit un serveur MCP local, un outil et des arguments JSON."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.serveurs = mcp.lire_config()
        self.outils: list[dict] = []
        self.setWindowTitle(f"Gemma {VERSION} — Outil MCP local")
        self.setStyleSheet(_STYLE)
        self.resize(480, 430)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Choisis un serveur MCP local et un outil. L'appel ne part qu'après ta confirmation."))
        form = QFormLayout()
        self.combo_serveur = QComboBox()
        self.combo_serveur.addItems(list(self.serveurs))
        form.addRow("Serveur :", self.combo_serveur)
        layout.addLayout(form)
        self.liste_outils = QListWidget()
        layout.addWidget(QLabel("Outil :"))
        layout.addWidget(self.liste_outils)
        layout.addWidget(QLabel("Arguments (objet JSON) :"))
        self.champ_args = QPlainTextEdit("{}")
        self.champ_args.setMaximumHeight(90)
        layout.addWidget(self.champ_args)
        self.label_etat = QLabel("")
        self.label_etat.setWordWrap(True)
        layout.addWidget(self.label_etat)
        ligne = QHBoxLayout()
        self.bouton_appeler = QPushButton("Demander l'accord pour appeler")
        self.bouton_appeler.clicked.connect(self._proposer)
        self.bouton_annuler = QPushButton("Annuler")
        self.bouton_annuler.clicked.connect(self.reject)
        ligne.addWidget(self.bouton_appeler)
        ligne.addWidget(self.bouton_annuler)
        ligne.addStretch(1)
        layout.addLayout(ligne)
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
