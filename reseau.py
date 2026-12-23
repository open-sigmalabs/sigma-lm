"""Coupure du reseau : `--sans-reseau` (ou SIGMA_SANS_RESEAU=1).

Pour les tests et le diagnostic. Quand le reseau est coupe, toute connexion vers une
adresse autre que la machine elle-meme est refusee, avant d'envoyer le moindre octet.
Les adresses locales (127.0.0.0/8, ::1, localhost) restent permises : le serveur du
modele local et le processus de calcul de Sigma ne sortent pas de la machine.

Deux barrieres :
- `verifier(url)` est appelee par le coeur de urllib (toutes les requetes HTTP de Sigma) ;
- `socket.connect`, `connect_ex`, `create_connection` et `getaddrinfo` sont gardes aussi,
  pour les bibliotheques qui n'utilisent pas urllib.
Les bibliotheques qui ne passent pas par `socket` de Python (comme la recherche web
`ddgs`) sont arretees par un appel explicite a `verifier()` dans `web.py`.

Module sans Qt : importable partout.
"""
from __future__ import annotations

import ipaddress
import os
import socket
import threading
import urllib.parse
import urllib.request

VARIABLE = "SIGMA_SANS_RESEAU"
_verrou = threading.Lock()
_coupe = False
_installe = False
_origines: dict = {}


class ErreurReseauCoupe(OSError):
    """Le reseau est coupe (--sans-reseau) : aucune connexion externe n'est faite."""


MESSAGE = "Réseau coupé (--sans-reseau) : aucune connexion externe n'est faite."


def coupe() -> bool:
    """Vrai si le reseau est coupe, par `couper()` ou par la variable d'environnement."""
    return _coupe or os.environ.get(VARIABLE, "") not in ("", "0")


def est_local(hote) -> bool:
    """Vrai pour la machine elle-meme (localhost, 127.x.x.x, ::1) ; faux sinon."""
    if hote is None:
        return True
    if isinstance(hote, bytes):
        hote = hote.decode("ascii", "ignore")
    hote = str(hote).strip().strip("[]").lower()
    if hote in ("", "localhost", "localhost.localdomain"):
        return True
    try:
        return ipaddress.ip_address(hote.split("%")[0]).is_loopback
    except ValueError:
        return False


def verifier(cible: str = "") -> None:
    """Leve ErreurReseauCoupe si le reseau est coupe et que `cible` (URL ou hote) n'est
    pas la machine locale. Sans effet quand le reseau n'est pas coupe."""
    if not coupe():
        return
    hote = urllib.parse.urlsplit(cible).hostname if "://" in str(cible) else cible
    if not est_local(hote):
        raise ErreurReseauCoupe(MESSAGE)


def _hote_adresse(adresse):
    if isinstance(adresse, tuple) and adresse:
        return adresse[0]
    return None   # socket Unix (chemin) : local par nature


def couper() -> None:
    """Coupe le reseau pour tout le processus (idempotent)."""
    global _coupe, _installe
    with _verrou:
        _coupe = True
        os.environ[VARIABLE] = "1"   # les processus enfants heritent de la coupure
        if _installe:
            return
        _installe = True
        _origines["connect"] = socket.socket.connect
        _origines["connect_ex"] = socket.socket.connect_ex
        _origines["create_connection"] = socket.create_connection
        _origines["getaddrinfo"] = socket.getaddrinfo
        _origines["ouvrir"] = urllib.request.OpenerDirector.open

        def connect(self, adresse):
            if coupe() and self.family in (socket.AF_INET, socket.AF_INET6):
                verifier(_hote_adresse(adresse) or "")
            return _origines["connect"](self, adresse)

        def connect_ex(self, adresse):
            if coupe() and self.family in (socket.AF_INET, socket.AF_INET6):
                verifier(_hote_adresse(adresse) or "")
            return _origines["connect_ex"](self, adresse)

        def create_connection(adresse, *args, **kwargs):
            verifier(_hote_adresse(adresse) or "")
            return _origines["create_connection"](adresse, *args, **kwargs)

        def getaddrinfo(hote, *args, **kwargs):
            if coupe() and hote is not None and not est_local(hote):
                raise ErreurReseauCoupe(MESSAGE)
            return _origines["getaddrinfo"](hote, *args, **kwargs)

        def ouvrir(self, fullurl, *args, **kwargs):
            url = fullurl.full_url if hasattr(fullurl, "full_url") else str(fullurl)
            verifier(url)
            return _origines["ouvrir"](self, fullurl, *args, **kwargs)

        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex
        socket.create_connection = create_connection
        socket.getaddrinfo = getaddrinfo
        urllib.request.OpenerDirector.open = ouvrir


def rouvrir() -> None:
    """Retablit le reseau (pour les tests) : les barrieres restent posees mais inactives."""
    global _coupe
    with _verrou:
        _coupe = False
    os.environ.pop(VARIABLE, None)


def activer_depuis_arguments(argv) -> bool:
    """Coupe le reseau si `--sans-reseau` figure dans `argv` ou si la variable est posee."""
    if "--sans-reseau" in argv or os.environ.get(VARIABLE, "") not in ("", "0"):
        couper()
        return True
    return False


def observer(fonction):
    """Appelle `fonction(url, methode, octets)` avant chaque requete urllib externe.

    Rend une fonction qui retire l'observateur. Rien n'est signale quand le reseau est
    coupe : rien ne part.
    """
    origine = urllib.request.OpenerDirector.open
    actif = [True]

    def ouvrir(self, fullurl, data=None, *args, **kwargs):
        if actif[0] and not coupe():
            requete = hasattr(fullurl, "full_url")
            url = fullurl.full_url if requete else str(fullurl)
            corps = data if data is not None else (fullurl.data if requete else None)
            methode = fullurl.get_method() if requete else ("POST" if corps else "GET")
            taille = len(corps) if isinstance(corps, (bytes, bytearray)) else 0
            fonction(url, methode, len(url) + taille)
        return origine(self, fullurl, data, *args, **kwargs)

    urllib.request.OpenerDirector.open = ouvrir

    def retirer():
        actif[0] = False
        if urllib.request.OpenerDirector.open is ouvrir:
            urllib.request.OpenerDirector.open = origine

    return retirer
