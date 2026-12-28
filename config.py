"""Reglages fixes de l'assistant."""

VERSION = "0.0.6"


DEPOT_GITHUB = "open-sigmalabs/sigma-lm"  # « proprietaire/depot » surveille pour les mises a jour


URL = "http://127.0.0.1:1234/v1/chat/completions"


MODEL = "gemma-3-1b-it"


SYSTEM = (
    "Tu es un assistant utile. Tu reponds toujours en francais. "
    "Tu ecris des phrases courtes et simples. Tu peux utiliser le Markdown."
)


MEMOIRE = 0  # echanges envoyes au modele (0 = aucun : tout passe par la memoire Obsidian)


MEMOIRE_LOCALE = 8  # echanges gardes en memoire vive (actions rapides, export, envoi en ligne)

# P2-3 : RAG hybride sur la memoire locale (BM25 + embeddings denses locaux, fusion RRF).
MEMOIRE_HYBRIDE = True  # False : classement BM25 seul, sans embeddings denses
MEMOIRE_BM25_K1 = 1.5
MEMOIRE_BM25_B = 0.75
MEMOIRE_RRF_K = 60
MEMOIRE_SEUIL_DENSE = 0.06
MEMOIRE_RAM_MAX_MB = 64  # budget RAM de la matrice dense en cache (SIGMA_MEMOIRE_RAM_MB)
MEMOIRE_LAZY_LOADING = True  # charge la matrice dense au premier besoin, pas au prechargement


# Niveaux de contexte du modele EN LIGNE (le petit modele local garde ses limites).
#  echanges/caracteres : historique filtre joint ; resultats/extrait/pages/passage/liens :
#  recherche web (pages_court : pages lues pour une question de moins de 8 mots) ;
#  notes/notes_car : extraits Obsidian, seulement si l'option « Joindre mes notes » est active.
NIVEAUX = {
    "small": {
        "libelle": "Small",
        "echanges": 3,
        "caracteres": 600,
        "resultats": 3,
        "extrait": 300,
        "pages": 1,
        "pages_court": 0,
        "passage": 600,
        "liens": 3,
        "notes": 0,
        "notes_car": 0,
    },
    "medium": {
        "libelle": "Medium",
        "echanges": 6,
        "caracteres": 3000,
        "resultats": 5,
        "extrait": 450,
        "pages": 3,
        "pages_court": 3,
        "passage": 1200,
        "liens": 4,
        "notes": 3,
        "notes_car": 900,
    },
    "high": {
        "libelle": "High",
        "echanges": 12,
        "caracteres": 6000,
        "resultats": 8,
        "extrait": 600,
        "pages": 5,
        "pages_court": 5,
        "passage": 2200,
        "liens": 5,
        "notes": 5,
        "notes_car": 2000,
    },
}
NIVEAU_DEFAUT = "medium"


SYSTEM_EN_LIGNE = (
    "Tu es un assistant précis, utile et chaleureux. Tu réponds en français, "
    "sauf si la demande est écrite dans une autre langue. Tu peux utiliser le Markdown "
    "(listes, tableaux, blocs de code). Sois complet sans remplissage, et dis-le "
    "clairement quand tu n'es pas sûr."
)


LIMITE_PRESSE_PAPIERS = 6000  # caracteres envoyes au petit modele


SYSTEM_EN = (
    "You are a helpful assistant. You always answer in English. "
    "You write short, simple sentences. You can use Markdown."
)


SYSTEM_EN_LIGNE_EN = (
    "You are a precise, helpful and warm assistant. You answer in English, "
    "unless the request is written in another language. You can use Markdown "
    "(lists, tables, code blocks). Be complete without filler, and say clearly "
    "when you are not sure."
)


# boutons sous la barre : (id, icone, libelle)
ACTIONS = (
    ("importer", "document", "Joindre"),
    ("web", "globe", "Rechercher"),
    ("image", "image", "Créer"),
)


ACTIONS_EN = (
    ("importer", "document", "Attach"),
    ("web", "globe", "Search"),
    ("image", "image", "Create"),
)


def systeme():
    """Consigne systeme du modele local, dans la langue de l'interface."""
    import langue

    return SYSTEM if langue.est_fr() else SYSTEM_EN


def systeme_en_ligne():
    """Consigne systeme des grands modeles, dans la langue de l'interface."""
    import langue

    return SYSTEM_EN_LIGNE if langue.est_fr() else SYSTEM_EN_LIGNE_EN


# Identite publique du modele : nom Sigma et editeur. Le premier motif trouve gagne.
NOMS_MODELES = (
    ("ling-3.0-tiny", "Sigma Nano 3"),
    ("gemma-4-26b", "Sigma Flex 4"),
    ("nemotron-3.5-lightning", "Sigma Lite 3.5"),
    ("nemotron-3.5-super", "Sigma Super 3.5"),
    ("nemotron-3-ultra", "Sigma Ultra 3"),
)
# Modeles des services gratuits sans cle. L'ordre est l'ordre de preference.
NOMS_LIBRES = (
    ("gpt-oss-120b", "Sigma Atlas 120"),
    ("llama-3_3-70b", "Sigma Orion 70"),
    ("llama-3.3-70b", "Sigma Orion 70"),
    ("qwen3.5-397b", "Sigma Titan 397"),
    ("qwen3.8-27b", "Sigma Vega 3.8"),
    ("qwen3.6-35b", "Sigma Vega 35"),
    ("qwen3.6-27b", "Sigma Vega 3.6"),
    ("qwen3-32b", "Sigma Vega 32"),
    ("mistral-small", "Sigma Brise 24"),
    ("gemma-4-26b", "Sigma Flex 4"),
    ("gpt-oss-20b", "Sigma Spark 20"),
    ("qwen3.5-9b", "Sigma Comet 9"),
    ("mistral-nemo", "Sigma Brise 12"),
    ("mistral-7b", "Sigma Brise 7"),
    ("nemotron-3-ultra", "Sigma Ultra 3"),
    ("nemotron-3.5-super", "Sigma Super 3.5"),
    ("nemotron-3.5-lightning", "Sigma Lite 3.5"),
    ("nemotron-3-nano-omni", "Sigma Pico Omni 3"),
    ("nemotron-3-nano", "Sigma Pico 3"),
    ("nemotron3-nano", "Sigma Pico 3"),
    ("deepseek", "Sigma Abyss 4"),
    ("laguna", "Sigma Lagune 2"),
    ("kilo-auto", "Sigma Nova Auto"),
    ("openrouter/free", "Sigma Nova Relais"),
)
NOM_MODELE_DEFAUT = "Sigma"
EDITEUR_MODELE = "open-sigmalabs"

# Choix du modele dans la barre et le menu : noms publics des modeles.
MODELES_SIGMA = (
    ("auto", "Auto", "S'adapte à la question"),
    ("nano_3", "Sigma Nano 3", "Local"),
    ("flex_4", "Sigma Flex 4", "Colab"),
    ("lite_3.5", "Sigma Lite 3.5", "Nvidia"),
    ("super_3.5", "Sigma Super 3.5", "Nvidia"),
    ("ultra_3", "Sigma Ultra 3", "Nvidia"),
)
CATEGORIES_NIM_SIGMA = {"lite_3.5": "rapide", "super_3.5": "generaliste", "ultra_3": "profond"}


def modele_sigma_valide(valeur):
    """Cle de modele Sigma connue, sinon « auto »."""
    texte = str(valeur or "auto").strip()
    return texte if any(cle == texte for cle, _t, _d in MODELES_SIGMA) else "auto"


def libelle_modele_sigma(valeur):
    """Nom affiche sur le bouton du selecteur (Auto, Sigma Nano 3...)."""
    cle = modele_sigma_valide(valeur)
    for code, titre, _detail in MODELES_SIGMA:
        if code == cle:
            return titre
    return "Auto"


def nom_modele(modele=""):
    """Nom public du modele (Sigma Nano 3, Sigma Flex 4...), « Sigma » par defaut."""
    texte = str(modele or "").lower()
    for motif, nom in NOMS_MODELES + NOMS_LIBRES:
        if motif in texte:
            return nom
    return NOM_MODELE_DEFAUT


def identite_modele(modele=""):
    """Phrase d'identite ajoutee a la consigne du modele, dans la langue de l'interface."""
    nom = nom_modele(modele)
    import langue

    # modele d'un autre editeur : le nom Sigma, sans pretendre l'avoir entraine
    if nom in {n for _m, n in NOMS_LIBRES} - {n for _m, n in NOMS_MODELES}:
        if langue.est_fr():
            return f"Tu t'appelles {nom}, un modèle proposé dans Sigma par {EDITEUR_MODELE}."
        return f"Your name is {nom}, a model offered in Sigma by {EDITEUR_MODELE}."
    if langue.est_fr():
        return (
            f"Tu t'appelles {nom}. Tu es un grand modèle de langage entraîné par {EDITEUR_MODELE}."
        )
    return f"Your name is {nom}. You are a large language model trained by {EDITEUR_MODELE}."


def avec_identite(messages, modele=""):
    """Copie des messages avec la consigne d'identite juste avant la question."""
    copie = [dict(m) for m in messages]
    place = len(copie)
    for i in range(len(copie) - 1, -1, -1):
        if copie[i].get("role") == "user":
            place = i
            break
    if place < len(copie) and not isinstance(copie[place].get("content"), str):
        return copie  # image jointe : le message garde ses blocs d'origine
    copie.insert(place, {"role": "system", "content": identite_modele(modele)})
    return copie


def actions():
    """Boutons sous la barre (libelles) dans la langue de l'interface."""
    import langue

    return ACTIONS if langue.est_fr() else ACTIONS_EN
