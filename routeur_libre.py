"""Modeles en ligne gratuits, sans cle ni compte : OVHcloud AI Endpoints (Europe).

L'acces anonyme est limite a 2 requetes par minute, par adresse IP et par modele.
Sigma passe donc au modele suivant des qu'un modele repond « trop de requetes ».
Rien n'est envoye d'ici sans les memes filtres que pour NVIDIA : mode « jamais »,
fichier d'entreprise, pseudonymisation des donnees personnelles.
"""

from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.request
from typing import Iterator

import config
import journal
import tor_sigma

BASE = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
FOURNISSEUR = "OVHcloud"
NOM = "Sigma Mini 4"
EFFORTS = ("small", "medium", "high")
EFFORT_DEFAUT = "medium"
# Les 3 modeles de Sigma Mini 4 : (palier, motif dans /models, nom de secours)
MODELES_MINI_4 = (
    ("small", "llama-3_3-70b", "Meta-Llama-3_3-70B-Instruct"),
    ("medium", "gpt-oss-120b", "gpt-oss-120b"),
    ("high", "qwen3.5-397b", "Qwen3.5-397B-A17B"),
)
# Ordre de repli de chaque niveau d'effort (le modele du palier passe en premier).
_REPLI = {
    "small": (
        "Meta-Llama-3_3-70B-Instruct",
        "gpt-oss-120b",
        "Qwen3.5-397B-A17B",
    ),
    "medium": (
        "gpt-oss-120b",
        "Meta-Llama-3_3-70B-Instruct",
        "Qwen3.5-397B-A17B",
    ),
    "high": (
        "Qwen3.5-397B-A17B",
        "gpt-oss-120b",
        "Meta-Llama-3_3-70B-Instruct",
    ),
}
PAUSE_429 = 60.0

_verrou = threading.Lock()
_liste: tuple[float, list[str]] = (0.0, [])
_en_pause: dict[str, float] = {}


def _entetes() -> dict[str, str]:
    return {"Content-Type": "application/json", "User-Agent": "SigmaBarre/2.0"}


def niveau_valide(niveau) -> str:
    """Ramene un niveau d'effort inconnu sur le niveau par defaut (medium)."""
    return niveau if niveau in EFFORTS else EFFORT_DEFAUT


def _choisir(noms: list[str], niveau: str = EFFORT_DEFAUT) -> list[str]:
    """Les modeles de Sigma Mini 4 presents dans /models, tries pour le palier."""
    presents: dict[str, str] = {}
    for _palier, motif, secours in MODELES_MINI_4:
        for nom in noms:
            if motif in str(nom).lower():
                presents[secours] = nom
                break
    return [presents[s] for s in _REPLI[niveau_valide(niveau)] if s in presents]


def modeles(timeout: float = 8.0, via_tor: bool = False, niveau: str = EFFORT_DEFAUT) -> list[str]:
    global _liste
    niveau = niveau_valide(niveau)
    with _verrou:
        bruts = list(_liste[1]) if _liste[1] and time.monotonic() - _liste[0] < 3600 else None
    if bruts is None:
        try:
            req = urllib.request.Request(BASE + "/models", headers=_entetes())
            with _ouvrir(req, timeout, via_tor) as resp:
                donnees = json.load(resp)
            bruts = [str(m["id"]) for m in donnees.get("data", [])]
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as exc:
            journal.exception("routeur_libre_modeles", exc)
            bruts = []
        if bruts:
            with _verrou:
                _liste = (time.monotonic(), bruts)
    choisis = _choisir(bruts, niveau) if bruts else []
    return choisis or list(_REPLI[niveau])


def _ouvrir(req, timeout: float, via_tor: bool = False):
    """Ouvre la requete : par Tor (SOCKS5 local) si demande, sinon en direct."""
    if via_tor:
        return tor_sigma.urlopen(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def demander_libre(
    messages: list[dict],
    stop: threading.Event,
    temperature: float | None = None,
    via_tor: bool = False,
    niveau: str = EFFORT_DEFAUT,
) -> Iterator[str]:
    """Streame une reponse, en changeant de modele tant que rien n'a ete recu."""
    niveau = niveau_valide(niveau)
    if via_tor:
        tor_sigma.assurer_pret()
    maintenant = time.monotonic()
    liste = modeles(via_tor=True, niveau=niveau) if via_tor else modeles(niveau=niveau)
    candidats = [m for m in liste if _en_pause.get(m, 0.0) <= maintenant]
    for modele in candidats:
        if stop.is_set():
            return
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
            BASE + "/chat/completions",
            data=json.dumps(corps).encode("utf-8"),
            headers=_entetes(),
            method="POST",
        )
        recu = False
        try:
            with _ouvrir(req, 60, via_tor) as resp:
                for ligne_brute in resp:
                    if stop.is_set():
                        return
                    ligne = ligne_brute.decode("utf-8", "replace").strip()
                    if not ligne.startswith("data:"):
                        continue
                    contenu = ligne[5:].strip()
                    if contenu == "[DONE]":
                        break
                    if not contenu:
                        continue
                    for choix in json.loads(contenu).get("choices", []):
                        morceau = (choix.get("delta") or {}).get("content")
                        if morceau:
                            recu = True
                            yield morceau
            if recu:
                return
        except urllib.error.HTTPError as exc:
            journal.exception("routeur_libre_http", exc)
            if exc.code == 429:
                _en_pause[modele] = time.monotonic() + PAUSE_429
        except (OSError, ValueError, http.client.HTTPException) as exc:
            journal.exception("routeur_libre_reseau", exc)
            if recu:
                raise RuntimeError("Réponse en ligne interrompue : réessaie.") from None
    raise RuntimeError(
        f"Le service gratuit {FOURNISSEUR} est saturé ou injoignable : réessaie dans une minute."
    )


def repondre(
    messages, stop, temperature, rein, envoyer, via_tor: bool = False, niveau: str = EFFORT_DEFAUT
) -> int:
    """Envoie la reponse a l'interface, donnees personnelles remises en place."""
    if any(isinstance(m.get("content"), list) or m.get("images") for m in messages):
        raise RuntimeError("Une image demande une clé NVIDIA.")
    longueur = 0
    for morceau in demander_libre(messages, stop, temperature, via_tor=via_tor, niveau=niveau):
        affiche = rein.pousser(morceau) if rein else morceau
        longueur += len(affiche or "")
        envoyer(("texte", affiche))
    if rein and (reste := rein.vider()):
        longueur += len(reste)
        envoyer(("texte", reste))
    return longueur
