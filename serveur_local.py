"""Modele local llama.cpp : lance llama-server.exe s'il n'y a pas de serveur sur 127.0.0.1:1234.

`installer.ps1` installe `llama/llama-server.exe` et le modele GGUF choisi dans
`modeles/` (son nom est note dans `modeles/choisi.txt`). Sigma demarre le serveur au
lancement et ne l'arrete pas a la fermeture : il reste pret pour le prochain
lancement, et Sigma ne le relance pas s'il repond deja. Si un autre serveur local
repond deja (par exemple LM Studio), Sigma ne lance rien.
"""

from __future__ import annotations
import journal

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from chemins import DOSSIER_APP

DOSSIER = DOSSIER_APP
DOSSIER_LLAMA = DOSSIER / "llama"
DOSSIER_MODELES = DOSSIER / "modeles"
FICHIER_CHOIX = "choisi.txt"
FICHIER_PID = "serveur.pid"
NOM_EXE = "llama-server.exe"
NOM_MODELE = "gemma-3-1b-it"
HOTE = "127.0.0.1"
PORT = 1234
URL_MODELES = f"http://{HOTE}:{PORT}/v1/models"
CONTEXTE = 4096
DELAI_DEMARRAGE = 90.0  # secondes : chargement du modele sur un disque lent

_processus: subprocess.Popen | None = None
_verrou = threading.Lock()


def chemin_exe(dossier_llama=None) -> Path:
    return Path(dossier_llama or DOSSIER_LLAMA) / NOM_EXE


def chemin_pid(dossier_llama=None) -> Path:
    return Path(dossier_llama or DOSSIER_LLAMA) / FICHIER_PID


def _ecrire_pid(pid: int) -> None:
    try:
        chemin_pid().write_text(str(int(pid)), encoding="ascii")
    except OSError as exc:
        journal.exception("serveur_local_pid", exc)


def _lire_pid() -> int:
    try:
        return int(chemin_pid().read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return 0


def _effacer_pid() -> None:
    try:
        chemin_pid().unlink()
    except OSError as exc:
        journal.exception("serveur_local_pid_suppression", exc)


def modele_gguf(dossier_modeles=None) -> Path | None:
    """Modele GGUF : SIGMA_MODELE_GGUF, sinon le choix de l'installateur, sinon gemma."""
    force = os.environ.get("SIGMA_MODELE_GGUF", "").strip()
    if force and Path(force).is_file():
        return Path(force)
    dossier = Path(dossier_modeles or DOSSIER_MODELES)
    if not dossier.is_dir():
        return None
    choix = dossier / FICHIER_CHOIX
    if choix.is_file():
        try:
            nom = choix.read_text(encoding="utf-8").strip()
        except OSError:
            nom = ""
        if nom and (dossier / nom).is_file():
            return dossier / nom
    fichiers = sorted(dossier.glob("*.gguf"))
    for fichier in fichiers:
        if "gemma" in fichier.name.lower():
            return fichier
    return fichiers[0] if fichiers else None


def installe(dossier_llama=None, dossier_modeles=None) -> bool:
    """Vrai si llama-server.exe et un modele GGUF sont presents."""
    return chemin_exe(dossier_llama).is_file() and modele_gguf(dossier_modeles) is not None


def pret(delai: float = 1.5) -> bool:
    """Vrai si un serveur local repond deja (llama-server ou autre)."""
    try:
        with urllib.request.urlopen(URL_MODELES, timeout=delai) as reponse:
            return bool(json.load(reponse).get("data"))
    except Exception:
        return False


def modele_servi(delai: float = 2.0) -> str:
    """Identifiant du modele renvoye par le serveur local, ou chaine vide."""
    try:
        with urllib.request.urlopen(URL_MODELES, timeout=delai) as reponse:
            donnees = json.load(reponse).get("data") or []
        return str(donnees[0].get("id", "")) if donnees else ""
    except Exception:
        return ""


def supporte_expert_streaming(exe=None) -> bool:
    """Vrai si llama-server.exe connait --expert-streaming (version Swap-MoE)."""
    chemin = Path(exe) if exe is not None else chemin_exe()
    if not chemin.is_file():
        return False
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        resultat = subprocess.run(
            [str(chemin), "--help"],
            cwd=str(chemin.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=10,
            **options,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return b"--expert-streaming" in (resultat.stdout or b"")


def arguments_demarrage(exe, modele) -> list[str]:
    """Arguments de llama-server : modele local et Swap-MoE si l'exe le permet."""
    arguments = [
        str(exe),
        "-m",
        str(modele),
        "--host",
        HOTE,
        "--port",
        str(PORT),
        "-c",
        str(CONTEXTE),
        "-ngl",
        "99",
        "--reasoning-budget",
        "0",
        "--alias",
        modele.stem,
    ]
    if supporte_expert_streaming(exe):
        arguments += ["--expert-streaming", "--expert-prefetch"]
    return arguments


def demarrer(delai: float = DELAI_DEMARRAGE) -> bool:
    """Demarre llama-server.exe si besoin ; True si le serveur repond a la fin."""
    global _processus
    if pret():
        return True
    modele = modele_gguf()
    exe = chemin_exe()
    if not exe.is_file() or modele is None:
        return False
    with _verrou:
        if _processus is None or _processus.poll() is not None:
            arguments = arguments_demarrage(exe, modele)
            options = {}
            if sys.platform == "win32":
                options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                _processus = subprocess.Popen(
                    arguments,
                    cwd=str(exe.parent),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **options,
                )
            except OSError:
                return False
            _ecrire_pid(_processus.pid)
    limite = time.monotonic() + delai
    while time.monotonic() < limite:
        if pret(delai=1.0):
            return True
        if _processus is not None and _processus.poll() is not None:
            return False
        time.sleep(0.4)
    return False


def demarrer_en_fond() -> threading.Thread:
    """Lance le demarrage dans un fil : l'interface s'ouvre sans attendre."""
    fil = threading.Thread(target=demarrer, name="sigma-llama", daemon=True)
    fil.start()
    return fil


def arreter_persistant() -> bool:
    """Arrete le llama-server lance par Sigma (fichier PID), meme d'une session precedente."""
    global _processus
    with _verrou:
        processus, _processus = _processus, None
    if processus is not None and processus.poll() is None:
        try:
            processus.terminate()
            processus.wait(timeout=5)
        except Exception:
            try:
                processus.kill()
            except Exception as exc:
                journal.exception("serveur_local_arret", exc)
        _effacer_pid()
        return True
    pid = _lire_pid()
    if not pid:
        return False
    try:
        import psutil

        proc = psutil.Process(pid)
        if proc.name().lower() != NOM_EXE.lower():
            _effacer_pid()
            return False
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except psutil.TimeoutExpired:
            proc.kill()
        _effacer_pid()
        return True
    except Exception:
        _effacer_pid()
        return False


def arreter() -> None:
    """Arrete llama-server si ce module l'a lance ; sans effet sinon. Non appele par Sigma."""
    arreter_persistant()


def appliquer_choix() -> bool:
    """Relance le serveur lance par Sigma si le modele de modeles/choisi.txt a change."""
    modele = modele_gguf()
    if modele is None or not chemin_exe().is_file():
        return False
    servi = modele_servi()
    if servi == modele.stem:
        return True
    if servi and not arreter_persistant():
        return False  # un autre serveur repond (LM Studio...) : Sigma n'y touche pas
    return demarrer()
