"""Modeles en ligne gratuits, sans cle ni compte : OVHcloud (Europe) et Kilo Gateway.

OVHcloud (actif par defaut) : 2 requetes par minute, par adresse IP et par modele.
Kilo (a activer dans les reglages) : 200 requetes par heure ; les fournisseurs derriere
Kilo peuvent enregistrer les messages. Sigma change de modele, puis de service, des que
l'un repond « trop de requetes ». Rien n'est envoye sans les memes filtres que pour
NVIDIA : mode « jamais », fichier d'entreprise, pseudonymisation des donnees.
"""

from __future__ import annotations

import http.client
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Iterator, NamedTuple

import config
import journal
import routeur_tor


class Fournisseur(NamedTuple):
    nom: str
    base: str
    secours: tuple[str, ...]  # si la liste des modeles est illisible
    gratuits_seulement: bool  # identifiants « :free » ou « /free »


OVH = Fournisseur(
    "OVHcloud",
    "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
    ("gpt-oss-120b", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-20b"),
    False,
)
KILO = Fournisseur("Kilo", "https://ai-gateway.kilo.ai/api/v1", ("kilo-auto/free",), True)
_EXCLUS = ("embed", "whisper", "guard", "diffusion", "coder", "rerank")
_EXCLUS_MOTS = {"vl", "tts", "bge"}
PAUSE_429 = 60.0
LIMITE_OVH = 2  # requetes par minute et par modele en acces anonyme

_verrou = threading.Lock()
_listes: dict[str, tuple[float, list[str]]] = {}
_en_pause: dict[str, float] = {}
_envois: dict[str, list[float]] = {}


def _entetes() -> dict[str, str]:
    return {"Content-Type": "application/json", "User-Agent": "SigmaBarre/2.0"}


def _choisir(noms: list[str]) -> list[str]:
    """Les modeles de discussion qui ont un nom Sigma, dans l'ordre de preference."""
    utiles = [
        n
        for n in noms
        if not any(x in n.lower() for x in _EXCLUS) and not _EXCLUS_MOTS & set(n.lower().split("-"))
    ]
    choisis: list[str] = []
    for motif, _nom in config.NOMS_LIBRES:
        choisis += [n for n in utiles if motif in n.lower() and n not in choisis]
    return choisis


def _reserver(modele: str) -> bool:
    """Compte l'envoi chez OVHcloud ; False si la limite de la minute est atteinte.

    La limite est tenue ici, par Sigma : changer de circuit Tor ne la releve pas."""
    maintenant = time.monotonic()
    with _verrou:
        recents = [t for t in _envois.get(modele, []) if maintenant - t < 60]
        libre = len(recents) < LIMITE_OVH
        _envois[modele] = recents + [maintenant] if libre else recents
    return libre


def _ouvrir(requete: urllib.request.Request, timeout: float, tor: str) -> Any:
    """`tor` : jeton d'isolation de la demande, vide pour une connexion directe."""
    if tor:
        return routeur_tor.ouvrir(requete, timeout, tor)
    return urllib.request.urlopen(requete, timeout=timeout)


def modeles(fournisseur: Fournisseur = OVH, timeout: float = 8.0, tor: str = "") -> list[str]:
    with _verrou:
        date, liste = _listes.get(fournisseur.nom, (0.0, []))
        if liste and time.monotonic() - date < 3600:
            return list(liste)
    try:
        req = urllib.request.Request(fournisseur.base + "/models", headers=_entetes())
        with _ouvrir(req, timeout, tor) as resp:
            donnees = json.load(resp)
        noms = [str(m["id"]) for m in donnees.get("data", [])]
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as exc:
        journal.exception("routeur_libre_modeles", exc)
        noms = []
    if fournisseur.gratuits_seulement:  # jamais un modele payant
        noms = [n for n in noms if n.endswith((":free", "/free"))]
    noms = _choisir(noms)
    if not noms:
        return list(fournisseur.secours)
    with _verrou:
        _listes[fournisseur.nom] = (time.monotonic(), noms)
    return list(noms)


def _flux(
    fournisseur: Fournisseur,
    modele: str,
    messages: list[dict[str, Any]],
    stop: threading.Event,
    temperature: float | None,
    tor: str,
) -> Iterator[str]:
    envoi = config.avec_identite(messages, modele)  # type: ignore[no-untyped-call]
    corps = {
        "model": modele,
        "messages": [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in envoi
            if m.get("content")
        ],
        "stream": True,
        "max_tokens": 4096,
        "temperature": 0.6 if temperature is None else temperature,
    }
    req = urllib.request.Request(
        fournisseur.base + "/chat/completions",
        data=json.dumps(corps).encode("utf-8"),
        headers=_entetes(),
        method="POST",
    )
    with _ouvrir(req, 60 if not tor else 120, tor) as resp:
        for ligne_brute in resp:
            if stop.is_set():
                return
            ligne = ligne_brute.decode("utf-8", "replace").strip()
            if not ligne.startswith("data:"):
                continue
            contenu = ligne[5:].strip()
            if contenu == "[DONE]":
                return
            if not contenu:
                continue
            for choix in json.loads(contenu).get("choices", []):
                morceau = (choix.get("delta") or {}).get("content")
                if morceau:
                    yield morceau


def demander_libre(
    messages: list[dict[str, Any]],
    stop: threading.Event,
    temperature: float | None = None,
    kilo: bool = False,
    choisi: dict[str, str] | None = None,
    tor: bool = False,
) -> Iterator[str]:
    """Streame une reponse, en changeant de modele tant que rien n'a ete recu.

    `choisi` recoit le modele et le service qui ont repondu."""
    jeton = ""
    if tor:  # IP cachee a OVHcloud ; Kilo, en direct, est alors ecarte
        routeur_tor.attendre(stop)
        jeton = secrets.token_hex(8)  # un circuit neuf pour chaque demande
    for fournisseur in (OVH, KILO) if kilo and not tor else (OVH,):
        for modele in modeles(fournisseur, tor=jeton):
            if stop.is_set():
                return
            cle = f"{fournisseur.nom}:{modele}"
            if _en_pause.get(cle, 0.0) > time.monotonic():
                continue
            if fournisseur is OVH and not _reserver(modele):
                continue
            recu = False
            try:
                for morceau in _flux(fournisseur, modele, messages, stop, temperature, jeton):
                    if not recu and choisi is not None:
                        choisi.update(modele=modele, service=fournisseur.nom)
                    recu = True
                    yield morceau
                if recu or stop.is_set():
                    return
            except urllib.error.HTTPError as exc:
                journal.exception("routeur_libre_http", exc)
                if exc.code == 429:
                    _en_pause[cle] = time.monotonic() + PAUSE_429
            except (OSError, ValueError, http.client.HTTPException) as exc:
                journal.exception("routeur_libre_reseau", exc)
                if recu:
                    raise RuntimeError("Réponse en ligne interrompue : réessaie.") from None
    raise RuntimeError(
        "Les services gratuits sont saturés ou injoignables : réessaie dans une minute."
    )


def repondre(
    messages: list[dict[str, Any]],
    stop: threading.Event,
    temperature: float | None,
    rein: Any,
    envoyer: Callable[[tuple[str, str]], None],
    kilo: bool = False,
    tor: bool = False,
) -> tuple[str, int]:
    """Envoie la reponse a l'interface, donnees personnelles remises en place.

    Retourne le modele qui a repondu et la longueur de la reponse."""
    if any(isinstance(m.get("content"), list) or m.get("images") for m in messages):
        raise RuntimeError("Une image demande une clé NVIDIA.")
    longueur = 0
    choisi: dict[str, str] = {}
    annonce = False
    for morceau in demander_libre(messages, stop, temperature, kilo, choisi, tor):
        if not annonce:
            nom = config.nom_modele(choisi["modele"])  # type: ignore[no-untyped-call]
            envoyer(("modele", f"{nom} · {choisi['service']}" + (" via Tor" if tor else "")))
            annonce = True
        affiche = rein.pousser(morceau) if rein else morceau
        longueur += len(affiche or "")
        envoyer(("texte", affiche))
    if rein and (reste := rein.vider()):
        longueur += len(reste)
        envoyer(("texte", reste))
    return choisi.get("modele", "libre"), longueur
