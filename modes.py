"""Modes de Sigma (fonctions pures, sans Qt).

Chaque mode s'ajoute au comportement « standard » : le filtre de donnees
personnelles, la regle local / en ligne, la confirmation d'envoi et le
consentement MCP restent obligatoires dans tous les modes.
"""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path

MODES = ("standard", "agent", "apprentissage", "coding", "entreprise")
DEFAUT = "standard"

LIBELLES = {
    "standard": "Standard",
    "agent": "Agent borné",
    "apprentissage": "Apprentissage",
    "coding": "Coding (un dossier)",
    "entreprise": "Entreprise",
}

DESCRIPTIONS = {
    "standard": "Le comportement habituel de Sigma.",
    "agent": "Enchaîne quelques étapes d'outils locaux autorisés, chacune montrée avant d'être faite.",
    "apprentissage": "Propose de garder des leçons (règles, méthodes) que tu valides une à une.",
    "coding": "Lit et écrit des fichiers dans un seul dossier, avec diff et sauvegarde.",
    "entreprise": "Réglages imposés par un administrateur (fichier entreprise.json).",
}

ETAPES_DEFAUT = 5
ETAPES_MIN, ETAPES_MAX = 1, 10
DELAI_AGENT = 120.0  # secondes, pour toute la boucle

from chemins import DOSSIER_APP

CHEMIN_JOURNAL = DOSSIER_APP / "mode_journal.jsonl"


def valider(valeur) -> str:
    """Valeur de reglage -> mode connu, sinon « standard »."""
    texte = str(valeur or "").strip().lower()
    return texte if texte in MODES else DEFAUT


def etapes_valides(valeur) -> int:
    """Nombre d'etapes de l'agent : entier borne, 5 par defaut."""
    try:
        n = int(valeur)
    except (TypeError, ValueError):
        return ETAPES_DEFAUT
    return max(ETAPES_MIN, min(ETAPES_MAX, n))


def pastille(mode: str) -> str:
    """Texte compact pour la barre de statut."""
    return LIBELLES[valider(mode)].split(" (")[0]


def analyser(texte: str) -> tuple[str, str]:
    """« /mode », « /mode coding » -> ('voir', '') | ('changer', mode) | ('inconnu', saisie)."""
    reste = re.sub(r"(?is)^/mode\b", "", texte).strip().lower()
    if not reste:
        return "voir", ""
    reste = reste.replace("é", "e").replace("è", "e")
    for mode in MODES:
        if reste in (mode, LIBELLES[mode].lower().split(" ")[0].replace("é", "e")):
            return "changer", mode
    return "inconnu", reste[:30]


def texte_liste(courant: str) -> str:
    """Markdown de `/mode`."""
    courant = valider(courant)
    lignes = ["### Modes", ""]
    for mode in MODES:
        marque = " ← actif" if mode == courant else ""
        lignes.append(f"- `{mode}` : {DESCRIPTIONS[mode]}{marque}")
    lignes += ["", "`/mode <nom>` pour changer (une confirmation est demandée)."]
    return "\n".join(lignes)


def journaliser(ancien: str, nouveau: str, chemin: Path | None = None) -> bool:
    """Note un changement de mode : date et noms de modes, jamais de texte de conversation."""
    entree = {
        "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "de": valider(ancien),
        "vers": valider(nouveau),
    }
    try:
        with Path(chemin or CHEMIN_JOURNAL).open("a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False
