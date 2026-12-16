"""Filtre de confidentialite : seul le modele local PiiLy-small repere les
donnees personnelles avant tout envoi vers un service cloud (NVIDIA). Si une
donnee est detectee, la question reste sur le modele local.

Sans modele PiiLy installe ou actif, aucune donnee n'est detectee.
"""
from __future__ import annotations

import re
import unicodedata

import filtre_pii

_ESPACES = re.compile(r"\s+")


def activer_modele_pii(actif: bool) -> None:
    """Active ou desactive le detecteur local PiiLy-small."""
    filtre_pii.activer(actif)


def _plat(texte: str) -> str:
    """Minuscules, sans accents, apostrophes uniformes, espaces simples."""
    norm = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    sans = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return _ESPACES.sub(" ", sans)


def detecter(texte: str) -> tuple[bool, str]:
    """Retourne (donnee_sensible, raison lisible). La raison sert au statut."""
    if not texte or not texte.strip():
        return False, ""
    spans = filtre_pii.detecter(texte)
    if spans:
        _debut, _fin, classe = spans[0]
        return True, f"donnée personnelle ({filtre_pii.libelle(classe)})"
    return False, ""


def masquer(texte: str) -> str:
    """Remplace les donnees personnelles trouvees par PiiLy-small par [masqué]."""
    spans = filtre_pii.detecter(texte)
    for debut, fin, _classe in sorted(spans, reverse=True):
        texte = texte[:debut] + "[masqué]" + texte[fin:]
    return texte


def epurer(messages: list[dict]) -> list[dict]:
    """Retire de l'historique les echanges qui contiennent une donnee personnelle.

    La consigne systeme et la demande en cours restent : la demande est verifiee
    a part, avant d'etre proposee au cloud. Une question et sa reponse partent
    ensemble ou pas du tout.
    """
    if len(messages) < 2:
        return list(messages)
    propres, tour = [], []

    def vider():
        if not any(detecter(str(m.get("content", "")))[0] for m in tour):
            propres.extend(tour)
        tour.clear()

    for message in messages[:-1]:
        if message.get("role") == "system":
            vider()
            propres.append(message)
            continue
        if message.get("role") == "user":
            vider()
        tour.append(message)
    vider()
    return propres + [messages[-1]]


def raison_courte(texte: str, maximum: int = 40) -> str:
    """Raison seule, tronquee pour la barre de statut."""
    sensible, raison = detecter(texte)
    return raison[:maximum] if sensible else ""
