"""Routage de OVHcloud via Tor (SOCKS5 local), avec un circuit fixe.

Reglage « tor_ovh » (desactive par defaut). Quand il est actif, Sigma lance
tor.exe (Tor Expert Bundle place dans le dossier tor/ a cote de Sigma) et
envoie les requetes du modele gratuit OVHcloud a travers son proxy SOCKS5
local. Le circuit n'est pas change automatiquement : l'adresse de sortie reste
la meme, donc le quota OVHcloud (2 requetes par minute par IP et par modele)
s'applique normalement a cette adresse.
"""

from __future__ import annotations

import atexit
import contextlib
import http.client
import os
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
from pathlib import Path

import journal

ATTENTE_MAX = 60.0  # secondes accordees a Tor pour demarrer

_verrou = threading.Lock()
_etat = "arrete"  # arrete, demarrage, pret, erreur, absent
_message = ""
_port: int | None = None
_processus: subprocess.Popen | None = None
_pidfile: Path | None = None


class ErreurTor(RuntimeError):
    """Tor est absent, arrete ou n'a pas repondu."""


def dossier_tor() -> Path:
    from chemins import DOSSIER_APP

    return Path(DOSSIER_APP) / "tor"


def executable(dossier: Path | str | None = None) -> Path:
    base = Path(dossier) if dossier is not None else dossier_tor()
    return base / "tor.exe"


def present(dossier: Path | str | None = None) -> bool:
    return executable(dossier).is_file()


def etat() -> tuple[str, str]:
    with _verrou:
        return _etat, _message


def texte_etat() -> str:
    code, message = etat()
    if code == "pret":
        return (
            "Tor est prêt : les demandes OVHcloud passent par Tor "
            "(circuit fixe, quota inchangé)."
        )
    if code == "demarrage":
        return "Tor démarre… (quelques secondes)"
    if code == "absent":
        return (
            "tor.exe est absent : copie le Tor Expert Bundle dans le dossier tor/ "
            "à côté de Sigma."
        )
    if code == "erreur":
        return f"Tor n'a pas démarré : {message}"
    return "Tor est arrêté."


def _image_processus(pid: int) -> str:
    """Chemin de l'executable d'un processus Windows ("" si inconnu)."""
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        noyau = ctypes.windll.kernel32
        handle = noyau.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            taille = wintypes.DWORD(1024)
            tampon = ctypes.create_unicode_buffer(1024)
            if noyau.QueryFullProcessImageNameW(handle, 0, tampon, ctypes.byref(taille)):
                return str(tampon.value)
        finally:
            noyau.CloseHandle(handle)
    except Exception as exc:
        journal.exception("tor_image_processus", exc)
    return ""


def _tuer_ancien(pidfile: Path, exe: Path) -> None:
    """Arrete un tor.exe laisse par un Sigma ferme brutalement (meme dossier)."""
    try:
        pid = int(pidfile.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pid = 0
    if pid > 0:
        image = _image_processus(pid)
        if image and os.path.normcase(os.path.abspath(image)) == os.path.normcase(
            os.path.abspath(str(exe))
        ):
            try:
                os.kill(pid, 15)  # TerminateProcess sous Windows
                time.sleep(0.5)
            except OSError as exc:
                journal.exception("tor_arret_ancien", exc)
    with contextlib.suppress(OSError):
        pidfile.unlink()


def _port_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _arreter_processus(processus: subprocess.Popen | None) -> None:
    if processus is None or processus.poll() is not None:
        return
    try:
        processus.terminate()
        processus.wait(timeout=5)
    except Exception as exc:
        journal.exception("tor_terminer", exc)
        try:
            processus.kill()
        except OSError as exc2:
            journal.exception("tor_tuer", exc2)


def demarrer(dossier: Path | str | None = None) -> bool:
    """Demarre Tor en arriere-plan ; rend False si tor.exe est absent."""
    global _etat, _message, _port
    with _verrou:
        if _etat in ("demarrage", "pret") and (_processus is None or _processus.poll() is None):
            return True
        if not present(dossier):
            _etat, _message, _port = "absent", "", None
            return False
        _etat, _message, _port = "demarrage", "", None
        base = Path(dossier) if dossier is not None else dossier_tor()
        threading.Thread(
            target=_lancer, args=(base,), daemon=True, name="sigma-tor"
        ).start()
    return True


def _lancer(dossier: Path) -> None:
    global _etat, _message, _port, _processus, _pidfile
    exe = executable(dossier)
    donnees = dossier / "etat"
    pidfile = donnees / "sigma.pid"
    try:
        donnees.mkdir(parents=True, exist_ok=True)
        _tuer_ancien(pidfile, exe)
        port = _port_libre()
        args = [
            str(exe),
            "--SocksPort",
            f"127.0.0.1:{port}",
            "--DataDirectory",
            str(donnees),
            "--RunAsDaemon",
            "0",
            "--AvoidDiskWrites",
            "1",
        ]
        drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        processus = subprocess.Popen(
            args,
            cwd=str(dossier),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=drapeaux,
        )
    except OSError as exc:
        journal.exception("tor_lancement", exc)
        with _verrou:
            _etat, _message = "erreur", str(exc)[:160]
        return
    with _verrou:
        _processus = processus
        _pidfile = pidfile
    try:
        pidfile.write_text(str(processus.pid), encoding="utf-8")
    except OSError as exc:
        journal.exception("tor_pid", exc)
    lignes: list[str] = []
    pret_evenement = threading.Event()

    def lire():
        try:
            for brute in processus.stdout:
                ligne = brute.strip()
                if not ligne:
                    continue
                lignes.append(ligne)
                if len(lignes) > 60:
                    del lignes[0]
                if "Bootstrapped 100%" in ligne:
                    pret_evenement.set()
        except Exception as exc:
            journal.exception("tor_lecture", exc)

    threading.Thread(target=lire, daemon=True, name="sigma-tor-log").start()
    limite = time.monotonic() + ATTENTE_MAX
    while time.monotonic() < limite and processus.poll() is None:
        if pret_evenement.wait(0.25):
            break
    if pret_evenement.is_set():
        with _verrou:
            _port = port
            _etat, _message = "pret", ""
        journal.evenement("tor_pret", module="tor_sigma")
        return
    code = processus.poll()
    detail = "délai dépassé" if code is None else f"tor.exe s'est arrêté (code {code})"
    for ligne in reversed(lignes):
        if "[err]" in ligne or "[warn]" in ligne:
            detail = f"{detail} : {ligne.split('] ', 1)[-1]}"
            detail = detail[:200]
            break
    with _verrou:
        _etat, _message, _processus = "erreur", detail, None
    journal.evenement("tor_echec", module="tor_sigma", detail=detail)
    _arreter_processus(processus)
    with contextlib.suppress(OSError):
        pidfile.unlink()


def arreter() -> None:
    global _processus, _port, _etat, _message, _pidfile
    with _verrou:
        processus, _processus = _processus, None
        pidfile, _pidfile = _pidfile, None
        _port = None
        _etat, _message = "arrete", ""
    _arreter_processus(processus)
    if pidfile is not None:
        with contextlib.suppress(OSError):
            pidfile.unlink()


def assurer_pret(attente: float = ATTENTE_MAX) -> int:
    """Demarre Tor si besoin et attend qu'il soit pret ; rend le port SOCKS5."""
    if not demarrer():
        raise ErreurTor(texte_etat())
    limite = time.monotonic() + max(0.0, attente)
    while True:
        code, message = etat()
        with _verrou:
            port = _port
        if code == "pret" and port:
            return port
        if code == "absent":
            raise ErreurTor(texte_etat())
        if code == "erreur":
            raise ErreurTor(message or "Tor n'a pas démarré.")
        if time.monotonic() >= limite:
            raise ErreurTor("Tor n'est pas encore prêt : réessaie dans un instant.")
        time.sleep(0.15)


def _lire_exactement(sock: socket.socket, taille: int) -> bytes:
    morceaux: list[bytes] = []
    reste = taille
    while reste > 0:
        morceau = sock.recv(reste)
        if not morceau:
            raise ErreurTor("connexion SOCKS fermée par Tor")
        morceaux.append(morceau)
        reste -= len(morceau)
    return b"".join(morceaux)


def connecter_socks(hote: str, port: int, port_socks: int, timeout: float = 20.0) -> socket.socket:
    """Ouvre une connexion TCP vers hote:port a travers le proxy SOCKS5 local."""
    try:
        sock = socket.create_connection(("127.0.0.1", int(port_socks)), timeout=timeout)
    except OSError as exc:
        raise ErreurTor(f"proxy Tor injoignable : {exc}") from exc
    try:
        sock.settimeout(timeout)
        sock.sendall(b"\x05\x01\x00")
        if _lire_exactement(sock, 2) != b"\x05\x00":
            raise ErreurTor("réponse SOCKS5 invalide")
        nom = hote.encode("idna")
        if not nom or len(nom) > 255:
            raise ErreurTor("nom d'hôte invalide")
        requete = b"\x05\x01\x00\x03" + bytes([len(nom)]) + nom + struct.pack("!H", int(port))
        sock.sendall(requete)
        tete = _lire_exactement(sock, 4)
        if tete[0] != 5:
            raise ErreurTor("réponse SOCKS5 invalide")
        if tete[1] != 0:
            raise ErreurTor(f"Tor a refusé la connexion (code {tete[1]})")
        if tete[3] == 1:
            _lire_exactement(sock, 6)
        elif tete[3] == 3:
            longueur = _lire_exactement(sock, 1)[0]
            _lire_exactement(sock, longueur + 2)
        elif tete[3] == 4:
            _lire_exactement(sock, 18)
        else:
            raise ErreurTor("réponse SOCKS5 illisible")
        return sock
    except Exception:
        sock.close()
        raise


def urlopen(req, timeout: float = 30.0):
    """Comme urllib.request.urlopen, mais a travers le proxy Tor local."""
    with _verrou:
        port_socks = _port if _etat == "pret" else None
    if not port_socks:
        raise ErreurTor("Tor n'est pas prêt.")
    morceaux = urllib.parse.urlsplit(req.full_url)
    if morceaux.scheme != "https" or not morceaux.hostname:
        raise ErreurTor("adresse refusée par le routage Tor")
    hote = morceaux.hostname
    port = morceaux.port or 443
    chemin = morceaux.path or "/"
    if morceaux.query:
        chemin += "?" + morceaux.query
    contexte = ssl.create_default_context()
    sock = connecter_socks(hote, port, port_socks, timeout=timeout)
    try:
        connexion_ssl = contexte.wrap_socket(sock, server_hostname=hote)
        connexion_ssl.settimeout(timeout)
    except Exception:
        sock.close()
        raise
    connexion = http.client.HTTPSConnection(hote, port, timeout=timeout, context=contexte)
    connexion.sock = connexion_ssl
    try:
        connexion.request(
            req.get_method(), chemin, body=req.data, headers=dict(req.header_items())
        )
        reponse = connexion.getresponse()
    except Exception:
        connexion.close()
        raise
    if reponse.status >= 400:
        statut, raison, entetes = reponse.status, reponse.reason, reponse.headers
        reponse.read()
        connexion.close()
        raise urllib.error.HTTPError(req.full_url, statut, raison, entetes, None)
    reponse._connexion_tor = connexion  # garde la socket ouverte pendant la lecture
    return reponse


atexit.register(arreter)
