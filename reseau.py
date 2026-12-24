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
import journal

import datetime
import ipaddress
import json
import os
import socket
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

VARIABLE = "SIGMA_SANS_RESEAU"
_verrou = threading.Lock()
_coupe = False
_installe = False
_origines: dict = {}


class ErreurReseauCoupe(OSError):
    """Le reseau est coupe (--sans-reseau) : aucune connexion externe n'est faite."""


MESSAGE = "Réseau coupé (--sans-reseau) : aucune connexion externe n'est faite."

SEUIL_TIMEOUTS = 3
DELAI_CIRCUIT = 60.0
FILE_ATTENTE_MAX = 20


class CircuitBreaker:
    """Disjoncteur simple : apres N timeouts consecutifs, l'API est mise de cote."""

    def __init__(
        self,
        seuil: int = SEUIL_TIMEOUTS,
        delai: float = DELAI_CIRCUIT,
        horloge: Callable[[], float] | None = None,
    ) -> None:
        self.seuil = max(1, int(seuil))
        self.delai = max(0.0, float(delai))
        self._horloge = horloge or time.monotonic
        self._echecs = 0
        self._ouvert = False
        self._ouvert_jusqu_a = 0.0
        self._semi_ouvert = False
        self._verrou = threading.Lock()

    @property
    def echecs(self) -> int:
        with self._verrou:
            return self._echecs

    def etat(self) -> str:
        """« ferme », « ouvert » ou « semi_ouvert » (delai ecoule, essai permis)."""
        with self._verrou:
            if not self._ouvert:
                return "ferme"
            if self._horloge() < self._ouvert_jusqu_a:
                return "ouvert"
            return "semi_ouvert"

    def permettre(self) -> bool:
        """Vrai si un appel API peut partir maintenant."""
        with self._verrou:
            if not self._ouvert:
                return True
            if self._horloge() < self._ouvert_jusqu_a:
                return False
            self._semi_ouvert = True
            return True

    def echec(self, timeout: bool = True) -> bool:
        """Note un timeout API ; rend Vrai si le circuit est maintenant ouvert."""
        if not timeout:
            return False
        with self._verrou:
            self._echecs += 1
            if self._semi_ouvert or self._echecs >= self.seuil:
                self._ouvert = True
                self._ouvert_jusqu_a = self._horloge() + self.delai
                self._semi_ouvert = False
            return self._ouvert

    def succes(self) -> None:
        """Un appel API a abouti : ferme le circuit et remet le compteur a zero."""
        with self._verrou:
            self._echecs = 0
            self._ouvert = False
            self._ouvert_jusqu_a = 0.0
            self._semi_ouvert = False

    def reinitialiser(self) -> None:
        self.succes()


_CIRCUIT = CircuitBreaker()


def circuit_ouvert() -> bool:
    """Vrai si l'API doit etre evitee (circuit ouvert, delai non ecoule)."""
    return not _CIRCUIT.permettre()


def etat_circuit() -> str:
    return _CIRCUIT.etat()


def signaler_timeout() -> bool:
    """Enregistre un timeout API ; rend Vrai si le circuit vient de s'ouvrir."""
    return _CIRCUIT.echec(True)


def signaler_succes() -> None:
    _CIRCUIT.succes()


def reinitialiser_circuit() -> None:
    _CIRCUIT.reinitialiser()


def est_timeout(erreur: object) -> bool:
    """Reconnait un timeout API (exception, urllib ou message lisible)."""
    if isinstance(erreur, (TimeoutError, socket.timeout)):
        return True
    cause = getattr(erreur, "reason", None)
    if isinstance(cause, (TimeoutError, socket.timeout)):
        return True
    if "timeout" in type(erreur).__name__.lower():
        return True
    texte = str(erreur or "").lower()
    return any(
        marque in texte for marque in ("timed out", "timeout", "délai dépassé", "delai depasse")
    )


def est_erreur_reseau(erreur: object) -> bool:
    """Timeout, connexion coupee ou API injoignable : mode degrade."""
    if isinstance(erreur, ErreurReseauCoupe) or est_timeout(erreur):
        return True
    texte = str(erreur or "").lower()
    return any(
        marque in texte
        for marque in (
            "injoignable",
            "connection refused",
            "connection reset",
            "remote end closed",
            "remotedisconnected",
            "name or service not known",
            "network is unreachable",
            "circuit ouvert",
            "circuit api",
            "winerror 100",
            "réseau coupé",
            "reseau coupe",
        )
    )


def chemin_file_attente() -> Path:
    force = os.environ.get("SIGMA_FILE_ATTENTE", "").strip()
    if force:
        return Path(force)
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "SigmaBarre"
    return base / "file_attente.json"


class FileAttenteLocale:
    """File persistante (JSON local) des demandes mises de cote en mode degrade."""

    def __init__(self, chemin: Path | None = None, maximum: int = FILE_ATTENTE_MAX) -> None:
        self.chemin = Path(chemin) if chemin is not None else chemin_file_attente()
        self.maximum = max(1, int(maximum))
        self._verrou = threading.Lock()
        self._entrees: list[dict[str, Any]] = self._charger()

    @staticmethod
    def _messages_propres(messages: object) -> list[dict[str, str]]:
        if not isinstance(messages, list):
            return []
        propres: list[dict[str, str]] = []
        for message in messages[-12:]:
            if not isinstance(message, dict):
                continue
            contenu = message.get("content")
            if not isinstance(contenu, str):
                continue
            propres.append(
                {
                    "role": str(message.get("role") or "user"),
                    "content": contenu[:4000],
                }
            )
        return propres

    def _charger(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        brut = data.get("entrees") if isinstance(data, dict) else data
        if not isinstance(brut, list):
            return []
        entrees: list[dict[str, Any]] = []
        for element in brut:
            if not isinstance(element, dict):
                continue
            identifiant = str(element.get("id") or "")
            contenu = element.get("contenu")
            if not identifiant or not isinstance(contenu, str):
                continue
            entrees.append(
                {
                    "id": identifiant,
                    "date": str(element.get("date") or ""),
                    "contenu": contenu[:4000],
                    "messages": self._messages_propres(element.get("messages")),
                    "raison": str(element.get("raison") or "")[:160],
                    "etat": "en_attente",
                }
            )
        return entrees[-self.maximum :]

    def _sauver(self) -> None:
        try:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            temporaire = self.chemin.with_name(self.chemin.name + ".tmp")
            temporaire.write_text(
                json.dumps({"version": 1, "entrees": self._entrees}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporaire, self.chemin)
        except OSError as exc:
            journal.exception("reseau_sauvegarde_file", exc)

    def ajouter(
        self,
        contenu: str,
        messages: object = None,
        raison: str = "",
        avec_historique: bool = False,
    ) -> dict[str, Any]:
        entree: dict[str, Any] = {
            "id": uuid.uuid4().hex[:12],
            "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "contenu": str(contenu or "")[:4000],
            "messages": self._messages_propres(messages),
            "raison": str(raison or "")[:160],
            "avec_historique": bool(avec_historique),
            "etat": "en_attente",
        }
        with self._verrou:
            self._entrees.append(entree)
            if len(self._entrees) > self.maximum:
                del self._entrees[: len(self._entrees) - self.maximum]
            self._sauver()
        return dict(entree)

    def lister(self) -> list[dict[str, Any]]:
        with self._verrou:
            return [dict(entree) for entree in self._entrees]

    def taille(self) -> int:
        with self._verrou:
            return len(self._entrees)

    def retirer(self, identifiant: str) -> bool:
        with self._verrou:
            avant = len(self._entrees)
            self._entrees = [e for e in self._entrees if e.get("id") != identifiant]
            change = len(self._entrees) != avant
            if change:
                self._sauver()
            return change

    def vider(self) -> int:
        with self._verrou:
            nombre = len(self._entrees)
            self._entrees = []
            self._sauver()
            return nombre


FILE_ATTENTE = FileAttenteLocale()


def etat_resilience() -> dict[str, Any]:
    """Etat lisible par l'interface : circuit, reseau coupe et file d'attente."""
    etat = etat_circuit()
    coupe_reseau = coupe()
    try:
        attente = FILE_ATTENTE.taille()
    except Exception:
        attente = 0
    degrade = coupe_reseau or etat in ("ouvert", "semi_ouvert")
    return {
        "circuit": etat,
        "circuit_ouvert": etat in ("ouvert", "semi_ouvert"),
        "echecs_timeout": _CIRCUIT.echecs,
        "reseau_coupe": coupe_reseau,
        "file_attente": attente,
        "mode_degrade": degrade,
    }


def resume_resilience() -> str:
    """Phrase courte pour le statut de l'interface."""
    etat = etat_resilience()
    attente = etat["file_attente"]
    suffixe = f"{attente} demande(s) en attente locale"
    if etat["reseau_coupe"]:
        return f"Mode dégradé · réseau coupé · secours local (serveur_local) · {suffixe}"
    if etat["circuit"] == "ouvert":
        return f"Mode dégradé · timeouts API (circuit ouvert) · secours local (serveur_local) · {suffixe}"
    if etat["circuit"] == "semi_ouvert":
        return f"Reprise API en test (circuit semi-ouvert) · {suffixe}"
    return f"Service normal · circuit fermé · {suffixe}"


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
    return None  # socket Unix (chemin) : local par nature


def couper() -> None:
    """Coupe le reseau pour tout le processus (idempotent)."""
    global _coupe, _installe
    with _verrou:
        _coupe = True
        os.environ[VARIABLE] = "1"  # les processus enfants heritent de la coupure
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
