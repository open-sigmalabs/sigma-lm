"""Choix de la langue de l'interface et traductions (francais -> anglais).

La langue est gardee dans QSettings("Sigma", "barre"), cle « langue ».
Valeurs : « en » (defaut) ou « fr ». Un changement de langue relance Sigma.
"""

from __future__ import annotations

LANGUES = (("en", "English"), ("fr", "Français"))
_DEFAUT = "en"
_COURANTE = _DEFAUT


def est_fr() -> bool:
    return _COURANTE == "fr"


def langue() -> str:
    return _COURANTE


def nom_langue(code: str | None = None) -> str:
    code = code or _COURANTE
    for cle, nom in LANGUES:
        if cle == code:
            return nom
    return LANGUES[0][1]


def choisir(code: str, reglages=None) -> str:
    global _COURANTE
    if code not in ("fr", "en"):
        code = _DEFAUT
    _COURANTE = code
    if reglages is not None:
        try:
            reglages.setValue("langue", code)
            reglages.sync()
        except Exception:
            pass
    return code


def relancer() -> None:
    """Relance Sigma avec la langue choisie (meme executable, memes arguments)."""
    import sys as _sys
    from PySide6.QtCore import QProcess, QProcessEnvironment
    from PySide6.QtWidgets import QApplication
    from chemins import est_fige

    # L'exe PyInstaller extrait ses fichiers dans un dossier _MEI temporaire.
    # Un enfant qui garde les variables _PYI_* reutilise ce dossier ; le parent
    # le supprime en quittant et le nouveau Sigma plante au demarrage.
    env = QProcessEnvironment.systemEnvironment()
    for nom in (
        "_PYI_APPLICATION_HOME_DIR",
        "_PYI_ARCHIVE_FILE",
        "_PYI_PARENT_PROCESS_LEVEL",
        "_PYI_SPLASH_IPC",
    ):
        env.remove(nom)
    if est_fige():
        programme = _sys.executable
        arguments = _sys.argv[1:]
    else:
        from pathlib import Path

        programme = _sys.executable
        pythonw = Path(programme).with_name("pythonw.exe")
        if pythonw.exists():
            programme = str(pythonw)
        arguments = _sys.argv
    processus = QProcess()
    processus.setProgram(programme)
    processus.setArguments(arguments)
    processus.setProcessEnvironment(env)
    processus.startDetached()
    app = QApplication.instance()
    if app is not None:
        app.quit()


def charger(reglages) -> str:
    try:
        code = str(reglages.value("langue", _DEFAUT))
    except Exception:
        code = _DEFAUT
    return choisir(code if code in ("fr", "en") else _DEFAUT)


# ---------------------------------------------------------------- traductions

from langue_textes import _EN, _FRAGMENTS


def _remplacer_fragments(texte: str) -> str:
    if not isinstance(texte, str) or not texte:
        return texte
    for fr in sorted(_FRAGMENTS, key=len, reverse=True):
        if fr in texte:
            texte = texte.replace(fr, _FRAGMENTS[fr])
    return texte


def t(texte):
    """Traduit un texte d'interface. En francais, renvoie le texte tel quel."""
    if not isinstance(texte, str):
        return texte
    if est_fr():
        return texte
    if texte in _EN:
        return _EN[texte]
    return _remplacer_fragments(texte)


def t_message(texte):
    """Traduit un message d'interface affiche dans la zone de reponse.

    Les reponses du modele ne sont pas touchees : seule une liste de messages
    connus (texte exact ou debut de message d'interface) est traduite.
    """
    if not isinstance(texte, str) or est_fr():
        return texte
    if texte in _EN:
        return _EN[texte]
    for debut in (
        "### Mise à jour",
        "### Outils MCP",
        "### Outil MCP",
        "### Appeler un outil MCP",
        "### Fichiers",
        "### Sigma ",
        "### Diagnostics",
        "### Utiliser un modèle en ligne",
        "### Erreur",
        "### Aide",
    ):
        if texte.startswith(debut):
            return _remplacer_fragments(texte)
    return texte


# ------------------------------------------------------------ widgets Qt
def traduire_interface(racine):
    """Traduit les textes des widgets et actions d'une fenetre (ou d'un menu)."""
    if racine is None:
        return
    try:
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import (
            QAbstractButton,
            QComboBox,
            QGroupBox,
            QLabel,
            QLineEdit,
            QListWidget,
            QMenu,
            QPlainTextEdit,
            QTabWidget,
            QTextEdit,
            QWidget,
        )
    except Exception:
        return

    def _attr(obj, prop, getter, setter, trad=True):
        try:
            src = obj.property(prop)
            cur = getter()
            out = obj.property(prop + "_tr")
            if src is None or (cur != out and cur != src):
                src = cur
                out = None
            cible = t(src) if trad else src
            obj.setProperty(prop, src)
            obj.setProperty(prop + "_tr", cible)
            if cur != cible:
                setter(cible)
        except Exception:
            pass

    widgets = [racine] if isinstance(racine, QWidget) else []
    try:
        widgets += racine.findChildren(QWidget)
    except Exception:
        pass
    for w in widgets:
        try:
            if isinstance(w, (QLabel, QAbstractButton)):
                _attr(w, "fr_texte", w.text, w.setText)
            if isinstance(w, QGroupBox):
                _attr(w, "fr_titre", w.title, w.setTitle)
            if isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit)):
                _attr(w, "fr_place", w.placeholderText, w.setPlaceholderText)
            if isinstance(w, QWidget):
                _attr(w, "fr_fenetre", w.windowTitle, w.setWindowTitle)
                _attr(w, "fr_astuce", w.toolTip, w.setToolTip)
            if isinstance(w, QComboBox):
                textes = []
                for i in range(w.count()):
                    cur = w.itemText(i)
                    item = w.itemData(i, 0x0100)
                    if not isinstance(item, str) or cur != item:
                        item = cur
                    cible = t(item) if item not in ("Français", "English") else item
                    if cur != cible:
                        w.setItemText(i, cible)
                    textes.append(cible)
                w.setProperty("fr_items_tr", textes)
            if isinstance(w, QListWidget):
                for i in range(w.count()):
                    it = w.item(i)
                    src = it.data(0x0100)
                    cur = it.text()
                    if not isinstance(src, str) or (cur != src and cur != t(src)):
                        src = cur
                    cible = t(src)
                    it.setData(0x0100, src)
                    if cur != cible:
                        it.setText(cible)
            if isinstance(w, QTabWidget):
                barre = w.tabBar()
                if barre is not None:
                    for i in range(w.count()):
                        cur = w.tabText(i)
                        src = w.property("fr_onglet_%d" % i)
                        if src is None or (cur != src and cur != t(src)):
                            src = cur
                        cible = t(src)
                        w.setProperty("fr_onglet_%d" % i, src)
                        if cur != cible:
                            w.setTabText(i, cible)
        except Exception:
            pass
    try:
        actions = list(racine.actions()) if hasattr(racine, "actions") else []
        actions += racine.findChildren(QAction)
    except Exception:
        actions = []
    for a in actions:
        try:
            _attr(a, "fr_action", a.text, a.setText)
            _attr(a, "fr_astuce_a", a.toolTip, a.setToolTip)
        except Exception:
            pass
    if isinstance(racine, QMenu):
        for m in racine.findChildren(QMenu):
            for a in m.actions():
                try:
                    _attr(a, "fr_action", a.text, a.setText)
                except Exception:
                    pass


# Complement : textes d'interface restants (aide, reglages, accueil, MCP).
_EN.update(
    {
        "Autoriser les leçons (Apprentissage)": "Allow lessons (Learning)",
        "Demander l'accord pour appeler": "Ask for approval to call",
        "Montrer ou cacher la barre (Windows, partout)": "Show or hide the bar (Windows, everywhere)",
        "Voir ou changer de mode (/mode coding) ; une confirmation est demandée": "View or change the mode (/mode coding); a confirmation is asked",
        "Échap": "Escape",
        "vide pour effacer": "empty to erase",
        "Confidentialité: l'offre d'essai NVIDIA enregistre tes échanges pour améliorer ses modèles: n'envoie rien de personnel": "Privacy: NVIDIA's trial offer records your chats to improve its models: send nothing personal",
        "Confidentialité : l'offre d'essai NVIDIA enregistre tes échanges pour améliorer ses modèles": "Privacy: NVIDIA's trial offer records your chats to improve its models",
        "recommandé": "recommended",
        "polyvalent": "versatile",
        "rapide": "fast",
        "environ 800 Mo": "about 800 MB",
        "environ 1,1 Go": "about 1.1 GB",
        "environ 2,5 Go": "about 2.5 GB",
        "Voir les étapes": "View steps",
        "Étapes de l'agent": "Agent steps",
        "Aucun serveur configuré pour l'instant.": "No server configured yet.",
        "Démarrer": "Start",
        "Réduire": "Collapse",
        "Agrandir": "Expand",
        "Tout": "All",
        "Effacer": "Clear",
        "Coller": "Paste",
        "Copier le texte": "Copy text",
        "Enregistrer sous…": "Save as…",
        "Ouvrir dans un dossier": "Open in folder",
        "Fermer la fenêtre": "Close window",
        "Quitter Sigma": "Quit Sigma",
        "Confirmer": "Confirm",
        "Refuser": "Refuse",
        "Autoriser": "Allow",
        "Fermer": "Close",
        "Suivant": "Next",
        "Terminer": "Finish",
        "Passer": "Skip",
        "Précédent": "Previous",
        "Pause": "Pause",
        "Reprendre": "Resume",
        "Rafraîchir": "Refresh",
        "Vérifier": "Check",
        "Mettre à jour": "Update",
        "Actualiser": "Refresh",
        "Rechercher": "Search",
    }
)
_FRAGMENTS.update(
    {
        " · recommandé": " · recommended",
        " actif (regex + modèle local piily-small)": " active (regex + local model piily-small)",
        " regex seule (modèle local absent ou désactivé)": " regex only (local model missing or off)",
        "environ 800 Mo": "about 800 MB",
        "environ 1,1 Go": "about 1.1 GB",
        "environ 2,5 Go": "about 2.5 GB",
    }
)

# --- 0.0.4 : vérification, repli des données, ergonomie, thème ---------------------------
_EN.update(
    {
        "Vérifier l'installation…": "Check the installation…",
        "Vérifier l'installation": "Check the installation",
        "Même contrôle que « sigma --verif » : lecture seule.": "Same check as “sigma --verif”: read-only.",
        "Restaurer la sauvegarde ?": "Restore the backup?",
        "Sigma a trouvé des fichiers absents ou abîmés :": "Sigma found missing or damaged files:",
        "Restaurer la dernière sauvegarde saine ? Le fichier abîmé est mis de côté, ": "Restore the last healthy backup? The damaged file is set aside, ",
        "jamais supprimé.": "never deleted.",
        "tes réglages": "your settings",
        "l'index de ta mémoire": "your memory index",
        "la corbeille de ta mémoire": "your memory trash",
        "le compteur d'appels en ligne": "the online call counter",
        "le choix du modèle local": "the local model choice",
        "absent": "missing",
        "abîmé": "damaged",
        "Copier  (Ctrl+Maj+C)": "Copy  (Ctrl+Shift+C)",
        "Copier la réponse": "Copy the answer",
        "Copier la réponse  (Ctrl+Maj+C)": "Copy the answer  (Ctrl+Shift+C)",
        "Installer ce modèle": "Install this model",
        "Téléchargement en cours : réception des données…": "Download in progress: receiving data…",
        "Modèle local. Aucun modèle n'est installé : Sigma ne contient pas d'IA. "
        "Choisis le modèle que tu veux, puis clique sur Installer : Sigma le "
        "télécharge et vérifie le fichier. Tu pourras changer plus tard en "
        "relançant l'installateur.": "Local model. No model is installed: Sigma does not include an AI model. "
        "Choose the model you want, then click Install: Sigma downloads it and "
        "checks the file. You can change it later by running the installer again.",
        "Réessayer : poser la question à nouveau": "Try again: ask the question again",
        "Arrêter la réponse en cours": "Stop the current answer",
        "Ctrl+Maj+R": "Ctrl+Shift+R",
        "Ctrl+Maj+C": "Ctrl+Shift+C",
        "Ctrl+Maj+S": "Ctrl+Shift+S",
        "Ctrl+.": "Ctrl+.",
        "Thème / Theme": "Theme",
        "Clair": "Light",
        "Sombre": "Dark",
        "Mise à jour refusée": "Update refused",
        "Aucun modèle local n'est installé. Installe-en un depuis Réglages → Modèles, "
        "ou télécharge le modèle conseillé :": "No local model is installed. Install one from Settings → Models, "
        "or download the recommended model:",
        "Vérifier les mises à jour au démarrage": "Check for updates at startup",
        "Rechercher une mise à jour…": "Check for updates…",
    }
)

# --- 0.0.5 : menu en cartes, finitions, voix locale -------------------------------------
_EN.update(
    {
        "Quota & statut NVIDIA…": "NVIDIA quota and status…",
        "Quota && statut NVIDIA…": "NVIDIA quota and status…",
        "— dossier :": "— folder:",
        "Actions & Médias": "Actions & Media",
        "Joindre": "Attach",
        "Rechercher": "Search",
        "Créer": "Create",
        "Importer une image\nou un document": "Import an image\nor a document",
        "Créer une image": "Create an image",
        "Créer une image…": "Create an image…",
        "Joindre une image ou un document…  (Ctrl+O)": "Attach an image or document…  (Ctrl+O)",
        "Joindre une image ou un document…": "Attach an image or document…",
        "Joindre une image ou un document (png, jpg, txt, md, pdf, docx)": "Attach an image or document (png, jpg, txt, md, pdf, docx)",
        "Importer une image ou un document": "Import an image or document",
        "Importer une image ou un document (png, jpg, txt, md, pdf, docx)": "Import an image or document (png, jpg, txt, md, pdf, docx)",
        "Recherche web : envoie ta question avec une recherche sur le web": "Web search: send your question with a web search",
        "Créer une image gratuitement grâce au web (sans clé)": "Create an image for free through the web (no key)",
        "Joindre : active le mode, puis appuie sur Envoyer pour choisir une image ou un document (png, jpg, txt, md, pdf, docx)": "Attach: turns the mode on, then press Send to choose an image or document (png, jpg, txt, md, pdf, docx)",
        "Joindre : ouvre le choix d'une image ou d'un document (png, jpg, txt, md, pdf, docx), puis Envoyer l'envoie": "Attach: opens the choice of an image or document (png, jpg, txt, md, pdf, docx), then Send sends it",
        "Rechercher : active le mode, puis appuie sur Envoyer pour chercher ta question sur le web": "Search: turns the mode on, then press Send to search your question on the web",
        "Créer : active le mode, puis appuie sur Envoyer pour créer une image gratuitement grâce au web (sans clé)": "Create: turns the mode on, then press Send to create an image for free through the web (no key)",
        "Écris ta question dans la barre, puis appuie sur Envoyer.": "Write your question in the bar, then press Send.",
        "Écris une description de l'image dans la barre, puis appuie sur Envoyer.": "Write a description of the image in the bar, then press Send.",
        "Écris ta question dans la barre, puis appuie sur « Recherche web ».": "Write your question in the bar, then press “Web search”.",
        "Recherche web impossible : la question reste en local.": "Web search unavailable: the question stays local.",
        "Écris une description de l'image dans la barre, puis appuie sur « Créer une image ».": "Write a description of the image in the bar, then press “Create an image”.",
        "Ta demande contient des données personnelles : l'image n'est pas créée. Reformule sans elles.": "Your request contains personal data: the image is not created. Rewrite without it.",
        "Le réseau est coupé : impossible de créer une image.": "The network is cut off: cannot create an image.",
        "Création de l'image… · Échap pour arrêter": "Creating the image… · Escape to stop",
        "Création de l'image…": "Creating the image…",
        "Création impossible.": "Creation failed.",
        "Image créée": "Image created",
        "Image non créée": "Image not created",
        "Image enregistrée : ": "Image saved: ",
        "Image introuvable.": "Image not found.",
        "Ouvrir l'image": "Open the image",
        "Modèle & Contexte": "Model & Context",
        "Web & Outils": "Web & Tools",
        "Nouvelle discussion  (Ctrl+N)": "New chat  (Ctrl+N)",
        "Exporter": "Export",
        "Aide ?": "Help?",
        "Accueil guidé": "Guided welcome",
        "Capturer l'écran…  (Ctrl+Maj+S)": "Capture the screen…  (Ctrl+Shift+S)",
        "Configurez les modèles d'IA, le contexte et la recherche web.": "Configure the AI models, the context and web search.",
        "Ce qui reste sur cet ordinateur et ce qui peut partir en ligne.": "What stays on this computer and what may go online.",
        "Langue, thème, démarrage et mises à jour.": "Language, theme, startup and updates.",
        "Outils externes, appelés seulement après ton accord.": "External tools, called only after your approval.",
        "Choisis la façon dont Sigma travaille.": "Choose how Sigma works.",
        "Dictée et lecture à voix haute, en local.": "Dictation and reading aloud, locally.",
        "Voix": "Voice",
        "Dicter": "Dictate",
        "Dicter  (Ctrl+Maj+Espace)": "Dictate  (Ctrl+Shift+Space)",
        "Arrêter la dictée": "Stop dictation",
        "Arrêter la dictée  (Ctrl+Maj+Espace)": "Stop dictation  (Ctrl+Shift+Space)",
        "Écoute… parle maintenant": "Listening… speak now",
        "Dictée indisponible": "Dictation unavailable",
        "Lecture indisponible": "Read aloud unavailable",
        "Lire": "Read aloud",
        "Arrêter": "Stop",
        "Lire la réponse à voix haute": "Read the answer aloud",
        "Arrêter la lecture": "Stop reading",
        "La dictée a besoin du module audio de PySide6 (QtMultimedia), absent ici.": "Dictation needs PySide6's audio module (QtMultimedia), which is missing here.",
        "La dictée est indisponible : installe la dépendance avec `pip install -r requirements-voix.txt`.": "Dictation is unavailable: install the dependency with `pip install -r requirements-voix.txt`.",
        "La dictée est indisponible : le modèle vocal est absent. Lance `python installer_voix.py` (une seule fois).": "Dictation is unavailable: the voice model is missing. Run `python installer_voix.py` (once).",
        "Aucun micro n'est branché ou autorisé.": "No microphone is connected or allowed.",
        "Le micro ne gère pas le format 16 kHz mono.": "The microphone does not support 16 kHz mono.",
        "La lecture à voix haute utilise la voix Windows : indisponible ici.": "Reading aloud uses the Windows voice: unavailable here.",
        "La lecture à voix haute est indisponible ici.": "Reading aloud is unavailable here.",
        "Ctrl+Maj+Espace": "Ctrl+Shift+Space",
        "Dicter à la voix (local) : un appui démarre, un autre arrête": "Dictate by voice (local): one press starts, another stops",
        "La voix reste sur cet ordinateur : aucun son n'est enregistré dans un fichier ni envoyé en ligne, même si le mode en ligne est actif.": "Voice stays on this computer: no sound is saved to a file or sent online, even when online mode is on.",
        "Dictée vocale (micro, Ctrl+Maj+Espace)": "Voice dictation (microphone, Ctrl+Shift+Space)",
        "Lecture à voix haute de la réponse (voix neuronale locale)": "Read answers aloud (local neural voice)",
        "Lecture à voix haute de la réponse (voix Windows)": "Read answers aloud (Windows voice)",
        "Dictée : prête.": "Dictation: ready.",
        "Lecture : prête.": "Reading: ready.",
    }
)


# Fenetre Colab
_EN.update(
    {
        "Revenir au client Google par défaut (rien à configurer)": "Back to the default Google client (nothing to set up)",
        "Client de type « Application Web » : ajoute exactement cette adresse dans « URI de redirection autorisés ».": '"Web application" client: add exactly this address to "Authorized redirect URIs".',
        "Gemma 4 26B tourne sur un GPU T4 gratuit de Google : rien à télécharger sur ce PC. Il faut Internet. Google limite la durée et le quota des sessions gratuites.": "Gemma 4 26B runs on a free Google T4 GPU: nothing to download on this PC. Internet is required. Google limits the length and quota of free sessions.",
        "Compte Google": "Google account",
        "Se connecter avec Google": "Sign in with Google",
        "Colle ici le code affiché par Google": "Paste the code shown by Google here",
        "Valider": "Confirm",
        "Garder une copie sur mon Google Drive (11 à 14 Go d'espace) pour redémarrer plus vite": "Keep a copy on my Google Drive (11 to 14 GB) for faster restarts",
        "Démarrer la session": "Start session",
        "Arrêter la session": "Stop session",
        "Réglages avancés": "Advanced settings",
        "Journal": "Log",
        "Oublier le compte": "Forget account",
        "Prêt": "Ready",
        "En cours…": "Working…",
        "Échec": "Failed",
        "Arrêté": "Stopped",
        "Rouvrir la page Google": "Reopen the Google page",
        "Compte connecté.": "Account connected.",
        "Il manque des autorisations : reconnecte-toi et coche toutes les cases.": "Some permissions are missing: sign in again and tick every box.",
        "Autorise Sigma dans ton navigateur (coche toutes les cases), puis colle le code affiché.": "Authorize Sigma in your browser (tick every box), then paste the code shown.",
        "La session est prête : Sigma répond avec Gemma 4 26B.": "The session is ready: Sigma answers with Gemma 4 26B.",
        "Connecte ton compte, puis démarre la session.": "Connect your account, then start the session.",
        "Premier démarrage : environ 5 à 10 minutes.": "First start: about 5 to 10 minutes.",
        "Modèle Colab (gratuit)": "Colab model (free)",
        "recommandé pour le T4 gratuit (15 Go de VRAM)": "recommended for the free T4 (15 GB of VRAM)",
    }
)


# Palette de commandes
_EN.update(
    {
        "Forcer une recherche sur le web": "Force a web search",
        "Cette question reste sur la machine": "This question stays on your machine",
        "Créer une image à partir d'une description": "Create an image from a description",
        "Voir ou changer de mode": "See or change the mode",
        "Choisir ou lister les skills": "Choose or list skills",
        "Proposer une leçon à retenir": "Propose a lesson to remember",
        "Gérer les leçons": "Manage lessons",
        "Outils MCP connectés": "Connected MCP tools",
        "Mode coding : lister les fichiers": "Coding mode: list files",
        "Mode coding : lire un fichier": "Coding mode: read a file",
        "Mode coding : enregistrer le code": "Coding mode: save the code",
        "Commandes": "Commands",
        "/ (champ vide)": "/ (empty field)",
        "Ouvrir la palette de commandes (Tab ou Entrée pour compléter)": "Open the command palette (Tab or Enter to complete)",
    }
)

# Rapport de support
_EN.update(
    {
        "Exporter le rapport de support…": "Export the support report…",
        "Contrôle d'installation et journal. Ni questions, ni réponses, ni clés.": "Installation check and log. No questions, answers or keys.",
        "Rapport enregistré": "Report saved",
        "Écriture impossible": "Could not write the file",
    }
)

# Journal des connexions sortantes
_EN.update(
    {
        "Voir ce qui est sorti de la machine": "See what left this machine",
        "Le journal des connexions n'est pas actif.": "The connection log is not active.",
        "Connexions sortantes": "Outgoing connections",
        "Aucune connexion externe enregistrée.": "No external connection recorded.",
        "Destination": "Destination",
        "Requêtes": "Requests",
        "Envoyé": "Sent",
        "Dernières": "Latest",
        "Journal intact.": "Log intact.",
        "Attention : le journal a été modifié ou abîmé.": "Warning: the log was changed or damaged.",
        "Confidentialité": "Privacy",
    }
)
_EN.update(
    {"Voir les connexions sorties de la machine": "See the connections that left the machine"}
)
