"""Authentication OAuth Google et configuration Cloud/Drive pour Colab."""

from __future__ import annotations
import journal

import base64
import hashlib
import http.server
import json
import os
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
OAUTH_AUTH_CLI = "https://accounts.google.com/o/oauth2/auth"
OAUTH_TOKEN = "https://oauth2.googleapis.com/token"
# Client par defaut : celui de google-colab-cli (l'outil officiel de Google).
# Sigma suit exactement son parcours : page de redirection Google qui affiche un
# code a coller, avec token_usage=remote et toutes les permissions d'un coup.
# Un client OAuth personnel utilise au contraire une adresse locale 127.0.0.1.
CLIENT_ID = "764086051850-6qr4p6gpi6hn506pt8ejuq83di341hur.apps.googleusercontent.com"
CLIENT_ID_DEFAUT = CLIENT_ID
# Le secret client n'est jamais ecrit dans le code source. Ordre de lecture :
# variable d'environnement, puis coffre local (.colab.json, chiffre par
# securite.proteger : ML-KEM + DPAPI). Absent : erreur claire a la connexion.
VARIABLE_SECRET = "SIGMA_COLAB_CLIENT_SECRET"
CLE_COFFRE_SECRET = "secret_client_defaut"
MANQUE_SECRET = (
    "Secret client Google absent. Définis la variable d'environnement "
    f"{VARIABLE_SECRET} ou enregistre ton propre client OAuth dans Réglages → Colab."
)
SCOPE_COLAB = "https://www.googleapis.com/auth/colaboratory"
SCOPE_CLOUD = "https://www.googleapis.com/auth/cloud-platform"
SCOPE_DRIVE = "https://www.googleapis.com/auth/drive.file"
SCOPES = (
    "openid",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/userinfo.email",
    SCOPE_CLOUD,
    SCOPE_COLAB,
    SCOPE_DRIVE,
)
REDIRECTION_DISTANTE = "https://sdk.cloud.google.com/applicationdefaultauthcode.html"
# Port fixe pour un client OAuth personnel : l'adresse a autoriser ne change jamais.
PORT_OAUTH = 8765
REDIRECTION_LOCALE = f"http://127.0.0.1:{PORT_OAUTH}"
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
# Le port 8080 est deja occupe sur les machines Colab.
PORT_LLAMA = 8642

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
        "url": (
            "https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/"
            "gemma-4-26B-A4B-it-UD-IQ3_XXS.gguf"
        ),
        "go": 11.4,
        "contexte": 8192,
    },
    "gemma-4-26b-a4b-q4": {
        "nom": "Gemma 4 26B A4B · UD-IQ4_XS (13,6 Go)",
        "note": "meilleure qualité, mais très serré sur le T4 (risque de manque de mémoire)",
        "fichier": "gemma-4-26B-A4B-it-UD-IQ4_XS.gguf",
        "url": (
            "https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/"
            "gemma-4-26B-A4B-it-UD-IQ4_XS.gguf"
        ),
        "go": 13.6,
        "contexte": 4096,
    },
}
MODELE_DEFAUT = "gemma-4-26b-a4b"

LIEN_PROJET = "https://console.cloud.google.com/projectcreate"
LIEN_API = "https://console.cloud.google.com/apis/api/colaboratory.googleapis.com"

_verrou = threading.Lock()
_verrou_demarrage = threading.Lock()
JETONS_MAX = 1500
_jeton = {"valeur": "", "expire": 0.0}


class ColabErreur(Exception):
    """Erreur lisible du mode Colab."""


class ColabReseau(ColabErreur):
    """Panne passagere (reseau ou serveur Google) : une lecture peut etre retentee."""


class ProjetRefuse(ColabErreur):
    """Le compte connecte n'a pas le droit d'utiliser le projet Google Cloud."""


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


def _secret_client_defaut() -> str:
    """Secret du client Google par defaut : variable d'environnement, puis coffre local."""
    env = str(os.environ.get(VARIABLE_SECRET, "") or "").strip()
    if env:
        return env
    protege = str(_lire().get(CLE_COFFRE_SECRET, "") or "")
    if not protege:
        return ""
    try:
        return securite.reveler(protege).strip()
    except Exception:
        return ""


def definir_secret_client_defaut(secret: str) -> None:
    """Range (ou efface) le secret du client Google par defaut dans le coffre local."""
    secret = (secret or "").strip()
    if not secret:
        _modifier(**{CLE_COFFRE_SECRET: None})
        return
    _modifier(**{CLE_COFFRE_SECRET: securite.proteger(secret)})


def _client_personnel_enregistre() -> tuple[str, str]:
    donnees = _lire()
    identifiant = str(donnees.get("client_id", "") or "").strip()
    secret_chiffre = str(donnees.get("client_secret", "") or "")
    if not (identifiant and secret_chiffre):
        return "", ""
    try:
        secret = securite.reveler(secret_chiffre)
    except Exception:
        secret = ""
    return (identifiant, secret) if secret else ("", "")


def _client_oauth() -> tuple[str, str]:
    """Client OAuth actif : celui de l'utilisateur s'il est defini, sinon le client public."""
    identifiant, secret = _client_personnel_enregistre()
    if identifiant and secret:
        return identifiant, secret
    secret = _secret_client_defaut()
    if not secret:
        raise ColabErreur(MANQUE_SECRET)
    return CLIENT_ID, secret


def client_personnel() -> bool:
    identifiant, secret = _client_personnel_enregistre()
    return bool(identifiant and secret and identifiant != CLIENT_ID_DEFAUT)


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
    _modifier(
        client_id=identifiant, client_secret=protege, refresh_token=None, session=None, pret=False
    )
    _jeton["valeur"], _jeton["expire"] = "", 0.0


def cache_drive_actif() -> bool:
    """Vrai si le modele doit etre garde dans le Google Drive de l'utilisateur."""
    return bool(_lire().get("cache_drive", False))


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
                        erreur
                        if erreur != "access_denied"
                        else "Autorisation refusee dans le navigateur."
                    )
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
        corps = (
            '<!doctype html><html lang="fr"><meta charset="utf-8">'
            f"<title>Sigma</title><p>{texte}</p></html>"
        ).encode("utf-8")
        self.send_response(statut)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *args):
        pass


class _ServeurOAuth(http.server.HTTPServer):
    # Sous Windows, la reutilisation d'adresse laisserait deux programmes sur le meme port.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def _demarrer_serveur_oauth() -> str:
    """Ouvre le serveur local d'attente et rend l'URI de redirection."""
    with _etat_oauth["verrou"]:
        serveur = _etat_oauth.get("serveur")
        if serveur is None:
            try:
                serveur = _ServeurOAuth(("127.0.0.1", PORT_OAUTH), _RetourOAuth)
            except OSError:
                raise ColabErreur(
                    f"Le port {PORT_OAUTH} est déjà utilisé : ferme l'autre fenêtre de Sigma "
                    "(ou le programme qui l'occupe), puis réessaie."
                ) from None
            _etat_oauth["serveur"] = serveur
            _etat_oauth["redirect"] = REDIRECTION_LOCALE
            fil = threading.Thread(
                target=serveur.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True
            )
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
        except Exception as exc:
            journal.exception("colab_oauth_arret", exc)
        try:
            serveur.server_close()
        except Exception as exc:
            journal.exception("colab_oauth_fermeture", exc)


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


def url_connexion() -> str:
    if client_personnel():
        redirect = _demarrer_serveur_oauth()
    else:
        arreter_attente_oauth()
        redirect = REDIRECTION_DISTANTE
        with _etat_oauth["verrou"]:
            _etat_oauth["redirect"] = redirect
            _etat_oauth["state"] = secrets.token_urlsafe(24)
            _etat_oauth["verifier"] = _base64url(secrets.token_bytes(48))
    with _etat_oauth["verrou"]:
        state = str(_etat_oauth["state"])
        challenge = defi_pkce(str(_etat_oauth["verifier"]))
    client_id, _secret = _client_oauth()
    params = {
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if redirect == REDIRECTION_DISTANTE:
        params["token_usage"] = "remote"
    # Le client par defaut utilise exactement la meme page que google-colab-cli.
    page = OAUTH_AUTH if client_personnel() else OAUTH_AUTH_CLI
    return page + "?" + urllib.parse.urlencode(params)


def _poster_formulaire(url: str, champs: dict, timeout: float = 30) -> dict:
    donnees = urllib.parse.urlencode(champs).encode("utf-8")
    requete = urllib.request.Request(
        url,
        data=donnees,
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "Sigma/0.0.5"},
    )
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
    if not redirect or not verifier:
        raise ColabErreur("Ce code n'est plus valable : clique à nouveau sur « Se connecter ».")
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
    # En cas d'echec (code mal colle), on garde la tentative pour pouvoir recoller.
    reponse = _poster_formulaire(OAUTH_TOKEN, champs)
    arreter_attente_oauth()
    jeton = str(reponse.get("refresh_token", "") or "")
    if not jeton:
        raise ColabErreur("Google n'a pas renvoyé de jeton. Réessaie la connexion.")
    protege = securite.proteger(jeton)
    scopes_accordes = str(reponse.get("scope", "") or "").strip()
    _modifier(refresh_token=protege, session=None, pret=False, scopes=scopes_accordes or None)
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
    reponse = _poster_formulaire(
        OAUTH_TOKEN,
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": jeton,
            "grant_type": "refresh_token",
        },
    )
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


def _google_requete(
    methode: str,
    url: str,
    corps: dict | None = None,
    timeout: float = 90,
    entetes: dict | None = None,
    quota: bool = False,
):
    """Appel REST Google authentifie (projet, API, Drive)."""
    entetes_base = {"Authorization": f"Bearer {jeton_acces()}", "User-Agent": "Sigma/0.0.5"}
    if entetes:
        entetes_base.update(entetes)
    if quota and projet_id():
        entetes_base["x-goog-user-project"] = projet_id()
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
                "pour accepter les autorisations (projet Google Cloud et Drive)."
            ) from None
        if exc.code == 403:
            raise ColabErreur(
                "Google refuse l'accès (403). Vérifie que l'API Colab est activée pour le "
                "projet Google Cloud, ou reconnecte ton compte."
            ) from None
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
        "POST", RESSOURCE_PROJETS, {"name": "Sigma Colab", "projectId": identifiant}
    )
    nom = str(donnees.get("name", "") or "")
    if nom:
        _attendre_operation(f"https://cloudresourcemanager.googleapis.com/v1/{nom}", timeout=120)
    return identifiant


def projets_existants() -> list[str]:
    donnees, _ = _google_requete(
        "GET", RESSOURCE_PROJETS + "?filter=lifecycleState:ACTIVE&pageSize=50"
    )
    sortie = []
    for projet in donnees.get("projects", []) or []:
        pid = str(projet.get("projectId", "") or "")
        if pid:
            sortie.append(pid)
    return sortie


def activer_api_colab(
    projet: str, progression=None, service: str = "colaboratory.googleapis.com"
) -> None:
    if progression:
        nom_api = "Colab" if service.startswith("colab") else "Drive"
        progression(f"Activation de l'API {nom_api} sur le projet {projet}…")
    donnees, _ = _google_requete(
        "POST", f"{RESSOURCE_SERVICES}/projects/{projet}/services/{service}:enable", {}
    )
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
            "ou crée le projet et l'API Colab à la main avec les liens ci-dessus."
        )
    # Ne jamais creer un nouveau projet a chaque clic : Google limite leur nombre.
    projet = projet_id()
    if not projet:
        try:
            projet = next((p for p in projets_existants() if p.startswith("sigma-colab-")), "")
        except ColabErreur:
            projet = ""
    try:
        projet = projet or creer_projet_colab(progression)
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
                "l'API à la main, puis colle l'ID du projet."
            ) from None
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
                "d'activation, sélectionne le projet, puis clique sur Activer."
            ) from None
    definir_projet(projet)
    dire(f"Projet Google Cloud prêt : {projet}")
    return projet


def drive_trouver_modele(cle_modele: str) -> str:
    """Cherche le GGUF que Sigma a lui-meme envoye sur le Drive (permission drive.file)."""
    modele = MODELES[cle_modele]
    requete = urllib.parse.urlencode(
        {
            "q": f"name = '{modele['fichier']}' and trashed = false",
            "fields": "files(id,name,size)",
            "pageSize": "10",
        }
    )
    donnees, _ = _google_requete("GET", f"{DRIVE_API}?{requete}", timeout=60, quota=True)
    for fichier in donnees.get("files", []) or []:
        if fichier.get("name") == modele["fichier"] and fichier.get("id"):
            return str(fichier["id"])
    return ""
