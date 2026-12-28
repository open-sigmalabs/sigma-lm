"""Tor, uniquement pour cacher l'adresse IP de l'utilisateur a OVHcloud.

Un seul processus Tor, aucun changement de circuit force : les limites du service
sont respectees telles quelles. Si Tor n'est pas pret, rien n'est envoye (jamais de
repli en connexion directe).
"""

from __future__ import annotations

import atexit
import base64
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import journal
from chemins import DOSSIER_APP

EXECUTABLE = DOSSIER_APP / "tor" / ("tor.exe" if os.name == "nt" else "tor")
DONNEES = DOSSIER_APP / "tor-donnees"
DELAI = 90.0

_verrou = threading.Lock()
_processus: subprocess.Popen[str] | None = None
_port = 0
_avancement = 0


def installe() -> bool:
    return Path(EXECUTABLE).is_file()


def actif() -> bool:
    return _processus is not None and _processus.poll() is None


def etat() -> tuple[str, int]:
    """("absent" | "arrete" | "connexion" | "pret", avancement en %)."""
    if not installe():
        return "absent", 0
    if not actif():
        return "arrete", 0
    return ("pret" if _avancement >= 100 else "connexion"), _avancement


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _suivre(processus: subprocess.Popen[str]) -> None:
    global _avancement
    for ligne in processus.stdout or ():
        trouve = re.search(r"Bootstrapped (\d+)%", ligne)
        if trouve and processus is _processus:
            _avancement = int(trouve.group(1))


def demarrer() -> None:
    """Lance Tor en arriere-plan s'il est installe et pas deja lance."""
    global _processus, _port, _avancement
    with _verrou:
        if actif() or not installe():
            return
        _port, _avancement = _port_libre(), 0
        commande = [
            str(EXECUTABLE),
            "--SocksPort",
            "0",
            "--HTTPTunnelPort",  # proxy HTTP CONNECT : aucune dependance Python
            f"127.0.0.1:{_port}",
            "--DataDirectory",
            str(DONNEES),
            "--Log",
            "notice stdout",
            "--__OwningControllerProcess",  # Tor s'arrete si Sigma disparait
            str(os.getpid()),
        ]
        try:
            _processus = subprocess.Popen(
                commande,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            journal.exception("tor_demarrage", exc)
            _processus = None
            return
        threading.Thread(target=_suivre, args=(_processus,), daemon=True).start()


def arreter() -> None:
    global _processus, _avancement
    with _verrou:
        if actif() and _processus is not None:
            _processus.terminate()
        _processus, _avancement = None, 0


atexit.register(arreter)


def attendre(stop: threading.Event, delai: float = DELAI) -> None:
    """Bloque jusqu'a ce que Tor soit connecte ; RuntimeError sinon."""
    if not installe():
        raise RuntimeError(
            "Tor est activé mais tor.exe est introuvable dans le dossier tor/ : "
            "rien n'a été envoyé."
        )
    demarrer()
    fin = time.monotonic() + delai
    while etat()[0] != "pret":
        if stop.is_set():
            return
        if not actif() or time.monotonic() > fin:
            raise RuntimeError("Tor n'arrive pas à se connecter : rien n'a été envoyé.")
        time.sleep(0.2)


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection repartirait sans le proxy : on la refuse."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def ouvrir(requete: urllib.request.Request, timeout: float = 60, jeton: str = "") -> Any:
    """Comme urlopen, mais toujours a travers Tor (HTTPS seulement).

    Deux `jeton` differents ne partagent jamais un circuit (isolation de flux de Tor) :
    chaque demande est ainsi separee des precedentes."""
    if etat()[0] != "pret" or requete.type != "https":
        raise urllib.error.URLError("Tor indisponible")
    # set_proxy plutot que ProxyHandler : NO_PROXY ne peut pas contourner Tor
    requete.set_proxy(f"127.0.0.1:{_port}", "https")
    if jeton:  # lu par Tor seulement : urllib ne le met que sur le CONNECT
        acces = base64.b64encode(f"tor-iso:{jeton}".encode()).decode()
        requete.add_unredirected_header("Proxy-authorization", "Basic " + acces)
    ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SansRedirection)
    return ouvreur.open(requete, timeout=timeout)
