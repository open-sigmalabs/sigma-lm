"""Installe les modeles vocaux locaux : dictee (faster-whisper « tiny ») dans
modeles/whisper-tiny/ et lecture (Piper fr_FR-siwis-medium) dans modeles/piper/.

    python installer_voix.py

Les telechargements passent par Hugging Face et ne sont faits qu'une seule fois.
Aucun audio de l'utilisateur n'est envoye. Dans Sigma, ce script est lance
automatiquement par le pack Voix au premier clic sur Lire ou le micro.
"""
from __future__ import annotations

import hashlib
import os
import sys
import urllib.request
from pathlib import Path

from chemins import DOSSIER_APP

DESTINATION = DOSSIER_APP / "modeles" / "whisper-tiny"
NOM_MODELE = "tiny"
DESTINATION_PIPER = DOSSIER_APP / "modeles" / "piper"
NOM_VOIX_PIPER = "fr_FR-siwis-medium"
URL_PIPER = ("https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/")
URL_WHISPER = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/"
FICHIERS_WHISPER = {
    "config.json": (2249, "a73a28cdfe1c43ccc7202fa333d1f89c202477271407ae9a7f19afa52039cac8"),
    "model.bin": (75538270, "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1"),
    "tokenizer.json": (2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    "vocabulary.txt": (459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
}
FICHIERS_PIPER = {
    f"{NOM_VOIX_PIPER}.onnx": (63221984, "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef"),
    f"{NOM_VOIX_PIPER}.onnx.json": (6369, "3b3efdbcdcae930c40d8255527170ec5c87bf05e510b67f53d75fd028df40f43"),
}
TAILLE_FICHIERS_VOIX = (
    sum(v[0] for v in FICHIERS_WHISPER.values())
    + sum(v[0] for v in FICHIERS_PIPER.values())
)


def _telecharger(url: str, cible: Path, taille: int, sha256: str, journal,
                 progres=None, arret=None) -> bool:
    if cible.is_file() and cible.stat().st_size == taille:
        if progres is not None:
            progres(taille, taille)
        return True
    cible.parent.mkdir(parents=True, exist_ok=True)
    partiel = cible.with_name(cible.name + ".part")
    empreinte = hashlib.sha256()
    recu = 0
    try:
        if arret is not None and arret.is_set():
            raise InterruptedError("Téléchargement annulé.")
        requete = urllib.request.Request(url, headers={"User-Agent": "Sigma-Voix/1.0"})
        with urllib.request.urlopen(requete, timeout=120) as reponse, \
                partiel.open("wb") as sortie:
            while True:
                if arret is not None and arret.is_set():
                    raise InterruptedError("Téléchargement annulé.")
                bloc = reponse.read(512 * 1024)
                if not bloc:
                    break
                sortie.write(bloc)
                empreinte.update(bloc)
                recu += len(bloc)
                if progres is not None:
                    progres(recu, taille)
        if empreinte.hexdigest().lower() != sha256.lower():
            journal(f"ERREUR : empreinte SHA-256 inattendue pour {cible.name}")
            partiel.unlink(missing_ok=True)
            return False
        os.replace(partiel, cible)
        return True
    except InterruptedError:
        partiel.unlink(missing_ok=True)
        raise
    except Exception as exc:
        partiel.unlink(missing_ok=True)
        journal(f"ERREUR : {exc}")
        return False


def installer(destination: Path | None = None, journal=print, progres=None,
              arret=None) -> bool:
    """Telecharge le modele de dictee dans `destination`. Vrai si tout est installe."""
    dest = Path(destination) if destination else DESTINATION
    ok = True
    for nom, (taille, sha) in FICHIERS_WHISPER.items():
        if not _telecharger(URL_WHISPER + nom, dest / nom, taille, sha, journal,
                            progres=progres, arret=arret):
            ok = False
    if ok:
        journal(f"Modèle vocal dans : {dest}")
    return ok


def installer_piper(destination: Path | None = None, journal=print, progres=None,
                    arret=None) -> bool:
    """Telecharge la voix neuronale Piper (modele + config) dans `destination`."""
    dest = Path(destination) if destination else DESTINATION_PIPER
    ok = True
    for nom, (taille, sha) in FICHIERS_PIPER.items():
        if not _telecharger(URL_PIPER + nom,
                            dest / nom, taille, sha, journal,
                            progres=progres, arret=arret):
            ok = False
    if ok:
        journal(f"Voix neuronale dans : {dest}")
    return ok


if __name__ == "__main__":
    ok_dictee = installer()
    ok_lecture = installer_piper()
    sys.exit(0 if ok_dictee and ok_lecture else 1)
