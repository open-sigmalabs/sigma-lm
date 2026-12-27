"""Transport MCP de Colab : appels JSON-RPC, outils et etat du runtime."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request

import colab_oauth as oauth


def _lire_reponse_http(texte: str) -> dict:
    """Accepte une reponse JSON simple ou un flux SSE (lignes `data:`)."""
    texte = (texte or "").strip()
    if not texte:
        raise oauth.ColabErreur("Réponse vide de l'API Colab.")
    if texte.startswith("{"):
        return json.loads(texte)
    dernier = None
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if not ligne.startswith("data:"):
            continue
        contenu = ligne[5:].strip()
        if not contenu or contenu == "[DONE]":
            continue
        try:
            message = json.loads(contenu)
        except ValueError:
            continue
        if isinstance(message, dict) and ("result" in message or "error" in message):
            dernier = message
    if dernier is None:
        raise oauth.ColabErreur("Réponse illisible de l'API Colab.")
    return dernier


def _requete_mcp(
    methode: str, params: dict | None = None, timeout: float = 60, authentifie: bool = True
) -> dict:
    corps = {"jsonrpc": "2.0", "id": 1, "method": methode}
    if params is not None:
        corps["params"] = params
    entetes = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "Sigma/0.0.5",
        "X-Colab-Client-Agent": "sigma",
    }
    if authentifie:
        entetes["Authorization"] = f"Bearer {oauth.jeton_acces()}"
        projet = oauth.projet_id()
        if projet:
            entetes["x-goog-user-project"] = projet
    requete = urllib.request.Request(
        oauth.MCP_URL, data=json.dumps(corps).encode("utf-8"), headers=entetes
    )
    for essai in range(5):
        try:
            with urllib.request.urlopen(requete, timeout=timeout) as reponse:
                message = _lire_reponse_http(reponse.read().decode("utf-8", "replace"))
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and essai < 4:
                try:
                    delai = int(str(exc.headers.get("Retry-After", "") or "0"))
                except (TypeError, ValueError):
                    delai = 0
                if delai <= 0:
                    delai = 15 * (essai + 1)
                time.sleep(min(90, max(5, delai)))
                continue
            detail = exc.read().decode("utf-8", "replace")[:400]
            if exc.code == 401:
                raise oauth.ColabErreur(
                    "Connexion Google refusée : reconnecte-toi dans Réglages → Colab."
                ) from None
            if exc.code == 403 and (
                "serviceusage" in detail.lower() or "permission to use project" in detail.lower()
            ):
                raise oauth.ProjetRefuse(
                    f"Le compte Google connecté n'a pas le droit d'utiliser le projet "
                    f"{oauth.projet_id()}."
                ) from None
            if exc.code == 403:
                raise oauth.ColabErreur(
                    "Google refuse l'accès (403). Vérifie l'ID de projet Google Cloud et que "
                    f"l'API Colab est activée pour ce projet. Détail : {detail[:200]}"
                ) from None
            if exc.code == 429:
                raise oauth.ColabErreur(
                    "Google limite temporairement les requêtes Colab. Réessaie dans une minute."
                ) from None
            genre = oauth.ColabReseau if exc.code >= 500 else oauth.ColabErreur
            raise genre(f"Erreur Colab (HTTP {exc.code}) : {detail}") from None
        except (OSError, http.client.HTTPException) as exc:
            raise oauth.ColabReseau(f"Colab inaccessible (réseau) : {exc}") from None
    else:
        raise oauth.ColabErreur(
            "Google limite temporairement les requêtes Colab. Réessaie dans une minute."
        )
    if "error" in message and message.get("error"):
        erreur = message["error"]
        texte = erreur.get("message") if isinstance(erreur, dict) else str(erreur)
        raise oauth.ColabErreur(f"Erreur Colab : {texte}")
    resultat = message.get("result")
    if not isinstance(resultat, dict):
        raise oauth.ColabErreur("Réponse Colab inattendue.")
    return resultat


def _texte_outil(resultat: dict) -> str:
    morceaux = []
    for bloc in resultat.get("content", []) or []:
        if isinstance(bloc, dict) and bloc.get("type") == "text":
            morceaux.append(str(bloc.get("text", "")))
    return "\n".join(morceaux).strip()


def appel_outil(nom: str, arguments: dict | None = None, timeout: float = 60) -> dict | str | list:
    """Appelle un outil MCP Colab et rend structuredContent (ou le texte)."""
    resultat = _requete_mcp(
        "tools/call", {"name": nom, "arguments": arguments or {}}, timeout=timeout
    )
    if resultat.get("isError"):
        texte = _texte_outil(resultat) or "Erreur Colab inconnue."
        raise oauth.ColabErreur(texte[:600])
    if "structuredContent" in resultat and resultat["structuredContent"] is not None:
        return resultat["structuredContent"]
    texte = _texte_outil(resultat)
    if texte:
        try:
            return json.loads(texte)
        except ValueError:
            return texte
    return resultat


def lister_specs() -> list:
    donnees = appel_outil("list_runtime_specs")
    if isinstance(donnees, dict):
        return list(donnees.get("runtimeSpecs", []) or [])
    return list(donnees or [])


def choisir_spec(specs: list) -> dict:
    """Choisit le T4 standard gratuit parmi les specifications eligibles."""
    eligibles = []
    for spec in specs or []:
        if not isinstance(spec, dict):
            continue
        cle = spec.get("key") or {}
        if spec.get("eligible") and isinstance(cle, dict):
            eligibles.append(cle)
    for cle in eligibles:
        if (
            cle.get("variant") == "VARIANT_GPU"
            and cle.get("accelerator") == "T4"
            and cle.get("shape") == "SHAPE_STANDARD"
        ):
            return cle
    raise oauth.ColabErreur(
        "Aucun T4 gratuit n'est disponible pour ce compte Google. Réessaie plus tard."
    )


def etat_runtime() -> dict | None:
    """Rend l'etat du runtime Colab `sigma`, ou None s'il n'existe pas."""
    try:
        resultat = appel_outil("get_runtime", {"name": oauth.NOM_RUNTIME})
    except oauth.ColabErreur as exc:
        if any(x in str(exc).lower() for x in ("not found", "not_found", "introuvable")):
            return None
        raise
    return resultat if isinstance(resultat, dict) else None
