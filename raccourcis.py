"""Raccourcis clavier de la barre (une seule liste : aide et tests s'y referent)."""

RACCOURCIS = (
    ("Entrée", "Envoyer la question"),
    ("Maj+Entrée", "Aller à la ligne"),
    ("Échap", "Arrêter, refermer la réponse, puis quitter"),
    ("Ctrl+L", "Mettre le curseur dans le champ de saisie"),
    ("Ctrl+Maj+Espace", "Dicter à la voix (cloud) : un appui démarre, un autre arrête"),
    ("Ctrl+Maj+C", "Copier la dernière réponse"),
    ("Ctrl+.", "Arrêter la réponse en cours"),
    ("Ctrl+Maj+R", "Réessayer : poser la question à nouveau"),
    ("↑ (champ vide)", "Rappeler la dernière question"),
    ("? (champ vide)", "Ouvrir cette aide"),
    ("Ctrl+N", "Nouvelle discussion"),
    ("Ctrl+O", "Importer une image ou un document (png, jpg, txt, md, pdf, docx)"),
    ("/ (champ vide)", "Ouvrir la palette de commandes (Tab ou Entrée pour compléter)"),
    ("/reseau", "Voir les connexions sorties de la machine"),
    ("/mode", "Voir ou changer de mode (/mode coding) ; une confirmation est demandée"),
    (
        "/lecons liste",
        "Leçons du mode Apprentissage ; /lecon <texte> en propose une, tu la valides",
    ),
    (
        "/fichiers, /lire, /ecrire",
        "Mode coding : lister, lire (en donnée non fiable), écrire avec diff",
    ),
    ("/skill liste", "Lister les skills ; /skill <nom> en choisit une, /skill aucune la retire"),
    ("Ctrl+Maj+S", "Capturer une zone de l'écran"),
    ("Ctrl+Alt+G", "Montrer ou cacher la barre (Windows, partout)"),
)
