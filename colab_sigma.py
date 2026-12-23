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
import hashlib
import http.server
import json
import secrets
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
# Client "application de bureau" (le meme que google-colab-cli). La page de
# redirection distante sdk.cloud.google.com est refusee par Google
# (redirect_uri_mismatch) : on utilise une adresse locale 127.0.0.1, autorisee
# pour ce type de client sans enregistrement.
CLIENT_ID = "764086051850-6qr4p6gpi6hn506pt8ejuq83di341hur.apps.googleusercontent.com"
CLIENT_SECRET = "***REMOVED***"
CLIENT_ID_DEFAUT = CLIENT_ID
CLIENT_SECRET_DEFAUT = CLIENT_SECRET
SCOPE_COLAB = "https://www.googleapis.com/auth/colaboratory"
SCOPE_CLOUD = "https://www.googleapis.com/auth/cloud-platform"
SCOPE_DRIVE = "https://www.googleapis.com/auth/drive.file"
# Connexion simple : seulement ce qu'il faut pour une session Colab.
SCOPES_CONNEXION = (
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    SCOPE_COLAB,
)
# Connexion etendue (bouton automatique) : creation du projet et cache Drive.
SCOPES = SCOPES_CONNEXION + (SCOPE_CLOUD, SCOPE_DRIVE)
DRIVE_SCOPES = (SCOPE_DRIVE,)
RESSOURCE_PROJETS = "https://cloudresourcemanager.googleapis.com/v1/projects"
RESSOURCE_SERVICES = "https://serviceusage.googleapis.com/v1"
DRIVE_API = "https://www.googleapis.com/drive/v3/files"
DRIVE_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"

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


def _client_oauth() -> tuple[str, str]:
    """Client OAuth actif : celui de l'utilisateur s'il est defini, sinon le client public."""
    donnees = _lire()
    identifiant = str(donnees.get("client_id", "") or "").strip()
    secret_chiffre = str(donnees.get("client_secret", "") or "")
    if identifiant and secret_chiffre:
        try:
            secret = securite.reveler(secret_chiffre)
        except Exception:
            secret = ""
        if secret:
            return identifiant, secret
    return CLIENT_ID, CLIENT_SECRET


def client_personnel() -> bool:
    return _client_oauth()[0] != CLIENT_ID_DEFAUT


def definir_client_oauth(client_id: str, client_secret: str) -> None:
    """Enregistre un client OAuth "application de bureau" personnel (ou l'efface)."""
    identifiant = (client_id or "").strip()
    secret = (client_secret or "").strip()
    if not identifiant and not secret:
        _modifier(client_id=None, client_secret=None, refresh_token=None, session=None, pret=False)
        _jeton["valeur"], _jeton["expire"] = "", 0.0
        return
    if not identifiant or not secret:
        raise ColabErreur("Renseigne l'identifiant client ET le secret client.")
    if "apps.googleusercontent.com" not in identifiant:
        raise ColabErreur("L'identifiant client Google se termine par .apps.googleusercontent.com.")
    protege = securite.proteger(secret)
    _modifier(client_id=identifiant, client_secret=protege,
              refresh_token=None, session=None, pret=False)
    _jeton["valeur"], _jeton["expire"] = "", 0.0


def cache_drive_actif() -> bool:
    """Vrai si le modele doit etre garde dans le Google Drive de l'utilisateur."""
    return bool(_lire().get("cache_drive", True))


def definir_cache_drive(actif: bool) -> None:
    _modifier(cache_drive=bool(actif))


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
_etat_oauth = {
    "serveur": None,
    "thread": None,
    "redirect": "",
    "state": "",
    "verifier": "",
    "code": "",
    "erreur": "",
    "verrou": threading.Lock(),
}


def _base64url(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode("ascii")


def defi_pkce(verifier: str) -> str:
    return _base64url(hashlib.sha256(verifier.encode("ascii")).digest())


class _RetourOAuth(http.server.BaseHTTPRequestHandler):
    """Recoit le code d'autorisation sur 127.0.0.1 apres l'accord Google."""

    def do_GET(self):
        requete = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(requete.query)
        with _etat_oauth["verrou"]:
            attendu = str(_etat_oauth.get("state") or "")
            recu = str((params.get("state") or [""])[0] or "")
            code = ""
            erreur = ""
            if attendu and recu == attendu:
                code = str((params.get("code") or [""])[0] or "")
                erreur = str((params.get("error") or [""])[0] or "")
                if code:
                    _etat_oauth["code"] = code
                    _etat_oauth["erreur"] = ""
                elif erreur:
                    _etat_oauth["erreur"] = (
                        erreur if erreur != "access_denied"
                        else "Autorisation refusee dans le navigateur.")
            elif recu:
                code = "__state_invalide__"
        if code == "__state_invalide__":
            texte = "Lien de connexion invalide. Reessaie depuis Sigma."
            statut = 400
        elif code:
            texte = "Sigma est connecte a Google. Tu peux fermer cet onglet."
            statut = 200
        elif erreur:
            texte = "Connexion Google refusee. Tu peux fermer cet onglet et reessayer dans Sigma."
            statut = 400
        else:
            texte = "En attente de l'accord Google..."
            statut = 400
        corps = ("<!doctype html><html lang=\"fr\"><meta charset=\"utf-8\">"
                 f"<title>Sigma</title><p>{texte}</p></html>").encode("utf-8")
        self.send_response(statut)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *args):
        pass


def _demarrer_serveur_oauth() -> str:
    """Ouvre le serveur local d'attente et rend l'URI de redirection."""
    with _etat_oauth["verrou"]:
        serveur = _etat_oauth.get("serveur")
        if serveur is None:
            serveur = http.server.HTTPServer(("127.0.0.1", 0), _RetourOAuth)
            serveur.daemon_threads = True
            _etat_oauth["serveur"] = serveur
            _etat_oauth["redirect"] = f"http://127.0.0.1:{serveur.server_port}"
            fil = threading.Thread(
                target=serveur.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
            fil.start()
            _etat_oauth["thread"] = fil
        _etat_oauth["code"] = ""
        _etat_oauth["erreur"] = ""
        _etat_oauth["state"] = secrets.token_urlsafe(24)
        _etat_oauth["verifier"] = _base64url(secrets.token_bytes(48))
        return str(_etat_oauth["redirect"])


def arreter_attente_oauth() -> None:
    with _etat_oauth["verrou"]:
        serveur = _etat_oauth.get("serveur")
        _etat_oauth["serveur"] = None
        _etat_oauth["thread"] = None
        _etat_oauth["redirect"] = ""
        _etat_oauth["state"] = ""
        _etat_oauth["verifier"] = ""
        _etat_oauth["code"] = ""
        _etat_oauth["erreur"] = ""
    if serveur is not None:
        try:
            serveur.shutdown()
        except Exception:
            pass
        try:
            serveur.server_close()
        except Exception:
            pass


def code_oauth() -> str:
    with _etat_oauth["verrou"]:
        return str(_etat_oauth["code"] or "")


def erreur_oauth() -> str:
    with _etat_oauth["verrou"]:
        return str(_etat_oauth["erreur"] or "")


def effacer_code_oauth() -> None:
    with _etat_oauth["verrou"]:
        _etat_oauth["code"] = ""
        _etat_oauth["erreur"] = ""


def url_connexion(etendu: bool = False) -> str:
    redirect = _demarrer_serveur_oauth()
    with _etat_oauth["verrou"]:
        state = str(_etat_oauth["state"])
        challenge = defi_pkce(str(_etat_oauth["verifier"]))
    client_id, _secret = _client_oauth()
    params = {
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": " ".join(SCOPES if etendu else SCOPES_CONNEXION),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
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
    with _etat_oauth["verrou"]:
        redirect = str(_etat_oauth.get("redirect") or "")
        verifier = str(_etat_oauth.get("verifier") or "")
    if not redirect:
        redirect = _demarrer_serveur_oauth()
        with _etat_oauth["verrou"]:
            verifier = str(_etat_oauth.get("verifier") or "")
    client_id, client_secret = _client_oauth()
    champs = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
    }
    if verifier:
        champs["code_verifier"] = verifier
    try:
        reponse = _poster_formulaire(OAUTH_TOKEN, champs)
    finally:
        arreter_attente_oauth()
    jeton = str(reponse.get("refresh_token", "") or "")
    if not jeton:
        raise ColabErreur("Google n'a pas renvoyé de jeton. Réessaie la connexion.")
    protege = securite.proteger(jeton) if jeton else ""
    scopes_accordes = str(reponse.get("scope", "") or "").strip()
    _modifier(refresh_token=protege, session=None, pret=False,
              scopes=scopes_accordes or None)
    _jeton["valeur"], _jeton["expire"] = "", 0.0


def scopes_etendus() -> bool:
    """Vrai si le jeton permet de creer le projet Cloud et d'utiliser Drive."""
    donnees = _lire()
    if "scopes" not in donnees:
        return True
    accordes = set(str(donnees.get("scopes", "") or "").split())
    return SCOPE_CLOUD in accordes and SCOPE_DRIVE in accordes


def deconnecter() -> None:
    _modifier(refresh_token=None, session=None, pret=False)
    _jeton["valeur"], _jeton["expire"] = "", 0.0


def _rafraichir() -> str:
    jeton = _jeton_enregistre()
    if not jeton:
        raise ColabErreur("Connexion Google requise (Réglages → Colab).")
    client_id, client_secret = _client_oauth()
    reponse = _poster_formulaire(OAUTH_TOKEN, {
        "client_id": client_id,
        "client_secret": client_secret,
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


# ----------------------------------------------------------------- Google Cloud / Drive
def _google_requete(methode: str, url: str, corps: dict | None = None,
                    timeout: float = 90, entetes: dict | None = None):
    """Appel REST Google authentifie (projet, API, Drive)."""
    entetes_base = {"Authorization": f"Bearer {jeton_acces()}", "User-Agent": "Sigma/0.0.5"}
    if entetes:
        entetes_base.update(entetes)
    charge = None
    if corps is not None:
        charge = json.dumps(corps).encode("utf-8")
        entetes_base.setdefault("Content-Type", "application/json")
    requete = urllib.request.Request(url, data=charge, headers=entetes_base, method=methode)
    try:
        with urllib.request.urlopen(requete, timeout=timeout) as reponse:
            brut = reponse.read().decode("utf-8", "replace")
            entetes_reponse = reponse.headers
        return (json.loads(brut) if brut.strip() else {}), entetes_reponse
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        bas = detail.lower()
        if exc.code == 401:
            raise ColabErreur("Connexion Google refusée ou expirée : reconnecte-toi.") from None
        if exc.code == 403 and ("scope" in bas or "insufficient" in bas or "permission" in bas):
            raise ColabErreur(
                "Autorisation Google insuffisante : clique sur « Se connecter avec Google » "
                "pour accepter les autorisations (projet Google Cloud et Drive).") from None
        if exc.code == 403:
            raise ColabErreur(
                "Google refuse l'accès (403). Vérifie que l'API Colab est activée pour le "
                "projet Google Cloud, ou reconnecte ton compte.") from None
        if exc.code == 404:
            raise ColabErreur("Ressource Google introuvable (404).") from None
        if exc.code == 409:
            raise ColabErreur("Ce projet Google Cloud existe déjà : réessaie.") from None
        raise ColabErreur(f"Erreur Google (HTTP {exc.code}) : {detail}") from None
    except OSError as exc:
        raise ColabErreur(f"Google inaccessible (réseau) : {exc}") from None


def _attendre_operation(url: str, timeout: float = 120) -> dict:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout:
        donnees, _ = _google_requete("GET", url)
        if donnees.get("done"):
            erreur = donnees.get("error")
            if erreur:
                message = erreur.get("message", "") if isinstance(erreur, dict) else str(erreur)
                raise ColabErreur(f"Opération Google en échec : {message}")
            return donnees
        time.sleep(2)
    raise ColabErreur("Google met trop de temps à répondre (opération en attente).")


def creer_projet_colab(progression=None) -> str:
    """Cree un projet Google Cloud gratuit dedie a Sigma Colab."""
    identifiant = "sigma-colab-" + uuid.uuid4().hex[:8]
    if progression:
        progression("Création du projet Google Cloud (gratuit)…")
    donnees, _ = _google_requete(
        "POST", RESSOURCE_PROJETS,
        {"name": "Sigma Colab", "projectId": identifiant})
    nom = str(donnees.get("name", "") or "")
    if nom:
        _attendre_operation(
            f"https://cloudresourcemanager.googleapis.com/v1/{nom}", timeout=120)
    return identifiant


def projets_existants() -> list[str]:
    donnees, _ = _google_requete(
        "GET", RESSOURCE_PROJETS + "?filter=lifecycleState:ACTIVE&pageSize=50")
    sortie = []
    for projet in donnees.get("projects", []) or []:
        pid = str(projet.get("projectId", "") or "")
        if pid:
            sortie.append(pid)
    return sortie


def activer_api_colab(projet: str, progression=None) -> None:
    if progression:
        progression(f"Activation de l'API Colab sur le projet {projet}…")
    donnees, _ = _google_requete(
        "POST",
        f"{RESSOURCE_SERVICES}/projects/{projet}/services/colaboratory.googleapis.com:enable",
        {})
    nom = str(donnees.get("name", "") or "")
    if nom:
        _attendre_operation(f"{RESSOURCE_SERVICES}/{nom}", timeout=120)


def configurer_automatiquement(progression=None) -> str:
    """Cree un projet Google Cloud, active l'API Colab et enregistre son ID."""
    def dire(texte):
        if progression:
            progression(texte)

    if not connecte():
        raise ColabErreur("Connecte d'abord ton compte Google.")
    if not scopes_etendus():
        raise ColabErreur(
            "La connexion simple ne donne pas accès à Google Cloud. Clique sur "
            "« Se connecter avec Google » puis accepte les autorisations demandées, "
            "ou crée le projet et l'API Colab à la main avec les liens ci-dessus.")
    projet = ""
    try:
        projet = creer_projet_colab(progression)
    except ColabErreur as creation:
        # Repli : reutiliser un projet actif existant si la creation est refusee.
        dire("Création directe impossible, recherche d'un projet existant…")
        try:
            existants = projets_existants()
        except ColabErreur:
            existants = []
        if not existants:
            raise ColabErreur(
                f"{creation} Utilise les liens ci-dessus pour créer le projet et activer "
                "l'API à la main, puis colle l'ID du projet.") from None
        projet = existants[0]
    try:
        activer_api_colab(projet, progression)
    except ColabErreur as exc:
        # L'activation peut demander quelques secondes juste apres la creation.
        for _ in range(3):
            time.sleep(3)
            try:
                activer_api_colab(projet)
                break
            except ColabErreur:
                continue
        else:
            raise ColabErreur(
                f"Activation automatique de l'API Colab impossible ({exc}). Ouvre le lien "
                "d'activation, sélectionne le projet, puis clique sur Activer.") from None
    definir_projet(projet)
    dire(f"Projet Google Cloud prêt : {projet}")
    return projet


def drive_trouver_modele(cle_modele: str) -> str:
    """Cherche le GGUF dans le dossier prive appDataFolder du Drive."""
    modele = MODELES[cle_modele]
    requete = urllib.parse.urlencode({
        "spaces": "appDataFolder",
        "q": f"name = '{modele['fichier']}'",
        "fields": "files(id,name,size)",
        "pageSize": "10",
    })
    donnees, _ = _google_requete("GET", f"{DRIVE_API}?{requete}", timeout=60)
    for fichier in donnees.get("files", []) or []:
        if fichier.get("name") == modele["fichier"] and fichier.get("id"):
            return str(fichier["id"])
    return ""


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
                raise ColabErreur("Connexion Google refusée : reconnecte-toi dans Réglages → Colab.") from None
            if exc.code == 403:
                raise ColabErreur(
                    "Google refuse l'accès (403). Vérifie l'ID de projet Google Cloud et que "
                    "l'API Colab est activée pour ce projet.") from None
            if exc.code == 429:
                raise ColabErreur(
                    "Google limite temporairement les requêtes Colab. Réessaie dans une minute.") from None
            raise ColabErreur(f"Erreur Colab (HTTP {exc.code}) : {detail}") from None
        except OSError as exc:
            raise ColabErreur(f"Colab inaccessible (réseau) : {exc}") from None
    else:
        raise ColabErreur(
            "Google limite temporairement les requêtes Colab. Réessaie dans une minute.")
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


def _script_upload(jeton: str, cle_modele: str) -> str:
    """Script Python execute dans Colab : envoi resumable du GGUF vers appDataFolder."""
    modele = MODELES[cle_modele]
    jeton_b64 = base64.b64encode(jeton.encode()).decode()
    return f'''import base64, json, os, time, urllib.request
TOKEN = base64.b64decode("{jeton_b64}").decode()
NOM = "{modele['fichier']}"
SRC = "/content/sigma/model.gguf"
taille = os.path.getsize(SRC)
req = urllib.request.Request(
    "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable",
    data=json.dumps({{"name": NOM, "parents": ["appDataFolder"]}}).encode(),
    headers={{"Authorization": "Bearer " + TOKEN,
             "Content-Type": "application/json; charset=UTF-8",
             "X-Upload-Content-Type": "application/octet-stream",
             "X-Upload-Content-Length": str(taille)}}, method="POST")
loc = urllib.request.urlopen(req, timeout=60).headers["Location"]
pos = 0
bloc = 50 * 1024 * 1024
with open(SRC, "rb") as f:
    while pos < taille:
        f.seek(pos)
        donnees = f.read(min(bloc, taille - pos))
        for essai in range(4):
            try:
                req = urllib.request.Request(loc, data=donnees, method="PUT", headers={{
                    "Authorization": "Bearer " + TOKEN,
                    "Content-Range": f"bytes {{pos}}-{{pos + len(donnees) - 1}}/{{taille}}",
                    "Content-Length": str(len(donnees))}})
                urllib.request.urlopen(req, timeout=300).read()
                break
            except Exception:
                if essai == 3:
                    raise
                time.sleep(3 * (essai + 1))
        pos += len(donnees)
print("UPLOADED")
'''


def _script_demarrage(cle_modele: str, jeton: str = "", drive_id: str = "",
                      sauvegarder: bool = False) -> str:
    modele = MODELES[cle_modele]
    if drive_id and jeton:
        telechargement = (
            'echo "Telechargement du modele depuis Google Drive..." >> "$D/setup.log"\n'
            f'curl -fsSL --retry 3 -H "Authorization: Bearer {jeton}" -o model.gguf '
            f'"https://www.googleapis.com/drive/v3/files/{drive_id}?alt=media" >> "$D/setup.log" 2>&1\n'
        )
    else:
        sauvegarde = ""
        if sauvegarder and jeton:
            script = base64.b64encode(_script_upload(jeton, cle_modele).encode()).decode()
            sauvegarde = (
                'echo "Sauvegarde du modele sur Google Drive..." >> "$D/setup.log"\n'
                f'echo {script} | base64 -d > "$D/drive_upload.py"\n'
                'python3 "$D/drive_upload.py" >> "$D/setup.log" 2>&1 '
                '|| echo "ATTENTION: sauvegarde Drive impossible" >> "$D/setup.log"\n'
                'rm -f "$D/drive_upload.py"\n'
            )
        telechargement = (
            f'echo "Telechargement du modele ({modele["fichier"]})..." >> "$D/setup.log"\n'
            f'curl -fsSL --retry 5 -C - -o model.gguf "{modele["url"]}" >> "$D/setup.log" 2>&1\n'
            + sauvegarde
        )
    return f"""#!/bin/bash
set -euo pipefail
D=/content/sigma
mkdir -p "$D"
cd "$D"
trap 'echo "ERROR: echec du demarrage (ligne $LINENO)" > "$D/status"' ERR
echo "Installation de llama.cpp..." > "$D/setup.log"
curl -fsSL --retry 3 -o llama.tar.gz "{URL_LLAMA}" >> "$D/setup.log" 2>&1
curl -fsSL --retry 3 -o cudart.tar.gz "{URL_CUDART}" >> "$D/setup.log" 2>&1
tar -xzf llama.tar.gz
tar -xzf cudart.tar.gz
LLAMA="$(find "$D" -type f -name llama-server | head -1)"
[ -n "$LLAMA" ]
chmod +x "$LLAMA"
LIB="$(dirname "$(find "$D" -type f -name 'libcudart.so*' | head -1)")"
{telechargement}echo "Demarrage du serveur..." >> "$D/setup.log"
export LD_LIBRARY_PATH="$LIB:$(dirname "$LLAMA"):${{LD_LIBRARY_PATH:-}}"
nohup "$LLAMA" -m model.gguf --host 127.0.0.1 --port 8080 -c 4096 -ngl 99 \\
    --alias {MODELE_SERVI} > "$D/llama.log" 2>&1 &
PID=$!
for i in $(seq 1 600); do
  if curl -sf http://127.0.0.1:8080/v1/models >/dev/null; then
    echo READY > "$D/status"
    exit 0
  fi
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "ERROR: llama-server s'est arrete" > "$D/status"
    echo "--- llama.log ---" >> "$D/setup.log"
    tail -n 30 "$D/llama.log" >> "$D/setup.log" 2>/dev/null || true
    exit 1
  fi
  sleep 2
done
echo "ERROR: le serveur ne repond pas apres 20 minutes" > "$D/status"
echo "--- llama.log ---" >> "$D/setup.log"
tail -n 30 "$D/llama.log" >> "$D/setup.log" 2>/dev/null || true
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
    cache = cache_drive_actif() and scopes_etendus()
    drive_id, jeton_drive = "", ""
    if cache:
        dire("Recherche du modèle sur Google Drive…")
        drive_id = drive_trouver_modele(cle)
        if drive_id:
            jeton_drive = jeton_acces()
            dire("Modèle trouvé sur Google Drive : téléchargement rapide…")
        else:
            dire("Modèle absent de Google Drive : téléchargement depuis Hugging Face…")
    script = _script_demarrage(cle, jeton_drive, drive_id, bool(cache and not drive_id))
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
    if cache and not drive_id:
        dire("Le modèle sera ensuite sauvegardé sur Google Drive pour les prochaines sessions.")
    debut = time.monotonic()
    limite = 2400
    while time.monotonic() - debut < limite:
        if session_attendue and session_attendue() is False:
            return
        try:
            sortie = executer(
                "import pathlib\n"
                "p = pathlib.Path('/content/sigma/status')\n"
                "print(p.read_text() if p.exists() else '')\n", timeout=90)
        except ColabErreur as exc:
            if "limite" in str(exc).lower() or "429" in str(exc):
                dire("Google limite les requêtes Colab : nouvelle tentative dans 30 s…")
                time.sleep(30)
                continue
            raise
        etat = str(sortie.get("stdout", "") or "").strip()
        if etat.startswith("READY"):
            break
        if etat.startswith("ERROR"):
            journal = executer(
                "import pathlib\n"
                "d = pathlib.Path('/content/sigma')\n"
                "for nom in ('setup.log', 'llama.log'):\n"
                "    p = d / nom\n"
                "    print('--- ' + nom + ' ---')\n"
                "    print(p.read_text(errors='replace')[-1500:] if p.exists() else '(absent)')\n", timeout=60)
            detail = str(journal.get("stdout", "") or "").strip()[-900:]
            raise ColabErreur(f"Échec du démarrage Colab : {etat}. {detail}".strip())
        minutes = int((time.monotonic() - debut) // 60)
        dire(f"Préparation en cours ({minutes} min) : téléchargement et chargement du modèle…")
        time.sleep(15)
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
    morceaux.append("Cache Google Drive : " + ("activé" if cache_drive_actif() else "désactivé"))
    morceaux.append("Modèle : " + MODELES[modele_choisi()]["nom"])
    return " · ".join(morceaux)
