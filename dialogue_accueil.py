"""Accueil au premier lancement."""

import journal

import filtre_pii
import filtre_sensible
import installer_filtre
import langue
import mcp
import memoire_obsidian
import modeles_locaux
import packs
import securite
import serveur_local
import threading
from PySide6.QtCore import (
    QTimer,
    Qt,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
)
from barre_telechargement import (
    BarreGoogle,
)
from chemins import (
    DOSSIER_APP,
)
from config import (
    VERSION,
)
from dialogue_base import (
    _DialogueCarte,
    _STYLE_ACCUEIL,
    _onglet,
)
from en_ligne import (
    MODES,
)
from interface import (
    MARGE,
)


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
            "le menu → Modèle en ligne."
        )
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.choix_auto = self._bouton_choix(
            "Colab gratuit (Gemma 4 26B) et NVIDIA NIM automatiquement (recommandé)"
        )
        self.choix_demander = self._bouton_choix("Utiliser un modèle en ligne après mon accord")
        self.choix_local = self._bouton_choix(
            "Mode hors-ligne (installe le secours local ~850 Mo si besoin)"
        )
        self._modes = {
            self.choix_local: "jamais",
            self.choix_demander: "demander",
            self.choix_auto: "auto",
        }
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
        lien_colab.clicked.connect(lambda: getattr(self.fen, "ouvrir_colab", lambda: None)())
        page.addWidget(lien_colab, alignment=Qt.AlignLeft)
        aide = QLabel(
            "La base fonctionne tout de suite avec Colab gratuit et NVIDIA NIM, "
            "sans modèle local. Le filtre de données personnelles regex est actif "
            "(zéro Mo). En mode hors-ligne, le secours local est téléchargé."
        )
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
            "ignorer cette étape."
        )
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
            "téléchargement sur ce PC (il faut Internet et un compte Google)."
        )
        note_colab.setWordWrap(True)
        page.addWidget(note_colab)
        self.btn_colab = self._bouton("Utiliser Colab (gratuit)…", "secondaire")
        self.btn_colab.clicked.connect(lambda: getattr(self.fen, "ouvrir_colab", lambda: None)())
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
                "Clique sur Télécharger : le fichier sera vérifié avant d'être utilisé."
            )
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
            langue.t("Téléchargement de ") + modele.nom + langue.t(" en cours…")
        )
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
                    progres=progres, arret=arret, journal=lambda _m: None, modele_cle=modele.cle
                )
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
                f"({etat['recu'] / (1024**2):.0f} Mo reçus)…"
            )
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
            self.barre_modele.setLegende(
                langue.t("Téléchargement terminé : le modèle est vérifié et prêt.")
            )
            self.label_modele.setText("Téléchargement terminé : le modèle est vérifié et prêt.")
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
            self.label_modele.setText(f"Échec du téléchargement : {etat['erreur']}")
            self.btn_telecharger.setEnabled(True)
        langue.traduire_interface(self)

    def _page_cle(self):
        page = QVBoxLayout()
        page.setSpacing(8)
        intro = QLabel(
            "Clé API NVIDIA (facultatif). Sans clé, Sigma reste en local. "
            "La clé est chiffrée sur cet ordinateur et n'est jamais affichée ici."
        )
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.champ_cle = QLineEdit()
        self.champ_cle.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        actuelle = securite.reveler(str(self.fen.reglages.value("nim_api_key", "") or ""))
        self.champ_cle.setPlaceholderText(
            "Clé déjà enregistrée — laisse vide pour la garder"
            if actuelle
            else "Colle ta clé API NVIDIA (facultatif)"
        )
        page.addWidget(self.champ_cle)
        note = QLabel(
            "Clé gratuite sur build.nvidia.com. Elle sert seulement "
            "aux modèles en ligne et à la vision."
        )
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
            "(réglages avancés). Tout reste sur ta machine."
        )
        intro.setWordWrap(True)
        page.addWidget(intro)
        self.case_filtre = self._bouton_choix(
            "Utiliser le pack renforcé s'il est installé (noms, adresses, numéros)"
        )
        self.case_filtre.setChecked(
            str(self.fen.reglages.value("filtre_pii", True)).lower() in ("true", "1")
        )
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
                "Tu peux l'installer maintenant (petit modèle PII, environ 107 Mo)."
            )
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
                ok = installer_filtre.installer(
                    progres=progres, arret=arret, journal=messages.append
                )
                if ok:
                    etat["ok"] = True
                else:
                    etat["erreur"] = next(
                        (m for m in reversed(messages) if "ERREUR" in m),
                        "Téléchargement impossible.",
                    )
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
                f"({etat['recu'] / (1024**2):.1f} Mo reçus)…"
            )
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
            "dossier. Laisse vide pour utiliser `Memoire/` dans son dossier."
        )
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
            "appel demande ta confirmation."
        )
        intro.setWordWrap(True)
        page.addWidget(intro)
        serveurs = mcp.lire_config()
        etat = (
            f"{len(serveurs)} serveur(s) configuré(s)."
            if serveurs
            else "Aucun serveur configuré pour l'instant."
        )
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
                if (
                    mode == "jamais"
                    and not packs.hors_ligne_installe()
                    and hasattr(self.fen, "lancer_pack")
                ):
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
            except OSError as exc:
                journal.exception("dialogue_accueil_choix", exc)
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
