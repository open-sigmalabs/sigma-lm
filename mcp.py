"""Client MCP pour Sigma : serveurs locaux (stdio) et distants (HTTPS).

Chaque serveur est defini dans `mcp.json` (voir `mcp.exemple.json`). Aucun
serveur n'est lance au demarrage. Un serveur distant n'est joint qu'en HTTPS,
et seulement si son hote figure dans `hotes_autorises` (liste blanche globale).
Un outil n'est appele qu'apres l'accord explicite de l'utilisateur
(`consentement=True`). Chaque appel est note dans `mcp_journal.jsonl` (fichier
local, ignore par git), sans jeton ni en-tete d'authentification.
"""

from __future__ import annotations
import journal

import datetime
import json
import os
import queue
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal, cast

import permissions
from chemins import DOSSIER_APP, est_fige
from config import VERSION

DOSSIER = DOSSIER_APP
CONFIG = DOSSIER / "mcp.json"
CHEMIN_JOURNAL = DOSSIER / "mcp_journal.jsonl"
DELAI = 10.0
TAILLE_MAX_SORTIE = 20000
TAILLE_MAX_REPONSE = 200000  # 200 Ko : une reponse MCP plus grosse est refusee

_NOM_ENTETE = re.compile(r"^[A-Za-z0-9-]+$")
_NOM_VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ErreurMcp(Exception):
    pass


def _hotes_propres(hotes: object) -> list[str]:
    if not isinstance(hotes, (list, tuple)):
        return []
    propres = []
    for hote in hotes:
        if isinstance(hote, str) and hote.strip():
            propre = hote.strip().lower().rstrip(".")
            if propre and propre not in propres:
                propres.append(propre)
    return propres


def _hote_sans_verifier(url: object) -> str:
    try:
        return (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


def hote_autorise(url: str, hotes: object) -> str:
    """Valide une adresse MCP distante : HTTPS, sans identifiants, hote autorise.

    Rend le nom d'hote normalise, ou leve ErreurMcp.
    """
    url = str(url or "").strip()
    if not url or any(ord(car) < 32 for car in url):
        raise ErreurMcp("adresse MCP distante invalide")
    try:
        parties = urllib.parse.urlsplit(url)
        hote = (parties.hostname or "").lower().rstrip(".")
        if parties.port is not None and not (0 < parties.port < 65536):
            raise ErreurMcp("port MCP distant invalide")
    except ValueError:
        raise ErreurMcp("adresse MCP distante invalide") from None
    if parties.scheme.lower() not in ("http", "https"):
        raise ErreurMcp("adresse MCP distante invalide")
    if parties.scheme.lower() != "https":
        raise ErreurMcp("serveur MCP distant refusé : HTTPS obligatoire")
    if parties.username or parties.password:
        raise ErreurMcp("serveur MCP distant refusé : identifiants dans l'adresse")
    if not hote:
        raise ErreurMcp("adresse MCP distante invalide")
    if not permissions.hote_dans_liste(hote, _hotes_propres(hotes)):
        raise ErreurMcp(f"hôte MCP non autorisé : {hote}")
    return hote


def est_distant(cfg: dict[str, Any]) -> bool:
    return isinstance(cfg, dict) and bool(str(cfg.get("url") or "").strip())


def hote_serveur(cfg: dict[str, Any]) -> str:
    return _hote_sans_verifier(cfg.get("url")) if est_distant(cfg) else ""


def lire_config(chemin: Path | None = None) -> dict[str, dict[str, Any]]:
    """Serveurs valides de `mcp.json` (vide si le fichier manque ou est invalide)."""
    chemin = Path(chemin) if chemin else CONFIG
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    hotes = _hotes_propres(data.get("hotes_autorises"))
    permissions_globales = data.get("permissions")
    if permissions_globales is not None:
        try:
            permissions.depuis_dict(permissions_globales, base=str(DOSSIER))
        except permissions.ErreurPermission:
            return {}
    serveurs = data.get("serveurs")
    if not isinstance(serveurs, dict):
        return {}
    propres: dict[str, dict[str, Any]] = {}
    for nom, cfg in serveurs.items():
        if not isinstance(cfg, dict) or not cfg.get("actif", True):
            continue
        brut_permissions = cfg.get("permissions", permissions_globales)
        manifeste_propre: dict[str, Any] | None = None
        if brut_permissions is not None:
            try:
                manifeste_propre = permissions.depuis_dict(
                    brut_permissions, base=str(DOSSIER)
                ).en_dict()
            except permissions.ErreurPermission:
                continue
        outils = cfg.get("outils")
        if outils is not None and (
            not isinstance(outils, list) or not all(isinstance(x, str) for x in outils)
        ):
            continue
        url = cfg.get("url")
        commande = cfg.get("commande")
        if url is not None:
            if not isinstance(url, str) or not url.strip() or commande is not None:
                continue
            jeton_env = cfg.get("jeton_env") or ""
            if not isinstance(jeton_env, str) or (
                jeton_env and not _NOM_VARIABLE.fullmatch(jeton_env)
            ):
                continue
            entetes_env = cfg.get("entetes_env") or {}
            if not isinstance(entetes_env, dict):
                continue
            propres_entetes: dict[str, str] = {}
            valide = True
            for cle, variable in entetes_env.items():
                if (
                    not isinstance(cle, str)
                    or not _NOM_ENTETE.fullmatch(cle)
                    or not isinstance(variable, str)
                    or not _NOM_VARIABLE.fullmatch(variable)
                ):
                    valide = False
                    break
                propres_entetes[cle] = variable
            if not valide:
                continue
            serveur_propre: dict[str, Any] = {
                "transport": "https",
                "url": url.strip(),
                "hotes_autorises": list(hotes),
                "jeton_env": jeton_env,
                "entetes_env": propres_entetes,
                "outils": list(outils) if isinstance(outils, list) else None,
            }
            if manifeste_propre is not None:
                serveur_propre["permissions"] = manifeste_propre
            propres[str(nom).strip() or "serveur"] = serveur_propre
            continue
        arguments = cfg.get("arguments") or []
        env = cfg.get("env") or {}
        if not isinstance(commande, str) or not commande.strip():
            continue
        if not isinstance(arguments, list) or not all(isinstance(a, str) for a in arguments):
            continue
        if not isinstance(env, dict):
            env = {}
        serveur_propre = {
            "transport": "stdio",
            "commande": commande.strip(),
            "arguments": list(arguments),
            "env": {str(k): str(v) for k, v in env.items()},
            "outils": list(outils) if isinstance(outils, list) else None,
        }
        if manifeste_propre is not None:
            serveur_propre["permissions"] = manifeste_propre
        propres[str(nom).strip() or "serveur"] = serveur_propre
    return propres


def manifeste_serveur(cfg: dict[str, Any]) -> permissions.Manifeste:
    """Manifeste du serveur ; un manifeste invalide ne donne aucun droit."""
    brut = cfg.get("permissions")
    if brut is not None:
        try:
            return permissions.depuis_dict(brut, base=str(DOSSIER))
        except permissions.ErreurPermission:
            return permissions.Manifeste(base=str(DOSSIER))
    hotes = _hotes_propres(cfg.get("hotes_autorises"))
    if est_distant(cfg):
        return permissions.Manifeste(
            reseau=tuple(hotes), confirmation=True, declare=bool(hotes), base=str(DOSSIER)
        )
    return permissions.Manifeste(confirmation=True, declare=False, base=str(DOSSIER))


def _hotes_effectifs(cfg: dict[str, Any]) -> list[str]:
    if cfg.get("permissions") is not None:
        return list(manifeste_serveur(cfg).reseau)
    return _hotes_propres(cfg.get("hotes_autorises"))


def _serveur(nom: str, serveurs: dict[str, Any] | None) -> dict[str, Any]:
    tous = lire_config() if serveurs is None else serveurs
    cfg = tous.get(nom) if isinstance(tous, dict) else None
    if not isinstance(cfg, dict):
        raise ErreurMcp(f"serveur MCP inconnu : {nom}")
    return cfg


class _Session:
    """Un processus serveur MCP sur stdin/stdout, le temps d'une ou deux requetes."""

    def __init__(self, cfg: dict[str, Any], delai: float = DELAI) -> None:
        self.cfg, self.delai = cfg, delai
        self.proc: subprocess.Popen[str] | None = None
        self.file: queue.Queue[str | None] = queue.Queue()
        self._id = 0

    def __enter__(self) -> "_Session":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        env = os.environ.copy()
        env.update(self.cfg.get("env") or {})
        commande = self.cfg["commande"]
        if not est_fige() and commande.lower() in ("python", "python3", "py"):
            commande = sys.executable
        try:
            self.proc = subprocess.Popen(
                [commande, *self.cfg["arguments"]],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
                cwd=str(DOSSIER),
                creationflags=flags,
            )
        except OSError as exc:
            raise ErreurMcp(f"serveur MCP introuvable : {exc}") from None
        threading.Thread(target=self._lire, daemon=True).start()
        return self

    def _lire(self) -> None:
        proc = self.proc
        if proc is None or proc.stdout is None:
            self.file.put(None)
            return
        try:
            for ligne in proc.stdout:
                self.file.put(ligne)
        except (OSError, ValueError) as exc:
            journal.exception("mcp_lecture_serveur", exc)
        finally:
            self.file.put(None)

    def envoyer(self, message: dict[str, Any]) -> None:
        proc = self.proc
        if proc is None or proc.stdin is None:
            raise ErreurMcp("serveur MCP arrêté")
        try:
            proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            proc.stdin.flush()
        except OSError as exc:
            raise ErreurMcp(f"serveur MCP fermé : {exc}") from None

    def notifier(self, methode: str, params: dict[str, Any] | None = None) -> None:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": methode}
        if params is not None:
            message["params"] = params
        self.envoyer(message)

    def demander(self, methode: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._id += 1
        ident = self._id
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": ident, "method": methode}
        if params is not None:
            message["params"] = params
        self.envoyer(message)
        fin = time.monotonic() + self.delai
        while True:
            reste = fin - time.monotonic()
            if reste <= 0:
                raise ErreurMcp("délai dépassé")
            try:
                ligne = self.file.get(timeout=reste)
            except queue.Empty:
                raise ErreurMcp("delai dépassé") from None
            if ligne is None:
                raise ErreurMcp("serveur MCP arrêté")
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                data = json.loads(ligne)
            except ValueError:
                continue  # ligne de journal du serveur
            if not isinstance(data, dict) or data.get("id") != ident:
                continue
            if data.get("error"):
                erreur = data["error"]
                raise ErreurMcp(
                    erreur.get("message", str(erreur)) if isinstance(erreur, dict) else str(erreur)
                )
            return cast(dict[str, Any], data.get("result") or {})

    def initialiser(self) -> dict[str, Any]:
        res = self.demander(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "Sigma", "version": VERSION},
            },
        )
        self.notifier("notifications/initialized")
        return res

    def outils(self) -> list[dict[str, Any]]:
        self.initialiser()
        res = self.demander("tools/list", {})
        outils = res.get("tools") or []
        autorises = self.cfg.get("outils")
        if isinstance(autorises, list):
            outils = [o for o in outils if isinstance(o, dict) and o.get("name") in autorises]
        propres: list[dict[str, Any]] = []
        for outil in outils:
            if not isinstance(outil, dict) or not isinstance(outil.get("name"), str):
                continue
            propres.append(
                {"nom": outil["name"], "description": str(outil.get("description") or "")[:500]}
            )
        return propres

    def appeler(self, outil: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.initialiser()
        return self.demander("tools/call", {"name": outil, "arguments": arguments})

    def __exit__(self, *_: object) -> Literal[False]:
        try:
            if self.proc and self.proc.stdin:
                self.proc.stdin.close()
        except OSError as exc:
            journal.exception("mcp_fermeture_entree", exc)
        if self.proc:
            try:
                self.proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            try:
                if self.proc.stdout:
                    self.proc.stdout.close()
            except OSError as exc:
                journal.exception("mcp_fermeture_sortie", exc)
        return False


class _RedirectionMcp(urllib.request.HTTPRedirectHandler):
    """Chaque redirection doit rester en HTTPS sur un hote de la liste blanche."""

    def __init__(self, hotes: Iterable[str] | None) -> None:
        super().__init__()
        self.hotes = list(hotes or [])

    def redirect_request(
        self,
        req: Any,
        fp: Any,
        code: int,
        msg: str,
        entetes: Any,
        nouvelle: str,
    ) -> Any:
        hote_autorise(nouvelle, self.hotes)
        return super().redirect_request(req, fp, code, msg, entetes, nouvelle)


def _contexte_tls() -> ssl.SSLContext:
    contexte = ssl.create_default_context()
    contexte.check_hostname = True
    contexte.verify_mode = ssl.CERT_REQUIRED
    return contexte


def _ouvrir_http(req: urllib.request.Request, timeout: float, hotes: Iterable[str] | None) -> Any:
    ouvreur = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_contexte_tls()),
        _RedirectionMcp(hotes),
    )
    return ouvreur.open(req, timeout=timeout)


class _HttpSession(_Session):
    """Serveur MCP distant : JSON-RPC en POST sur HTTPS, reponses JSON ou SSE."""

    def __init__(
        self, cfg: dict[str, Any], delai: float = DELAI, taille_max: int | None = None
    ) -> None:
        self.cfg, self.delai = cfg, delai
        self.url = str(cfg.get("url") or "").strip()
        self.hotes = _hotes_effectifs(cfg)
        self.taille_max = TAILLE_MAX_REPONSE if taille_max is None else int(taille_max)
        self.session_id = ""
        self.hote = ""
        self._id = 0

    def __enter__(self) -> "_HttpSession":
        self.hote = hote_autorise(self.url, self.hotes)
        legacy = _hotes_propres(self.cfg.get("hotes_autorises"))
        if legacy and not permissions.hote_dans_liste(self.hote, legacy):
            raise ErreurMcp(f"hôte MCP non autorisé : {self.hote}")
        ok, raison = permissions.autoriser_reseau(manifeste_serveur(self.cfg), self.hote)
        if not ok:
            raise ErreurMcp(f"hôte MCP non autorisé : {raison}")
        return self

    def __exit__(self, *_: object) -> Literal[False]:
        return False

    def _entetes(self) -> dict[str, str]:
        entetes = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": f"Sigma-MCP/{VERSION}",
        }
        if self.session_id:
            entetes["Mcp-Session-Id"] = self.session_id
        for nom, variable in (self.cfg.get("entetes_env") or {}).items():
            if _NOM_ENTETE.fullmatch(str(nom)):
                valeur = os.environ.get(str(variable), "")
                if valeur:
                    entetes[str(nom)] = valeur
        jeton_env = self.cfg.get("jeton_env") or ""
        if isinstance(jeton_env, str) and _NOM_VARIABLE.fullmatch(jeton_env):
            jeton = os.environ.get(jeton_env, "")
            if jeton:
                entetes["Authorization"] = "Bearer " + jeton
        return entetes

    def _poster(self, message: dict[str, Any], attendre: bool = True) -> bytes:
        corps = json.dumps(message, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.url, data=corps, headers=self._entetes(), method="POST")
        try:
            with _ouvrir_http(req, self.delai, self.hotes) as reponse:
                self._garder_session(reponse)
                if not attendre:
                    return b""
                brut: bytes = reponse.read(self.taille_max + 1)
        except ErreurMcp:
            raise
        except urllib.error.HTTPError as exc:
            try:
                exc.close()
            except Exception as erreur:
                journal.exception("mcp_http_error", erreur)
            raise ErreurMcp(f"serveur MCP distant : erreur HTTP {exc.code}") from None
        except urllib.error.URLError as exc:
            raison = exc.reason
            if isinstance(raison, ssl.SSLCertVerificationError):
                raise ErreurMcp("certificat TLS invalide : serveur MCP distant refusé") from None
            if isinstance(raison, ssl.SSLError):
                raise ErreurMcp("certificat TLS invalide : serveur MCP distant refusé") from None
            if (
                isinstance(raison, (TimeoutError, socket.timeout))
                or "timed out" in str(raison).lower()
                or "timeout" in str(raison).lower()
            ):
                raise ErreurMcp("délai dépassé") from None
            raise ErreurMcp(f"serveur MCP distant injoignable : {raison}") from None
        except ssl.SSLCertVerificationError:
            raise ErreurMcp("certificat TLS invalide : serveur MCP distant refusé") from None
        except ssl.SSLError:
            raise ErreurMcp("certificat TLS invalide : serveur MCP distant refusé") from None
        except (TimeoutError, socket.timeout):
            raise ErreurMcp("délai dépassé") from None
        except OSError as exc:
            if "timed out" in str(exc).lower() or "timeout" in str(exc).lower():
                raise ErreurMcp("délai dépassé") from None
            raise ErreurMcp(f"serveur MCP distant injoignable : {exc}") from None
        if len(brut) > self.taille_max:
            raise ErreurMcp("réponse MCP trop volumineuse : refusée")
        return brut

    def _garder_session(self, reponse: Any) -> None:
        try:
            entetes = reponse.headers
            session = entetes.get("Mcp-Session-Id") if entetes is not None else None
        except Exception:
            session = None
        if session:
            self.session_id = str(session)[:200]

    def notifier(self, methode: str, params: dict[str, Any] | None = None) -> None:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": methode}
        if params is not None:
            message["params"] = params
        self._poster(message, attendre=False)

    def demander(self, methode: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._id += 1
        ident = self._id
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": ident, "method": methode}
        if params is not None:
            message["params"] = params
        brut = self._poster(message, attendre=True)
        return self._lire_reponse(brut, ident)

    @staticmethod
    def _lire_reponse(brut: bytes, ident: int) -> dict[str, Any]:
        texte = brut.decode("utf-8", "replace").strip()
        if not texte:
            raise ErreurMcp("réponse MCP vide")
        data = None
        try:
            data = json.loads(texte)
        except ValueError:
            for ligne in texte.splitlines():
                ligne = ligne.strip()
                if not ligne.startswith("data:"):
                    continue
                morceau = ligne[5:].strip()
                if not morceau or morceau == "[DONE]":
                    continue
                try:
                    candidat = json.loads(morceau)
                except ValueError:
                    continue
                if isinstance(candidat, dict) and candidat.get("id") == ident:
                    data = candidat
                    break
        if not isinstance(data, dict):
            raise ErreurMcp("réponse MCP illisible")
        if data.get("id") != ident:
            raise ErreurMcp("réponse MCP illisible")
        if data.get("error"):
            erreur = data["error"]
            raise ErreurMcp(
                erreur.get("message", str(erreur)) if isinstance(erreur, dict) else str(erreur)
            )
        resultat = data.get("result") or {}
        if not isinstance(resultat, dict):
            raise ErreurMcp("réponse MCP illisible")
        return resultat


def _ouvrir_session(cfg: dict[str, Any], delai: float = DELAI) -> _Session:
    if est_distant(cfg):
        return _HttpSession(cfg, delai)
    return _Session(cfg, delai)


def lister_outils(
    nom: str, serveurs: dict[str, Any] | None = None, delai: float = DELAI
) -> list[dict[str, Any]]:
    cfg = _serveur(nom, serveurs)
    with _ouvrir_session(cfg, delai) as session:
        return session.outils()


def lister_tous(
    serveurs: dict[str, Any] | None = None, delai: float = DELAI
) -> dict[str, dict[str, Any]]:
    tous = lire_config() if serveurs is None else serveurs
    resultat: dict[str, dict[str, Any]] = {}
    for nom, cfg in tous.items():
        try:
            resultat[nom] = {
                "outils": lister_outils(nom, tous, delai),
                "erreur": "",
                "distant": est_distant(cfg),
            }
        except ErreurMcp as exc:
            resultat[nom] = {"outils": [], "erreur": str(exc), "distant": est_distant(cfg)}
    return resultat


def journaliser(entree: dict[str, Any], chemin: Path | None = None) -> None:
    chemin = Path(chemin) if chemin else CHEMIN_JOURNAL
    try:
        with chemin.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
    except OSError as exc:
        journal.exception("mcp_journal", exc)


def appeler_outil(
    nom: str,
    outil: str,
    arguments: dict[str, Any] | None = None,
    serveurs: dict[str, Any] | None = None,
    consentement: bool = False,
    chemin_journal: Path | None = None,
    delai: float = DELAI,
) -> dict[str, Any]:
    """Appelle un outil MCP. Refuse sans accord explicite de l'utilisateur."""
    if consentement is not True:
        raise ErreurMcp("accord de l'utilisateur requis")
    arguments_valides: dict[str, Any] = {} if arguments is None else arguments
    if not isinstance(arguments_valides, dict):
        raise ErreurMcp("arguments invalides : objet JSON attendu")
    cfg = _serveur(nom, serveurs)
    autorises = cfg.get("outils")
    if isinstance(autorises, list) and outil not in autorises:
        raise ErreurMcp(f"outil non autorisé par la configuration : {outil}")
    ok_permission, raison_permission = permissions.verifier_appel(
        manifeste_serveur(cfg), outil, arguments_valides, confirme=True
    )
    if not ok_permission:
        raise ErreurMcp(f"permission refusée par le manifeste : {raison_permission}")
    distant = est_distant(cfg)
    entree: dict[str, Any] = {
        "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "serveur": nom,
        "outil": outil,
        "arguments": arguments_valides,
        "accord": True,
        "transport": "https" if distant else "stdio",
    }
    if distant:
        entree["hote"] = hote_serveur(cfg)
    try:
        with _ouvrir_session(cfg, delai) as session:
            res = session.appeler(outil, arguments_valides)
        entree["ok"] = True
    except ErreurMcp as exc:
        entree["ok"], entree["erreur"] = False, str(exc)
        journaliser(entree, chemin_journal)
        raise
    journaliser(entree, chemin_journal)
    return res


def texte_resultat(res: dict[str, Any], maximum: int = TAILLE_MAX_SORTIE) -> str:
    """Texte lisible d'un resultat d'outil MCP, tronque si trop long."""
    if not isinstance(res, dict):
        return "(réponse vide)"
    morceaux = []
    for bloc in res.get("content") or []:
        if isinstance(bloc, dict) and bloc.get("type") == "text":
            morceaux.append(str(bloc.get("text") or ""))
        elif isinstance(bloc, dict):
            morceaux.append(f"[{bloc.get('type', 'contenu')}]")
    texte = "\n".join(morceaux).strip()
    if not texte:
        texte = json.dumps(res, ensure_ascii=False, indent=2)
    if len(texte) > maximum:
        texte = texte[:maximum] + "\n… (tronqué)"
    return texte or "(réponse vide)"
