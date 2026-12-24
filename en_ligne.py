"""Qui repond : la machine, le solveur ou un grand modele en ligne ?

Fonctions pures (sans Qt, sans reseau) pour que la decision soit testable.
Les outils exacts (maths, heure, cartes...) passent avant, dans routage.py :
ce module ne tranche que le cas « le modele doit repondre ».
"""

from __future__ import annotations

import re

import filtre_sensible
import reseau

MODES = ("auto", "demander", "jamais")
LIBELLES = {
    "auto": "Automatique",
    "demander": "Demander à chaque fois",
    "jamais": "Jamais (tout en local)",
}

_MOTS_LEGERS = (
    r"bonjour|bonsoir|salut|coucou|hello|hey|hi|yo|merci|merci beaucoup|"
    r"ok|okay|d'accord|oui|non|super|parfait|top|cool|genial|bravo|"
    r"au revoir|a plus|a bientot|a demain|bonne nuit|bonne journee|bonne soiree|"
    r"ca va|ca va bien|comment ca va|comment vas[- ]tu|comment tu vas|"
    r"comment allez[- ]vous|tu vas bien|quoi de neuf|"
    r"qui es[- ]tu|tu es qui|t'es qui|tu t'appelles comment|comment tu t'appelles|"
    r"comment t'appelles[- ]tu|presente[- ]toi|que sais[- ]tu faire|"
    r"tu peux m'aider|peux[- ]tu m'aider|t'es la|tu es la|es[- ]tu la"
)
_VOCATIF = r"(?:\s+(?:sigma|a tous|tout le monde|les gars|toi|et toi|aussi))*"
_SIMPLE = re.compile(rf"(?:{_MOTS_LEGERS}){_VOCATIF}(?:\s+(?:{_MOTS_LEGERS}){_VOCATIF})?")


def _normaliser(texte: str) -> str:
    plat = filtre_sensible._plat(texte)
    return " ".join(re.sub(r"[!?.,;:…\"«»()]+", " ", plat).split())


def est_simple(question: str) -> bool:
    """Salutation, remerciement ou bavardage : inutile de deranger un gros modele."""
    q = _normaliser(question)
    return bool(q) and len(q) <= 60 and _SIMPLE.fullmatch(q) is not None


def decider(
    question: str,
    mode: str = "auto",
    cle: bool = True,
    cle_refusee: bool = False,
    quota=None,
    forcer_local: bool = False,
    externe: bool = False,
    texte_supplementaire: str = "",
    pseudo: bool = False,
    entreprise_interdit: bool = False,
) -> tuple[str, str]:
    """Rend (« local » | « demander » | « en_ligne », raison lisible).

    `externe` : le texte vient du presse-papiers ou d'une selection, que
    l'utilisateur n'a pas relu dans la barre : on demande toujours avant.
    `pseudo` (5.8) : une donnee personnelle ne force plus le local ici ; le texte sera
    pseudonymise puis controle (taux de masquage, reste sensible) avant tout envoi, et le
    repli local se decide a ce moment-la. Sans `pseudo`, l'ancien comportement : local.
    `entreprise_interdit` : le fichier entreprise interdit tout envoi en ligne.
    """
    if forcer_local:
        return "local", "Local · demandé avec /local"
    if reseau.coupe():
        return "local", "Local · mode dégradé · réseau coupé (--sans-reseau)"
    if reseau.circuit_ouvert():
        return "local", "Local · mode dégradé · timeouts API (circuit ouvert)"
    if mode == "jamais":
        return "local", "Local · modèle en ligne désactivé"
    if entreprise_interdit:
        return "local", "Local · envoi en ligne interdit par l'entreprise"
    if not pseudo:
        sensible, pourquoi = filtre_sensible.detecter(
            question + ("\n" + texte_supplementaire if texte_supplementaire else "")
        )
        if sensible:
            return "local", f"Données personnelles ({pourquoi}) · reste en local"
    if est_simple(question):
        return "local", "Local"
    if not cle:
        return "local", "NVIDIA non configuré · mode standard"
    if cle_refusee:
        return "local", "Clé NVIDIA refusée · mode standard"
    if quota is not None and not quota.disponible:
        return "local", f"{quota.raison_blocage or 'Quota atteint'} · mode standard"[:90]
    if mode == "demander" or externe:
        return "demander", (
            "Le texte vient du presse-papiers ou d'une sélection."
            if externe and mode != "demander"
            else "Cette demande demande un grand modèle."
        )
    return "en_ligne", ""
