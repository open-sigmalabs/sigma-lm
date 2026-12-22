"""Modele Colab gratuit : session T4 pilotee par l'API Colab officielle.

Sigma cree la session avec l'API Colab (colaboratory.googleapis.com) apres
l'accord de l'utilisateur (OAuth Google), installe llama.cpp et Gemma 4 26B
A4B sur la machine Colab, puis envoie chaque question par le point d'acces
MCP officiel (HTTPS, jeton OAuth). Aucun tunnel public n'est ouvert et aucun
modele n'est telecharge sur le PC.

Le jeton OAuth est range chiffre (DPAPI/ML-KEM comme la cle NVIDIA) dans
`.colab.json` a cote de Sigma. Le mode ne marche pas hors ligne, et la
session gratuite reste soumise aux limites Google (quota, duree, veille).
"""
from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from chemins import DOSSIER_APP
import securite

MCP_URL = "https://colaboratory.googleapis.com/mcp"
OAUTH_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN = "https://oauth2.googleapis.com/token"
# Flux "copier-coller" officiel de Google Cloud SDK (le meme que google-colab-cli).
REDIRECT_URI = "https://sdk.cloud.google.com/applicationdefaultauthcode.html"
CLIENT_ID = "764086051850-6qr4p6gpi6hn506pt8ejuq83di341hur.apps.googleusercontent.com"
CLIENT_SECRET = "***REMOVED***"
SCOPES = (
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/colaboratory",
)

FICHIER_ETAT = ".colab.json"
RUNTIME_ID = "sigma"
SESSION_ID = "sigma"
NOM_RUNTIME = f"runtimes/{RUNTIME_ID}"
NOM_SESSION = f"runtimes/{RUNTIME_ID}/sessions/{SESSION_ID}"
MODELE_SERVI = "gemma-4-26b-a4b"

# Build llama.cpp precompile pour Linux x64 + CUDA 12.8 (verifie le 22/12/2026).
BUILD_LLAMA = "b13627"
_LLAMA = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD_LLAMA}"
URL_LLAMA = f"{_LLAMA}/llama-{BUILD_LLAMA}-bin-ubuntu-cuda-12.8-x64.tar.gz"
URL_CUDART = f"{_LLAMA}/cudart-llama-{BUILD_LLAMA}-bin-ubuntu-cuda-12.8-x64.tar.gz"

MODELES = {
    "gemma-4-26b-a4b": {
        "nom": "Gemma 4 26B A4B · UD-IQ3_XXS (11,4 Go)",
        "note": "recommandé pour le T4 gratuit (15 Go de VRAM)",
        "fichier": "gemma-4-26B-A4B-it-UD-IQ3_XXS.gguf",
        "url": ("https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/"
                "gemma-4-26B-A4B-it-UD-IQ3_XXS.gguf"),
    },
    "gemma-4-26b-a4b-q4": {
        "nom": "Gemma 4 26B A4B · UD-IQ4_XS (13,6 Go)",
        "note": "meilleure qualité, mais très serré sur le T4 (risque de manque de mémoire)",
        "fichier": "gemma-4-26B-A4B-it-UD-IQ4_XS.gguf",
        "url": ("https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/"
                "gemma-4-26B-A4B-it-UD-IQ4_XS.gguf"),
    },
}
MODELE_DEFAUT = "gemma-4-26b-a4b"

LIEN_PROJET = "https://console.cloud.google.com/projectcreate"
LIEN_API = "https://console.cloud.google.com/apis/api/colaboratory.googleapis.com"

_verrou = threading.Lock()
_jeton = {"valeur": "", "expire": 0.0}


class ColabErreur(Exception):
    """Erreur lisible du mode Colab."""


# ----------------------------------------------------------------- etat local
def chemin_etat() -> Path:
    return DOSSIER_APP / FICHIER_ETAT


def _lire() -> dict:
    try:
        donnees = json.loads(chemin_etat().read_text(encoding="utf-8"))
        return donnees if isinstance(donnees, dict) else {}
    except (OSError, ValueError):
        return {}


def _ecrire(donnees: dict) -> None:
    chemin = chemin_etat()
    try:
        chemin.write_text(json.dumps(donnees, indent=2), encoding="utf-8")
    except OSError as exc:
        raise ColabErreur(f"Enregistrement des réglages Colab impossible : {exc}") from None


def _modifier(**champs) -> dict:
    with _verrou:
        donnees = _lire()
        for cle, valeur in champs.items():
            if valeur is None:
                donnees.pop(cle, None)
            else:
                donnees[cle] = valeur
        _ecrire(donnees)
        return donnees


def projet_id() -> str:
    return str(_lire().get("projet", "") or "").strip()


def definir_projet(identifiant: str) -> None:
    _modifier(projet=identifiant.strip() or None)


def modele_choisi() -> str:
    cle = str(_lire().get("modele", "") or "")
    return cle if cle in MODELES else MODELE_DEFAUT


def definir_modele(cle: str) -> None:
    if cle not in MODELES:
        raise ColabErreur("Modèle Colab inconnu.")
    _modifier(modele=cle)


def _jeton_enregistre() -> str:
    brut = str(_lire().get("refresh_token", "") or "")
    if not brut:
        return ""
    try:
        return securite.reveler(brut)
    except Exception:
        return ""


def connecte() -> bool:
    return bool(_jeton_enregistre())


def session_prete() -> bool:
    donnees = _lire()
    return bool(donnees.get("session") and donnees.get("pret"))


def actif() -> bool:
    """Vrai si Sigma doit passer par Colab pour le mode local."""
    return connecte() and session_prete()


# ----------------------------------------------------------------- OAuth Google
def url_connexion() -> str:
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "token_usage": "remote",
        "include_granted_scopes": "true",
    }
    return OAUTH_AUTH + "?" + urllib.parse.urlencode(params)


def _poster_formulaire(url: str, champs: dict, timeout: float = 30) -> dict:
    donnees = urllib.parse.urlencode(champs).encode("utf-8")
    requete = urllib.request.Request(
        url, data=donnees,
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "User-Agent": "Sigma/0.0.5"})
    try:
        with urllib.request.urlopen(requete, timeout=timeout) as reponse:
            return json.loads(reponse.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ColabErreur(f"Refus de Google (HTTP {exc.code}) : {detail}") from None
    except OSError as exc:
        raise ColabErreur(f"Google inaccessible : {exc}") from None


def terminer_connexion(code: str) -> None:
    """Echange le code affiche par Google contre un jeton de rafraichissement."""
    code = (code or "").strip()
    if not code:
        raise ColabErreur("Colle le code affiché par Google.")
    reponse = _poster_formulaire(OAUTH_TOKEN, {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    })
    jeton = str(reponse.get("refresh_token", "") or "")
    if not jeton:
        raise ColabErreur("Google n'a pas renvoyé de jeton. Réessaie la connexion.")
    protege = securite.proteger(jeton) if jeton else ""
    _modifier(refresh_token=protege, session=None, pret=False)
    _jeton["valeur"], _jeton["expire"] = "", 0.0


def deconnecter() -> None:
    _modifier(refresh_token=None, session=None, pret=False)
    _jeton["valeur"], _jeton["expire"] = "", 0.0


def _rafraichir() -> str:
    jeton = _jeton_enregistre()
    if not jeton:
        raise ColabErreur("Connexion Google requise (Réglages → Colab).")
    reponse = _poster_formulaire(OAUTH_TOKEN, {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "refresh_token": jeton,
        "grant_type": "refresh_token",
    })
    acces = str(reponse.get("access_token", "") or "")
    if not acces:
        raise ColabErreur("Connexion Google expirée : reconnecte-toi dans Réglages → Colab.")
    _jeton["valeur"] = acces
    _jeton["expire"] = time.time() + max(60, int(reponse.get("expires_in", 3600)) - 120)
    return acces


def jeton_acces() -> str:
    with _verrou:
        if _jeton["valeur"] and time.time() < _jeton["expire"]:
            return _jeton["valeur"]
    acces = _rafraichir()
    return acces


# ----------------------------------------------------------------- MCP Colab
def _lire_reponse_http(texte: str) -> dict:
    """Accepte une reponse JSON simple ou un flux SSE (lignes `data:`)."""
    texte = (texte or "").strip()
    if not texte:
        raise ColabErreur("Réponse vide de l'API Colab.")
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
        raise ColabErreur("Réponse illisible de l'API Colab.")
    return dernier


def _requete_mcp(methode: str, params: dict | None = None,
                 timeout: float = 60, authentifie: bool = True) -> dict:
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
        entetes["Authorization"] = f"Bearer {jeton_acces()}"
        projet = projet_id()
        if projet:
            entetes["x-goog-user-project"] = projet
    requete = urllib.request.Request(
        MCP_URL, data=json.dumps(corps).encode("utf-8"), headers=entetes)
    try:
        with urllib.request.urlopen(requete, timeout=timeout) as reponse:
            message = _lire_reponse_http(reponse.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        if exc.code == 401:
            raise ColabErreur("Connexion Google refusée : reconnecte-toi dans Réglages → Colab.") from None
        if exc.code == 403:
            raise ColabErreur(
                "Google refuse l'accès (403). Vérifie l'ID de projet Google Cloud et que "
                "l'API Colab est activée pour ce projet.") from None
        if exc.code == 429:
            raise ColabErreur("Limite de requêtes Colab atteinte : réessaie dans un instant.") from None
        raise ColabErreur(f"Erreur Colab (HTTP {exc.code}) : {detail}") from None
    except OSError as exc:
        raise ColabErreur(f"Colab inaccessible (réseau) : {exc}") from None
    if "error" in message and message.get("error"):
        erreur = message["error"]
        texte = erreur.get("message") if isinstance(erreur, dict) else str(erreur)
        raise ColabErreur(f"Erreur Colab : {texte}")
    resultat = message.get("result")
    if not isinstance(resultat, dict):
        raise ColabErreur("Réponse Colab inattendue.")
    return resultat


def _texte_outil(resultat: dict) -> str:
    morceaux = []
    for bloc in resultat.get("content", []) or []:
        if isinstance(bloc, dict) and bloc.get("type") == "text":
            morceaux.append(str(bloc.get("text", "")))
    return "\n".join(morceaux).strip()


def appel_outil(nom: str, arguments: dict | None = None,
                timeout: float = 60) -> dict | str | list:
    """Appelle un outil MCP Colab et rend structuredContent (ou le texte)."""
    resultat = _requete_mcp("tools/call", {"name": nom, "arguments": arguments or {}},
                            timeout=timeout)
    if resultat.get("isError"):
        texte = _texte_outil(resultat) or "Erreur Colab inconnue."
        raise ColabErreur(texte[:600])
    if "structuredContent" in resultat and resultat["structuredContent"] is not None:
        return resultat["structuredContent"]
    texte = _texte_outil(resultat)
    if texte:
        try:
            return json.loads(texte)
        except ValueError:
            return texte
    return resultat


# ----------------------------------------------------------------- session Colab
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
        if (cle.get("variant") == "VARIANT_GPU" and cle.get("accelerator") == "T4"
                and cle.get("shape") == "SHAPE_STANDARD"):
            return cle
    raise ColabErreur("Aucun T4 gratuit n'est disponible pour ce compte Google. Réessaie plus tard.")


def etat_runtime() -> dict | None:
    """Rend l'etat du runtime Colab `sigma`, ou None s'il n'existe pas."""
    try:
        resultat = appel_outil("get_runtime", {"name": NOM_RUNTIME})
    except ColabErreur as exc:
        if "not found" in str(exc).lower() or "introuvable" in str(exc).lower():
            return None
        raise
    return resultat if isinstance(resultat, dict) else None


def _script_demarrage(cle_modele: str) -> str:
    modele = MODELES[cle_modele]
    return f"""#!/bin/bash
set -euo pipefail
D=/content/sigma
mkdir -p "$D"
cd "$D"
echo "Installation de llama.cpp..." > "$D/setup.log"
curl -fL --retry 3 -o llama.tar.gz "{URL_LLAMA}"
curl -fL --retry 3 -o cudart.tar.gz "{URL_CUDART}"
tar -xzf llama.tar.gz
tar -xzf cudart.tar.gz
LLAMA="$(find "$D" -type f -name llama-server | head -1)"
[ -n "$LLAMA" ]
chmod +x "$LLAMA"
LIB="$(dirname "$(find "$D" -type f -name 'libcudart.so*' | head -1)")"
echo "Telechargement du modele ({modele['fichier']})..." >> "$D/setup.log"
curl -fL --retry 5 -C - -o model.gguf "{modele['url']}"
echo "Demarrage du serveur..." >> "$D/setup.log"
export LD_LIBRARY_PATH="$LIB:$(dirname "$LLAMA"):${{LD_LIBRARY_PATH:-}}"
nohup "$LLAMA" -m model.gguf --host 127.0.0.1 --port 8080 -c 4096 -ngl 99 \\
    --alias {MODELE_SERVI} > "$D/llama.log" 2>&1 &
for i in $(seq 1 240); do
  if curl -sf http://127.0.0.1:8080/v1/models >/dev/null; then
    echo READY > "$D/status"
    exit 0
  fi
  sleep 2
done
echo "ERROR: le serveur ne repond pas" > "$D/status"
echo "ERROR: le serveur ne repond pas"
exit 1
"""


def executer(code: str, timeout: float = 200) -> dict:
    """Execute du Python dans la session Colab et rend stdout/result."""
    donnees = _lire()
    session = str(donnees.get("session", "") or "")
    if not session:
        raise ColabErreur("Aucune session Colab active : démarre-la dans Réglages → Colab.")
    resultat = appel_outil("execute_code", {
        "session": session,
        "code": code,
        "executionId": str(uuid.uuid4()),
    }, timeout=timeout)
    if isinstance(resultat, dict):
        erreur = resultat.get("executionError")
        if isinstance(erreur, dict) and (erreur.get("name") or erreur.get("value")):
            raise ColabErreur(
                f"Erreur dans la session Colab : {erreur.get('name', '')} "
                f"{erreur.get('value', '')}".strip())
        return resultat
    return {"stdout": str(resultat), "result": ""}


def demarrer(progression=None, session_attendue: str = "") -> None:
    """Cree le runtime T4 si besoin, installe le modele et demarre llama-server."""
    def dire(texte):
        if progression is not None:
            try:
                progression(texte)
            except Exception:
                pass

    if not connecte():
        raise ColabErreur("Connecte d'abord ton compte Google dans Réglages → Colab.")
    if not projet_id():
        raise ColabErreur(
            "Renseigne l'ID de projet Google Cloud (menu dans Réglages → Colab).")
    cle = modele_choisi()
    modele = MODELES[cle]
    dire("Vérification de l'abonnement Colab…")
    appel_outil("get_subscription")
    dire("Vérification du runtime T4…")
    runtime = etat_runtime()
    if runtime is None:
        dire("Recherche d'un T4 gratuit…")
        spec = choisir_spec(lister_specs())
        dire("Création de la session Colab gratuite (1 à 3 min)…")
        appelle = appel_outil("create_runtime", {
            "runtime": {"runtimeSpec": spec},
            "runtimeId": RUNTIME_ID,
            "requestId": str(uuid.uuid4()),
        }, timeout=580)
        if not isinstance(appelle, dict):
            raise ColabErreur("Création du runtime Colab impossible.")
    dire("Ouverture du noyau Python Colab…")
    session = appel_outil("create_session", {"parent": NOM_RUNTIME, "sessionId": SESSION_ID})
    nom = session.get("name") if isinstance(session, dict) else ""
    nom = nom or NOM_SESSION
    _modifier(session=nom, pret=False, modele=cle)
    script = _script_demarrage(cle)
    code = (
        "import base64, pathlib, subprocess\n"
        "d = pathlib.Path('/content/sigma')\n"
        "d.mkdir(parents=True, exist_ok=True)\n"
        f"(d / 'start.sh').write_bytes(base64.b64decode({base64.b64encode(script.encode()).decode()!r}))\n"
        "for nom in ('status', 'llama.log'):\n"
        "    p = d / nom\n"
        "    if p.exists(): p.unlink()\n"
        "subprocess.Popen(['bash', str(d / 'start.sh')], stdout=open(d / 'setup.log', 'ab'), "
        "stderr=subprocess.STDOUT, start_new_session=True)\n"
        "print('STARTED')\n"
    )
    executer(code, timeout=90)
    dire(f"Téléchargement de {modele['fichier']} et installation (plusieurs minutes)…")
    debut = time.monotonic()
    limite = 1500
    while time.monotonic() - debut < limite:
        if session_attendue and session_attendue() is False:
            return
        sortie = executer(
            "import pathlib\n"
            "p = pathlib.Path('/content/sigma/status')\n"
            "print(p.read_text() if p.exists() else '')\n", timeout=90)
        etat = str(sortie.get("stdout", "") or "").strip()
        if etat.startswith("READY"):
            break
        if etat.startswith("ERROR"):
            journal = executer(
                "import pathlib\n"
                "p = pathlib.Path('/content/sigma/setup.log')\n"
                "print(p.read_text()[-1200:] if p.exists() else '')\n", timeout=60)
            detail = str(journal.get("stdout", "") or "").strip()[-400:]
            raise ColabErreur(f"Échec du démarrage Colab : {etat}. {detail}".strip())
        minutes = int((time.monotonic() - debut) // 60)
        dire(f"Préparation en cours ({minutes} min) : téléchargement et chargement du modèle…")
        time.sleep(5)
    else:
        raise ColabErreur("La session Colab n'est pas prête après 25 minutes. Réessaie.")
    dire("Test du modèle…")
    test = executer(
        "import json, urllib.request\n"
        "req = urllib.request.Request('http://127.0.0.1:8080/v1/models')\n"
        "print(urllib.request.urlopen(req, timeout=20).read().decode()[:400])\n", timeout=60)
    if MODELE_SERVI not in str(test.get("stdout", "")):
        raise ColabErreur("Le serveur llama.cpp Colab répond, mais le modèle attendu est absent.")
    _modifier(pret=True, session=nom, modele=cle, quand=time.time())
    dire("Session Colab prête : Gemma 4 26B A4B répond.")


def arreter() -> None:
    """Libere la session Colab gratuite (supprime le runtime)."""
    try:
        if connecte():
            appel_outil("delete_runtime", {"name": NOM_RUNTIME, "allowMissing": True}, timeout=60)
    except ColabErreur:
        pass
    finally:
        _modifier(session=None, pret=False)


def _vider_session() -> None:
    _modifier(session=None, pret=False)


# ----------------------------------------------------------------- dialogue
def _normaliser_messages(messages) -> list[dict]:
    """Regroupe les consignes systeme et alterne user/assistant (comme sigma.pyw)."""
    systemes = []
    autres = []
    for m in messages:
        contenu = m.get("content") or ""
        if m.get("role") == "system":
            if contenu.strip():
                systemes.append(contenu)
            continue
        role = "assistant" if m.get("role") == "assistant" else "user"
        if autres and autres[-1]["role"] == role:
            autres[-1]["content"] += "\n\n" + contenu
        else:
            autres.append({"role": role, "content": contenu})
    sortie = []
    if systemes:
        sortie.append({"role": "system", "content": "\n\n".join(systemes)})
    sortie.extend(autres)
    return sortie


def _extraire_reponse(sortie: dict) -> str:
    """Lit la ligne SIGMA_REPONSE ou SIGMA_ERREUR ecrite par le code Colab."""
    texte = str(sortie.get("stdout", "") or "")
    for ligne in texte.splitlines():
        if ligne.startswith("SIGMA_REPONSE:"):
            try:
                contenu = json.loads(ligne[len("SIGMA_REPONSE:"):]).get("content", "")
                return str(contenu or "").strip()
            except ValueError:
                return ""
        if ligne.startswith("SIGMA_ERREUR:"):
            try:
                erreur = json.loads(ligne[len("SIGMA_ERREUR:"):]).get("erreur", "")
            except ValueError:
                erreur = ""
            raise ColabErreur(f"Le modèle Colab n'a pas répondu : {erreur or 'erreur inconnue'}")
    raise ColabErreur("Réponse du modèle Colab illisible.")


def demander(messages, stop=None, temperature: float = 0.4):
    """Genere la reponse du modele Colab (sans tunnel : passe par MCP Colab)."""
    if not session_prete():
        raise ColabErreur(
            "Session Colab non démarrée. Ouvre Réglages → Colab et clique sur "
            "« Démarrer la session Colab ».")
    charge = {
        "model": MODELE_SERVI,
        "messages": _normaliser_messages(messages),
        "max_tokens": 1500,
        "temperature": float(temperature),
        "stream": False,
    }
    code = (
        "import base64, json, urllib.request\n"
        f"p = json.loads(base64.b64decode({base64.b64encode(json.dumps(charge, ensure_ascii=False).encode()).decode()!r}))\n"
        "try:\n"
        "    req = urllib.request.Request('http://127.0.0.1:8080/v1/chat/completions',\n"
        "        data=json.dumps(p).encode(), headers={'Content-Type': 'application/json'})\n"
        "    with urllib.request.urlopen(req, timeout=280) as r:\n"
        "        d = json.load(r)\n"
        "    print('SIGMA_REPONSE:' + json.dumps({'content': d['choices'][0]['message']['content']}, ensure_ascii=False))\n"
        "except Exception as e:\n"
        "    print('SIGMA_ERREUR:' + json.dumps({'erreur': str(e)}, ensure_ascii=False))\n"
    )
    try:
        sortie = executer(code, timeout=320)
    except ColabErreur as exc:
        texte = str(exc).lower()
        if "not found" in texte or "n'existe" in texte or "arrêt" in texte:
            _vider_session()
            raise ColabErreur(
                "La session Colab s'est arrêtée. Relance-la dans Réglages → Colab.") from None
        raise
    if stop is not None and stop.is_set():
        return
    contenu = _extraire_reponse(sortie)
    for morceau in _decouper(contenu):
        if stop is not None and stop.is_set():
            return
        yield morceau


def _decouper(texte: str, taille: int = 180) -> list[str]:
    """Petits morceaux pour que l'interface s'affiche vite, comme un flux."""
    if not texte:
        return []
    morceaux = []
    courant = ""
    for mot in texte.split(" "):
        ajout = mot if not courant else " " + mot
        if courant and len(courant) + len(ajout) > taille:
            morceaux.append(courant)
            courant = mot
        else:
            courant += ajout
    if courant:
        morceaux.append(courant)
    return morceaux


def statut_texte() -> str:
    """Resume lisible pour la fenetre de reglages."""
    morceaux = []
    morceaux.append("Compte Google : " + ("connecté" if connecte() else "non connecté"))
    projet = projet_id()
    morceaux.append("Projet Google Cloud : " + (projet or "non renseigné"))
    morceaux.append("Session Colab : " + ("prête" if session_prete() else "arrêtée"))
    morceaux.append("Modèle : " + MODELES[modele_choisi()]["nom"])
    return " · ".join(morceaux)
