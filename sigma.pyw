"""Sigma : barre flottante hybride (mode local, outils NumWorks/Maps/Apps et relais NVIDIA)."""
import base64
import json
import math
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
    QRectF,
    QSettings,
    QTimer,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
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
    QMenu,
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

import calcul
import capture
import demarrage
import devises
import documents
import en_fond
import en_ligne
import etapes
import filtre_pii
import filtre_sensible
import image_web
import langue
import maths_numworks
import mcp
import memoire_obsidian
import messages_erreur
import packs
import pseudonymisation
import reseau
import routage
import routeur_nim
import securite
import serveur_local
import colab_sigma
import skills
import verificateur
import voix
import transitions
import web
from config import (
    SYSTEM_EN,
    MEMOIRE,
    MEMOIRE_LOCALE,
    MODEL,
    NIVEAU_DEFAUT,
    NIVEAUX,
    SYSTEM,
    CATEGORIES_NIM_SIGMA,
    MODELES_SIGMA,
    avec_identite,
    libelle_modele_sigma,
    modele_sigma_valide,
    systeme as systeme_config,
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
    BORD,
    Bouton,
    DOSSIER,
    DOUX,
    ECART,
    FOND,
    GRIS,
    H_BARRE,
    H_ECOUTE,
    H_MAX,
    H_MIN,
    H_PASTILLE,
    LARGEUR,
    LIGNES_MAX,
    MARGE,
    POLICE,
    RAYON,
    ROUGE,
    ROUGE_FOND,
    Raccourci,
    Saisie,
    TEXTE,
    arrondir,
    aurore,
    H_IMAGE,
    MenuChoix,
    trame_image,
    trois_points,
    G_BLEU,
    G_JAUNE,
    G_ROUGE,
    G_VERT,
    RAYON_PUCE,
    contour,
    degrade_google,
    halo,
    lueur,
    ombre,
)
from markdown_vue import (
    Vue as Reponse,
    decouper,
    formater_latex,
)
from theme import (
    c,
)


_MOTIF_PASSAGER = re.compile(
    r"timed out|timeout|\b429\b|overload|queue max_wait|satur|temporar|"
    r"\b50[0234]\b|Bad Gateway|Service Unavailable|RemoteDisconnected|"
    r"Remote end closed|Connection reset|Connection aborted|BrokenPipe|"
    r"WinError 10054|WinError 10053", re.I)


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
    body = json.dumps({
        "model": modele,
        "messages": normaliser_messages(messages),
        "max_tokens": 1500,
        "temperature": temperature,
        "repeat_penalty": 1.1,  # limite les redites des petits modeles
        "stream": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        URL, data=body, headers={"Content-Type": "application/json"}
    )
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


def texte_a_copier(markdown):
    """Retire la mise en forme du texte, sans jamais toucher au code."""
    morceaux = decouper(markdown)
    sortie = []
    for m in morceaux:
        if m[0] == "code":
            # un bloc seul se colle directement, sans les ```
            sortie.append(m[2] if len(morceaux) == 1
                          else "```%s\n%s\n```" % (m[1], m[2]))
        elif m[0] == "table":  # colle en colonnes dans un tableur
            sortie.append("\n".join(
                "\t".join(sans_style(c) for c in r) for r in [m[1]] + m[2]))
        elif m[0] == "map":
            url = m[1].get("url", "")
            if url:
                sortie.append(url)
        elif m[0] == "formule":
            sortie.append(sans_style(formater_latex("$$%s$$" % m[1])))
        elif m[0] == "graph":
            titre = m[1].get("titre", "")
            if titre:
                sortie.append(f"[Graphique : {titre}]")
        elif m[0] == "image":
            sortie.append(m[2] if len(m) > 2 and m[2] else m[1])
        else:
            sortie.append(sans_style(m[1]))
    return "\n\n".join(sortie).strip()


def sans_style(texte):
    parties = re.split(r"(`[^`\n]*`)", texte)  # les impairs sont du code
    for i, p in enumerate(parties):
        if i % 2:
            parties[i] = p[1:-1]
        else:
            p = re.sub(r"\*\*(.+?)\*\*", r"\1", p)
            p = re.sub(r"(?m)^(\s*)[*-] ", "\\1• ", p)
            parties[i] = re.sub(r"(?m)^#{1,6} ", "", p)
    return "".join(parties)


class Sigma(Modes, Reglages, Cloud, MiseAJour, QWidget):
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
        self.document = None       # document joint (consomme par la prochaine question)
        self._image_en_cours = False
        self._image_creee = ""
        self._erreur_image = None
        self.skill = None          # skill choisie pour la prochaine question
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
        self._apparition = 1.0   # fondu de la carte de reponse
        self._visibles = set()
        self.logo = QPixmap(str(DOSSIER / "logo_barre.png"))  # logo de la barre d'envoi
        self._logo_lisse = None
        self._logo_cote = 0

        self.champ = Saisie(self, self.envoyer, self.rappeler, self.afficher_raccourcis)
        self.champ.textChanged.connect(self.etat_bouton)
        self.champ.setContextMenuPolicy(Qt.CustomContextMenu)
        self.champ.customContextMenuRequested.connect(self.clic_droit_saisie)
        self.champ.textChanged.connect(self.ajuster_saisie)
        self.champ.document().documentLayout().documentSizeChanged.connect(
            self.ajuster_saisie)

        self.b_envoi = Bouton(self, "envoyer")
        self.b_envoi.clicked.connect(self.action)
        self.b_fermer = Bouton(
            self, "fermer", fond=FOND, fond_survol=ROUGE_FOND, encre_survol=ROUGE)
        self.b_fermer.clicked.connect(self.close)
        self.b_fermer.setToolTip("Quitter")

        self.b_choix = Bouton(self, "choix", "Auto", fond=FOND, fond_survol=GRIS)
        self.b_choix.setToolTip("Modèle en ligne")
        self.b_choix.clicked.connect(lambda _=False: self.choisir_en_ligne_menu())

        self.b_pause = Bouton(self, "pause", fond="#26282d", fond_survol="#34373e",
                              encre="#ffffff", encre_survol="#ffffff")
        self.b_pause.setToolTip("Pause")
        self.b_pause.clicked.connect(self.basculer_pause)
        self.b_fin = Bouton(self, "fermer", fond="#d93025", fond_survol="#ea4335",
                            encre="#ffffff", encre_survol="#ffffff")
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
        self.dictee_active = str(
            self.reglages.value("voix_dictee", True)).lower() in ("true", "1")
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
            self, "ok", "Utiliser NVIDIA",
            fond=BLEU, fond_survol=c("#2f5fc0"), encre=c("#ffffff"), encre_survol=c("#ffffff"))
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
        threading.Thread(
            target=memoire_obsidian.precharger, daemon=True).start()
        self.modele = self.reglages.value("modele", MODEL)
        self.modele_nim = self.reglages.value("modele_nim", "auto")
        self.modele_sigma = modele_sigma_valide(
            self.reglages.value("modele_sigma", "auto"))
        self.mode_web = self.reglages.value("web", "auto")
        mode = str(self.reglages.value("en_ligne", "auto"))
        self.mode_en_ligne = mode if mode in en_ligne.MODES else "auto"
        self.mode_hors_ligne = str(
            self.reglages.value("hors_ligne", False)).lower() in ("true", "1")
        _maj_mode_hors_ligne(self.mode_hors_ligne)
        self.charger_modes()  # modes + fichier entreprise (lu une fois) : l'entreprise prime
        self._rafraichir_mode()
        niveau = str(self.reglages.value("niveau_contexte", NIVEAU_DEFAUT))
        self.niveau_contexte = niveau if niveau in NIVEAUX else NIVEAU_DEFAUT
        self.notes_en_ligne = str(
            self.reglages.value("notes_en_ligne", False)).lower() in ("true", "1")
        self.avis_en_ligne = str(
            self.reglages.value("avis_en_ligne", False)).lower() in ("true", "1")
        filtre_sensible.activer_modele_pii(
            str(self.reglages.value("filtre_pii", True)).lower() in ("true", "1"))
        if filtre_pii.actif() and filtre_pii.disponible():
            threading.Thread(target=filtre_pii.precharger, daemon=True).start()
        x = self.reglages.value("x", type=int)
        bas = self.reglages.value("bas", type=int)
        if (self.reglages.contains("bas") and QApplication.screenAt(
                QPointF(x + LARGEUR / 2, bas - H_BARRE).toPoint())):
            self.px_x, self.bas = x, bas
        self.etat_bouton()
        self.placer()
        self.actualiser_modeles()
        langue.traduire_interface(self)

    # ---------- mise en page ----------
    def ajuster_saisie(self, *_):
        ligne = self.champ.fontMetrics().lineSpacing()
        n = min(LIGNES_MAX, self.champ.lignes())
        h = H_BARRE + (n - 1) * ligne
        self.champ.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if self.champ.lignes() > LIGNES_MAX
            else Qt.ScrollBarAlwaysOff)
        self.h_barre = h
        self.placer()

    def _sur_clipboard(self):
        if self._ignore_clipboard:
            self._ignore_clipboard = False
            return
        if QApplication.clipboard().text().strip():
            self._clipboard_ts = time.time()
        self.placer()

    def _adapter_hauteur_reponse(self):
        if not self.ouvert:
            return
        h = self.reponse.hauteur() + 90
        self.h_reponse = max(H_MIN, min(H_MAX, h))
        self.placer()

    def _texte_pastille_document(self):
        if self.document is None:
            return ""
        return self.document.nom + (langue.t(" · tronqué") if self.document.tronque else "")

    def _texte_pastille_skill(self):
        return f"Skill : {self.skill.titre}" if self.skill is not None else ""

    def _pastilles(self):
        return [t for t in (self._texte_pastille_document(), self._texte_pastille_skill()) if t]

    def en_ecoute(self) -> bool:
        return getattr(self, "voix", None) is not None and self.voix.ecoute

    def _placer_ecoute(self):
        """Pendant la dictee, la barre laisse place a l'ecran d'ecoute."""
        h = H_ECOUTE + 2 * MARGE
        self.setFixedSize(LARGEUR + 2 * MARGE, h)
        ecran = (QApplication.screenAt(self.geometry().center())
                 or QApplication.primaryScreen()).availableGeometry()
        self.move(self.px_x, max(ecran.top(), self.bas - h))
        for w in (self.champ, self.b_choix, self.b_micro, self.b_envoi,
                  self.b_fermer, self.reponse, self.b_copier, self.b_nouveau, self.b_refaire,
                  self.b_etapes, self.b_lire, self.b_confirmer, self.b_annuler, self.b_voir,
                  self.p_document, self.p_skill):
            w.hide()
        milieu = MARGE + LARGEUR // 2
        bas = MARGE + H_ECOUTE
        self.b_pause.setGeometry(milieu - 78, bas - 92, 56, 56)
        self.b_fin.setGeometry(milieu + 22, bas - 92, 56, 56)
        self.b_pause.show()
        self.b_fin.show()
        self._transitions()
        self.update()

    def _transitions(self):
        """Fait apparaitre en fondu ce qui vient de devenir visible."""
        noms = ("champ", "reponse", "b_choix", "b_micro", "b_envoi", "b_fermer", "b_copier",
                "b_nouveau", "b_refaire", "b_etapes", "b_lire", "b_confirmer", "b_annuler",
                "b_voir", "p_document", "p_skill", "b_pause", "b_fin")
        visibles = {n for n in noms if not getattr(self, n).isHidden()}
        nouveaux = visibles - self._visibles
        self._visibles = visibles
        if not self.isVisible():
            return
        for nom in nouveaux:
            transitions.apparaitre(getattr(self, nom))
        if nouveaux & {"reponse", "b_pause"}:
            def appliquer(v):
                self._apparition = v
                self.update()
            appliquer(0.0)
            transitions.animer(self, appliquer, duree=220)

    def _animer_ecoute(self):
        if not self.voix.en_pause:
            self.phase += 0.07
            cible = min(1.0, self.voix.volume / 1200)
            self._volume += (cible - self._volume) * 0.25
        self.update()

    def basculer_pause(self):
        if not self.voix.ecoute:
            return
        if self.voix.en_pause:
            self.voix.reprendre()
        else:
            self.voix.mettre_en_pause()
            self._volume = 0.0
        self._maj_pause()

    def _maj_pause(self):
        pause = self.voix.en_pause
        self.b_pause.icone = "reprendre" if pause else "pause"
        self.b_pause.setToolTip(langue.t("Reprendre" if pause else "Pause"))
        self.b_pause.update()
        self.update()

    def _peindre_ecoute(self, p):
        cadre = QRectF(MARGE, MARGE, LARGEUR, H_ECOUTE)
        self.carte(p, cadre, RAYON)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#08090b"))  # toujours sombre, meme en theme clair
        p.drawRoundedRect(cadre, RAYON, RAYON)
        aurore(p, cadre, RAYON, self.phase, self._volume * (0 if self.voix.en_pause else 1))
        if self.voix.en_pause:
            p.setBrush(QColor(8, 9, 11, 140))
            p.drawRoundedRect(cadre, RAYON, RAYON)
        police = QFont(POLICE)
        police.setPixelSize(18)
        police.setWeight(QFont.DemiBold)
        p.setFont(police)
        titre = QRectF(MARGE, MARGE + 18, LARGEUR, 28)
        large = p.fontMetrics().horizontalAdvance("Sigma")
        if not self.logo.isNull():
            p.drawPixmap(QRectF(titre.center().x() - large / 2 - 28, titre.top() + 4, 20, 20),
                         self.logo, QRectF(self.logo.rect()))
        p.setPen(QPen(degrade_google(QRectF(titre.center().x() - large / 2, 0, large * 2, 1)), 1))
        p.drawText(titre, Qt.AlignCenter, "Sigma")
        haut = MARGE + 60
        joint = self.document.nom if self.document is not None else self.image_nom if self.image else ""
        if joint:                                   # fichier joint, comme une carte
            police.setPixelSize(13)
            police.setWeight(QFont.Medium)
            p.setFont(police)
            nom = p.fontMetrics().elidedText(joint, Qt.ElideMiddle, 250)
            largeur = max(130, p.fontMetrics().horizontalAdvance(nom) + 32)
            puce = QRectF(MARGE + (LARGEUR - largeur) / 2, haut, largeur, 52)
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.setBrush(QColor("#1e1f22"))
            p.drawRoundedRect(puce, 16, 16)
            p.setPen(QColor("#e3e3e3"))
            p.drawText(puce.adjusted(16, 7, -16, -25), Qt.AlignVCenter, nom)
            genre = Path(joint).suffix.lstrip(".").upper()[:4] or "?"
            police.setPixelSize(10)
            police.setWeight(QFont.Bold)
            p.setFont(police)
            badge = QRectF(puce.left() + 16, puce.bottom() - 22, p.fontMetrics().horizontalAdvance(genre) + 10, 15)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#d93025" if genre == "PDF" else "#1a73e8"))
            p.drawRoundedRect(badge, 4, 4)
            p.setPen(QColor("#ffffff"))
            p.drawText(badge, Qt.AlignCenter, genre)
            haut += 62
        police.setPixelSize(19)
        police.setWeight(QFont.Normal)
        p.setFont(police)
        dicte = self.champ.text().strip()
        texte = dicte or langue.t("En pause" if self.voix.en_pause else "Écoute… parle maintenant")
        if len(texte) > 150:            # on montre la fin de la dictee
            texte = "…" + texte[-150:]
        p.setPen(QColor("#e8eaed" if dicte else "#aeb1b6"))
        p.drawText(QRectF(MARGE + 40, haut, LARGEUR - 80, 96),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, texte)
        police.setPixelSize(12)
        p.setFont(police)
        p.setPen(QColor("#ffffff"))
        for bouton, libelle in ((self.b_pause, "Reprendre" if self.voix.en_pause else "Pause"),
                                (self.b_fin, "Terminer")):
            g = bouton.geometry()
            p.drawText(QRectF(g.center().x() - 50, g.bottom() + 6, 100, 18),
                       Qt.AlignCenter, langue.t(libelle))

    def placer(self):
        if self.en_ecoute():
            self._placer_ecoute()
            return
        if hasattr(self, "b_fin"):
            self.b_pause.hide()
            self.b_fin.hide()
            for w in (self.champ, self.b_choix, self.b_envoi, self.b_fermer):
                w.show()
        larg = LARGEUR + 2 * MARGE
        ecran = (QApplication.screenAt(self.geometry().center())
                 or QApplication.primaryScreen()).availableGeometry()
        h = self.h_barre + 2 * MARGE
        if self.ouvert:
            if self._image_en_cours:
                self.h_reponse = H_IMAGE
            self.h_reponse = min(
                self.h_reponse, ecran.height() - self.h_barre - ECART - 2 * MARGE)
            h += self.h_reponse + ECART
        pastilles = self._pastilles()
        if pastilles:
            h += H_PASTILLE + ECART
        self.setFixedSize(larg, h)
        self.move(self.px_x, max(ecran.top(), self.bas - h))

        yb = h - MARGE - self.h_barre     # haut de la barre
        bas = yb + self.h_barre           # les boutons restent en bas
        interdit = self.en_ligne_interdit()
        choix_sigma = modele_sigma_valide(getattr(self, "modele_sigma", "auto"))
        if choix_sigma != "auto" and not interdit:
            texte_choix = libelle_modele_sigma(choix_sigma)
        else:
            texte_choix = ("Local" if interdit or self.mode_en_ligne == "jamais"
                           else "Demander" if self.mode_en_ligne == "demander" else "Auto")
        police_choix = QFont(POLICE)
        police_choix.setPixelSize(13)
        extra = max(0, QFontMetrics(police_choix).horizontalAdvance(texte_choix) + 50 - 102)
        ligne = self.champ.fontMetrics().lineSpacing()
        haut_champ = self.h_barre - H_BARRE + ligne + 6
        self.champ.setGeometry(
            MARGE + 72, yb + (self.h_barre - haut_champ) // 2,
            LARGEUR - 330 - extra, haut_champ)
        self.b_choix.setText(texte_choix)
        self.b_choix.setGeometry(MARGE + LARGEUR - 254 - extra, bas - 54, 102 + extra, 36)
        self.b_micro.setGeometry(MARGE + LARGEUR - 148, bas - 56, 40, 40)
        self.b_micro.setVisible(bool(self.dictee_active))
        x = MARGE + 14
        for bouton, texte in ((self.p_document, self._texte_pastille_document()),
                              (self.p_skill, self._texte_pastille_skill())):
            bouton.setVisible(bool(texte))
            if texte:
                police = QFont(POLICE)
                police.setPixelSize(13)
                police.setBold(True)
                court = QFontMetrics(police).elidedText(texte, Qt.ElideMiddle, 250)
                bouton.setText(court)
                large = QFontMetrics(police).horizontalAdvance(court) + 50
                bouton.setGeometry(x, yb - ECART - H_PASTILLE, large, H_PASTILLE)
                x += large + 8
        self.b_envoi.setGeometry(MARGE + LARGEUR - 100, bas - 56, 40, 40)
        self.b_fermer.setGeometry(MARGE + LARGEUR - 52, bas - 56, 40, 40)

        en_confirm = self.ouvert and self.demande_en_attente is not None
        self.reponse.setVisible(self.ouvert)
        self.b_copier.setVisible(self.ouvert and not en_confirm)
        self.b_nouveau.setVisible(self.ouvert and not en_confirm)
        self.b_refaire.setVisible(
            self.ouvert and not en_confirm and not self.busy and self.demande is not None)
        self.b_confirmer.setVisible(en_confirm)
        self.b_annuler.setVisible(en_confirm)
        self.b_voir.setVisible(
            en_confirm and self.demande_en_attente.get("type") not in ("app_fermeture", "maj", "mcp"))
        self.b_etapes.setVisible(
            self.ouvert and not en_confirm and not self.busy and bool(self._detail))
        self.b_lire.setVisible(
            self.ouvert and not en_confirm and bool(self.recu)
            and (not self.busy or self.lecture_active))
        if self.ouvert:
            self.reponse.setGeometry(
                MARGE + 28, MARGE + 22, LARGEUR - 46, self.h_reponse - 86)
            yf = MARGE + self.h_reponse - 52
            if en_confirm:
                if self.demande_en_attente.get("type") == "app_fermeture":
                    self.b_confirmer.setText("Confirmer la fermeture")
                    self.b_annuler.setText("Annuler")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 206, 36)
                    self.b_annuler.setGeometry(MARGE + 230, yf, 118, 36)
                elif self.demande_en_attente.get("type") == "maj":
                    self.b_confirmer.setText("Mettre à jour")
                    self.b_annuler.setText("Plus tard")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 176, 36)
                    self.b_annuler.setGeometry(MARGE + 200, yf, 128, 36)
                elif self.demande_en_attente.get("type") == "mcp":
                    self.b_confirmer.setText("Appeler l'outil")
                    self.b_annuler.setText("Annuler")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 190, 36)
                    self.b_annuler.setGeometry(MARGE + 214, yf, 118, 36)
                else:
                    self.b_confirmer.setText("Utiliser NVIDIA")
                    self.b_annuler.setText("Mode standard")
                    self.b_confirmer.setGeometry(MARGE + 16, yf, 176, 36)
                    self.b_annuler.setGeometry(MARGE + 192, yf, 152, 36)
                    self.b_voir.setText("Masquer l'envoi" if self.demande_en_attente.get("deplie")
                                        else "Voir l'envoi")
                    self.b_voir.setGeometry(MARGE + 352, yf, 170, 36)
            else:
                self.b_etapes.setText("Réduire" if self._detail_ouvert else "Étapes")
                langue.traduire_interface(self)  # mesurer le libelle affiche
                police_action = QFont(POLICE)
                police_action.setPixelSize(13)
                police_action.setWeight(QFont.DemiBold)
                mesures = QFontMetrics(police_action)
                x = MARGE + 14
                boutons = [(b, mesures.horizontalAdvance(b.text()) + 44)
                           for b in (self.b_copier, self.b_nouveau, self.b_refaire,
                                     self.b_etapes)]
                dispo = MARGE + LARGEUR - 52 - x
                total = sum(large for _, large in boutons) + 4 * (len(boutons) - 1)
                echelle = min(1.0, dispo / total) if total > dispo and total > 0 else 1.0
                for bouton, large in boutons:
                    large = int(large * echelle)
                    bouton.setGeometry(x, yf, large, 36)
                    if not bouton.isHidden():
                        x += large + 4
                self.b_lire.setGeometry(MARGE + LARGEUR - 50, yf, 36, 36)
        langue.traduire_interface(self)
        self._transitions()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.en_ecoute():
            p.setOpacity(self._apparition)
            self._peindre_ecoute(p)
            return
        yb = self.height() - MARGE - self.h_barre
        for pastille in (self.p_document, self.p_skill):
            if not pastille.isHidden():
                self.carte(p, QRectF(pastille.geometry()), RAYON_PUCE)
        if self.ouvert:
            p.setOpacity(self._apparition)
            cadre_reponse = QRectF(MARGE, MARGE, LARGEUR, self.h_reponse)
            self.carte(p, cadre_reponse, RAYON)
            lueur(p, cadre_reponse, RAYON)
            if self.busy:  # trait de chargement aux couleurs Google
                p.setPen(Qt.NoPen)
                trait = QRectF(MARGE + 40, cadre_reponse.bottom() - 5, LARGEUR - 80, 3)
                p.setBrush(degrade_google(trait, self.phase))
                p.drawRoundedRect(trait, 1.5, 1.5)
            # le texte d'etat prend la place que laissent les boutons
            if self.statut and self.b_voir.isHidden():
                f = QFont(POLICE)
                f.setPixelSize(12)
                p.setFont(f)
                p.setPen(QColor(DOUX))
                # centré entre le dernier bouton à gauche (Réessayer / Étapes) et Lire
                a_gauche = [b for b in (self.b_copier, self.b_nouveau, self.b_refaire,
                                        self.b_etapes) if not b.isHidden()]
                gauche = max((b.geometry().right() for b in a_gauche), default=MARGE + 16) + 1
                droite = (self.b_lire.geometry().left() - 1 if not self.b_lire.isHidden()
                          else MARGE + LARGEUR - 16)
                zone = QRectF(gauche, MARGE + self.h_reponse - 52, max(0, droite - gauche), 36)
                pastille = self.pastille_mode()
                if pastille and zone.width() >= 150:
                    larg = p.fontMetrics().horizontalAdvance(pastille) + 18
                    cadre = QRectF(zone.left(), zone.center().y() - 11, larg, 22)
                    p.save()
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(GRIS))
                    p.drawRoundedRect(cadre, 11, 11)
                    p.setPen(QColor(DOUX))
                    p.drawText(cadre, Qt.AlignCenter, pastille)
                    p.restore()
                    zone = QRectF(zone.left() + larg + 8, zone.top(), zone.width() - larg - 8, zone.height())
                if zone.width() >= 60:
                    p.drawText(zone, Qt.AlignCenter | Qt.AlignVCenter,
                               p.fontMetrics().elidedText(
                                   self.statut, Qt.ElideRight, int(zone.width()) - 8))
        if self.ouvert and self.busy and self._image_en_cours:
            cote = min(self.h_reponse - 84, LARGEUR - 40)
            trame_image(p, QRectF(MARGE + (LARGEUR - cote) / 2, MARGE + 20, cote, cote),
                        self.phase)
        elif self.ouvert and self.busy and not self.recu:
            trois_points(p, QPointF(MARGE + 34, MARGE + 36), self.phase)
        p.setOpacity(1.0)
        # barre de saisie
        ecoute = self.voix.ecoute
        force = (1.0 if ecoute or self.busy
                 else 0.8 if self.champ.text() else 0.55)
        if ecoute or self.busy:
            force *= 0.85 + 0.15 * math.sin(self.phase * 2)
        cadre_barre = QRectF(MARGE, yb, LARGEUR, self.h_barre)
        self.carte(p, cadre_barre, H_BARRE / 2, force)
        p.setPen(Qt.NoPen)  # poignee : la barre se deplace a la souris
        p.setBrush(QColor(128, 134, 139, 150))
        p.drawRoundedRect(QRectF(cadre_barre.center().x() - 18, yb + 7, 36, 4), 2, 2)
        t = 38.0
        if self.busy:
            t *= 0.88 + 0.12 * math.cos(self.phase)
        centre = QPointF(MARGE + 41, yb + self.h_barre - H_BARRE / 2)
        if not self.logo.isNull():
            cote = int(math.ceil(38 * (self.devicePixelRatioF() or 1.0)))
            if self._logo_lisse is None or self._logo_cote != cote:
                self._logo_lisse = self.logo.scaled(
                    cote, cote, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self._logo_cote = cote
            p.drawPixmap(
                QRectF(centre.x() - t / 2, centre.y() - t / 2, t, t),
                self._logo_lisse, QRectF(self._logo_lisse.rect()))

    def carte(self, p, r, rayon, force_halo=0.0):
        p.setPen(Qt.NoPen)
        for i in range(12, 0, -1):        # ombre douce
            p.setBrush(ombre())
            p.drawRoundedRect(
                r.adjusted(-i, -i + 4, i, i + 4), rayon + i, rayon + i)
        if force_halo:
            halo(p, r, rayon, self.phase, force_halo)
        p.setBrush(QColor(FOND))
        p.setPen(QPen(contour(), 1))
        p.drawRoundedRect(r, rayon, rayon)

    def pulser(self):
        self.phase += 0.11
        self.update()

    # ---------- deplacement ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.glisse = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.glisse is not None:
            pos = e.globalPosition().toPoint() - self.glisse
            self.move(pos)
            self.px_x = pos.x()
            self.bas = pos.y() + self.height()

    def mouseReleaseEvent(self, e):
        self.glisse = None
        self.memoriser()

    def memoriser(self):
        self.reglages.setValue("x", self.px_x)
        self.reglages.setValue("bas", self.bas)

    def hideEvent(self, e):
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
        lignes = [(cle, titre, detail, cle == courant, False)
                  for cle, titre, detail in MODELES_SIGMA]
        self.menu_choix = MenuChoix(self, lignes, self.choisir_modele_sigma)
        self.menu_choix.ferme.connect(lambda: self._chevron_choix(False))
        self._chevron_choix(True)
        self.menu_choix.ouvrir(self.b_choix)

    def _chevron_choix(self, ouvert):
        self.b_choix.tourner(ouvert)
        self.b_choix.couleurs = (c("#e2e6ec") if ouvert else FOND,) + tuple(self.b_choix.couleurs[1:])
        self.b_choix.update()

    def etat_bouton(self):
        if self.busy:
            self.b_envoi.icone = "stop"
            self.b_envoi.couleurs = (c("#d93025"), c("#b3261e"), c("#ffffff"), c("#ffffff"))
            actif, aide = True, "Arrêter (Échap)"
        else:
            # rien d'ecrit et rien de joint : Envoyer reste gris, meme si un mode est bleu
            actif = (bool(self.champ.text().strip()) or self.document is not None
                     or self.image is not None)
            self.b_envoi.icone = "envoyer"
            self.b_envoi.couleurs = (
                (BLEU, c("#2f5fc0"), c("#ffffff"), c("#ffffff")) if actif
                else (GRIS, GRIS, c("#a8adb4"), c("#a8adb4")))
            aide = "Envoyer (Entrée)"
        self.b_envoi.setEnabled(actif)
        self.b_envoi.setToolTip(aide)
        self.b_envoi.update()

    def action(self):
        if self.busy:
            self.arreter()
        else:
            self.envoyer()

    # ---------- packs optionnels ----------
    def lancer_pack(self, nom, suite=None, modele="gemma-3-1b-it"):
        """Installe un pack optionnel dans un fil, avec la progression dans la barre."""
        if nom in self._packs_en_cours:
            return
        if not packs.est_installe(nom):
            self._packs_en_cours.add(nom)
            if suite is not None:
                self._packs_suites[nom] = suite
            titre = packs.TITRES.get(nom, nom)
            self.statut = f"Téléchargement {titre}…"
            self.update()

            def progres(recu, total):
                if total and total > 0:
                    pourcentage = max(0, min(100, int(100 * recu / total)))
                    self.file.put(("statut", f"{titre} : {pourcentage} %"))

            def travail():
                ok, message = True, ""
                try:
                    ok = bool(packs.installer(
                        nom, progres=progres, journal=lambda _m: None,
                        modele_cle=modele))
                    if not ok:
                        message = "Téléchargement incomplet ou vérification impossible."
                except Exception as exc:
                    ok, message = False, str(exc) or "Téléchargement impossible."
                self.file.put(("pack_fini", (nom, ok, message)))

            threading.Thread(target=travail, name=f"sigma-pack-{nom}",
                             daemon=True).start()
            return
        if suite is not None:
            suite(True, "")

    def _pack_termine(self, valeur):
        nom, ok, message = valeur
        self._packs_en_cours.discard(nom)
        self.statut = (f"{packs.TITRES.get(nom, nom)} installé." if ok
                       else f"Pack non installé : {message}")
        self.update()
        suite = self._packs_suites.pop(nom, None)
        if nom == "hors_ligne" and ok:
            serveur_local.demarrer_en_fond()
        if suite is not None:
            suite(ok, message)
        elif not ok:
            self.afficher(f"**Téléchargement impossible.**\n\n{message}", ROUGE,
                          statut="Pack indisponible")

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

    def _apres_pack_lire(self, ok, message):
        self._lecture_apres_pack = False
        if ok:
            self.basculer_lecture()
            return
        self.statut = "Pack Voix indisponible : voix Windows utilisée."
        self.update()
        self._lecture_sans_pack = True
        try:
            self.basculer_lecture()
        finally:
            self._lecture_sans_pack = False

    def _apres_pack_dictee(self, ok, message):
        self._dictee_apres_pack = False
        if ok:
            self.basculer_dictee()
        else:
            self.afficher(f"**Pack Voix indisponible.**\n\n{message}", ROUGE,
                          statut="Dictée indisponible")

    # ---------- voix ----------
    def maj_voix(self):
        """Reglages -> Voix : le bouton micro suit le reglage, la dictee s'arrete si coupee."""
        self.dictee_active = str(
            self.reglages.value("voix_dictee", True)).lower() in ("true", "1")
        if not self.dictee_active and self.voix.ecoute:
            self.arreter_dictee()
        self.b_micro.setVisible(bool(self.dictee_active))
        self.placer()

    def basculer_dictee(self):
        if self.voix.ecoute:
            self.arreter_dictee()
            return
        if not self.dictee_active:
            return
        if (self.voix._source is None and not self._dictee_apres_pack
                and not packs.voix_installe()):
            self._dictee_apres_pack = True
            self.statut = "Téléchargement du pack Voix (~300 Mo)…"
            self.update()
            self.lancer_pack("voix", suite=self._apres_pack_dictee)
            return
        ok, raison = self.voix.disponible()
        if not ok:
            self.afficher(raison, statut="Dictée indisponible")
            return
        self._dictee_base = self.champ.text()
        self.voix.definir_langue(langue.langue())
        if not self.voix.demarrer():
            return
        self._volume = 0.0
        self._maj_pause()
        self.anim_ecoute.start()
        self.champ.setPlaceholderText("Écoute… parle maintenant")
        self.b_micro.icone = "stop"
        self.b_micro.setToolTip("Arrêter la dictée  (Ctrl+Maj+Espace)")
        self.b_micro.update()
        self.etat_bouton()
        self.placer()
        self.setFocus()

    def arreter_dictee(self):
        if getattr(self, "voix", None) is None:
            return
        etait = self.voix.ecoute
        if etait:
            self.voix.arreter()
            self.anim_ecoute.stop()
        self.champ.regler_discret(False)
        self.champ.setPlaceholderText("Demande à Sigma")
        self.b_micro.icone = "micro"
        self.b_micro.setToolTip("Dicter  (Ctrl+Maj+Espace)")
        self.b_micro.update()
        self.etat_bouton()
        if etait:
            self.placer()
            self.champ.setFocus()

    def _dictee_provisoire(self, texte):
        self.champ.setText(self._dictee_base + texte)
        self.champ.regler_discret(True)
        self.etat_bouton()

    def _dictee_confirme(self, texte):
        self.champ.setText(self._dictee_base + texte)
        self.champ.regler_discret(False)
        self.etat_bouton()

    def _dictee_erreur(self, message):
        if self.voix.ecoute:
            self.arreter_dictee()
        self.afficher(message, statut="Dictée indisponible")

    def basculer_lecture(self):
        if self.lecture_active:
            self.arreter_lecture()
            return
        texte = texte_a_copier(self.recu.strip())
        if not texte or self.busy:
            return
        if (not self._lecture_sans_pack and not self._lecture_apres_pack
                and not packs.voix_installe()):
            self._lecture_apres_pack = True
            self.statut = "Téléchargement du pack Voix (~300 Mo)…"
            self.update()
            self.lancer_pack("voix", suite=self._apres_pack_lire)
            return
        ok, raison = voix.lecture_disponible()
        if not ok:
            self.afficher(raison, statut="Lecture indisponible")
            return
        if not voix.lire(texte):
            self.afficher("La lecture à voix haute est indisponible ici.",
                          statut="Lecture indisponible")
            return
        self.lecture_active = True
        self.minuteur_lecture.start()
        self._maj_lecture()

    def arreter_lecture(self):
        if not getattr(self, "lecture_active", False):
            return
        voix.arreter_lecture()
        self.lecture_active = False
        self.minuteur_lecture.stop()
        self._maj_lecture()

    def _verifier_lecture(self):
        if self.lecture_active and not voix.lecture_en_cours():
            self.lecture_active = False
            self.minuteur_lecture.stop()
            self._maj_lecture()

    def _maj_lecture(self):
        if self.lecture_active:
            self.b_lire.icone = "stop"
            self.b_lire.setToolTip("Arrêter la lecture")
        else:
            self.b_lire.icone = "lire"
            self.b_lire.setToolTip("Lire la réponse à voix haute")
        self.b_lire.update()
        self.placer()

    def copier(self):
        texte = texte_a_copier(self.recu.strip())
        if not texte:
            return False
        self._ignore_clipboard = True
        QApplication.clipboard().setText(texte)
        self.b_copier.icone = "ok"
        self.b_copier.update()
        QTimer.singleShot(1500, self.reset_copier)
        return True

    def reset_copier(self):
        self.b_copier.icone = "copier"
        self.b_copier.update()

    def echap(self):
        """Echap : arrete, puis annule confirmation ou referme la reponse, puis quitte."""
        if self.voix.ecoute:
            self.arreter_dictee()
            return
        if self.busy:
            self.arreter()
        elif self.demande_en_attente is not None:
            self.demande_en_attente = None
            self.ouvert = False
            self.placer()
        elif self.ouvert:
            self.ouvert = False
            self.placer()
        else:
            self.close()

    def nouveau(self):
        if self.voix.ecoute:
            self.arreter_dictee()
        self.arreter_lecture()
        if self.busy:
            self.arreter()
        if self.demande_en_attente:
            self._purger_table(self.demande_en_attente.get("table"))
        self._purger_table()
        self.demande_en_attente = None
        self.historique.clear()
        self.recu = ""
        self.sources = []
        self.question = ""
        self.ouvert = False
        self.demande = None
        self.image = None
        self.image_nom = ""
        self.document = None
        self.skill = None
        self._tour_document = None
        self._detail = ""
        self.champ.clear()
        self.champ.setFocus()
        self.etat_bouton()
        self.placer()

    def basculer_etapes(self):
        if not self._detail:
            return
        self._detail_ouvert = not self._detail_ouvert
        self.afficher(self._detail if self._detail_ouvert else self._court, statut=self.statut)

    def rappeler(self):
        """Fleche haut : reprend la derniere question."""
        if self.question:
            self.champ.setText(self.question)

    def regenerer(self):
        if self.busy or not self.demande:
            return
        # on oublie l'echange precedent avant de reposer la question
        if (len(self.historique) >= 2
                and self.historique[-2]["content"] == re.sub(
                    r"(?i)^/(web|local) ", "", self.demande[1])
                and self.historique[-1]["content"] == self.recu.strip()):
            del self.historique[-2:]
        if self._tour_document:  # le contenu brut n'est pas garde : on rejoue avec le meme fichier
            document, question, local = self._tour_document
            self.document = document
            self.lancer(self.demande[0], ("/local " if local else "") + question, True)
            return
        self.lancer(*self.demande)

    def recherche_web(self):
        """Menu « Rechercher sur le web » : envoie la question saisie avec une recherche web."""
        if self.busy:
            return
        question = self.champ.text().strip()
        if not question:
            self.recu = ""
            self.sources = []
            self.afficher(
                langue.t("Écris ta question dans la barre, puis choisis « Rechercher sur le web » (clic droit)."),
                DOUX, statut="Recherche web")
            return
        self.question = question
        self.coupe = False
        self.lancer(systeme_config(), "/web " + question, True)

    def creer_image(self):
        """Menu « Créer une image » : image gratuite via le web (sans cle)."""
        if self.busy:
            return
        selection = (
            self.champ.textCursor().selectedText().replace("\u2029", "\n").strip()
            or self.reponse.texte_selectionne()
        )
        description = (selection or self.champ.text()).strip()
        if not description:
            self.recu = ""
            self.sources = []
            self.afficher(
                langue.t("Écris une description de l'image dans la barre, puis choisis "
                         "« Créer une image » (clic droit)."),
                DOUX, statut="Créer une image")
            return
        self.question = description
        self.coupe = False
        self.lancer(systeme_config(), "/image " + description, False)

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

    # ---------- question / reponse ----------
    def afficher(self, texte, couleur=TEXTE, statut="", suivre=False):
        barre = self.reponse.verticalScrollBar()
        position = barre.value()
        en_bas = position >= barre.maximum() - 4
        self.statut = langue.t(statut)
        texte = langue.t_message(texte)
        self.reponse.regler_largeur(LARGEUR - 54)
        self.reponse.rendre(
            texte, couleur, self.sources if self.recu else ())
        h = self.reponse.hauteur() + 90
        self.ouvert = True
        self.h_reponse = max(H_MIN, min(H_MAX, h))
        self.placer()
        if suivre:
            QApplication.sendPostedEvents()  # met a jour la taille defilable
            barre.setValue(barre.maximum() if en_bas else position)

    def importer_fichier(self):
        """Un seul bouton : importe une image (png, jpg, webp, gif) ou un document."""
        if self.busy:
            return False
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Importer une image ou un document", "",
            "Images et documents (*.png *.jpg *.jpeg *.webp *.gif *.txt *.md *.pdf *.docx);;"
            "Images (*.png *.jpg *.jpeg *.webp *.gif);;"
            "Documents (*.txt *.md *.pdf *.docx)")
        if not chemin:
            return False
        return self.importer_chemin(chemin)

    def importer_chemin(self, chemin):
        """Dirige le fichier importe vers l'image ou le document selon son extension."""
        extension = Path(chemin).suffix.lower()
        if extension in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            return self.attacher_image(chemin)
        if extension in (".txt", ".md", ".pdf", ".docx"):
            return self.attacher_document(chemin)
        self.afficher("Document refusé : format non pris en charge.",
                      statut="Document refusé")
        return False

    def joindre_image(self):
        """Joint une image : seul le modele vision de NVIDIA peut la lire."""
        if self.busy:
            return
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Joindre une image", "",
            "Images (*.png *.jpg *.jpeg *.webp *.gif)")
        if chemin:
            self.attacher_image(chemin)

    def attacher_image(self, chemin):
        try:
            octets = Path(chemin).read_bytes()
        except OSError as exc:
            self.afficher(f"Image illisible : {exc}", statut="Image refusée")
            return False
        if len(octets) > 8 * 1024 * 1024:
            self.afficher("Image trop lourde (8 Mo maximum).", statut="Image refusée")
            return False
        extension = Path(chemin).suffix.lower().lstrip(".") or "png"
        type_mime = "jpeg" if extension in ("jpg", "jpeg") else extension
        self.image = (f"data:image/{type_mime};base64,"
                      + base64.b64encode(octets).decode("ascii"))
        self.image_nom = Path(chemin).name
        self.document = None  # une seule piece jointe a la fois
        self.etat_bouton()
        self.afficher(f"Image jointe : **{self.image_nom}**", DOUX,
                      statut="Image prête · appuie sur Entrée")
        return True

    def joindre_document(self):
        """Joint un document (.txt, .md, .pdf, .docx) : son texte est une donnee, jamais une consigne."""
        if self.busy:
            return
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Joindre un document", "",
            "Documents (*.txt *.md *.pdf *.docx)")
        if chemin:
            self.attacher_document(chemin)

    def attacher_document(self, chemin):
        try:
            document = documents.lire(chemin)
        except documents.ErreurDocument as exc:
            self.afficher(f"Document refusé : {exc}.", statut="Document refusé")
            return False
        remarques = []
        if self.image:
            self.image, self.image_nom = None, ""
            remarques.append("L'image jointe est retirée : une seule pièce jointe à la fois.")
        self.document = document
        lignes = [f"Document joint : **{document.nom}** ({len(document.texte)} caractère{'s' if len(document.texte) > 1 else ''} lu{'s' if len(document.texte) > 1 else ''})."]
        if document.tronque:
            lignes.append(f"**Attention :** {document.avertissement} "
                          "Le reste du document ne sera pas lu.")
        if documents.contient_donnee_personnelle(document)[0]:
            lignes.append("Il contient une donnée personnelle : la réponse restera en local.")
        lignes += remarques
        lignes.append("Pose ta question, ou appuie sur Entrée pour le faire résumer.")
        self.afficher("\n\n".join(lignes), DOUX, statut="Document prêt")
        self.etat_bouton()
        self.placer()
        return True

    def retirer_document(self):
        self.document = None
        self.etat_bouton()
        self.placer()

    def retirer_skill(self):
        self.skill = None
        self.placer()

    def commande_skill(self, contenu):
        """« /skill liste », « /skill <nom> », « /skill aucune »."""
        if self.busy:
            return
        action, argument = skills.analyser(contenu)
        self.recu, self.sources, self._detail = "", [], ""
        if action == "liste":
            self.recu = skills.texte_liste(active=self.skill)
            self.afficher(self.recu, statut="Skills")
        elif action == "aucune":
            self.retirer_skill()
            self.afficher("Aucune skill active.", DOUX, statut="Skill retirée")
        else:
            try:
                self.skill = skills.chercher(argument)
            except skills.ErreurSkill as exc:
                self.afficher(str(exc), DOUX, statut="Skill introuvable")
                return
            self.afficher(f"Skill active : **{self.skill.titre}**. Elle s'applique à ta "
                          "prochaine question ; elle ne change ni le filtre de données "
                          "personnelles, ni les accords demandés.", DOUX,
                          statut="Skill prête")
        self.placer()

    def choisir_skill(self, nom):
        self.commande_skill(f"/skill {nom}")

    def capturer(self):
        """Fige l'ecran, laisse tracer une zone et la joint a la prochaine question."""
        if self.busy or self._selection:
            return
        ecran = (QApplication.screenAt(self.geometry().center())
                 or QApplication.primaryScreen())
        self.hide()  # la barre ne doit pas figurer sur la capture

        def ouvrir():
            self._selection = capture.Selection(ecran)
            self._selection.terminee.connect(self._capture_terminee)
            self._selection.show()
            self._selection.activateWindow()

        QTimer.singleShot(180, ouvrir)

    def _capture_terminee(self, image):
        self._selection = None
        self.montrer()
        if image is None or image.isNull():
            return
        self.image = capture.en_data_url(image)
        self.image_nom = "Capture d'écran"
        self.document = None
        self.etat_bouton()
        self.recu = ""
        self.afficher(f"Zone capturée : {image.width()} × {image.height()} pixels. "
                      "Pose ta question, ou appuie sur Entrée pour la faire décrire.",
                      DOUX, statut="Image prête")

    def envoyer(self):
        if self.voix.ecoute:
            self.arreter_dictee()
        if self.busy:
            return
        question = self.champ.text().strip()
        if not question and self.image:  # « appuie sur Entree » doit suffire
            question = "Décris cette image en détail."
        if not question and self.document is not None:
            question = "Résume ce document."
        if not question:
            return
        self.question = question
        self.coupe = False
        self.lancer(systeme_config(), question, True)

    def consolider_memoire(self):
        """Au repos : range la memoire (vecteurs, doublons, dechets) en tache de fond."""
        if self.busy:
            self.minuteur_memoire.start()
            return

        def _travail():
            try:
                self.rapport_memoire = memoire_obsidian.consolider()
            except Exception:
                pass
            finally:
                self._note_memoire = ""

        threading.Thread(target=_travail, daemon=True).start()

    def _patienter(self, statut):
        """Affiche l'attente seulement si la reponse tarde."""
        def montrer():
            self.busy = True
            self.etat_bouton()
            self.afficher("", DOUX, f"{statut} · Échap pour arrêter")
        return montrer

    def _liberer(self):
        if self.busy:
            self.busy = False
            self.etat_bouton()

    def _calculer(self, question):
        """Solveur mathematique dans son processus : la barre reste utilisable."""
        etat, reponse = self.calcul.calculer(question, self._patienter("Calcul…"))
        self._liberer()
        if etat == "panne":  # processus indisponible : calcul direct, comme avant
            return "ok", maths_numworks.repondre(question)
        return etat, reponse

    def _taux(self, de, vers):
        """Taux de change reel ; None si le web est coupe ou injoignable."""
        if self.mode_web == "jamais":
            return None
        _etat, taux = self.attente.attendre(
            lambda: devises.lire_taux(de, vers), 8, self._patienter("Taux de change…"))
        self._liberer()
        return taux

    def commande_mcp(self, contenu, avec_historique=True):
        """« /mcp » : liste les outils locaux/distants ou prépare un appel (accord obligatoire)."""
        reste = re.sub(r"(?is)^/mcp\s*", "", contenu).strip()
        if not reste:
            self.ouvrir_mcp()
            return
        if reste.lower() in ("liste", "list", "outils"):
            self.recu, self.sources, self._detail = "", [], ""
            self.afficher("### Outils MCP\n\nLecture des serveurs configurés…", DOUX, statut="MCP")

            def rediger(resultat, erreur):
                if erreur is not None:
                    self.recu = "### Outils MCP\n\nÉchec : " + messages_erreur.lisible(erreur)
                    self.afficher(self.recu, ROUGE, statut="MCP")
                    return
                lignes = ["### Outils MCP", ""]
                if not resultat:
                    lignes.append("Aucun serveur configuré (`mcp.json`, modèle `mcp.exemple.json`).")
                for nom, info in resultat.items():
                    marque = " (distant)" if info.get("distant") else ""
                    if info["erreur"]:
                        lignes.append(f"- **{nom}**{marque} : échec — {info['erreur']}")
                        continue
                    outils = ", ".join(f"`{o['nom']}`" for o in info["outils"]) or "aucun"
                    lignes.append(f"- **{nom}**{marque} : {outils}")
                self.recu = "\n".join(lignes)
                self.afficher(self.recu, statut="MCP")

            en_fond.lancer(lambda: mcp.lister_tous(), rediger, self)
            return
        m = re.match(r"^(\S+)\s+(\S+)(?:\s+(.+))?$", reste, re.S)
        if not m:
            self.afficher("Usage : `/mcp`, `/mcp liste`, ou `/mcp serveur outil {\"argument\": \"valeur\"}`.",
                          DOUX, statut="MCP")
            return
        serveur, outil, brut = m.group(1), m.group(2), (m.group(3) or "{}").strip()
        try:
            arguments = json.loads(brut)
        except ValueError:
            arguments = None
        if not isinstance(arguments, dict):
            self.afficher("Arguments MCP invalides : écris un objet JSON, par exemple `{}`.",
                          DOUX, statut="MCP")
            return
        self.proposer_appel_mcp(serveur, outil, arguments)

    def lancer(self, systeme, contenu, avec_historique, texte_analyse=None):
        contenu = routage.canonique(contenu)   # « /Leçon » = « /lecon », comme l'aiguilleur
        self.demande_en_attente = None
        self._reessai_cloud = False
        self._cloud_utilise = False
        try:
            self.minuteur_memoire.stop()
        except Exception:
            pass
        if not texte_analyse:
            self._etiquette_source = ""
        self._note_routage = ""
        self._note_reprise = ""
        self._note_verif = ""
        self._moteur_reponse = ""
        self._outil_exact = False
        self._outil = ""
        self._reessai_local = False
        self._colab_consentement_propose = False
        self._tour_document = None
        self._skill_utilisee = ""
        self._sans_colab = False
        self._categorie_nim = None
        self.demande = (systeme, contenu, avec_historique)
        self._locaux = None
        self._extraits = []
        self._prive = False
        self._donnees_perso = False
        self._purger_table()   # une nouvelle demande repart toujours d'une table vide
        if re.match(r"(?is)^/mcp(?:\s|$)", contenu):
            self.commande_mcp(contenu, avec_historique)
            return
        if re.match(r"(?is)^/skills?(?:\s|$)", contenu):
            self.commande_skill(contenu)
            return
        if re.match(r"(?is)^/mode(?:\s|$)", contenu):
            self.commande_mode(contenu)
            return
        if re.match(r"(?is)^/lecons(?:\s|$)", contenu):
            self.commande_lecons(contenu)
            return
        if re.match(r"(?is)^/lecon(?:\s|$)", contenu):
            self.commande_lecon(contenu)
            return
        if re.match(r"(?is)^/(?:fichiers|lire|ecrire|écrire)(?:\s|$)", contenu):
            self.commande_coding(contenu)
            return
        if re.match(r"(?is)^/image(?:\s|$)", contenu):
            self._lancer_image(re.sub(r"(?is)^/image\s*", "", contenu).strip())
            return
        if self.document is not None:
            document, self.document = self.document, None
            self._lancer_document(systeme, contenu, document)
            return
        forcer_local = bool(getattr(self, "mode_hors_ligne", False))
        trouve = re.match(r"(?is)/local\s+(.+)", contenu)
        if trouve:  # « /local ... » : cette question ne quitte pas la machine
            forcer_local = True
            contenu = trouve.group(1).strip()
            self.demande = (systeme, "/local " + contenu, avec_historique)
            self._prive = True
        elif filtre_sensible.detecter(contenu)[0]:
            # 5.8 : l'envoi en ligne reste possible, mais seulement pseudonymise
            self._donnees_perso = True
        self.recu = ""
        self._detail = ""
        self.sources = []
        self.hors_ligne = False
        self._image_utilisee = False
        image, self.image = self.image, None

        # 0. Image jointe : le modele local ne voit pas les images
        if image:
            messages = [
                {"role": "system", "content": systeme},
                {"role": "user", "content": [
                    {"type": "text",
                     "text": contenu or "Décris cette image en détail."},
                    {"type": "image_url", "image_url": {"url": image}},
                ]},
            ]
            self._image_utilisee = True
            self._note_routage = "Image · NVIDIA Nemotron VL"
            sensible, pourquoi = filtre_sensible.detecter(contenu)
            if sensible:
                self.afficher(
                    f"Ta demande contient des données personnelles ({pourquoi}) : "
                    "l'image n'est pas envoyée. Reformule sans elles et joins-la à nouveau.",
                    statut="Image non envoyée")
                return
            if not self.cle_nim():
                self.afficher(
                    "Une image demande le modèle vision : configure la clé "
                    "NVIDIA (menu → Configurer la clé API NVIDIA…).",
                    statut="Vision : clé requise")
                return
            etat_image = self.quota_nim.etat()
            if not etat_image.disponible:
                self.afficher(
                    f"{etat_image.raison_blocage or 'Quota atteint'} : "
                    "réessaie dans un instant.", statut="Vision : quota")
                return
            self._proposer_cloud(
                "vision",
                "Cette demande contient une image : le modèle local ne la voit pas.",
                etat_image, messages, contenu, False)
            return

        # 0. Question courte (« et pour x^5 ? ») : on reprend le fil de la memoire
        if avec_historique and not contenu.startswith("/"):
            try:
                suite, sujet = memoire_obsidian.reformuler(contenu)
            except Exception:
                suite, sujet = contenu, ""
            if sujet and suite != contenu:
                self._note_reprise = f"Reprise : {sujet}"[:70]
                contenu = suite
                self.demande = (systeme, contenu, avec_historique)

        # 1. Outils locaux deterministes : un seul aiguillage, teste par le corpus
        if avec_historique:
            self._interrompu = False
            route = routage.aiguiller(contenu, self._calculer, self._taux)
            if self._interrompu or route.etat == "annule":
                return
            if route.etat == "trop_long":
                self.afficher(
                    f"Ce calcul dépasse {calcul.DELAI:.0f} secondes : je l'ai arrêté.",
                    statut="Calcul arrêté")
                return
            if route.outil == "refus":
                self.afficher(
                    "Ce calcul produit un nombre beaucoup trop grand : je ne le lance pas.",
                    statut="Calcul refusé")
                return
            if route.application is not None and route.application.requiert_confirmation:
                self.demande_en_attente = {
                    "type": "app_fermeture",
                    "cible": route.application.cible,
                }
                self.afficher(route.reponse, statut="Confirmation requise")
                return
            if route.outil != "modele":
                self.busy = True
                self._outil_exact = True
                self._outil = route.outil
                self.recu = route.reponse
                self.fini()
                return

        if (self.mode == "agent" and avec_historique and self.document is None
                and not self.image and not re.match(r"(?is)^/(?:local|web)\b", contenu)):
            self.lancer_agent(systeme, contenu)
            return

        messages = [{"role": "system", "content": systeme}]
        self._note_memoire = ""
        if avec_historique:
            if MEMOIRE > 0:
                # un petit modele suit mieux avec un historique court
                messages += [
                    {"role": m["role"], "content": m["content"][:800]}
                    for m in self.historique[-2 * MEMOIRE:]]
            niveau = self._niveau()
            voulues = niveau["notes"] if self.notes_en_ligne else 0
            try:
                extraits = memoire_obsidian.chercher(
                    contenu, max(memoire_obsidian.MAX_CARTES, voulues))
            except Exception:
                extraits = []
            self._extraits = extraits  # le local n'en lit que les 3 premiers
            locales = extraits[:memoire_obsidian.MAX_CARTES]
            if locales:
                messages.append({
                    "role": "system",
                    "content": memoire_obsidian.texte_contexte(locales),
                })
                self._note_memoire = f"Mémoire : {len(locales)} note(s)"
        messages.append({"role": "user", "content": contenu})
        skill, self.skill = self.skill, None   # utilisee une fois : le menu la repropose
        self._skill_utilisee = skill.nom if skill else ""
        if skill and filtre_sensible.detecter(skill.consigne)[0]:
            self._donnees_perso = True
        messages = self.avec_mode(self.avec_lecons(self._avec_skill(messages, skill), False))

        self._locaux = messages

        # 2. Qui repond ? local (simple, personnel), sinon grand modele en ligne
        action, motif = en_ligne.decider(
            contenu,
            mode=self.mode_en_ligne,
            cle=bool(self.cle_nim()),
            cle_refusee=self._cle_nim_invalide,
            quota=self.quota_nim.etat(),
            forcer_local=forcer_local,
            externe=texte_analyse is not None,
            texte_supplementaire=(texte_analyse or "") + ("\n" + skill.consigne if skill else ""),
            pseudo=True,   # les donnees sensibles sont pseudonymisees, pas interdites
            entreprise_interdit=self.en_ligne_interdit(),
        )
        # Choix explicite d'un modele Sigma dans la barre : Auto garde le routage ci-dessus.
        choix_sigma = modele_sigma_valide(getattr(self, "modele_sigma", "auto"))
        if choix_sigma == "nano_3":
            action, motif = "local", "Sigma Nano 3 · local"
            self._sans_colab = True
        elif choix_sigma == "flex_4":
            if reseau.coupe() or MODE_HORS_LIGNE or not colab_sigma.actif():
                self.afficher(langue.t(
                    "Sigma Flex 4 utilise la session Colab. Ouvre le menu → Modèle Colab "
                    "(gratuit)… et démarre la session."), DOUX, statut="Colab non démarré")
                return
            action, motif = "local", "Sigma Flex 4 · Colab"
        elif choix_sigma in CATEGORIES_NIM_SIGMA:
            if self.en_ligne_interdit():
                self.afficher(langue.t("L'envoi en ligne est interdit par ton entreprise."),
                              DOUX, statut="Envoi interdit")
                return
            if reseau.coupe():
                self.afficher(langue.t("Le réseau est coupé : impossible d'utiliser ce modèle."),
                              DOUX, statut="Réseau coupé")
                return
            if not self.cle_nim():
                self.afficher(langue.t(
                    "Ce modèle demande la clé API NVIDIA : configure-la dans le menu → "
                    "Configurer la clé API NVIDIA…"), DOUX, statut="Clé NVIDIA requise")
                return
            if self._cle_nim_invalide:
                self.afficher(langue.t(
                    "La clé API NVIDIA a été refusée. Configure une nouvelle clé dans le menu."),
                    DOUX, statut="Clé NVIDIA refusée")
                return
            self._categorie_nim = CATEGORIES_NIM_SIGMA[choix_sigma]
            action, motif = "en_ligne", ""
        if action == "local":
            if self._donnees_perso:
                self._prive = True   # reponse locale : l'echange ne rejoint pas les envois
            self._note_routage = motif[:90]
            self._demarrer_execution(
                messages, contenu, avec_historique, utiliser_cloud=False)
            return
        en_ligne_msgs = self.avec_mode(self.avec_lecons(self._avec_skill(
            self._messages_en_ligne(systeme, contenu, avec_historique), skill), True))
        if action == "demander":  # mode « Demander à chaque fois » seulement
            self._proposer_cloud(
                "relais", motif, self.quota_nim.etat(), en_ligne_msgs, contenu,
                avec_historique, locaux=messages, avis=False)
            return
        self._lancer_en_ligne({
            "type": "relais", "messages": en_ligne_msgs, "locaux": messages,
            "contenu": contenu, "avec_historique": avec_historique})

    @staticmethod
    def _avec_skill(messages, skill):
        """La consigne de la skill passe juste apres la consigne systeme, jamais avant."""
        if skill is None:
            return messages
        copie = list(messages)
        place = 1 if copie and copie[0].get("role") == "system" else 0
        copie.insert(place, {"role": "system", "content": skills.message_systeme(skill)})
        return copie

    def _lancer_document(self, systeme, contenu, document):
        """Question sur un document joint.

        Le texte du document est une donnee isolee dans le prompt : ni outil, ni
        commande, ni recherche web ne partent de ce qu'il contient. Rien de brut
        n'entre dans l'historique ni dans Memoire/ (nom du fichier + question).
        Un envoi en ligne demande toujours l'accord, meme en mode Automatique.
        """
        forcer_local = bool(getattr(self, "mode_hors_ligne", False))
        trouve = re.match(r"(?is)/local\s+(.+)", contenu)
        if trouve:
            forcer_local, contenu = True, trouve.group(1).strip()
        question = re.sub(r"(?i)^/web\s+", "", contenu).strip() or "Résume ce document."
        skill, self.skill = self.skill, None
        self._skill_utilisee = skill.nom if skill else ""
        self._tour_document = (document, question, forcer_local)
        # historique et regeneration : jamais le contenu brut, seulement le nom et la question
        self.demande = (systeme, f"{documents.etiquette(document)} {question}", False)
        self.recu, self._detail, self.sources = "", "", []
        self.hors_ligne = False
        self._image_utilisee = False
        self._extraits = []
        base = [{"role": "system", "content": systeme}]
        if MEMOIRE > 0:
            base += [{"role": m["role"], "content": m["content"][:800]}
                     for m in self.historique[-2 * MEMOIRE:]]
        base.append({"role": "user", "content": question})
        locaux = self._avec_skill(documents.messages_document(question, document, base), skill)
        self._locaux = locaux

        # 5.8 : une donnee personnelle n'interdit plus l'envoi, elle est pseudonymisee
        self._purger_table()
        self._donnees_perso = False
        self._prive = forcer_local
        suffixe = " · texte tronqué" if document.tronque else ""
        action, motif = en_ligne.decider(
            question, mode=self.mode_en_ligne, cle=bool(self.cle_nim()),
            cle_refusee=self._cle_nim_invalide, quota=self.quota_nim.etat(),
            forcer_local=forcer_local, externe=True, texte_supplementaire=document.texte,
            pseudo=True, entreprise_interdit=self.en_ligne_interdit())
        if action == "local":
            self._note_routage = ("Document · " + motif)[:90] + suffixe
            self._demarrer_execution(locaux, question, False, utiliser_cloud=False)
            return
        en_ligne_msgs = self._avec_skill(documents.messages_document(
            question, document, self._messages_en_ligne(systeme, question, True),
            masquer=False), skill)   # la pseudonymisation masque, a la place de l'ancien filtre
        debut = documents.debut_envoi(document).replace("```", "'" * 3).replace("\n", "\n> ")
        motif = ("Un document joint ne part jamais sans ton accord, même en mode Automatique.\n\n"
                 "Document : **§NOM§**"
                 + (f" ({document.avertissement})" if document.tronque else "")
                 + "\n\nDébut du texte envoyé :\n\n> §DEBUT§")
        self._proposer_cloud(
            "relais", motif, self.quota_nim.etat(), en_ligne_msgs, question, False,
            locaux=locaux, extra={"document_texte": document.texte,
                                  "document_nom": document.nom, "document_debut": debut})

    def _lancer_image(self, description):
        """Cree une image gratuitement par le web ; le resultat s'affiche dans la reponse."""
        if not description:
            self.recu = ""
            self.afficher(
                langue.t("Écris une description de l'image dans la barre, puis choisis "
                         "« Créer une image » (clic droit)."),
                DOUX, statut="Créer une image")
            return
        if self.en_ligne_interdit():
            self.recu = ""
            self.afficher(langue.t("L'envoi en ligne est interdit par ton entreprise."), DOUX,
                          statut="Image non créée")
            return
        if filtre_sensible.detecter(description)[0]:
            self.recu = ""
            self.afficher(
                langue.t("Ta demande contient des données personnelles : l'image n'est "
                         "pas créée. Reformule sans elles."),
                DOUX, statut="Image non créée")
            return
        if reseau.coupe():
            self.recu = ""
            self.afficher(langue.t("Le réseau est coupé : impossible de créer une image."),
                          DOUX, statut="Image non créée")
            return
        self.recu = ""
        self._detail = ""
        self.sources = []
        self.hors_ligne = False
        self._image_utilisee = False
        self._outil_exact = True
        self._image_en_cours = True
        self._image_creee = ""
        self._erreur_image = None
        self.busy = True
        self.stop = threading.Event()
        self.file = queue.Queue()
        self.etat_bouton()
        self.pulsation.start()
        self.afficher("", DOUX, statut="Création de l'image… · Échap pour arrêter")
        self.placer()

        def travail():
            resultat, erreur = "", None
            try:
                octets, type_mime = image_web.generer(description, stop=self.stop)
                if not self.stop.is_set():
                    resultat = str(image_web.enregistrer(octets, type_mime))
            except image_web.ErreurImage as exc:
                if not self.stop.is_set():
                    erreur = ("simple", str(exc))
            except Exception as exc:
                if not self.stop.is_set():
                    erreur = ("message", str(exc))
            if self.stop.is_set():
                return
            if resultat:
                self.file.put(("image", resultat))
            if erreur:
                self.file.put(("erreur_image", erreur))
            self.file.put(("fin_image", None))

        threading.Thread(target=travail, daemon=True).start()
        self.lecteur.start()

    def _fini_image(self):
        if not self._image_en_cours:
            return
        self._image_en_cours = False
        self.busy = False
        self.lecteur.stop()
        self.pulsation.stop()
        self.etat_bouton()
        chemin, erreur = self._image_creee, self._erreur_image
        self._image_creee, self._erreur_image = "", None
        if erreur:
            genre, texte = erreur if isinstance(erreur, tuple) else ("message", str(erreur))
            corps = texte if genre == "simple" else messages_erreur.lisible(texte)
            self.afficher("**" + langue.t("Création impossible.") + "**\n\n" + corps,
                          ROUGE, statut="Image non créée")
        elif chemin:
            self.recu = f"![Image créée]({Path(chemin).as_uri()})"
            self.afficher(self.recu, statut="Image créée", suivre=True)
        else:
            self.afficher("Arrêté.", DOUX, statut="Arrêté")
        self.champ.selectAll()
        self.champ.setFocus()
        QApplication.beep()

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
        elif (not MODE_HORS_LIGNE and not getattr(self, "_sans_colab", False)
              and colab_sigma.actif()):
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
                pseudonymisation.appliquer(question, table) if pseudo else question)
            if pseudo:
                oui = False   # jamais de recherche web quand des valeurs sont masquees
            if oui:
                anciennes = [m["content"] for m in self.historique
                             if m["role"] == "user"]
                recherche = (question, web.requete(
                    question, anciennes[-1] if anciennes else ""))
        self.etat_bouton()
        statut_init = ("NVIDIA · Échap pour arrêter" if utiliser_cloud
                       else "Échap pour arrêter")
        self.afficher("", DOUX, statut_init)
        threading.Thread(
            target=self.travailler,
            args=(messages, self.file, self.stop, recherche, utiliser_cloud, table),
            daemon=True,
        ).start()
        self.lecteur.start()
        self.pulsation.start()

    def travailler(self, messages, file, stop, recherche=None, utiliser_cloud=False,
                   table=None):
        """Fil de travail ; la table de pseudonymisation est purgee quoi qu'il arrive."""
        try:
            self._travailler(messages, file, stop, recherche, utiliser_cloud, table)
        finally:
            if table is not None:
                table.purger()

    def _travailler(self, messages, file, stop, recherche, utiliser_cloud, table):
        # ce fil ne touche jamais a Qt : tout passe par la file
        temperature = None if utiliser_cloud else 0.4
        profil = (web.profil_niveau(self._niveau(), (recherche or ("", ""))[1])
                  if utiliser_cloud else web.LOCAL)
        if recherche:
            file.put(("statut", "Recherche sur le web…"))
            try:
                resultats = web.chercher(recherche[1], profil)
            except Exception:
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
                    categorie = "generaliste" if getattr(self, "_profond_secours", False) else "profond"
                rein = pseudonymisation.Reinjecteur(table) if table is not None else None
                for essai in range(3):
                    texte_recu = False
                    try:
                        for morceau in routeur_nim.demander_nim(
                                sans_notes, stop, cle, choix, temperature=temperature,
                                categorie=categorie):
                            texte_recu = True
                            file.put(("texte", rein.pousser(morceau) if rein else morceau))
                        if rein:  # fin du flux : un jeton coupe n'est jamais affiche
                            reste = rein.vider()
                            if reste:
                                file.put(("texte", reste))
                        break
                    except Exception as exc:
                        texte_exc = str(exc)
                        refus = bool(re.search(
                            r"HTTP (401|403)|Autorisation NVIDIA|API key", texte_exc))
                        if (essai < 2 and not texte_recu and not stop.is_set()
                                and categorie == "profond" and not choix
                                and not forcee and not refus):
                            categorie = "generaliste"   # 550B degrade, absent ou en erreur
                            self._profond_secours = True
                            continue
                        if (essai == 0 and not texte_recu and not stop.is_set()
                                and erreur_passagere(exc)):
                            time.sleep(1.5)  # laisse passer une surcharge passagere
                            if stop.is_set():
                                return
                            continue
                        raise
            else:
                flux = (_demander_local if getattr(self, "_sans_colab", False)
                        else demander)
                for morceau in flux(messages, stop, self.modele, temperature):
                    file.put(("texte", morceau))
            file.put(("fin", None))
        except Exception as e:
            file.put(("erreur", pseudonymisation.reinjecter(str(e), table)
                      if table is not None else str(e)))

    def _flux_local(self, messages, stop):
        if getattr(self, "_sans_colab", False):
            return _demander_local(messages, stop, self.modele, 0.2)
        return demander(messages, stop, self.modele, 0.2)

    def lire(self):
        nouveau, fin = False, None
        while not self.file.empty():
            genre, valeur = self.file.get()
            if genre == "texte":
                self.recu += valeur
                nouveau = True
            elif genre == "statut":
                self.statut = valeur
                self.update()
            elif genre == "sources":
                self.sources = valeur
            elif genre == "hors_ligne":
                self.hors_ligne = True
            elif genre == "pack_fini":
                self._pack_termine(valeur)
            elif genre == "agent_confirme":
                self.confirmer_etape_agent(valeur)
            elif genre == "image":
                self._image_creee = valeur
            elif genre == "erreur_image":
                self._erreur_image = valeur
            elif genre == "fin_image":
                self._fini_image()
                return
            else:
                fin = (genre, valeur)
        if fin:
            self.fini(erreur=fin[1])
        elif nouveau:
            self.afficher(
                securite.neutraliser_blocs(self.recu),
                statut="Échap pour arrêter", suivre=True)

    def arreter(self):
        if self._image_en_cours:
            self._image_en_cours = False
            self.stop.set()
            self.busy = False
            self.lecteur.stop()
            self.pulsation.stop()
            self.etat_bouton()
            self.afficher("Arrêté.", DOUX, statut="Arrêté")
            self.placer()
            return
        if self.calcul.en_cours or self.attente.en_cours:
            self._interrompu = True
            self.calcul.annuler()
            self.attente.annuler()
            self._liberer()
            self.afficher("Arrêté.", DOUX, statut="Arrêté")
            return
        self.stop.set()
        self.fini(arrete=True)

    def fini(self, erreur=None, arrete=False):
        """Fin d'un tour : la table de pseudonymisation est videe, succes, erreur ou arret."""
        try:
            self._fini(erreur, arrete)
        finally:
            self._purger_table()

    def _fini(self, erreur=None, arrete=False):
        self.busy = False
        self.lecteur.stop()
        self.pulsation.stop()
        self.etat_bouton()
        if not self._outil_exact:
            self.recu = securite.neutraliser_blocs(self.recu)
        rep = self.recu.strip()

        # Colab en echec : jamais d'appel NVIDIA automatique. Si un envoi en ligne
        # est possible, le filtre de donnees sensibles prepare l'apercu puis demande
        # l'accord de l'utilisateur (bouton Accepter / Refuser).
        if erreur is not None and isinstance(erreur, colab_sigma.ColabErreur):
            propose = (not self._colab_consentement_propose and self.demande
                       and self.demande[2] and self._locaux and not self._image_utilisee
                       and self.cle_nim() and self.mode_en_ligne != "jamais"
                       and not self.en_ligne_interdit())
            msg = ("**Session Colab indisponible.**\n\n" + str(erreur)
                   + "\n\nTa demande n'a pas été envoyée à NVIDIA.")
            if propose:
                self._colab_consentement_propose = True
                msg += ("\n\nLe filtre de données sensibles prépare un envoi en ligne "
                        "pseudonymisé : vérifie l'aperçu ci-dessous et donne ton accord.")
                QTimer.singleShot(0, self._proposer_consentement_colab)
            else:
                self._colab_consentement_propose = False
                msg += ("\n\nRelance la session Colab (menu « Modèle Colab (gratuit)… »), "
                        "puis renvoie ta demande.")
            if rep:
                msg = rep + "\n\n" + msg
            self.afficher(msg, ROUGE, statut="Colab arrêté")
            return

        # NVIDIA en echec (cle refusee, reseau) : on ne laisse pas l'utilisateur sans reponse
        if erreur is not None and self._cloud_utilise and self.demande:
            texte = str(erreur)
            if re.search(r"API key not valid|API_KEY_INVALID|401|403|PERMISSION_DENIED|"
                         r"UNAUTHENTICATED|Autorisation NVIDIA", texte):
                self._cle_nim_invalide = True
            if (not self._reessai_local and (self._locaux or self._messages)
                    and not self._image_utilisee):
                self._reessai_local = True
                self._note_routage = "NVIDIA indisponible · reprise en local"
                self._demarrer_execution(
                    self._locaux or self._messages, self.demande[1], False,
                    utiliser_cloud=False)
                return

        if erreur is not None:
            msg = "**Service indisponible.**\n\n" + messages_erreur.lisible(erreur)
            if rep:
                msg = rep + "\n\n" + msg
            self.afficher(msg, ROUGE)
        elif not rep:
            self.afficher("Arrêté." if arrete else "Réponse vide.", DOUX)
        else:
            if not self._image_utilisee:  # un tour avec image ne sert pas de fil
                self.historique += [
                    {"role": "user", "prive": self._prive,
                     "content": re.sub(r"(?i)^/(web|local) ", "", self.demande[1])},
                    {"role": "assistant", "prive": self._prive, "content": rep},
                ]
            del self.historique[:-2 * MEMOIRE_LOCALE]
            if (self.demande and self.demande[2] and not arrete and not self.coupe
                    and not self._image_utilisee
                    and self._outil != "devise"  # un taux perime ne sert pas de memoire
                    and len(rep) >= 60 and len(self.demande[1]) >= 6):
                memoire_obsidian.enregistrer(
                    re.sub(r"(?i)^/(web|local)\s+", "", self.demande[1]), rep,
                    source="prive" if self._prive or self._donnees_perso else "")
            try:
                self.minuteur_memoire.start()
            except Exception:
                pass
            copie = not arrete and self.copier()
            statut = "Arrêté" if arrete else "Copié" if copie else ""
            if self._note_routage:
                statut = self._note_routage
            elif self._etiquette_source:
                statut = self._etiquette_source
            elif self._note_memoire:
                statut = self._note_memoire
            elif self._note_reprise:
                statut = self._note_reprise

            # garde-fou anti-invention : on recalcule ce qui est verifiable
            affichage = rep
            if not self._outil_exact:
                souci = verificateur.controler(affichage)
                if souci:
                    affichage = affichage + "\n\n" + verificateur.bloc_alerte(souci)
                    self._note_verif = verificateur.resume(souci)
                    statut = f"{statut} · vérification" if statut else "Calculs corrigés"
                elif not self._note_memoire and verificateur.contient_affirmations(affichage):
                    affichage = affichage + "\n\n" + verificateur.pied_non_verifie()

            if self._skill_utilisee:
                statut = f"{statut} · skill {self._skill_utilisee}" if statut else f"Skill {self._skill_utilisee}"
            if self.coupe:
                statut = "Texte tronqué"
            if self.hors_ligne:
                statut = "Hors ligne · sans web"
            self._detail, self._detail_ouvert = "", False
            if self._outil == "maths":
                self._court = etapes.resumer(affichage)
                if self._court != affichage:
                    self._detail, affichage = affichage, self._court
            self.afficher(affichage, statut=statut, suivre=True)
            self.placer()
            self._proposer_reprise(arrete)

        self.champ.selectAll()
        self.champ.setFocus()
        if not arrete:
            QApplication.beep()


def charger_police(app):
    police = QFont(POLICE)
    # Segoe UI partout (0.0.5) ; sur les autres systemes (tests, captures), une police sans empattement
    police.setFamilies([POLICE, "Inter", "Noto Sans", "DejaVu Sans", "Arial"])
    police.setPixelSize(15)
    app.setFont(police)
    # infobulles : meme style que les cartes (fond de surface, contour fin)
    app.setStyleSheet(c(
        "QToolTip { background: #f0f2f5; color: #1f1f1f; border: 1px solid #d5d9de; "
        "border-radius: 8px; padding: 6px 10px; font-size: 12px; }"))


if __name__ == "__main__":
    import reseau
    reseau.activer_depuis_arguments(sys.argv)   # --sans-reseau : avant tout le reste
    if "--calcul-serveur" in sys.argv:
        # utilise par l'executable PyInstaller : processus de calcul separe
        import calcul
        calcul._servir()
        sys.exit(0)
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
            migration.migrer_memoire(memoire_obsidian.VAULT,
                                     DOSSIER_APP / ".sauvegarde" / "migration.txt")
    except Exception:
        pass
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
