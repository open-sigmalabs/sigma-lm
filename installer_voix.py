"""Installe les modeles vocaux locaux : dictee (faster-whisper « tiny ») dans
modeles/whisper-tiny/ et lecture (Piper fr_FR-siwis-medium) dans modeles/piper/.

    python installer_voix.py

Les telechargements passent par Hugging Face et ne sont faits qu'une seule fois.
Aucun audio de l'utilisateur n'est envoye.
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

from chemins import DOSSIER_APP

DESTINATION = DOSSIER_APP / "modeles" / "whisper-tiny"
NOM_MODELE = "tiny"
DESTINATION_PIPER = DOSSIER_APP / "modeles" / "piper"
NOM_VOIX_PIPER = "fr_FR-siwis-medium"
URL_PIPER = ("https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/"
             f"{NOM_VOIX_PIPER}.onnx")


def installer(destination: Path | None = None, journal=print) -> bool:
    """Telecharge le modele dans `destination`. Vrai si tout est installe."""
    dest = Path(destination) if destination else DESTINATION
    try:
        from faster_whisper.utils import download_model
    except Exception:
        journal("faster-whisper n'est pas installé : pip install -r requirements-voix.txt")
        return False
    try:
        dest.mkdir(parents=True, exist_ok=True)
        journal(f"Téléchargement du modèle vocal ({NOM_MODELE})…")
        download_model(NOM_MODELE, output_dir=str(dest))
    except Exception as exc:
        journal(f"ERREUR : {exc}")
        return False
    journal(f"Modèle vocal dans : {dest}")
    return True


def installer_piper(destination: Path | None = None, journal=print) -> bool:
    """Telecharge la voix neuronale Piper (modele + config) dans `destination`."""
    dest = Path(destination) if destination else DESTINATION_PIPER
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for suffixe in (".onnx", ".onnx.json"):
            cible = dest / f"{NOM_VOIX_PIPER}{suffixe}"
            if cible.is_file() and cible.stat().st_size > 0:
                continue
            journal(f"Téléchargement de la voix ({NOM_VOIX_PIPER}{suffixe})…")
            with urllib.request.urlopen(URL_PIPER + suffixe, timeout=120) as reponse:
                cible.write_bytes(reponse.read())
    except Exception as exc:
        journal(f"ERREUR : {exc}")
        return False
    journal(f"Voix neuronale dans : {dest}")
    return True


if __name__ == "__main__":
    ok_dictee = installer()
    ok_lecture = installer_piper()
    sys.exit(0 if ok_dictee and ok_lecture else 1)
