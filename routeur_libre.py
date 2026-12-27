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

BASE = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
FOURNISSEUR = "OVHcloud"
# ordre de preference ; la liste reelle est lue sur /models (les noms changent)
PREFERENCES = ("gpt-oss-120b", "llama-3_3-70b", "qwen3", "mistral", "gpt-oss-20b")
SECOURS = ("gpt-oss-120b", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-20b")
# fragments de nom (« qwen3guard ») et mots entiers (« -vl- »)
_EXCLUS = ("embed", "whisper", "guard", "diffusion", "coder", "rerank")
_EXCLUS_MOTS = {"vl", "tts", "bge", "omni"}
PAUSE_429 = 60.0

_verrou = threading.Lock()
_liste: tuple[float, list[str]] = (0.0, [])
_en_pause: dict[str, float] = {}


def _entetes() -> dict[str, str]:
    return {"Content-Type": "application/json", "User-Agent": "SigmaBarre/2.0"}


def _choisir(noms: list[str]) -> list[str]:
    """Les modeles de discussion, dans l'ordre de preference."""
    utiles = [
        n
        for n in noms
        if not any(x in n.lower() for x in _EXCLUS) and not _EXCLUS_MOTS & set(n.lower().split("-"))
    ]
    choisis: list[str] = []
    for motif in PREFERENCES:
        choisis += [n for n in utiles if motif in n.lower() and n not in choisis]
    return choisis


def modeles(timeout: float = 8.0) -> list[str]:
    global _liste
    with _verrou:
        if _liste[1] and time.monotonic() - _liste[0] < 3600:
            return list(_liste[1])
    try:
        req = urllib.request.Request(BASE + "/models", headers=_entetes())
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            donnees = json.load(resp)
        noms = _choisir([str(m["id"]) for m in donnees.get("data", [])])
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as exc:
        journal.exception("routeur_libre_modeles", exc)
        noms = []
    if not noms:
        return list(SECOURS)
    with _verrou:
        _liste = (time.monotonic(), noms)
    return list(noms)


def demander_libre(
    messages: list[dict], stop: threading.Event, temperature: float | None = None
) -> Iterator[str]:
    """Streame une reponse, en changeant de modele tant que rien n'a ete recu."""
    maintenant = time.monotonic()
    candidats = [m for m in modeles() if _en_pause.get(m, 0.0) <= maintenant]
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
            with urllib.request.urlopen(req, timeout=60) as resp:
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


def repondre(messages, stop, temperature, rein, envoyer) -> int:
    """Envoie la reponse a l'interface, donnees personnelles remises en place."""
    if any(isinstance(m.get("content"), list) or m.get("images") for m in messages):
        raise RuntimeError("Une image demande une clé NVIDIA.")
    longueur = 0
    for morceau in demander_libre(messages, stop, temperature):
        affiche = rein.pousser(morceau) if rein else morceau
        longueur += len(affiche or "")
        envoyer(("texte", affiche))
    if rein and (reste := rein.vider()):
        longueur += len(reste)
        envoyer(("texte", reste))
    return longueur
