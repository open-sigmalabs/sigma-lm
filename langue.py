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
_EN = {
    # Fenetre principale / barre
    "Montrer la barre": "Show the bar",
    "Actions rapides": "Quick actions",
    "Résumer": "Summarize",
    "Corriger": "Fix",
    "Traduire": "Translate",
    "Joindre une image": "Attach an image",
    "Joindre une image…": "Attach an image…",
    "Joindre un document…  (Ctrl+O)": "Attach a document…  (Ctrl+O)",
    "Joindre un document…": "Attach a document…",
    "Joindre un document": "Attach a document",
    "Joindre un document (.txt, .md, .pdf, .docx)": "Attach a document (.txt, .md, .pdf, .docx)",
    "Capturer l'écran…": "Capture the screen…",
    "Skill pour la prochaine question": "Skill for the next question",
    "Aucune skill (modèles : skills.exemple/)": "No skill (templates: skills.exemple/)",
    "Lister les skills": "List skills",
    "Aucune skill": "No skill",
    "Aucune skill active.": "No active skill.",
    "Skill introuvable": "Skill not found",
    "Skill prête": "Skill ready",
    "Skill retirée": "Skill removed",
    "Retirer la skill": "Remove the skill",
    "Skill active : **": "Active skill: **",
    "Capturer une zone de l'écran…  (Ctrl+Maj+S)": "Capture a screen area…  (Ctrl+Shift+S)",
    "Capturer une zone de l'écran": "Capture a screen area",
    "Exporter la conversation…": "Export the conversation…",
    "Exporter la conversation": "Export the conversation",
    "Export terminé": "Export complete",
    "Export impossible : ": "Export failed: ",
    "Rien à exporter : la conversation est vide.": "Nothing to export: the conversation is empty.",
    "Aide et raccourcis clavier…  (?)": "Help and keyboard shortcuts…  (?)",
    "Aide (?)": "Help (?)",
    "Exporter…": "Export…",
    "Accueil guidé…": "Guided setup…",
    "Aide et raccourcis clavier": "Help and keyboard shortcuts",
    "Revoir l'accueil guidé…": "See the guided setup again…",
    "Bienvenue — quelques réglages de départ": "Welcome — a few starting settings",
    "Mode": "Mode",
    "Choisir le mode": "Choose the mode",
    "Actions & Médias": "Actions & Media",
    "Modèle & Contexte": "Model & Context",
    "Web & Outils": "Web & Tools",
    "Standard": "Standard",
    "Coding": "Coding",
    "Apprentissage": "Learning",
    "Entreprise": "Enterprise",
    "  (verrouillé)": "  (locked)",
    "Leçons (Apprentissage)": "Lessons (Learning)",
    "Enregistrer la dernière réponse comme leçon…": "Save the last answer as a lesson…",
    "Lister les leçons": "List lessons",
    "Modèle": "Model",
    "Modèle local": "Local model",
    "Modèle local :": "Local model:",
    "Modèle en ligne": "Online model",
    "Modèle en ligne :": "Online model:",
    "Modèles en ligne": "Online models",
    "Modèle et envoi": "Model and sending",
    "Aucun modèle local trouvé": "No local model found",
    "Contexte en ligne": "Online context",
    "Contexte en ligne :": "Online context:",
    "Small : rapide et économe": "Small: fast and light",
    "Medium : équilibré": "Medium: balanced",
    "High : approfondi": "High: in depth",
    "Joindre mes notes pertinentes (Medium et High)": "Attach my relevant notes (Medium and High)",
    "Réglages…": "Settings…",
    "Réglages": "Settings",
    "Web et outils": "Web and tools",
    "Recherche web": "Web search",
    "Recherche web :": "Web search:",
    "Toujours": "Always",
    "Jamais": "Never",
    "Appeler un outil MCP…  (/mcp)": "Call an MCP tool…  (/mcp)",
    "Appeler un outil MCP…": "Call an MCP tool…",
    "Système": "System",
    "Rechercher une mise à jour…": "Check for updates…",
    "Vérifier les mises à jour au démarrage": "Check for updates at startup",
    "Quota et statut NVIDIA…": "NVIDIA quota and status…",
    "Quota et statut NVIDIA": "NVIDIA quota and status",
    "Quota NVIDIA": "NVIDIA quota",
    "Configurer la clé API NVIDIA…": "Set up the NVIDIA API key…",
    "Quitter": "Quit",
    "Conversation": "Conversation",
    "Décris cette image en détail.": "Describe this image in detail.",
    "Zone capturée : ": "Captured area: ",
    " pixels. Pose ta question, ou appuie sur Entrée pour la faire décrire.": " pixels. Ask your question, or press Enter to have it described.",
    "Image prête": "Image ready",
    "Image prête · appuie sur Entrée": "Image ready · press Enter",
    "Image non envoyée": "Image not sent",
    "Image refusée": "Image refused",
    "Image illisible : ": "Unreadable image: ",
    "Image trop lourde (8 Mo maximum).": "Image too large (8 MB maximum).",
    "Image jointe : **": "Attached image: **",
    "L'image jointe est retirée : une seule pièce jointe à la fois.": "The attached image is removed: one attachment at a time.",
    "Cette demande contient une image : le modèle local ne la voit pas.": "This request contains an image: the local model cannot see it.",
    "Une image demande le modèle vision : configure la clé NVIDIA (menu → Configurer la clé API NVIDIA…).": "An image needs the vision model: set up the NVIDIA key (menu → Set up the NVIDIA API key…).",
    "Ta demande contient des données personnelles (": "Your request contains personal data (",
    ") : l'image n'est pas envoyée. Reformule sans elles et joins-la à nouveau.": "): the image is not sent. Rewrite without it and attach it again.",
    "Document prêt": "Document ready",
    "Document refusé": "Document refused",
    "Document refusé : ": "Document refused: ",
    "Document joint : **": "Attached document: **",
    "Document · ": "Document · ",
    "Retirer le document": "Remove the document",
    "Texte tronqué": "Text truncated",
    " · tronqué": " · truncated",
    "Le reste du document ne sera pas lu.": " The rest of the document will not be read.",
    "**Attention :** ": "**Warning:** ",
    "Pose ta question, ou appuie sur Entrée pour le faire résumer.": "Ask your question, or press Enter to summarize it.",
    "Copier": "Copy",
    "Copié": "Copied",
    "Nouvelle discussion": "New chat",
    "Étapes": "Steps",
    "Réduire": "Collapse",
    "Ouvrir le menu": "Open the menu",
    "Fermer le menu": "Close the menu",
    "Pause": "Pause",
    "Reprendre": "Resume",
    "En pause": "Paused",
    "S'adapte à ta question": "Adapts to your question",
    "Avant chaque envoi en ligne": "Before anything goes online",
    "Aucun modèle en ligne": "No online model",
    "Rechercher sur le web": "Search the web",
    "Menu de Sigma…": "Sigma menu…",
    "Écris ta question dans la barre, puis choisis « Rechercher sur le web » (clic droit).": "Write your question in the bar, then choose “Search the web” (right-click).",
    "Écris une description de l'image dans la barre, puis choisis « Créer une image » (clic droit).": "Write a description of the image in the bar, then choose “Create an image” (right-click).",
    "Écoute… parle maintenant": "Listening… speak now",
    "Demander": "Ask",
    "Envoyer (Entrée)": "Send (Enter)",
    "Envoyer la question": "Send the question",
    "Arrêter (Échap)": "Stop (Escape)",
    "Arrêter, refermer la réponse, puis quitter": "Stop, close the answer, then quit",
    "OK": "OK",
    "Oui": "Yes",
    "Non": "No",
    "Confirmer la fermeture": "Confirm closing",
    "Confirmation requise": "Confirmation required",
    "Mettre à jour": "Update",
    "Plus tard": "Later",
    "Utiliser NVIDIA": "Use NVIDIA",
    "Mode standard": "Standard mode",
    "Utiliser NVIDIA?": "Use NVIDIA?",
    "Erreur : ": "Error: ",
    "Réponse vide.": "Empty answer.",
    "Nouvelle discussion  (Ctrl+N)": "New chat  (Ctrl+N)",
    "Quota atteint": "Quota reached",
    "Annulé.": "Cancelled.",
    "Arrêté": "Stopped",
    "Arrêté.": "Stopped.",
    "Recherche sur le web…": "Searching the web…",
    "Lecture des pages…": "Reading pages…",
    "Lecture des outils…": "Reading tools…",
    "MCP": "MCP",
    "MCP : ": "MCP: ",
    "MCP terminé": "MCP done",
    "MCP échoué": "MCP failed",
    "Mode local": "Local mode",
    "Mode standard choisi": "Standard mode selected",
    "Mode inchangé": "Mode unchanged",
    "Mode inchangé.": "Mode unchanged.",
    "Mode inconnu": "Unknown mode",
    "Mode indisponible": "Mode unavailable",
    "Mode verrouillé": "Locked mode",
    "Mode coding requis": "Coding mode required",
    "Apprentissage inactif": "Learning is off",
    "Calcul…": "Calculating…",
    "Calcul arrêté": "Calculation stopped",
    "Calcul refusé": "Calculation refused",
    "Calcul trop grand : refusé.": "Calculation too large: refused.",
    "Calcul trop long : abandonné.": "Calculation too long: abandoned.",
    "Ce calcul produit un nombre beaucoup trop grand : je ne le lance pas.": "This calculation gives a much too large number: I will not run it.",
    "Calculs corrigés": "Calculations fixed",
    "Aucun résultat de calcul.": "No calculation result.",
    "Aucun texte ciblé": "No selected text",
    "Échec du vérificateur de calculs": "The calculation checker failed",
    "Échec outil calcul de base": "Basic calculation tool failed",
    "Taux de change…": "Exchange rate…",
    "Hors ligne · sans web": "Offline · no web",
    "NVIDIA indisponible · reprise en local": "NVIDIA unavailable · falling back to local",
    "NVIDIA · Échap pour arrêter": "NVIDIA · Escape to stop",
    "Agent · local": "Agent · local",
    "Agent · Échap pour arrêter": "Agent · Escape to stop",
    " · Échap pour arrêter": " · Escape to stop",
    "Mémoire : ": "Memory: ",
    " · vérification": " · checking",
    " · mode standard": " · standard mode",
    " · skill ": " · skill ",
    " · texte tronqué": " · truncated text",
    "Skill : ": "Skill: ",
    "Document prêt · appuie sur Entrée": "Document ready · press Enter",
    " · installé": " · installed",
    " · pseudonymisé": " · pseudonymized",
    "Les fichiers demandent le mode **Coding** (`/mode coding`).": "Files need **Coding** mode (`/mode coding`).",
    "Les leçons demandent le mode **Apprentissage** activé (`/mode apprentissage`, puis Réglages → Mode).": "Lessons need **Learning** mode on (`/mode apprentissage`, then Settings → Mode).",
    "Leçon enregistrée": "Lesson saved",
    "Leçon enregistrée : `": "Lesson saved: `",
    "Leçon conservée.": "Lesson kept.",
    "Leçon introuvable": "Lesson not found",
    "Leçon non enregistrée.": "Lesson not saved.",
    "Leçon refusée": "Lesson refused",
    "Leçon supprimée": "Lesson deleted",
    "Leçon supprimée : `": "Lesson deleted: `",
    "Leçons": "Lessons",
    "Aucune leçon trouvée.": "No lesson found.",
    "Titre proposé :": "Suggested title:",
    "Enregistrer une leçon ?": "Save a lesson?",
    "Enregistrer": "Save",
    "Ne pas enregistrer": "Do not save",
    "Supprimer": "Delete",
    "Supprimer cette leçon ?": "Delete this lesson?",
    "Changer": "Change",
    "Changer de mode ?": "Change mode?",
    "Chaque mode s'ajoute au comportement normal : filtre des données personnelles, règle local/en ligne et confirmations restent obligatoires.": "Each mode adds to normal behavior: the personal data filter, the local/online rule and confirmations stay required.",
    "Passer de « ": "Switch from “",
    " » à « ": "” to “",
    " » inconnu. Tape `/mode` pour la liste.": "” is unknown. Type `/mode` for the list.",
    " déjà actif.": " is already active.",
    "Mode « ": "Mode “",
    "Le mode est imposé par ton entreprise : changement refusé.": "Your company forces the mode: change refused.",
    "Le mode entreprise est indisponible : ": "Enterprise mode is unavailable: ",
    "Verrouillé par l'entreprise : ": "Locked by your company: ",
    "Mode coding : propose le code dans des blocs ```. L'utilisateur l'enregistre lui-même avec /ecrire <chemin> après avoir vu le diff. Tu ne lances aucune commande.": "Coding mode: offer code in ``` blocks. The user saves it with /ecrire <path> after seeing the diff. You run no command.",
    "(l'ancien contenu sera sauvegardé dans .sauvegarde_coding/)\n\n": "(the old content will be saved in .sauvegarde_coding/)\n\n",
    "Fichier prêt": "File ready",
    "Fichier écrit": "File written",
    "Fichier refusé": "File refused",
    "Écriture annulée : rien n'a été modifié.": "Write cancelled: nothing was changed.",
    "Écrire": "Write",
    "Dossier coding": "Coding folder",
    "Dossier de travail du mode coding": "Coding mode working folder",
    "Aucun dossier choisi": "No folder chosen",
    "Choisir un dossier…": "Choose a folder…",
    "Choisir…": "Choose…",
    "Dossier de notes": "Notes folder",
    "Dossier de notes (facultatif). Sigma garde ses notes Markdown dans ce dossier. Laisse vide pour utiliser `Memoire/` dans son dossier.": "Notes folder (optional). Sigma keeps its Markdown notes in this folder. Leave empty to use `Memoire/` in its own folder.",
    "Memoire": "Memoire",
    "Notes": "Notes",
    "Usage : `/ecrire <chemin>` enregistre le dernier bloc de code.": "Usage: `/ecrire <path>` saves the last code block.",
    "Usage : `/lecons liste`, `/lecons supprime <nom>`, `/lecons modifie <nom>`.": "Usage: `/lecons liste`, `/lecons supprime <name>`, `/lecons modifie <name>`.",
    "Aucun bloc de code dans la dernière réponse.": "No code block in the last answer.",
    " Arguments MCP invalides.": " Invalid MCP arguments.",
    "Arguments MCP invalides.": "Invalid MCP arguments.",
    "Arguments invalides : un objet JSON est attendu.": "Invalid arguments: a JSON object is expected.",
    "Arguments invalides : écris un objet JSON, par exemple {}.": "Invalid arguments: write a JSON object, for example {}.",
    "Accord MCP requis": "MCP approval required",
    "Appel MCP annulé.": "MCP call cancelled.",
    "Outil MCP": "MCP tool",
    "Outil inconnu.": "Unknown tool.",
    "Serveur MCP inconnu.": "Unknown MCP server.",
    "Aucun serveur configuré (copie mcp.exemple.json vers mcp.json).": "No server configured (copy mcp.exemple.json to mcp.json).",
    "Aucun serveur configuré (`mcp.json`, modèle `mcp.exemple.json`).": "No server configured (`mcp.json`, template `mcp.exemple.json`).",
    "Aucun serveur dans mcp.json. Copie mcp.exemple.json vers mcp.json.": "No server in mcp.json. Copy mcp.exemple.json to mcp.json.",
    "Aucun serveur configuré pour l'instant.": "No server configured yet.",
    "Choisis un outil dans la liste.": "Choose a tool in the list.",
    "Choisis un serveur MCP local ou distant et un outil. L'appel ne part qu'après ta confirmation.": "Choose a local or remote MCP server and a tool. The call starts only after your confirmation.",
    "Ce serveur ne propose aucun outil autorisé.": "This server offers no allowed tool.",
    "Outil absent de la liste blanche du serveur : refusé.": "Tool not in the server allowlist: refused.",
    "  (modèle : mcp.exemple.json)": "  (template: mcp.exemple.json)",
    "Outils MCP (facultatif). Les serveurs se déclarent dans `mcp.json` (modèle `mcp.exemple.json`), en local (stdio) ou à distance (HTTPS avec liste blanche d'hôtes). Aucun serveur n'est lancé au démarrage ; chaque appel demande ta confirmation.": "MCP tools (optional). Servers are declared in `mcp.json` (template `mcp.exemple.json`), locally (stdio) or remotely (HTTPS with host allowlist). No server starts at launch; each call asks for your confirmation.",
    "Serveurs MCP locaux (stdio) ou distants (HTTPS, liste blanche d'hôtes). Aucun serveur n'est lancé au démarrage.\nChaque appel d'outil demande ta confirmation et est noté dans le journal local.": "Local (stdio) or remote (HTTPS, host allowlist) MCP servers. No server starts at launch.\nEach tool call asks for your confirmation and is logged locally.",
    "Serveur :": "Server:",
    "Outil :": "Tool:",
    "Arguments (objet JSON) :": "Arguments (JSON object):",
    "Recharger": "Reload",
    "Actualiser": "Refresh",
    "Aider et raccourcis clavier": "Help and keyboard shortcuts",
    "Impossible de lire les outils : ": "Could not read tools: ",
    "Appeler un outil MCP ?": "Call an MCP tool?",
    "outils autorisés : ": "allowed tools: ",
    "Appeler l'outil": "Call the tool",
    "Annuler": "Cancel",
    # Reglages
    "Clé API": "API key",
    "Clé API NVIDIA": "NVIDIA API key",
    "Clé API NVIDIA :": "NVIDIA API key:",
    "Clé API NVIDIA (facultatif). Sans clé, Sigma reste en local. La clé est chiffrée sur cet ordinateur et n'est jamais affichée ici.": "NVIDIA API key (optional). Without a key, Sigma stays local. The key is encrypted on this computer and is never shown here.",
    "Clé gratuite sur build.nvidia.com. Elle sert seulement aux modèles en ligne et à la vision.": "Free key on build.nvidia.com. It is used only for online models and vision.",
    "Colle ta clé API NVIDIA (facultatif)": "Paste your NVIDIA API key (optional)",
    "Clé NVIDIA…": "NVIDIA key…",
    "Clé déjà enregistrée — laisse vide pour la garder": "Key already saved — leave empty to keep it",
    "Crée une clé sur build.nvidia.com, puis colle-la ici. Elle est chiffrée sur cet ordinateur et n'apparaît jamais dans les journaux.": "Create a key on build.nvidia.com, then paste it here. It is encrypted on this computer and never appears in logs.",
    "Enregistrer la clé": "Save the key",
    "Laisse le champ vide puis enregistre pour effacer la clé.": "Leave the field empty and save to erase the key.",
    "La clé enregistrée a été refusée. Colle une nouvelle clé.": "The saved key was refused. Paste a new key.",
    "Clé enregistrée.": "Key saved.",
    "Clé effacée.": "Key erased.",
    "Confidentialité": "Privacy",
    "En local, rien ne quitte ta machine. En ligne, le filtre de données personnelles reste actif.": "Local: nothing leaves your machine. Online: the personal data filter stays active.",
    "Filtre de données personnelles : ": "Personal data filter: ",
    "Filtre de données personnelles. La regex repère les e-mails, téléphones, IBAN et adresses. Le modèle local optionnel ajoute les noms et adresses sans format. Tout reste sur ta machine.": "Personal data filter. The regex finds emails, phones, IBANs and addresses. The optional local model adds names and addresses without a format. Everything stays on your machine.",
    "Utiliser le filtre renforcé (regex + modèle local si installé)": "Use the stronger filter (regex + local model if installed)",
    "Utiliser le modèle local en plus de la regex (noms, adresses, numéros)": "Use the local model in addition to the regex (names, addresses, numbers)",
    "Actif (regex + modèle local piily-small)": "Active (regex + local model piily-small)",
    "actif (regex + modèle local piily-small)": "active (regex + local model piily-small)",
    "Regex seule (modèle local absent ou désactivé)": "Regex only (local model missing or off)",
    "regex seule (modèle local absent ou désactivé)": "regex only (local model missing or off)",
    "Le modèle local est installé.": "The local model is installed.",
    "Installer le petit modèle PII": "Install the small PII model",
    "Le modèle local n'est pas installé : la regex reste active. Tu peux l'installer maintenant (petit modèle PII, environ 107 Mo).": "The local model is not installed: the regex stays active. You can install it now (small PII model, about 107 MB).",
    "Téléchargement du petit modèle PII en cours…": "Downloading the small PII model…",
    " Mo reçus)…": " MB received)…",
    "Le modèle local n'est pas installé : la regex reste active. Installe-le plus tard avec `python installer_filtre.py`.": "The local model is not installed: the regex stays active. Install it later with `python installer_filtre.py`.",
    "Utiliser un modèle en ligne après mon accord": "Use an online model after my approval",
    "Utiliser un modèle en ligne automatiquement": "Use an online model automatically",
    "Comment Sigma doit-il répondre ? Tu pourras changer ce choix dans le menu → Modèle en ligne.": "How should Sigma answer? You can change this in the menu → Online model.",
    "Automatique": "Automatic",
    "Rester en local (recommandé)": "Stay local (recommended)",
    "Rester en local": "Stay local",
    "Réponse locale": "Local answer",
    "Diagnostics": "Diagnostics",
    "Tester la clé API et l'accès NVIDIA": "Test the API key and NVIDIA access",
    "Test de la clé API et de l'accès NVIDIA en cours…": "Testing the API key and NVIDIA access…",
    "Voir l'envoi": "View the request",
    "Masquer l'envoi": "Hide the request",
    "Contenu exact enregistré :": "Exact saved content:",
    "Aucune note trouvée.": "No note found.",
    # Accueil guide
    "Accueil": "Setup",
    "Passer": "Skip",
    "Suivant": "Next",
    "Terminer": "Finish",
    "Précédent": "Previous",
    "Choisis un modèle local.": "Choose a local model.",
    "Télécharger ce modèle": "Download this model",
    "Téléchargement de ": "Downloading ",
    "Téléchargement en cours : ": "Download in progress: ",
    "Téléchargement terminé : le modèle est vérifié et prêt.": "Download complete: the model is checked and ready.",
    "Téléchargement impossible.": "Download failed.",
    "Échec du téléchargement : ": "Download failed: ",
    "Modèle local. Choisis le modèle à télécharger : Sigma tourne avec llama.cpp, sur ta machine. Tu pourras changer plus tard en relançant l'installateur.": "Local model. Choose the model to download: Sigma runs with llama.cpp, on your machine. You can change it later by running the installer again.",
    "Go reçus)…": " MB received)…",
    " en cours…": " in progress…",
    " est déjà installé et prêt.": " is already installed and ready.",
    " n'est pas encore téléchargé (": " is not downloaded yet (",
    "). Clique sur Télécharger : le fichier sera vérifié avant d'être utilisé.": "). Click Download: the file is checked before use.",
    "Ouvrir la fenêtre MCP après l'accueil": "Open the MCP window after setup",
    "étapes": "steps",
    "Étape ": "Step ",
    " / ": " / ",
    " — ": " — ",
    "Configuration : ": "Configuration: ",
    "données personnelles": "personal data",
    "Certains contrôles ont échoué. Tu peux réessayer ou continuer en mode local.": "Some checks failed. You can try again or continue in local mode.",
    # Aide / raccourcis
    "Aller à la ligne": "New line",
    "Entrée": "Enter",
    "Maj+Entrée": "Shift+Enter",
    "Mettre le curseur dans le champ de saisie": "Put the cursor in the input field",
    "Rappeler la dernière question": "Recall the last question",
    "Copier la dernière réponse": "Copy the last answer",
    "Touche ? dans le champ vide pour ouvrir cette liste.": "Press ? in the empty field to open this list.",
    "Leçons du mode Apprentissage ; /lecon <texte> en propose une, tu la valides": "Learning mode lessons; /lecon <text> suggests one, you approve it",
    "Lister les skills ; /skill <nom> en choisit une, /skill aucune la retire": "List skills; /skill <name> picks one, /skill aucune removes it",
    "Mode coding : lister, lire (en donnée non fiable), écrire avec diff": "Coding mode: list, read (as untrusted data), write with diff",
    "Régénérer": "Regenerate",
    "Réessayer": "Try again",
    "↑ (champ vide)": "↑ (empty field)",
    "? (champ vide)": "? (empty field)",
    # Quota / statut
    "Accès API NVIDIA": "NVIDIA API access",
    "Accès NVIDIA": "NVIDIA access",
    "Accès OK": "Access OK",
    "Indisponible": "Unavailable",
    "Vérification…": "Checking…",
    "Débit par minute": "Rate per minute",
    "requêtes restantes": "requests left",
    "appels restants aujourd'hui": "calls left today",
    "appels effectués": "calls made",
    "API NVIDIA": "NVIDIA API",
    "Plafond journalier illimité": "Unlimited daily cap",
    "disponible": "available",
    "Dernière vérification : à l'instant": "Last check: just now",
    "Dernière vérification : en cours…": "Last check: in progress…",
    "appels effectués · plafond journalier illimité": "calls made · no daily cap",
    "Trop de demandes pour le moment. Attends un peu puis réessaie.": "Too many requests right now. Wait a bit, then try again.",
    " min · plafond journalier illimité": " min · no daily cap",
    # Mises a jour
    "Mise à jour": "Update",
    "Mise à jour disponible": "Update available",
    "Mise à jour installée": "Update installed",
    "Mise à jour échouée": "Update failed",
    "Mise à jour reportée. Elle reste disponible dans le menu.": "Update postponed. It stays available in the menu.",
    "Mise à jour sans empreinte": "Update without checksum",
    "Mise à jour sans signature": "Update without signature",
    "Reporté": "Postponed",
    "### Mise à jour": "### Update",
    "### Mise à jour\n\nVérification en cours…": "### Update\n\nChecking…",
    "### Mise à jour\n\nImpossible de vérifier : ": "### Update\n\nCould not check: ",
    "### Mise à jour\n\nLa mise à jour ne s'installe pas toute seule pour la version `.exe`. Télécharge la nouvelle version sur le dépôt GitHub.": "### Update\n\nThe `.exe` version does not install updates by itself. Download the new version from the GitHub repository.",
    "### Mise à jour\n\nSigma ": "### Update\n\nSigma ",
    "### Mise à jour\n\nTéléchargement de ": "### Update\n\nDownloading ",
    "### Mise à jour disponible : ": "### Update available: ",
    "### Mise à jour échouée\n\n": "### Update failed\n\n",
    " est à jour (dépôt surveillé : `": " is up to date (watched repository: `",
    "Vérification en cours…": "Checking…",
    "Échec : ": "Failed: ",
    "Échec": "Failed",
    "Prêt": "Ready",
    "En attente": "Waiting",
    "En attente…": "Waiting…",
    # Messages d'erreur
    "Pas de connexion réseau. Vérifie ta connexion internet.": "No network connection. Check your internet connection.",
    "La connexion a été coupée. Vérifie ta connexion puis réessaie.": "The connection was cut. Check your connection, then try again.",
    "La réponse a pris trop de temps. Réessaie dans un instant.": "The answer took too long. Try again in a moment.",
    "Le service en ligne est en panne. Réessaie dans un instant.": "The online service is down. Try again in a moment.",
    "Le service en ligne est très demandé. Réessaie dans un instant.": "The online service is very busy. Try again in a moment.",
    "Le modèle en ligne n'est pas disponible. Vérifie le modèle dans Réglages.": "The online model is not available. Check the model in Settings.",
    "La clé API est refusée. Vérifie-la dans Réglages > NVIDIA.": "The API key is refused. Check it in Settings > NVIDIA.",
    "La demande a été refusée par le service. Raccourcis le message ou vérifie le modèle dans Réglages.": "The service refused the request. Shorten the message or check the model in Settings.",
    "La mise à jour a échoué. Réessaie plus tard.": "The update failed. Try again later.",
    "Le modèle local ne répond pas. Redémarre Sigma pour relancer llama.cpp.": "The local model does not answer. Restart Sigma to start llama.cpp again.",
    "Une erreur est survenue. Réessaie dans un instant.": "An error occurred. Try again in a moment.",
    "Image non envoyée.": "Image not sent.",
    "Messages": "Messages",
    # Dialogue en ligne / cloud
    "Annulé": "Cancelled",
    "Fermeture annulée.": "Close cancelled.",
    "La réponse de Sigma semble faible.": "Sigma's answer looks weak.",
    "L'envoi en ligne est interdit par ton entreprise.": "Your company forbids online sending.",
    "Ton entreprise interdit les envois en ligne : recherche web refusée.": "Your company forbids online sending: web search refused.",
    "Local · envoi en ligne interdit par l'entreprise": "Local · online sending forbidden by your company",
    "Local · repli : ": "Local · fallback: ",
    "Données personnelles (": "Personal data (",
    ") · reste en local": ") · stays local",
    "> Étape ": "> Step ",
    "Envoi interdit": "Sending forbidden",
    "Quota atteint.": "Quota reached.",
    "Vision : clé requise": "Vision: key required",
    "Vision : quota": "Vision: quota",
    "Image · NVIDIA Nemotron VL": "Image · NVIDIA Nemotron VL",
    "Confidentialité : ": "Privacy: ",
    "Texte exact envoyé (les données sensibles sont remplacées ici, sur ta machine) :": "Exact text sent (sensitive data is replaced here, on your machine):",
    "Date du jour : ": "Today's date: ",
    "Aujourd'hui (heure du Pacifique)": "Today (Pacific time)",
    "HTTP 404": "HTTP 404",
    "Aucun résultat.": "No result.",
    "Outil : ": "Tool: ",
    "Serveur : ": "Server: ",
    "Cible : ": "Target: ",
    "Demande à Sigma": "Ask Sigma",
    "Ouvrir cette aide": "Open this help",
    "Capture d'écran": "Screenshot",
    "Rien n'est écrit tant que tu n'as pas cliqué sur Enregistrer.": "Nothing is written until you click Save.",
    "Écrire dans le dossier de coding ?": "Write in the coding folder?",
    "Fichier : ": "File: ",
    "Fichier ": "File ",
    "Ouvrir": "Open",
    "Résume ce document.": "Summarize this document.",
    "Aide": "Help",
    "Fermer": "Close",
    "Demander à chaque fois": "Ask every time",
    "Jamais (tout en local)": "Never (all local)",
    "Agent borné": "Bounded agent",
    "Coding (un dossier)": "Coding (one folder)",
    "Le comportement habituel de Sigma.": "Sigma's usual behavior.",
    "Enchaîne quelques étapes d'outils locaux autorisés, chacune montrée avant d'être faite.": "Chains a few allowed local tool steps, each shown before it runs.",
    "Propose de garder des leçons (règles, méthodes) que tu valides une à une.": "Offers to keep lessons (rules, methods) that you approve one by one.",
    "Lit et écrit des fichiers dans un seul dossier, avec diff et sauvegarde.": "Reads and writes files in one folder, with diff and backup.",
    "Réglages imposés par un administrateur (fichier entreprise.json).": "Settings forced by an administrator (entreprise.json file).",
    "tous les outils (avec accord)": "all tools (with approval)",
    "Langue de l'interface": "Interface language",
    "Redémarre Sigma pour changer la langue.": "Restart Sigma to change the language.",
}


# Fragments qui apparaissent au milieu de textes dynamiques (f-strings).
_FRAGMENTS = {
    "### Mise à jour\n\n": "### Update\n\n",
    "\n\nVérification en cours…": "\n\nChecking…",
    "\n\nÉchec : ": "\n\nFailed: ",
    "Téléchargement en cours : ": "Download in progress: ",
    "Téléchargement de ": "Downloading ",
    "Étape ": "Step ",
    " — ": " — ",
    " / ": " / ",
    " fichier(s) remplacé(s). **Relance Sigma** pour l'utiliser (la barre actuelle tourne encore sur l'ancien code).": " file(s) replaced. **Restart Sigma** to use it (the current bar still runs the old code).",
    " n'est pas encore téléchargé (": " is not downloaded yet (",
    " est déjà installé et prêt.": " is already installed and ready.",
    " serveur(s) configuré(s).": " server(s) configured.",
    " fichier(s) illisible(s) : /skill liste": " unreadable file(s): /skill liste",
    " · Échap pour arrêter": " · Escape to stop",
    " · mode standard": " · standard mode",
    " · skill ": " · skill ",
    " · vérification": " · checking",
    " : réessaie dans un instant.": ": try again in a moment.",
    "Ancien contenu gardé dans `": "Old content kept in `",
    "Ce calcul dépasse ": "This calculation exceeds ",
    " secondes : je l'ai arrêté.": " seconds: I stopped it.",
    "Document joint : **": "Attached document: **",
    " caractères). Pose ta question dessus : son contenu est traité comme une donnée non fiable.": " characters). Ask your question about it: its content is treated as untrusted data.",
    "Document refusé : ": "Document refused: ",
    " pixels. Pose ta question, ou appuie sur Entrée pour la faire décrire.": " pixels. Ask your question, or press Enter to have it described.",
    "Zone capturée : ": "Captured area: ",
    " : sélection → presse-papiers récent → saisie → dernier message": ": selection → recent clipboard → input → last message",
    "Conversation exportée : **": "Conversation exported: **",
    "Export impossible : ": "Export failed: ",
    "Exception : ": "Exception: ",
    "Impossible de lire les outils : ": "Could not read tools: ",
    "Échec du téléchargement : ": "Download failed: ",
    "Téléchargement terminé : le modèle est vérifié et prêt.": "Download complete: the model is checked and ready.",
    "Téléchargement impossible.": "Download failed.",
    "Configuration : ": "Configuration: ",
    "  (modèle : mcp.exemple.json)": "  (template: mcp.exemple.json)",
    "Filtre de données personnelles : ": "Personal data filter: ",
    "\nLe modèle est facultatif : lance `python installer_filtre.py` pour l'installer dans `modele_pii/`.": "\nThe model is optional: run `python installer_filtre.py` to install it in `modele_pii/`.",
    "Go reçus)…": "GB received)…",
    " en cours…": " in progress…",
    " — Modèle": " — Model",
    " — Clé API": " — API key",
    " — Confidentialité": " — Privacy",
    " — Notes": " — Notes",
    " — MCP": " — MCP",
    " — Mode": " — Mode",
    " — Réglages": " — Settings",
    " — Accueil": " — Setup",
    " — Clé API NVIDIA": " — NVIDIA API key",
    " — Leçon": " — Lesson",
    " — Quota et statut NVIDIA": " — NVIDIA quota and status",
    " — Raccourcis clavier": " — Keyboard shortcuts",
    " — Outil MCP": " — MCP tool",
    "**Service indisponible.**": "**Service unavailable.**",
    " est à jour (dépôt surveillé : `": " is up to date (watched repository: `",
    "Quota : **": "Quota: **",
    "**Premier envoi en mode automatique.** Désormais, ce qui n'est ni simple, ni personnel, ni un calcul exact part vers les grands modèles sans te redemander. Tu peux changer cela dans le menu → Modèle en ligne.": "**First send in Automatic mode.** From now on, anything that is not simple, personal, or an exact calculation goes to the large models without asking again. You can change this in the menu → Online model.",
    "Skill active : **": "Active skill: **",
    "**. Elle s'applique à ta prochaine question ; elle ne change ni le filtre de données personnelles, ni les accords demandés.": "**. It applies to your next question; it changes neither the personal data filter nor the required approvals.",
    " ne change ni le filtre de données personnelles, ni les accords demandés.": " changes neither the personal data filter nor the required approvals.",
    "Données personnelles (": "Personal data (",
    ") · reste en local": ") · stays local",
    " · installé": " · installed",
    " · pseudonymisé": " · pseudonymized",
    " · texte tronqué": " · truncated text",
    "Leçon enregistrée : `": "Lesson saved: `",
    "Leçon supprimée : `": "Lesson deleted: `",
    " » inconnu. Tape `/mode` pour la liste.": "” is not recognized. Type `/mode` for the list.",
    " déjà actif.": " is already active.",
    "Mode « ": "Mode “",
    "Passer de « ": "Switch from “",
    " » à « ": "” to “",
    "» à «": "” to “",
    "déjà actif.": "already active.",
    " → ": " → ",
    " : ": ": ",
    "Téléchargement de  en cours…": "Downloading in progress…",
    "Accès API NVIDIA": "NVIDIA API access",
    "Erreur : ": "Error: ",
    "Mise à jour vers ": "Update to ",
    "Mettre à jour vers ": "Update to ",
    "Serveur distant : **": "Remote server: **",
    "hôte inconnu": "unknown host",
    "Requêtes": "Requests",
    " outil(s) disponible(s).": " tool(s) available.",
    "tous les outils (avec accord)": "all tools (with approval)",
}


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
