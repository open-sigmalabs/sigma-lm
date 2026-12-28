"""Qui repond ? Application du modele choisi par l'utilisateur, sans interface.

`en_ligne.decider` donne l'avis automatique ; un modele Sigma nomme le remplace, ou
explique pourquoi il n'est pas utilisable. Fonction pure : aucune lecture d'etat.
"""

from __future__ import annotations

from dataclasses import dataclass

from config import CATEGORIES_NIM_SIGMA, MINI4_CLE


@dataclass(frozen=True)
class Decision:
    action: str  # local | demander | en_ligne | refus
    motif: str = ""
    sans_colab: bool = False
    categorie_nim: str | None = None
    message: str = ""  # refus : explication (a traduire)
    statut: str = ""  # refus : texte de la barre


def _refus(message: str, statut: str) -> Decision:
    return Decision("refus", message=message, statut=statut)


def resoudre(
    choix: str,
    *,
    action_auto: str,
    motif_auto: str,
    colab_pret: bool,
    en_ligne_interdit: bool,
    reseau_coupe: bool,
    cle_presente: bool,
    cle_refusee: bool,
) -> Decision:
    if choix == "nano_3":
        return Decision("local", "Sigma Nano 3 · local", sans_colab=True)
    if choix == "flex_4":
        if not colab_pret:
            return _refus(
                "Sigma Flex 4 utilise la session Colab. Ouvre le menu → Modèle Colab "
                "(gratuit)… et démarre la session.",
                "Colab non démarré",
            )
        return Decision("local", "Sigma Flex 4 · Colab")
    if choix == MINI4_CLE:
        if en_ligne_interdit:
            return _refus("L'envoi en ligne est interdit par ton entreprise.", "Envoi interdit")
        if reseau_coupe:
            return _refus("Le réseau est coupé : impossible d'utiliser ce modèle.", "Réseau coupé")
        return Decision("en_ligne", "Sigma Mini 4 · OVHcloud")
    if choix in CATEGORIES_NIM_SIGMA:
        if en_ligne_interdit:
            return _refus("L'envoi en ligne est interdit par ton entreprise.", "Envoi interdit")
        if reseau_coupe:
            return _refus("Le réseau est coupé : impossible d'utiliser ce modèle.", "Réseau coupé")
        if not cle_presente:
            return _refus(
                "Ce modèle demande la clé API NVIDIA : configure-la dans le menu → "
                "Configurer la clé API NVIDIA…",
                "Clé NVIDIA requise",
            )
        if cle_refusee:
            return _refus(
                "La clé API NVIDIA a été refusée. Configure une nouvelle clé dans le menu.",
                "Clé NVIDIA refusée",
            )
        return Decision("en_ligne", categorie_nim=CATEGORIES_NIM_SIGMA[choix])
    return Decision(action_auto, motif_auto)
