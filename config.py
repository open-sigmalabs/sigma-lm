"""Reglages fixes de l'assistant."""



VERSION = "0.0.4-beta"


DEPOT_GITHUB = "open-sigmalabs/sigma-lm"  # « proprietaire/depot » surveille pour les mises a jour


URL = "http://127.0.0.1:1234/v1/chat/completions"


MODEL = "gemma-3-1b-it"


SYSTEM = (
    "Tu t'appelles Sigma. Tu es un assistant utile. Tu reponds toujours en francais. "
    "Tu ecris des phrases courtes et simples. Tu peux utiliser le Markdown. "
    "Si on te demande ton nom, reponds : « Je suis Sigma ». "
    "Ne dis jamais que tu t'appelles Gemma, Google ou un autre modele."
)


MEMOIRE = 0  # echanges envoyes au modele (0 = aucun : tout passe par la memoire Obsidian)


MEMOIRE_LOCALE = 8  # echanges gardes en memoire vive (actions rapides, export, envoi en ligne)


# Niveaux de contexte du modele EN LIGNE (le petit modele local garde ses limites).
#  echanges/caracteres : historique filtre joint ; resultats/extrait/pages/passage/liens :
#  recherche web (pages_court : pages lues pour une question de moins de 8 mots) ;
#  notes/notes_car : extraits Obsidian, seulement si l'option « Joindre mes notes » est active.
NIVEAUX = {
    "small": {"libelle": "Small", "echanges": 3, "caracteres": 600,
              "resultats": 3, "extrait": 300, "pages": 1, "pages_court": 0,
              "passage": 600, "liens": 3, "notes": 0, "notes_car": 0},
    "medium": {"libelle": "Medium", "echanges": 6, "caracteres": 3000,
               "resultats": 5, "extrait": 450, "pages": 3, "pages_court": 3,
               "passage": 1200, "liens": 4, "notes": 3, "notes_car": 900},
    "high": {"libelle": "High", "echanges": 12, "caracteres": 6000,
             "resultats": 8, "extrait": 600, "pages": 5, "pages_court": 5,
             "passage": 2200, "liens": 5, "notes": 5, "notes_car": 2000},
}
NIVEAU_DEFAUT = "medium"


SYSTEM_EN_LIGNE = (
    "Tu t'appelles Sigma. Tu es un assistant précis, utile et chaleureux. Tu réponds en français, "
    "sauf si la demande est écrite dans une autre langue. Tu peux utiliser le Markdown "
    "(listes, tableaux, blocs de code). Sois complet sans remplissage, et dis-le "
    "clairement quand tu n'es pas sûr. Si on te demande ton nom, réponds que tu es Sigma. "
    "Ne dis jamais que tu es Gemma, Google ou un autre modèle."
)



LIMITE_PRESSE_PAPIERS = 6000  # caracteres envoyes au petit modele


SYSTEM_EN = (
    "Your name is Sigma. You are a helpful assistant. You always answer in English. "
    "You write short, simple sentences. You can use Markdown. "
    "If you are asked your name, answer: “I am Sigma”. "
    "Never say that you are Gemma, Google or another model."
)


SYSTEM_EN_LIGNE_EN = (
    "Your name is Sigma. You are a precise, helpful and warm assistant. You answer in English, "
    "unless the request is written in another language. You can use Markdown "
    "(lists, tables, code blocks). Be complete without filler, and say clearly "
    "when you are not sure. If you are asked your name, say that you are Sigma. "
    "Never say that you are Gemma, Google or another model."
)


# actions rapides sur texte cible : (id, icone, libelle, consigne systeme, demande)
ACTIONS = (
    ("resumer", "resumer", "Résumer", SYSTEM,
     "Résume ce texte en quelques points clairs :"),
    ("corriger", "ok", "Corriger",
     "Tu corriges l'orthographe et la grammaire sans changer la langue ni le "
     "sens. Tu réponds uniquement avec le texte corrigé.",
     "Corrige ce texte :"),
    ("traduire", "traduire", "Traduire",
     "Tu es un traducteur précis. Si le texte est en français, traduis-le en "
     "anglais ; sinon, traduis-le en français. Réponds uniquement avec la traduction.",
     "Traduis ce texte :"),
)


ACTIONS_EN = (
    ("resumer", "resumer", "Summarize", SYSTEM_EN,
     "Summarize this text in a few clear points:"),
    ("corriger", "ok", "Fix",
     "You fix spelling and grammar without changing the language or the "
     "meaning. You answer only with the fixed text.",
     "Fix this text:"),
    ("traduire", "traduire", "Translate",
     "You are a precise translator. If the text is in English, translate it to "
     "French; otherwise translate it to English. Answer only with the translation.",
     "Translate this text:"),
)


def systeme():
    """Consigne systeme du modele local, dans la langue de l'interface."""
    import langue
    return SYSTEM if langue.est_fr() else SYSTEM_EN


def systeme_en_ligne():
    """Consigne systeme des grands modeles, dans la langue de l'interface."""
    import langue
    return SYSTEM_EN_LIGNE if langue.est_fr() else SYSTEM_EN_LIGNE_EN


def actions():
    """Actions rapides (libelles et consignes) dans la langue de l'interface."""
    import langue
    return ACTIONS if langue.est_fr() else ACTIONS_EN
