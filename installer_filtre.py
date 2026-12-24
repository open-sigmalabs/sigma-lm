"""Installe le modele local de filtre PII (piily-small, ONNX int8) dans modele_pii/.

    python installer_filtre.py

Telecharge trois fichiers depuis Hugging Face (revision figee), verifie leur
SHA-256 puis les ecrit dans `modele_pii/`. Aucun autre acces reseau.
"""

from __future__ import annotations
import journal as journal_systeme

import hashlib
import os
import sys
import urllib.request
from pathlib import Path

from chemins import DOSSIER_APP

DOSSIER = DOSSIER_APP
DESTINATION = DOSSIER / "modele_pii"
REVISION = "ebd49972794e00883588ca1b9ebe0387fce5f5da"
BASE = f"https://huggingface.co/Jwuthrich/piily-small/resolve/{REVISION}/"
TAILLE_TOTALE = 107_500_000  # ordre de grandeur : tokenizer + modele ONNX
FICHIERS = {
    "config.json": "78fd7cad9501c324f6278316592934dc57522a6430cbe4c9a7fec9a515c5efb9",
    "tokenizer.json": "609d8f4c067cd3950f88594c5a802616cea245823836ef5848ee4fc40aab5b6f",
    "onnx/model_int8.onnx": "2eb8ef949a339cbc3298180c622f9e2d507f36194b27f11f585b96c0b4a28cf3",
}


def _sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


def installer(destination: Path | None = None, journal=print, progres=None, arret=None) -> bool:
    """Telecharge les fichiers du modele dans `destination`.

    `progres(recu, total)` est appele pendant le transfert. `arret` est un
    threading.Event qui interrompt le transfert. Renvoie True si tout est installe.
    """
    dest = Path(destination) if destination else DESTINATION
    ok = True
    recu_total = 0
    total_estime = 0
    for rel, attendu in FICHIERS.items():
        cible = dest.joinpath(*rel.split("/"))
        if cible.exists() and _sha256(cible) == attendu:
            journal(f"déjà présent : {rel}")
            try:
                taille = cible.stat().st_size
            except OSError:
                taille = 0
            recu_total += taille
            total_estime += taille
            if progres is not None:
                progres(recu_total, max(total_estime, TAILLE_TOTALE))
            continue
        cible.parent.mkdir(parents=True, exist_ok=True)
        journal(f"téléchargement : {rel}")
        partiel = cible.with_name(cible.name + ".part")
        empreinte = hashlib.sha256()
        recu = 0
        try:
            if arret is not None and arret.is_set():
                raise InterruptedError("Téléchargement annulé.")
            req = urllib.request.Request(BASE + rel, headers={"User-Agent": "Sigma-Filtre/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, partiel.open("wb") as sortie:
                longueur = int(r.headers.get("Content-Length") or 0)
                if longueur > 0:
                    total_estime += longueur
                while True:
                    if arret is not None and arret.is_set():
                        raise InterruptedError("Téléchargement annulé.")
                    bloc = r.read(256 * 1024)
                    if not bloc:
                        break
                    sortie.write(bloc)
                    empreinte.update(bloc)
                    recu += len(bloc)
                    if progres is not None:
                        progres(
                            recu_total + recu, max(total_estime, TAILLE_TOTALE, recu_total + recu)
                        )
            if empreinte.hexdigest() != attendu:
                journal(f"ERREUR : empreinte SHA-256 inattendue pour {rel}")
                try:
                    partiel.unlink()
                except OSError as exc:
                    journal_systeme.exception("installer_filtre_nettoyage_empreinte", exc)
                ok = False
                continue
            os.replace(partiel, cible)
            recu_total += recu
        except InterruptedError:
            try:
                partiel.unlink()
            except OSError as exc:
                journal_systeme.exception("installer_filtre_nettoyage_arret", exc)
            raise
        except Exception as exc:
            try:
                partiel.unlink()
            except OSError as erreur:
                journal_systeme.exception("installer_filtre_nettoyage_erreur", erreur)
            journal(f"ERREUR pour {rel} : {exc}")
            ok = False
    journal(f"Modèle dans : {dest}")
    if ok and progres is not None:
        progres(max(recu_total, 1), max(recu_total, 1))
    return ok


if __name__ == "__main__":
    sys.exit(0 if installer() else 1)
