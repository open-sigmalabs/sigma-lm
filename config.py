"""Reglages fixes de l'assistant."""



VERSION = "1.1"


DEPOT_GITHUB = "Simonc44/gemma"  # « proprietaire/depot » surveille pour les mises a jour


URL = "http://127.0.0.1:1234/v1/chat/completions"


MODEL = "gemma-3-1b-it"


SYSTEM = (
    "Tu es Gemma, un assistant utile. Tu reponds toujours en francais. "
    "Tu ecris des phrases courtes et simples. Tu peux utiliser le Markdown."
)


MEMOIRE = 0  # echanges envoyes au modele (0 = aucun : tout passe par la memoire Obsidian)


MEMOIRE_LOCALE = 8  # echanges gardes en memoire vive (actions rapides, export, envoi en ligne)


HISTORIQUE_EN_LIGNE = 12  # derniers echanges (filtres) joints a une demande en ligne


SYSTEM_EN_LIGNE = (
    "Tu es Gemma, un assistant précis, utile et chaleureux. Tu réponds en français, "
    "sauf si la demande est écrite dans une autre langue. Tu peux utiliser le Markdown "
    "(listes, tableaux, blocs de code). Sois complet sans remplissage, et dis-le "
    "clairement quand tu n'es pas sûr."
)


LIMITE_PRESSE_PAPIERS = 6000  # caracteres envoyes au petit modele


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
