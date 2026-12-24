"""Second fournisseur cloud : NVIDIA NIM (essai gratuit, API compatible OpenAI).

Attention : les conditions de l'offre d'essai NVIDIA autorisent NVIDIA a
enregistrer les echanges pour ameliorer ses produits, y compris ses modeles.
Rien de personnel ne doit y passer : l'application le rappelle avant chaque
envoi, et les notes de memoire ne partent jamais.
"""

from __future__ import annotations
import journal

import json
import os
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterator

import config
import routeur_gemini

BASE = "https://integrate.api.nvidia.com/v1"
URL = BASE + "/chat/completions"
# Trois modeles, un par usage : le generaliste raisonne, le code est specialise
# et le rapide repond court pour presque rien.
MODELES = {
    "generaliste": "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "code": "moonshotai/kimi-k3.1-pro",
    "rapide": "nvidia/nemotron-3.5-lightning-30b-a3b",
    # Moteur 550B de la 5.8 (texte pseudonymise). Identifiant lu sur la page API de
    # build.nvidia.com ; NON verifie dans la liste /v1/models (pas de cle a l'ecriture).
    # Changeable sans toucher au code : variable d'environnement SIGMA_MODELE_550B.
    "profond": "nvidia/nemotron-3-ultra-550b-a55b",
}
VARIABLE_MODELE_PROFOND = "SIGMA_MODELE_550B"
MODELE_DEFAUT = MODELES["generaliste"]
NOMS_COURTS = {
    "generaliste": "Nemotron Super",
    "code": "Kimi K3.1",
    "rapide": "Nemotron Lite",
    "vision": "Nemotron VL",
    "profond": "Nemotron Ultra 550B",
}  # barre de statut, etroite
RPM_DEFAUT = 40
# L'acces d'essai NVIDIA n'a plus de credits ni de duree limitee : seul le debit
# de 40 requetes par minute compte. On garde un compteur journalier informatif.
RPD_DEFAUT = 10**9
AVERTISSEMENT = (
    "l'offre d'essai NVIDIA enregistre tes échanges pour améliorer ses "
    "modèles : n'envoie rien de personnel"
)


# reglages d'appel par usage : le generaliste raisonne, le code est precis,
# le rapide doit repondre court.
_REGLAGES: dict[str, dict[str, Any]] = {
    "generaliste": {
        "max_tokens": 16384,
        "temperature": 1.0,
        "top_p": 0.95,
        "seed": 42,
        "chat_template_kwargs": {"enable_thinking": True},
    },
    "code": {
        "max_tokens": 16384,
        "temperature": 0.3,
        "seed": 0,
        "reasoning_effort": "low",
    },
    "profond": {  # 550B : reflexion activee, reglages par defaut de la page API NVIDIA
        "max_tokens": 16384,
        "temperature": 1.0,
        "top_p": 0.95,
        "seed": 42,
        "chat_template_kwargs": {"enable_thinking": True},
    },
    "rapide": {
        "max_tokens": 1024,
        "temperature": 0.5,
        "top_p": 1.0,
        "seed": 0,
    },
}

_MOTIF_CODE = re.compile(
    r"```|\b(?:python|javascript|typescript|html|css|json|sql|regex|docker|git|"
    r"algorithme|script|compil\w*|traceback|bug|variable|boucle|def|class|"
    r"api|npm|pip|django|flask|react|fonction\s+python)\b"
)


def classer(question: str) -> str:
    """Choisit le modele : code, reponse courte, ou assistant generaliste.

    Depuis la 5.8 l'aiguilleur n'appelle plus cette fonction : tout texte en ligne passe par
    le moteur « profond » (550B). Elle reste pour les reglages et le repli.
    """
    q = (question or "").lower()
    if _MOTIF_CODE.search(q):
        return "code"
    return "rapide" if len(re.findall(r"\w+", q)) <= 8 else "generaliste"


def modele_pour(categorie: str) -> str:
    if categorie == "profond":
        # identifiant reglable : un modele renomme chez NVIDIA ne bloque pas Sigma
        return os.environ.get(VARIABLE_MODELE_PROFOND, "").strip() or MODELES["profond"]
    return MODELES.get(categorie, MODELE_DEFAUT)


def chemin_quota_defaut() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "SigmaBarre"
    return base / "nim_quota.json"


def texte_quota(etat: Any) -> str:
    """Resume lisible : le debit par minute, sans plafond journalier."""
    if getattr(etat, "rpd_limite", 0) >= 10**8:
        return f"{etat.rpm_restant}/{etat.rpm_limite} cette minute · plafond journalier illimité"
    return str(etat.texte_resume())


def quota_defaut(chemin: Path | None = None) -> routeur_gemini.QuotaGemini:
    """40 requetes/minute, sans plafond journalier, comptees a part de Gemini."""
    return routeur_gemini.QuotaGemini(
        chemin=chemin or chemin_quota_defaut(),
        rpm_limite=RPM_DEFAUT,
        rpd_limite=RPD_DEFAUT,
    )


def lire_cle_nim(cle_reglage: str = "", dossier_env: Path | None = None) -> str:
    """Cherche la cle NVIDIA dans l'ordre : argument, env, .env local."""
    if cle_reglage and cle_reglage.strip():
        return cle_reglage.strip()
    for var in ("NVIDIA_API_KEY", "NIM_API_KEY"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    from chemins import DOSSIER_APP

    env_path = (dossier_env or DOSSIER_APP) / ".env"
    if env_path.exists():
        try:
            for ligne in env_path.read_text(encoding="utf-8").splitlines():
                ligne = ligne.strip()
                if not ligne or ligne.startswith("#") or "=" not in ligne:
                    continue
                k, v = ligne.split("=", 1)
                if k.strip() in ("NVIDIA_API_KEY", "NIM_API_KEY"):
                    val = v.strip().strip("\"'")
                    if val:
                        return val
        except OSError as exc:
            journal.exception("routeur_nim_cle", exc)
    return ""


def _entetes(cle: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {cle}",
        "User-Agent": "SigmaBarre/2.0",
    }


def tester_disponibilite_nim(cle_api: str, timeout: float = 6.0) -> tuple[bool, str]:
    """Verifie la cle sans lancer de generation (liste des modeles)."""
    cle = (cle_api or "").strip()
    if not cle:
        return False, "Clé API NVIDIA manquante (NVIDIA_API_KEY)"
    req = urllib.request.Request(
        BASE + "/models",
        headers={"Authorization": f"Bearer {cle}", "User-Agent": "SigmaBarre/2.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                return True, "API NVIDIA joignable et clé validée"
            return False, f"Réponse inattendue de NVIDIA (HTTP {resp.status})"
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            return False, f"Clé API NVIDIA invalide ou refusée (HTTP {err.code})"
        if err.code == 429:
            return False, "Quota NVIDIA temporairement saturé (HTTP 429)"
        return False, f"Erreur HTTP NVIDIA ({err.code})"
    except Exception as exc:
        return False, f"NVIDIA inaccessible : {exc}"


def modeles_disponibles(cle_api: str, timeout: float = 8.0) -> list[str]:
    """Identifiants des modeles proposes par l'endpoint (vide si echec)."""
    cle = (cle_api or "").strip()
    if not cle:
        return []
    req = urllib.request.Request(
        BASE + "/models",
        headers={"Authorization": f"Bearer {cle}", "User-Agent": "SigmaBarre/2.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
        return [m["id"] for m in data.get("data", []) if m.get("id")]
    except Exception:
        return []


def _a_image(messages: list[dict[str, Any]]) -> bool:
    """Vrai si un message porte une image (contenu en blocs OpenAI)."""
    for message in messages:
        contenu = message.get("content")
        if isinstance(contenu, list) and any(
            isinstance(bloc, dict) and bloc.get("type") == "image_url" for bloc in contenu
        ):
            return True
    return False


def _question(messages: list[dict[str, str]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            contenu = message.get("content")
            return contenu if isinstance(contenu, str) else ""
    return ""


def demander_nim(
    messages: list[dict[str, str]],
    stop: threading.Event,
    cle_api: str,
    modele: str | None = None,
    temperature: float | None = None,
    categorie: str | None = None,
) -> Iterator[str]:
    """Streame une reponse au format OpenAI (SSE), modele choisi selon l'usage."""
    cle = (cle_api or "").strip()
    if not cle:
        raise RuntimeError("Clé API NVIDIA non configurée.")

    categorie = categorie or classer(_question(messages))
    if _a_image(messages):
        # seul Nemotron VL voit les images : ni « rapide » ni « code »
        categorie = "generaliste"
        modele = MODELES["generaliste"]
    reglages = dict(_REGLAGES.get(categorie, _REGLAGES["generaliste"]))
    if temperature is not None:
        reglages["temperature"] = temperature
    modele_effectif = modele or modele_pour(categorie)
    messages = config.avec_identite(messages, modele_effectif)  # type: ignore[no-untyped-call]
    payload = {
        "model": modele_effectif,
        "messages": [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in messages
            if m.get("content")
        ]
        or [{"role": "user", "content": "Bonjour"}],
        "stream": True,
        **reglages,
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=_entetes(cle),
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            detail = err.read()[:200].decode("utf-8", "replace")
        except Exception as exc:
            journal.exception("routeur_nim_detail", exc)
        if err.code in (401, 403):
            raise RuntimeError(
                f"Autorisation NVIDIA refusée (HTTP {err.code}) : la clé est reconnue "
                "mais l'accès à ce modèle est refusé. Ouvre build.nvidia.com, page du "
                f"modèle, et clique « Acknowledge & Continue ». {detail}"
            ) from None
        raise RuntimeError(f"Erreur NVIDIA HTTP {err.code} : {detail}") from None
    with resp:
        for raw_line in resp:
            if stop.is_set():
                return
            ligne = raw_line.decode("utf-8", "replace").strip()
            if not ligne.startswith("data:"):
                continue
            contenu = ligne[5:].strip()
            if not contenu or contenu == "[DONE]":
                if contenu == "[DONE]":
                    return
                continue
            data = json.loads(contenu)
            if "error" in data:
                message = data["error"]
                if isinstance(message, dict):
                    message = message.get("message", message)
                raise RuntimeError(str(message))
            for choix in data.get("choices", []):
                morceau = (choix.get("delta") or {}).get("content")
                if morceau:
                    yield morceau
