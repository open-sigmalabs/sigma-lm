"""Packs optionnels de Sigma (hors-ligne, confidentialite renforcee).

La base de Sigma reste legere : Sigma.exe, le filtre PII regex (zero Mo) et SymPy.
Colab T4 (Gemma 4 26B) et NVIDIA NIM fonctionnent sans aucun pack. Chaque pack
n'est telecharge que sur demande explicite de l'utilisateur :

- hors_ligne (~850 Mo) : llama-server.exe (llama.cpp) + gemma-3-1b-it Q4_K_M ;
- confidentialite (~107 Mo) : piily-small ONNX dans modele_pii/ ;
"""

from __future__ import annotations
import journal as journal_systeme

import hashlib
import os
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import filtre_pii
import installer_filtre
import modeles_locaux
import serveur_local
from chemins import DOSSIER_APP

LLAMA_RELEASE = "b13523"
LLAMA_ASSET = f"llama-{LLAMA_RELEASE}-bin-win-cpu-x64.zip"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_RELEASE}/{LLAMA_ASSET}"
LLAMA_SHA256 = "73b79955ad6f384718c9456752e745209f7ddf0fd1600aa29d550a12301aa43e"
LLAMA_TAILLE = 27_719_470
MODELE_SECOURS = "gemma-3-1b-it"

TITRES = {
    "hors_ligne": "Secours local (hors-ligne)",
    "confidentialite": "Pack Confidentialité renforcée",
}


def _dossier(dossier=None) -> Path:
    return Path(dossier) if dossier else DOSSIER_APP


def _partiel(destination: Path) -> Path:
    return destination.with_name(destination.name + ".part")


def _telecharger(
    url: str, destination: Path, sha256: str = "", progres=None, arret=None, timeout: float = 120
) -> Path:
    """Telecharge un fichier (reprise non requise), verifie le SHA-256 s'il est fourni."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partiel = _partiel(destination)
    empreinte = hashlib.sha256()
    recu = 0
    requete = urllib.request.Request(url, headers={"User-Agent": "Sigma-Packs/1.0"})
    try:
        with (
            urllib.request.urlopen(requete, timeout=timeout) as reponse,
            partiel.open("wb") as sortie,
        ):
            total = int(reponse.headers.get("Content-Length") or 0)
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
                    progres(recu, total or recu)
    except BaseException:
        try:
            partiel.unlink()
        except OSError as exc:
            journal_systeme.exception("packs_nettoyage_arret", exc)
        raise
    if sha256 and empreinte.hexdigest().lower() != sha256.lower():
        try:
            partiel.unlink()
        except OSError as exc:
            journal_systeme.exception("packs_nettoyage_sha", exc)
        raise ValueError("Le fichier téléchargé est incorrect (SHA-256). Réessaie.")
    os.replace(partiel, destination)
    return destination


def _extraire_zip(archive: Path, destination: Path) -> None:
    """Extrait une archive en refusant les chemins qui sortent du dossier cible."""
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for membre in z.infolist():
            cible = (destination / membre.filename).resolve()
            if cible != destination and destination not in cible.parents:
                raise ValueError("Archive refusée : chemin dangereux.")
        z.extractall(destination)


# ------------------------------------------------------------------ hors-ligne
def hors_ligne_installe(dossier=None) -> bool:
    base = _dossier(dossier)
    return serveur_local.installe(base / "llama", base / "modeles")


def installer_hors_ligne(
    dossier=None, progres=None, arret=None, journal=print, modele_cle: str = MODELE_SECOURS
) -> bool:
    """Installe llama.cpp et un modele GGUF choisi (defaut : gemma-3-1b-it)."""
    base = _dossier(dossier)
    modele = modeles_locaux.par_cle(modele_cle)
    if modele is None:
        raise ValueError("Modèle local inconnu.")
    llama_dir = base / "llama"
    dossier_modeles = base / "modeles"
    exe = llama_dir / "llama-server.exe"
    destination_modele = dossier_modeles / modele.fichier

    besoin_llama = not exe.is_file()
    besoin_modele = not destination_modele.is_file()
    total = (LLAMA_TAILLE if besoin_llama else 0) + (800_000_000 if besoin_modele else 0)
    if total <= 0:
        total = 1
    recu_base = 0

    if besoin_llama:
        journal("Téléchargement de llama.cpp (llama-server.exe)…")
        llama_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / LLAMA_ASSET

            def progres_llama(recu, total_llama):
                if progres is not None:
                    progres(recu, max(total, total_llama))

            _telecharger(LLAMA_URL, archive, LLAMA_SHA256, progres_llama, arret)
            _extraire_zip(archive, llama_dir)
        if not exe.is_file():
            raise ValueError("llama-server.exe est absent de l'archive téléchargée.")
        recu_base += LLAMA_TAILLE
        journal("llama.cpp installé.")

    if besoin_modele:
        journal(f"Téléchargement du modèle {modele.nom} ({modele.taille})…")
        dossier_modeles.mkdir(parents=True, exist_ok=True)

        def progres_modele(recu, total_modele):
            if progres is not None:
                progres(recu_base + recu, max(total, recu_base + total_modele, 1))

        modele_ok = modeles_locaux.Modele(
            modele.cle,
            modele.nom,
            modele.fichier,
            modele.taille,
            modele.url,
            modele.sha256,
            modele.note,
        )
        modeles_locaux.telecharger(modele_ok, dossier_modeles, progres=progres_modele, arret=arret)
        try:
            modeles_locaux.ecrire_choix(modele.fichier, dossier_modeles)
        except OSError as exc:
            journal_systeme.exception("packs_choix_modele", exc)
        journal(f"Modèle {modele.nom} installé.")
    else:
        try:
            modeles_locaux.ecrire_choix(modele.fichier, dossier_modeles)
        except OSError as exc:
            journal_systeme.exception("packs_choix_modele_secours", exc)
    if progres is not None:
        final = max(total, recu_base)
        progres(final, final)
    return hors_ligne_installe(base)


# ------------------------------------------------------------ confidentialite
def confidentialite_installe(dossier=None) -> bool:
    return filtre_pii.modele_present(_dossier(dossier) / "modele_pii")


def installer_confidentialite(dossier=None, progres=None, arret=None, journal=print) -> bool:
    base = _dossier(dossier)
    journal("Téléchargement du pack Confidentialité renforcée (piily-small ONNX)…")
    ok = installer_filtre.installer(
        base / "modele_pii", journal=journal, progres=progres, arret=arret
    )
    return bool(ok) and confidentialite_installe(base)


# ------------------------------------------------------------------ interface
def est_installe(nom: str, dossier=None) -> bool:
    if nom == "hors_ligne":
        return hors_ligne_installe(dossier)
    if nom == "confidentialite":
        return confidentialite_installe(dossier)
    raise ValueError("Pack inconnu.")


def installer(
    nom: str,
    progres=None,
    arret=None,
    journal=print,
    modele_cle: str = MODELE_SECOURS,
    dossier=None,
) -> bool:
    if nom == "hors_ligne":
        return installer_hors_ligne(
            dossier=dossier, progres=progres, arret=arret, journal=journal, modele_cle=modele_cle
        )
    if nom == "confidentialite":
        return installer_confidentialite(
            dossier=dossier, progres=progres, arret=arret, journal=journal
        )
    raise ValueError("Pack inconnu.")
