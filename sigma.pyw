"""Sigma : barre flottante hybride (mode local, outils NumWorks/Maps/Apps et relais NVIDIA)."""

import json
import os
import queue
import re
import sys
import threading
import time
import urllib.request

if __name__ == "__main__" and "--verif" in sys.argv:
    # `sigma --verif` : controle de l'installation, sans fenetre (0 = tout va bien, 1 = sinon)
    import diagnostic

    sys.exit(diagnostic.main([a for a in sys.argv[1:] if a != "--verif"]))

from PySide6.QtCore import (
    QPointF,
    QSettings,
    QTimer,
    Qt,
)
from PySide6.QtGui import (
    QFont,
    QIcon,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtNetwork import (
    QLocalServer,
    QLocalSocket,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QSystemTrayIcon,
    QWidget,
)
from pathlib import (
    Path,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Theme choisi dans Reglages → Systeme (0.0.4) : lu avant d'importer theme.
try:
    _choix_theme = str(QSettings("Sigma", "barre").value("theme", "sombre") or "sombre").lower()
    if _choix_theme in ("clair", "sombre"):
        os.environ["SIGMA_THEME"] = _choix_theme
    else:
        os.environ.pop("SIGMA_THEME", None)
except Exception:
    pass

import audit_reseau
import calcul
import demarrage
import en_fond
import en_ligne
import filtre_pii
import filtre_sensible
import journal
import langue
import memoire_obsidian
import packs
import pseudonymisation
import reseau
import routeur_nim
import serveur_local
import colab_sigma
import voix
import transitions
import web
from barre_disposition import Disposition
from barre_peinture import Peinture
from barre_voix import Voix
from barre_envoi import Envoi
from barre_reponse import Reponses
from palette import PaletteCommandes
from config import (
    SYSTEM_EN,
    MEMOIRE,
    MEMOIRE_LOCALE,
    MODEL,
    NIVEAU_DEFAUT,
    NIVEAUX,
    SYSTEM,
    MODELES_SIGMA,
    avec_identite,
    modele_sigma_valide,
    URL,
    VERSION,
)
from fenetre_cloud import (
    Cloud,
)
from fenetre_maj import (
    MiseAJour,
)
from fenetre_modes import Modes
from fenetre_reglages import (
    Reglages,
)
from interface import (
    BLEU,
    Bouton,
    DOSSIER,
    DOUX,
    FOND,
    GRIS,
    H_BARRE,
    H_MIN,
    LARGEUR,
    MARGE,
    POLICE,
    ROUGE,
    ROUGE_FOND,
    Raccourci,
    Saisie,
    MenuChoix,
    G_BLEU,
)
from markdown_vue import (
    Vue as Reponse,
)
from theme import (
    c,
)


_MOTIF_PASSAGER = re.compile(
    r"timed out|timeout|\b429\b|overload|queue max_wait|satur|temporar|"
    r"\b50[0234]\b|Bad Gateway|Service Unavailable|RemoteDisconnected|"
    r"Remote end closed|Connection reset|Connection aborted|BrokenPipe|"
    r"WinError 10054|WinError 10053",
    re.I,
)


def erreur_passagere(erreur) -> bool:
    """Vrai si l'erreur en ligne peut disparaitre en reessayant une fois."""
    return bool(_MOTIF_PASSAGER.search(str(erreur or "")))


def normaliser_messages(messages):
    """Fusionne les messages de meme role : Gemma exige user et assistant alternes.

    Les messages systeme (consigne, memoire, skill, lecon) sont regroupes en un seul
    en tete, puis les messages user ou assistant qui se suivent sont colles.
    """
    systemes = []
    autres = []
    for m in messages:
        contenu = m.get("content") or ""
        if m.get("role") == "system":
            if contenu.strip():
                systemes.append(contenu)
            continue
        role = "assistant" if m.get("role") == "assistant" else "user"
        if autres and autres[-1]["role"] == role:
            autres[-1]["content"] += "\n\n" + contenu
        else:
            autres.append({"role": role, "content": contenu})
    sortie = []
    if systemes:
        sortie.append({"role": "system", "content": "\n\n".join(systemes)})
    sortie.extend(autres)
    return sortie


MODE_HORS_LIGNE = False


def _maj_mode_hors_ligne(actif: bool) -> None:
    global MODE_HORS_LIGNE
    MODE_HORS_LIGNE = bool(actif)


def demander(messages, stop, modele, temperature=0.4):
    """Genere la reponse morceau par morceau (Colab si pret, sinon SSE local)."""
    if not MODE_HORS_LIGNE and colab_sigma.actif():
        messages = avec_identite(messages, colab_sigma.MODELE_SERVI)
        yield from colab_sigma.demander(messages, stop, temperature)
        return
    yield from _demander_local(messages, stop, modele, temperature)


def _demander_local(messages, stop, modele, temperature=0.4):
    """Genere la reponse morceau par morceau avec le serveur local seulement."""
    effectif = serveur_local.modele_servi(0.5) or modele
    messages = avec_identite(messages, effectif)
    body = json.dumps(
        {
            "model": modele,
            "messages": normaliser_messages(messages),
            "max_tokens": 1500,
            "temperature": temperature,
            "repeat_penalty": 1.1,  # limite les redites des petits modeles
            "stream": True,
        }
    ).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:  # 1er chargement du modele long
        for ligne in r:
            if stop.is_set():
                return
            ligne = ligne.decode("utf-8", "replace").strip()
            if not ligne.startswith("data:"):
                continue
            contenu = ligne[5:].strip()
            if contenu == "[DONE]":
                return
            data = json.loads(contenu)
            if "error" in data:
                raise RuntimeError(data["error"])
            for choix in data.get("choices", []):
                morceau = choix.get("delta", {}).get("content")
                if morceau:
                    yield morceau


class Sigma(
    Disposition, Peinture, Voix, Envoi, Reponses, Modes, Reglages, Cloud, MiseAJour, QWidget
):
    """Fenetre principale : etat, cablage des widgets et fil de generation."""

    def activer_hors_ligne(self, actif):
        """Bascule le mode hors-ligne et telecharge le secours local si besoin."""
        self.mode_hors_ligne = bool(actif)
        self.reglages.setValue("hors_ligne", self.mode_hors_ligne)
        self.reglages.sync()
        _maj_mode_hors_ligne(self.mode_hors_ligne)
        if self.mode_hors_ligne:
            if packs.hors_ligne_installe():
                serveur_local.demarrer_en_fond()
                self.statut = "Mode hors-ligne : secours local prêt."
                self.update()
            else:
                self.lancer_pack("hors_ligne")
        else:
            self.statut = "Mode hors-ligne désactivé."
            self.update()

    def __init__(self, quota=None):
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_QuitOnClose)
        self.setWindowTitle(f"Sigma {VERSION}")
        self.reglages = QSettings("Sigma", "barre")
        langue.charger(self.reglages)

        self.busy = False
        self.ouvert = False
        self.coupe = False
        self.historique = []  # {role, content, prive}
        self.image = None
        self.image_nom = ""
        self._image_utilisee = False
        self.document = None  # document joint (consomme par la prochaine question)
        self._image_en_cours = False
        self._image_creee = ""
        self._erreur_image = None
        self.skill = None  # skill choisie pour la prochaine question
        self._tour_document = None
        self._skill_utilisee = ""
        self.recu = ""
        self.question = ""
        self.statut = ""
        self.file = queue.Queue()
        self.stop = threading.Event()
        self.h_reponse = H_MIN
        self.phase = 0.0
        self.glisse = None
        self.h_barre = H_BARRE
        self.demande = None  # (systeme, texte envoye, avec_historique)
        self.demande_en_attente = None
        self.quota_nim = quota or routeur_nim.quota_defaut()
        self.rapport_demarrage = []
        self.rapport_memoire = {}
        self._messages = None
        self._locaux = None
        self._extraits = []
        self._maj_info = None
        self._cloud_utilise = False
        self._reessai_cloud = False
        self._profond_secours = False
        self._note_routage = ""
        self._note_memoire = ""
        self._note_reprise = ""
        self._note_verif = ""
        self._outil_exact = False
        self._outil = ""
        self._interrompu = False
        self._detail = self._court = ""
        self._detail_ouvert = False
        self.attente = en_fond.Attente()
        self._packs_en_cours = set()
        self._packs_suites = {}
        self._lecture_sans_pack = False
        self._lecture_apres_pack = False
        self._dictee_apres_pack = False
        self.mode_hors_ligne = False
        self._modeles = []
        self._selection = None
        self._reessai_local = False
        self._cle_nim_invalide = False
        self._colab_consentement_propose = False
        self._etiquette_source = ""
        self._moteur_reponse = ""
        self._sans_colab = False
        self._categorie_nim = None
        self._ignore_clipboard = False
        self._clipboard_ts = 0.0
        self.sources = []
        self.hors_ligne = False
        self._apparition = 1.0  # fondu de la carte de reponse
        self._visibles = set()
        self.logo = QPixmap(str(DOSSIER / "logo_barre.png"))  # logo de la barre d'envoi
        self._logo_lisse = None
        self._logo_cote = 0

        self.champ = Saisie(self, self.envoyer, self.rappeler, self.afficher_raccourcis)
        self.champ.textChanged.connect(self.etat_bouton)
        self.champ.palette_commandes = PaletteCommandes(self.champ)
        self.champ.textChanged.connect(self.champ.palette_commandes.actualiser)
        self.champ.setContextMenuPolicy(Qt.CustomContextMenu)
        self.champ.customContextMenuRequested.connect(self.clic_droit_saisie)
        self.champ.textChanged.connect(self.ajuster_saisie)
        self.champ.document().documentLayout().documentSizeChanged.connect(self.ajuster_saisie)

        self.b_envoi = Bouton(self, "envoyer")
        self.b_envoi.clicked.connect(self.action)
        self.b_fermer = Bouton(
            self, "fermer", fond=FOND, fond_survol=ROUGE_FOND, encre_survol=ROUGE
        )
        self.b_fermer.clicked.connect(self.close)
        self.b_fermer.setToolTip("Quitter")

        self.b_choix = Bouton(self, "choix", "Auto", fond=FOND, fond_survol=GRIS)
        self.b_choix.setToolTip("Modèle en ligne")
        self.b_choix.clicked.connect(lambda _=False: self.choisir_en_ligne_menu())

        self.b_pause = Bouton(
            self,
            "pause",
            fond="#26282d",
            fond_survol="#34373e",
            encre="#ffffff",
            encre_survol="#ffffff",
        )
        self.b_pause.setToolTip("Pause")
        self.b_pause.clicked.connect(self.basculer_pause)
        self.b_fin = Bouton(
            self,
            "fermer",
            fond="#d93025",
            fond_survol="#ea4335",
            encre="#ffffff",
            encre_survol="#ffffff",
        )
        self.b_fin.setToolTip("Terminer")
        self.b_fin.clicked.connect(self.arreter_dictee)
        self.b_pause.hide()
        self.b_fin.hide()
        self.anim_ecoute = QTimer(self, interval=33, timeout=self._animer_ecoute)
        self._volume = 0.0

        self.reponse = Reponse(self)
        self.reponse.taille_changee.connect(self._adapter_hauteur_reponse)
        self.b_copier = Bouton(self, "copier", "Copier la réponse", fond=FOND, fond_survol=GRIS)
        self.b_copier.setToolTip("Copier la réponse  (Ctrl+Maj+C)")
        self.b_copier.teinte = G_BLEU
        self.b_copier.clicked.connect(self.copier)
        self.b_nouveau = Bouton(self, "nouveau", "Nouvelle discussion", fond=FOND, fond_survol=GRIS)
        self.b_nouveau.setToolTip("Nouvelle discussion  (Ctrl+N)")
        self.b_nouveau.clicked.connect(self.nouveau)
        self.b_refaire = Bouton(self, "refaire", "Réessayer", fond=FOND, fond_survol=GRIS)
        self.b_refaire.setToolTip("Réessayer : poser la question à nouveau")
        self.b_refaire.clicked.connect(self.regenerer)
        self.b_etapes = Bouton(self, "resumer", "Étapes", fond=FOND, fond_survol=GRIS)
        self.b_etapes.clicked.connect(self.basculer_etapes)
        self.dictee_active = str(self.reglages.value("voix_dictee", True)).lower() in ("true", "1")
        self.lecture_active = False
        self._dictee_base = ""
        self.voix = voix.Dictee(self)
        self.voix.provisoire.connect(self._dictee_provisoire)
        self.voix.confirme.connect(self._dictee_confirme)
        self.voix.erreur.connect(self._dictee_erreur)
        self.b_micro = Bouton(self, "micro", fond=FOND, fond_survol=GRIS)
        self.b_micro.setToolTip("Dicter  (Ctrl+Maj+Espace)")
        self.b_micro.clicked.connect(self.basculer_dictee)
        self.b_lire = Bouton(self, "lire", fond=FOND, fond_survol=GRIS)
        self.b_lire.setToolTip("Lire la réponse à voix haute")
        self.b_lire.clicked.connect(self.basculer_lecture)
        self.b_voir = Bouton(self, "resumer", "Voir l'envoi")
        self.b_voir.clicked.connect(self.basculer_apercu)

        self.p_document = Bouton(self, "fermer", fond=FOND, fond_survol=GRIS)
        self.p_document.clicked.connect(self.retirer_document)
        self.p_document.setToolTip("Retirer le document")
        self.p_skill = Bouton(self, "fermer", fond=FOND, fond_survol=GRIS)
        self.p_skill.clicked.connect(self.retirer_skill)
        self.p_skill.setToolTip("Retirer la skill")
        self.p_document.hide()
        self.p_skill.hide()

        self.b_confirmer = Bouton(
            self,
            "ok",
            "Utiliser NVIDIA",
            fond=BLEU,
            fond_survol=c("#2f5fc0"),
            encre=c("#ffffff"),
            encre_survol=c("#ffffff"),
        )
        self.b_confirmer.clicked.connect(self.accepter_confirmation)
        self.b_annuler = Bouton(self, "fermer", "Mode standard")
        self.b_annuler.clicked.connect(self.refuser_confirmation)

        QShortcut(QKeySequence("Escape"), self, self.echap)
        QShortcut(QKeySequence("Ctrl+N"), self, self.nouveau)
        QShortcut(QKeySequence("Ctrl+O"), self, self.importer_fichier)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, self.capturer)
        QShortcut(QKeySequence("Ctrl+L"), self, self.focus_saisie)
        QShortcut(QKeySequence("Ctrl+Shift+Space"), self, self.basculer_dictee)
        QShortcut(QKeySequence("Ctrl+Shift+C"), self, self.copier)
        QShortcut(QKeySequence("Ctrl+Shift+R"), self, self.regenerer)
        QShortcut(QKeySequence("Ctrl+."), self, self.arreter)

        self.lecteur = QTimer(self, interval=60, timeout=self.lire)
        self.minuteur_lecture = QTimer(self, interval=200, timeout=self._verifier_lecture)
        self.pulsation = QTimer(self, interval=16, timeout=self.pulser)
        # consolidation de la memoire quand Sigma est au repos
        self.minuteur_memoire = QTimer(self, singleShot=True, interval=90000)
        self.minuteur_memoire.timeout.connect(self.consolider_memoire)
        self.minuteur_memoire.start()

        if QApplication.clipboard().text().strip():
            self._clipboard_ts = time.time()
        QApplication.clipboard().dataChanged.connect(self._sur_clipboard)

        ecran = QApplication.primaryScreen().availableGeometry()
        self.px_x = ecran.center().x() - (LARGEUR + 2 * MARGE) // 2
        self.bas = ecran.bottom() - 40
        # on retrouve la position precedente si elle est encore a l'ecran
        self.reglages = QSettings("Sigma", "barre")
        self._migrer_cle()
        # processus de calcul pret avant la premiere question
        self.calcul = calcul.Calculateur(self)
        self.calcul.demarrer()
        dossier_notes = str(self.reglages.value("dossier_notes", "") or "").strip()
        if dossier_notes:
            memoire_obsidian.regler_dossier(dossier_notes)
        # precharge l'index memoire pendant que la fenetre s'installe
        threading.Thread(target=memoire_obsidian.precharger, daemon=True).start()
        self.modele = self.reglages.value("modele", MODEL)
        self.modele_nim = self.reglages.value("modele_nim", "auto")
        self.modele_sigma = modele_sigma_valide(self.reglages.value("modele_sigma", "auto"))
        self.mode_web = self.reglages.value("web", "auto")
        mode = str(self.reglages.value("en_ligne", "auto"))
        self.mode_en_ligne = mode if mode in en_ligne.MODES else "auto"
        self.mode_hors_ligne = str(self.reglages.value("hors_ligne", False)).lower() in (
            "true",
            "1",
        )
        _maj_mode_hors_ligne(self.mode_hors_ligne)
        self.charger_modes()  # modes + fichier entreprise (lu une fois) : l'entreprise prime
        self._rafraichir_mode()
        niveau = str(self.reglages.value("niveau_contexte", NIVEAU_DEFAUT))
        self.niveau_contexte = niveau if niveau in NIVEAUX else NIVEAU_DEFAUT
        self.notes_en_ligne = str(self.reglages.value("notes_en_ligne", False)).lower() in (
            "true",
            "1",
        )
        self.avis_en_ligne = str(self.reglages.value("avis_en_ligne", False)).lower() in (
            "true",
            "1",
        )
        filtre_sensible.activer_modele_pii(
            str(self.reglages.value("filtre_pii", True)).lower() in ("true", "1")
        )
        if filtre_pii.actif() and filtre_pii.disponible():
            threading.Thread(target=filtre_pii.precharger, daemon=True).start()
        x = self.reglages.value("x", type=int)
        bas = self.reglages.value("bas", type=int)
        if self.reglages.contains("bas") and QApplication.screenAt(
            QPointF(x + LARGEUR / 2, bas - H_BARRE).toPoint()
        ):
            self.px_x, self.bas = x, bas
        self.etat_bouton()
        self.placer()
        self.actualiser_modeles()
        langue.traduire_interface(self)

    def _sur_clipboard(self):
        if self._ignore_clipboard:
            self._ignore_clipboard = False
            return
        if QApplication.clipboard().text().strip():
            self._clipboard_ts = time.time()
        self.placer()

    def hideEvent(self, e):
        self.champ.palette_commandes.hide()
        self.arreter_dictee()
        self.arreter_lecture()
        super().hideEvent(e)

    def closeEvent(self, e):
        self.arreter_dictee()
        self.arreter_lecture()
        self.memoriser()
        self.calcul.annuler()
        self.calcul.arreter()
        super().closeEvent(e)

    def basculer(self):
        """Ctrl+Alt+G : montre ou cache la barre."""
        if self.isVisible() and self.isActiveWindow():
            self.hide()
        else:
            self.montrer()

    # ---------- actions ----------
    def choisir_en_ligne_menu(self):
        """Selecteur de la barre : Auto ou un modele Sigma nomme."""
        courant = modele_sigma_valide(getattr(self, "modele_sigma", "auto"))
        lignes = [
            (cle, titre, detail, cle == courant, False) for cle, titre, detail in MODELES_SIGMA
        ]
        self.menu_choix = MenuChoix(self, lignes, self.choisir_modele_sigma)
        self.menu_choix.ferme.connect(lambda: self._chevron_choix(False))
        self._chevron_choix(True)
        self.menu_choix.ouvrir(self.b_choix)

    def _chevron_choix(self, ouvert):
        self.b_choix.tourner(ouvert)
        self.b_choix.couleurs = (c("#e2e6ec") if ouvert else FOND,) + tuple(
            self.b_choix.couleurs[1:]
        )
        self.b_choix.update()

    def action(self):
        if self.busy:
            self.arreter()
        else:
            self.envoyer()

    def focus_saisie(self):
        """Ctrl+L : place le curseur dans le champ de saisie."""
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()
        self.champ.setFocus()

    def showEvent(self, e):
        super().showEvent(e)
        transitions.ouvrir_en_fondu(self, 10, 200)

    def clic_droit_saisie(self, pos):
        """Champ vide : menu de Sigma ; sinon les actions d'edition, puis Sigma."""
        if not self.champ.text():
            self.ouvrir_menu()
            return
        edition = self.champ.createStandardContextMenu()
        edition.addSeparator()
        edition.addAction(langue.t("Menu de Sigma…"), self.ouvrir_menu)
        edition.setAttribute(Qt.WA_DeleteOnClose)
        edition.popup(self.champ.mapToGlobal(pos))

    def montrer(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.champ.setFocus()

    def _hors_ligne_force(self) -> bool:
        """Etat global du mode hors-ligne, lu par les mixins."""
        return MODE_HORS_LIGNE

    def _demarrer_execution(self, messages, contenu, avec_historique, utiliser_cloud=False):
        self._image_en_cours = False
        self.busy = True
        self.recu = ""
        self._messages = messages
        # la table (si elle existe) ne sert qu'a un envoi en ligne ; sinon on la vide
        table = self._table_pseudo if utiliser_cloud else None
        if not utiliser_cloud:
            self._purger_table()
        self._cloud_utilise = utiliser_cloud
        if utiliser_cloud:
            self._moteur_reponse = "Nvidia"
        elif (
            not MODE_HORS_LIGNE and not getattr(self, "_sans_colab", False) and colab_sigma.actif()
        ):
            self._moteur_reponse = "Colab"
        else:
            self._moteur_reponse = "Local"
        self.sources = []
        self.hors_ligne = False
        self.file = queue.Queue()
        self.stop = threading.Event()
        recherche = None
        if avec_historique:
            oui, question = web.faut_chercher(contenu, self.mode_web)
            pseudo = table is not None and len(table) > 0
            messages[-1]["content"] = (
                pseudonymisation.appliquer(question, table) if pseudo else question
            )
            if pseudo:
                oui = False  # jamais de recherche web quand des valeurs sont masquees
            if oui:
                anciennes = [m["content"] for m in self.historique if m["role"] == "user"]
                recherche = (question, web.requete(question, anciennes[-1] if anciennes else ""))
        self.etat_bouton()
        statut_init = "NVIDIA · Échap pour arrêter" if utiliser_cloud else "Échap pour arrêter"
        self.afficher("", DOUX, statut_init)
        threading.Thread(
            target=self.travailler,
            args=(messages, self.file, self.stop, recherche, utiliser_cloud, table),
            daemon=True,
        ).start()
        self.lecteur.start()
        self.pulsation.start()

    def travailler(self, messages, file, stop, recherche=None, utiliser_cloud=False, table=None):
        """Fil de travail ; la table de pseudonymisation est purgee quoi qu'il arrive."""
        try:
            self._travailler(messages, file, stop, recherche, utiliser_cloud, table)
        finally:
            if table is not None:
                table.purger()

    def _travailler(self, messages, file, stop, recherche, utiliser_cloud, table):
        # ce fil ne touche jamais a Qt : tout passe par la file
        temperature = None if utiliser_cloud else 0.4
        profil = (
            web.profil_niveau(self._niveau(), (recherche or ("", ""))[1])
            if utiliser_cloud
            else web.LOCAL
        )
        if recherche:
            file.put(("statut", "Recherche sur le web…"))
            try:
                resultats = web.chercher(recherche[1], profil)
            except Exception as exc:
                journal.exception("recherche_web", exc)
                resultats = []
                file.put(("hors_ligne", None))
            if stop.is_set():
                return
            if resultats:
                file.put(("statut", "Lecture des pages…"))
                liens = web.enrichir(resultats, recherche[1], profil)
                if stop.is_set():
                    return
                if utiliser_cloud:
                    messages = web.messages_en_ligne(recherche[0], resultats, messages)
                    temperature = 0.2
                else:
                    messages = web.messages(recherche[0], resultats)
                    temperature = 0.1
                file.put(("sources", liens))
            file.put(("statut", "Échap pour arrêter"))
        try:
            if utiliser_cloud:
                cle = self.cle_nim()
                sans_notes = self._preparer_envoi(messages)
                choix = None if self.modele_nim in ("", "auto") else self.modele_nim
                image = routeur_nim._a_image(sans_notes)
                # 5.8 : le 550B, sauf vision ; repli generaliste garde pour la session
                forcee = getattr(self, "_categorie_nim", None)
                if image:
                    categorie = None
                elif forcee:
                    categorie = forcee
                else:
                    categorie = (
                        "generaliste" if getattr(self, "_profond_secours", False) else "profond"
                    )
                rein = pseudonymisation.Reinjecteur(table) if table is not None else None
                for essai in range(3):
                    texte_recu = False
                    try:
                        for morceau in routeur_nim.demander_nim(
                            sans_notes,
                            stop,
                            cle,
                            choix,
                            temperature=temperature,
                            categorie=categorie,
                        ):
                            texte_recu = True
                            file.put(("texte", rein.pousser(morceau) if rein else morceau))
                        if rein:  # fin du flux : un jeton coupe n'est jamais affiche
                            reste = rein.vider()
                            if reste:
                                file.put(("texte", reste))
                        break
                    except Exception as exc:
                        texte_exc = str(exc)
                        refus = bool(
                            re.search(r"HTTP (401|403)|Autorisation NVIDIA|API key", texte_exc)
                        )
                        if (
                            essai < 2
                            and not texte_recu
                            and not stop.is_set()
                            and categorie == "profond"
                            and not choix
                            and not forcee
                            and not refus
                        ):
                            categorie = "generaliste"  # 550B degrade, absent ou en erreur
                            self._profond_secours = True
                            continue
                        if (
                            essai == 0
                            and not texte_recu
                            and not stop.is_set()
                            and erreur_passagere(exc)
                        ):
                            time.sleep(1.5)  # laisse passer une surcharge passagere
                            if stop.is_set():
                                return
                            continue
                        raise
            else:
                flux = _demander_local if getattr(self, "_sans_colab", False) else demander
                for morceau in flux(messages, stop, self.modele, temperature):
                    file.put(("texte", morceau))
            file.put(("fin", None))
        except Exception as e:
            journal.exception("generation", e)
            file.put(
                (
                    "erreur",
                    pseudonymisation.reinjecter(str(e), table) if table is not None else str(e),
                )
            )

    def _flux_local(self, messages, stop):
        if getattr(self, "_sans_colab", False):
            return _demander_local(messages, stop, self.modele, 0.2)
        return demander(messages, stop, self.modele, 0.2)


def charger_police(app):
    police = QFont(POLICE)
    # Segoe UI partout (0.0.5) ; sur les autres systemes (tests, captures), une police sans empattement
    police.setFamilies([POLICE, "Inter", "Noto Sans", "DejaVu Sans", "Arial"])
    police.setPixelSize(15)
    app.setFont(police)
    # infobulles : meme style que les cartes (fond de surface, contour fin)
    app.setStyleSheet(
        c(
            "QToolTip { background: #f0f2f5; color: #1f1f1f; border: 1px solid #d5d9de; "
            "border-radius: 8px; padding: 6px 10px; font-size: 12px; }"
        )
    )


if __name__ == "__main__":
    import reseau

    reseau.activer_depuis_arguments(sys.argv)  # --sans-reseau : avant tout le reste
    if "--calcul-serveur" in sys.argv:
        # utilise par l'executable PyInstaller : processus de calcul separe
        import calcul

        calcul._servir()
        sys.exit(0)
    journal.installer()
    journal.evenement("demarrage", version=VERSION)
    audit_reseau.activer()
    app = QApplication(sys.argv)

    # une seule fenetre : relancer le raccourci la remet au premier plan
    nom = "sigma-barre-" + Path.home().name
    client = QLocalSocket()
    client.connectToServer(nom)
    if client.waitForConnected(200):
        sys.exit(0)
    QLocalServer.removeServer(nom)
    serveur = QLocalServer()
    serveur.listen(nom)

    if packs.hors_ligne_installe():
        serveur_local.demarrer_en_fond()

    charger_police(app)
    app.setWindowIcon(QIcon(str(DOSSIER / "logo.ico")))
    quota_global = routeur_nim.quota_defaut()
    try:  # migration douce depuis Gemma 5.x / Sigma 0.0.1 (0.0.4), une seule fois
        import migration

        _sig = QSettings("Sigma", "barre")
        _copiees = migration.migrer_reglages(_sig, QSettings("Gemma", "barre"))
        migration.migrer_quota()
        if _copiees:
            from chemins import DOSSIER_APP

            migration.migrer_memoire(
                memoire_obsidian.VAULT, DOSSIER_APP / ".sauvegarde" / "migration.txt"
            )
    except Exception as exc:
        journal.exception("migration", exc)
    fenetre = Sigma(quota=quota_global)
    # etat avant toute ecriture (mise a jour auto, position...) pour l'accueil
    fenetre._installation_avant = fenetre.installation_existante()
    serveur.newConnection.connect(fenetre.montrer)

    if "--no-splash" in sys.argv:
        fenetre.show()
        fenetre.activateWindow()
        fenetre.champ.setFocus()
        QTimer.singleShot(0, fenetre.verifier_accueil)
    else:
        ecran_demarrage = demarrage.EcranDemarrage(quota=quota_global)

        def apres_demarrage(rapport):
            fenetre.demarrer_apres_diagnostics(rapport)
            QTimer.singleShot(0, fenetre.verifier_accueil)

        ecran_demarrage.termine.connect(apres_demarrage)
        ecran_demarrage.show()
        ecran_demarrage.lancer_tests()

    icone = QSystemTrayIcon(QIcon(str(DOSSIER / "logo.ico")), app)
    icone.setToolTip("Sigma (Ctrl+Alt+G)")

    def clic(raison):
        if raison == QSystemTrayIcon.Trigger:
            fenetre.montrer()
        elif raison == QSystemTrayIcon.Context:
            fenetre.ouvrir_menu()

    icone.activated.connect(clic)
    icone.show()
    QTimer.singleShot(5000, fenetre.verifier_maj_auto)
    QTimer.singleShot(1500, fenetre.afficher_avis_modes)
    raccourci = Raccourci(fenetre.basculer)
    app.installNativeEventFilter(raccourci)
    sys.exit(app.exec())
