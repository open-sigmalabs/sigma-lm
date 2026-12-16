"""Client MCP local (stdio) pour Gemma.

Chaque serveur est une commande locale definie dans `mcp.json` (voir
`mcp.exemple.json`). Aucun serveur n'est lance au demarrage. Un outil n'est
appele qu'apres l'accord explicite de l'utilisateur (`consentement=True`).
Chaque appel est note dans `mcp_journal.jsonl` (fichier local, ignore par git).
"""
from __future__ import annotations

import datetime
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from config import VERSION

DOSSIER = Path(__file__).resolve().parent
CONFIG = DOSSIER / "mcp.json"
CHEMIN_JOURNAL = DOSSIER / "mcp_journal.jsonl"
DELAI = 10.0
TAILLE_MAX_SORTIE = 20000


class ErreurMcp(Exception):
    pass


def lire_config(chemin: Path | None = None) -> dict[str, dict]:
    """Serveurs valides de `mcp.json` (vide si le fichier manque ou est invalide)."""
    chemin = Path(chemin) if chemin else CONFIG
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    serveurs = data.get("serveurs") if isinstance(data, dict) else None
    if not isinstance(serveurs, dict):
        return {}
    propres: dict[str, dict] = {}
    for nom, cfg in serveurs.items():
        if not isinstance(cfg, dict) or not cfg.get("actif", True):
            continue
        commande = cfg.get("commande")
        arguments = cfg.get("arguments") or []
        env = cfg.get("env") or {}
        outils = cfg.get("outils")
        if not isinstance(commande, str) or not commande.strip():
            continue
        if not isinstance(arguments, list) or not all(isinstance(a, str) for a in arguments):
            continue
        if not isinstance(env, dict):
            env = {}
        if outils is not None and (not isinstance(outils, list)
                                   or not all(isinstance(x, str) for x in outils)):
            continue
        propres[str(nom).strip() or "serveur"] = {
            "commande": commande.strip(),
            "arguments": list(arguments),
            "env": {str(k): str(v) for k, v in env.items()},
            "outils": list(outils) if isinstance(outils, list) else None,
        }
    return propres


def _serveur(nom: str, serveurs: dict | None) -> dict:
    tous = lire_config() if serveurs is None else serveurs
    cfg = tous.get(nom) if isinstance(tous, dict) else None
    if not isinstance(cfg, dict):
        raise ErreurMcp(f"serveur MCP inconnu : {nom}")
    return cfg


class _Session:
    """Un processus serveur MCP sur stdin/stdout, le temps d'une ou deux requetes."""

    def __init__(self, cfg: dict, delai: float = DELAI):
        self.cfg, self.delai = cfg, delai
        self.proc = None
        self.file: queue.Queue = queue.Queue()
        self._id = 0

    def __enter__(self):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        env = os.environ.copy()
        env.update(self.cfg.get("env") or {})
        commande = self.cfg["commande"]
        if commande.lower() in ("python", "python3", "py"):
            commande = sys.executable
        try:
            self.proc = subprocess.Popen(
                [commande, *self.cfg["arguments"]],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                errors="replace", bufsize=1, env=env, cwd=str(DOSSIER),
                creationflags=flags,
            )
        except OSError as exc:
            raise ErreurMcp(f"serveur MCP introuvable : {exc}") from None
        threading.Thread(target=self._lire, daemon=True).start()
        return self

    def _lire(self):
        try:
            for ligne in self.proc.stdout:
                self.file.put(ligne)
        except (OSError, ValueError):
            pass
        finally:
            self.file.put(None)

    def envoyer(self, message: dict) -> None:
        try:
            self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except OSError as exc:
            raise ErreurMcp(f"serveur MCP fermé : {exc}") from None

    def notifier(self, methode: str, params: dict | None = None) -> None:
        message = {"jsonrpc": "2.0", "method": methode}
        if params is not None:
            message["params"] = params
        self.envoyer(message)

    def demander(self, methode: str, params: dict | None = None) -> dict:
        self._id += 1
        ident = self._id
        message = {"jsonrpc": "2.0", "id": ident, "method": methode}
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
                raise ErreurMcp("délai dépassé") from None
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
                raise ErreurMcp(erreur.get("message", str(erreur))
                                if isinstance(erreur, dict) else str(erreur))
            return data.get("result") or {}

    def initialiser(self) -> dict:
        res = self.demander("initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "Gemma", "version": VERSION},
        })
        self.notifier("notifications/initialized")
        return res

    def outils(self) -> list[dict]:
        self.initialiser()
        res = self.demander("tools/list", {})
        outils = res.get("tools") or []
        autorises = self.cfg.get("outils")
        if isinstance(autorises, list):
            outils = [o for o in outils if isinstance(o, dict) and o.get("name") in autorises]
        propres = []
        for outil in outils:
            if not isinstance(outil, dict) or not isinstance(outil.get("name"), str):
                continue
            propres.append({"nom": outil["name"],
                            "description": str(outil.get("description") or "")[:500]})
        return propres

    def appeler(self, outil: str, arguments: dict) -> dict:
        self.initialiser()
        return self.demander("tools/call", {"name": outil, "arguments": arguments})

    def __exit__(self, *_):
        try:
            if self.proc and self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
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
            except OSError:
                pass
        return False


def lister_outils(nom: str, serveurs: dict | None = None,
                  delai: float = DELAI) -> list[dict]:
    cfg = _serveur(nom, serveurs)
    with _Session(cfg, delai) as session:
        return session.outils()


def lister_tous(serveurs: dict | None = None, delai: float = DELAI) -> dict[str, dict]:
    tous = lire_config() if serveurs is None else serveurs
    resultat: dict[str, dict] = {}
    for nom in tous:
        try:
            resultat[nom] = {"outils": lister_outils(nom, tous, delai), "erreur": ""}
        except ErreurMcp as exc:
            resultat[nom] = {"outils": [], "erreur": str(exc)}
    return resultat


def journaliser(entree: dict, chemin: Path | None = None) -> None:
    chemin = Path(chemin) if chemin else CHEMIN_JOURNAL
    try:
        with chemin.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
    except OSError:
        pass


def appeler_outil(nom: str, outil: str, arguments: dict | None = None,
                  serveurs: dict | None = None, consentement: bool = False,
                  chemin_journal: Path | None = None, delai: float = DELAI) -> dict:
    """Appelle un outil MCP. Refuse sans accord explicite de l'utilisateur."""
    if consentement is not True:
        raise ErreurMcp("accord de l'utilisateur requis")
    arguments = {} if arguments is None else arguments
    if not isinstance(arguments, dict):
        raise ErreurMcp("arguments invalides : objet JSON attendu")
    cfg = _serveur(nom, serveurs)
    autorises = cfg.get("outils")
    if isinstance(autorises, list) and outil not in autorises:
        raise ErreurMcp(f"outil non autorisé par la configuration : {outil}")
    entree = {
        "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "serveur": nom, "outil": outil, "arguments": arguments, "accord": True,
    }
    try:
        with _Session(cfg, delai) as session:
            res = session.appeler(outil, arguments)
        entree["ok"] = True
    except ErreurMcp as exc:
        entree["ok"], entree["erreur"] = False, str(exc)
        journaliser(entree, chemin_journal)
        raise
    journaliser(entree, chemin_journal)
    return res


def texte_resultat(res: dict, maximum: int = TAILLE_MAX_SORTIE) -> str:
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
