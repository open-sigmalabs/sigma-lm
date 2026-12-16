"""Messages d'erreur lisibles : une phrase simple, sans trace technique."""
import re

_CAS = (
    (r"refused|refus|WinError 10061|Connection reset|Errno 111|Errno 61",
     "Le serveur local ne répond pas. Lance LM Studio et démarre le serveur."),
    (r"timed out|timeout|délai dépassé|delai depasse",
     "La réponse a pris trop de temps. Réessaie dans un instant."),
    (r"401|403|API key|API_KEY|UNAUTHENTICATED|PERMISSION_DENIED|Autorisation",
     "La clé API est refusée. Vérifie-la dans Réglages > NVIDIA."),
    (r"429|quota|rate limit|trop de demandes",
     "Trop de demandes pour le moment. Attends un peu puis réessaie."),
    (r"\b5\d\d\b|Bad Gateway|Service Unavailable",
     "Le service en ligne est en panne. Réessaie plus tard."),
    (r"Name or service|getaddrinfo|11001|Network is unreachable|URLError|Errno -2|Errno -3",
     "Pas de connexion réseau. Vérifie ta connexion internet."),
    (r"archiv|zip|dépôt|GitHub", "La mise à jour a échoué. Réessaie plus tard."),
)


def lisible(erreur) -> str:
    """Phrase courte pour l'utilisateur ; la trace (fichiers, lignes) n'y figure pas."""
    texte = str(erreur or "").strip()
    for motif, phrase in _CAS:
        if re.search(motif, texte, re.I):
            return phrase
    return "Une erreur est survenue. Réessaie dans un instant."
