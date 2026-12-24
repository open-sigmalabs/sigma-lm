"""Catalogue des modeles locaux GGUF et telechargement verifie (accueil guide).

Le choix est note dans `modeles/choisi.txt` : `serveur_local.py` lit ce fichier
au lancement de llama-server.
"""

from __future__ import annotations
import journal

import hashlib
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from chemins import DOSSIER_APP

DOSSIER = DOSSIER_APP
DOSSIER_MODELES = DOSSIER / "modeles"
FICHIER_CHOIX = "choisi.txt"


@dataclass(frozen=True)
class Modele:
    cle: str
    nom: str
    fichier: str
    taille: str
    url: str
    sha256: str
    note: str = ""


MODELES = (
    Modele(
        cle="gemma-3-1b-it",
        nom="gemma-3-1b-it Q4_K_M",
        fichier="gemma-3-1b-it-Q4_K_M.gguf",
        taille="environ 800 Mo",
        url="https://huggingface.co/unsloth/gemma-3-1b-it-GGUF/resolve/main/gemma-3-1b-it-Q4_K_M.gguf",
        sha256="8270790f3ab69fdfe860b7b64008d9a19986d8df7e407bb018184caa08798ebd",
        note="recommandé",
    ),
    Modele(
        cle="qwen3-1.7b",
        nom="Qwen3-1.7B Q4_K_M",
        fichier="Qwen3-1.7B-Q4_K_M.gguf",
        taille="environ 1,1 Go",
        url="https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf",
        sha256="b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897",
    ),
    Modele(
        cle="gemma-3-4b-it",
        nom="gemma-3-4b-it Q4_K_M",
        fichier="gemma-3-4b-it-Q4_K_M.gguf",
        taille="environ 2,5 Go",
        url="https://huggingface.co/unsloth/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf",
        sha256="04a43a22e8d2003deda5acc262f68ec1005fa76c735a9962a8c77042a74a7d19",
    ),
    Modele(
        cle="qwen3-4b",
        nom="Qwen3-4B Q4_K_M",
        fichier="Qwen3-4B-Q4_K_M.gguf",
        taille="environ 2,5 Go",
        url="https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf",
        sha256="f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a",
    ),
    Modele(
        cle="ling-3.0-tiny",
        nom="Ling-3.0-tiny Q4_K_M",
        fichier="Ling-3.0-tiny-Q4_K_M.gguf",
        taille="environ 4,8 Go",
        url="https://huggingface.co/inclusionAI/Ling-3.0-tiny-GGUF/resolve/main/Ling-3.0-tiny-Q4_K_M.gguf",
        sha256="246d67d45f5b0c7447ca0ce0bdb8b46b8a47b593c5068635dc16422c051d7be9",
        note="experts, Swap-MoE",
    ),
)


def par_cle(cle: str) -> Modele | None:
    """Modele du catalogue par cle courte ou nom de fichier."""
    for modele in MODELES:
        if modele.cle == cle or modele.fichier == cle:
            return modele
    return None


def _dossier(dossier_modeles=None) -> Path:
    return Path(dossier_modeles) if dossier_modeles else DOSSIER_MODELES


def est_present(modele: Modele, dossier_modeles=None) -> bool:
    return (_dossier(dossier_modeles) / modele.fichier).is_file()


def aucun_installe(dossier_modeles=None) -> bool:
    """Vrai si le dossier des modeles ne contient aucun fichier GGUF (rien a lancer)."""
    try:
        return not any(p.suffix.lower() == ".gguf" for p in _dossier(dossier_modeles).iterdir())
    except OSError:
        return True


def lire_choix(dossier_modeles=None) -> str:
    """Nom du fichier GGUF choisi, ou chaine vide."""
    chemin = _dossier(dossier_modeles) / FICHIER_CHOIX
    try:
        return chemin.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def ecrire_choix(fichier: str, dossier_modeles=None) -> None:
    cible = _dossier(dossier_modeles)
    cible.mkdir(parents=True, exist_ok=True)
    (cible / FICHIER_CHOIX).write_text(fichier + "\n", encoding="ascii")


def telecharger(modele: Modele, dossier_modeles=None, progres=None, arret=None) -> Path:
    """Telecharge un modele dans modeles/, verifie le SHA-256, note le choix.

    `progres(recu, total)` est appele pendant le transfert. `arret` est un
    threading.Event qui interrompt le transfert. Leve OSError ou ValueError
    si le telechargement echoue. Un fichier deja present n'est pas retéléchargé.
    """
    cible = _dossier(dossier_modeles)
    cible.mkdir(parents=True, exist_ok=True)
    destination = cible / modele.fichier
    if destination.is_file():
        ecrire_choix(modele.fichier, cible)
        return destination
    partiel = cible / (modele.fichier + ".part")
    requete = urllib.request.Request(modele.url, headers={"User-Agent": "Sigma-Modeles/1.0"})
    empreinte = hashlib.sha256()
    recu = 0
    try:
        with urllib.request.urlopen(requete, timeout=60) as reponse, partiel.open("wb") as sortie:
            total = int(reponse.headers.get("Content-Length") or 0)
            while True:
                if arret is not None and arret.is_set():
                    raise InterruptedError("Téléchargement annulé.")
                bloc = reponse.read(1024 * 1024)
                if not bloc:
                    break
                sortie.write(bloc)
                empreinte.update(bloc)
                recu += len(bloc)
                if progres is not None:
                    progres(recu, total)
    except BaseException:
        try:
            partiel.unlink()
        except OSError as exc:
            journal.exception("modeles_locaux_nettoyage_arret", exc)
        raise
    if empreinte.hexdigest() != modele.sha256.lower():
        try:
            partiel.unlink()
        except OSError as exc:
            journal.exception("modeles_locaux_nettoyage_sha", exc)
        raise ValueError("Le fichier téléchargé est incorrect (SHA-256). Réessaie.")
    os.replace(partiel, destination)
    ecrire_choix(modele.fichier, cible)
    return destination
