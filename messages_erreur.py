"""Messages d'erreur lisibles : une phrase simple, sans trace technique."""

import journal

import re

_CAS = (
    (
        r"refused|refus|WinError 10061|Errno 111|Errno 61",
        "Le modèle local ne répond pas. Redémarre Sigma pour relancer llama.cpp.",
    ),
    (
        r"timed out|timeout|délai dépassé|delai depasse",
        "La réponse a pris trop de temps. Réessaie dans un instant.",
    ),
    (
        r"401|403|API key|API_KEY|UNAUTHENTICATED|PERMISSION_DENIED|Autorisation",
        "La clé API est refusée. Vérifie-la dans Réglages > NVIDIA.",
    ),
    (
        r"429|quota|rate limit|trop de demandes|Limite par minute|\bRPM\b",
        "Trop de demandes pour le moment. Attends un peu puis réessaie.",
    ),
    (
        r"Overloaded|queue max_wait|satur|capacity",
        "Le service en ligne est très demandé. Réessaie dans un instant.",
    ),
    (
        r"\b5\d\d\b|Bad Gateway|Service Unavailable",
        "Le service en ligne est en panne. Réessaie dans un instant.",
    ),
    (
        r"\b404\b|not found|unknown model|invalid model|no such model",
        "Le modèle en ligne n'est pas disponible. Vérifie le modèle dans Réglages.",
    ),
    (
        r"\b400\b|Bad Request|context length|maximum context|n_ctx|MODEL_NOT_LOADED|"
        r"model not loaded|No model loaded|Erreur NVIDIA HTTP",
        "La demande a été refusée par le service. Raccourcis le message ou vérifie "
        "le modèle dans Réglages.",
    ),
    (
        r"RemoteDisconnected|Remote end closed|Connection reset|ConnectionReset|"
        r"Connection aborted|BrokenPipe|WinError 10054|WinError 10053|\b10054\b|\b10053\b|"
        r"IncompleteRead",
        "La connexion a été coupée. Vérifie ta connexion puis réessaie.",
    ),
    (
        r"Name or service|getaddrinfo|11001|Network is unreachable|URLError|Errno -2|Errno -3|"
        r"SSLError|certificate",
        "Pas de connexion réseau. Vérifie ta connexion internet.",
    ),
    (r"archiv|zip|dépôt|GitHub", "La mise à jour a échoué. Réessaie plus tard."),
)


def sans_modele_local() -> str:
    """Message quand aucun modele local n'est installe, avec le lien du modele conseille."""
    import langue
    import modeles_locaux

    conseille = modeles_locaux.MODELES[0]
    return (
        langue.t(
            "Aucun modèle local n'est installé. Installe-en un depuis "
            "Réglages → Modèles, ou télécharge le modèle conseillé :"
        )
        + f" [{conseille.nom}]({conseille.url})"
    )


def lisible(erreur, dossier_modeles=None) -> str:
    """Phrase courte pour l'utilisateur ; la trace (fichiers, lignes) n'y figure pas.

    Cas « le serveur local ne repond pas » : si aucun modele n'est installe, on le dit
    avec le lien du modele conseille.
    """
    import langue

    texte = str(erreur or "").strip()
    for motif, phrase in _CAS:
        if re.search(motif, texte, re.I):
            if "refused" in motif:
                try:
                    import modeles_locaux

                    if modeles_locaux.aucun_installe(dossier_modeles):
                        return sans_modele_local()
                except Exception as exc:
                    journal.exception("messages_erreur_modeles", exc)
            return langue.t(phrase)
    return langue.t("Une erreur est survenue. Réessaie dans un instant.")
