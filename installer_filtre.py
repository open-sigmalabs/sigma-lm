"""Installe le modele local de filtre PII (piily-small, ONNX int8) dans modele_pii/.

    python installer_filtre.py

Telecharge trois fichiers depuis Hugging Face (revision figee), verifie leur
SHA-256 puis les ecrit dans `modele_pii/`. Aucun autre acces reseau.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

from chemins import DOSSIER_APP

DOSSIER = DOSSIER_APP
DESTINATION = DOSSIER / "modele_pii"
REVISION = "ebd49972794e00883588ca1b9ebe0387fce5f5da"
BASE = f"https://huggingface.co/Jwuthrich/piily-small/resolve/{REVISION}/"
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


def installer(destination: Path | None = None, journal=print) -> bool:
    dest = Path(destination) if destination else DESTINATION
    ok = True
    for rel, attendu in FICHIERS.items():
        cible = dest.joinpath(*rel.split("/"))
        if cible.exists() and _sha256(cible) == attendu:
            journal(f"déjà présent : {rel}")
            continue
        cible.parent.mkdir(parents=True, exist_ok=True)
        journal(f"téléchargement : {rel}")
        try:
            req = urllib.request.Request(BASE + rel, headers={"User-Agent": "Sigma-Filtre/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                donnees = r.read()
            if hashlib.sha256(donnees).hexdigest() != attendu:
                journal(f"ERREUR : empreinte SHA-256 inattendue pour {rel}")
                ok = False
                continue
            cible.write_bytes(donnees)
        except Exception as exc:
            journal(f"ERREUR pour {rel} : {exc}")
            ok = False
    journal(f"Modèle dans : {dest}")
    return ok


if __name__ == "__main__":
    sys.exit(0 if installer() else 1)
