"""Journal des connexions sortantes : ce qui a quitte la machine, et quand.

Une ligne JSON par requete externe : heure, nom d'hote, methode, taille. Jamais le
chemin, les parametres ni le contenu (ils portent la question). Chaque ligne est
chainee a la precedente par SHA-256 : une modification ou une suppression au milieu
se voit. Ce n'est pas une preuve contre quelqu'un qui reecrirait tout le fichier.

Limites : les programmes lances a part (serveurs MCP locaux) et les liens ouverts
dans le navigateur ne passent pas par ici.
"""

from __future__ import annotations

import collections
import datetime
import hashlib
import json
import threading
import urllib.parse
from pathlib import Path

import journal
import reseau

TAILLE_MAX = 1024 * 1024
_verrou = threading.Lock()
_fichier: Path | None = None
_dernier = ""
_retirer = None


def _empreinte(entree: dict) -> str:
    texte = json.dumps({k: v for k, v in entree.items() if k != "h"}, sort_keys=True)
    return hashlib.sha256(texte.encode()).hexdigest()


def _lignes(fichier: Path) -> list[str]:
    try:
        return fichier.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def noter(url: str, methode: str = "GET", octets: int = 0) -> None:
    """N'echoue jamais : un journal en panne ne doit pas couper l'application."""
    global _dernier
    if _fichier is None:
        return
    try:
        hote = urllib.parse.urlsplit(url).hostname or "?"
        if reseau.est_local(hote):
            return
        with _verrou:
            entree = {
                "t": datetime.datetime.now().isoformat(timespec="seconds"),
                "hote": hote,
                "methode": methode,
                "octets": int(octets),
                "precedent": _dernier,
            }
            entree["h"] = _empreinte(entree)
            if _fichier.exists() and _fichier.stat().st_size > TAILLE_MAX:
                _fichier.replace(_fichier.with_suffix(".1"))
            with _fichier.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entree) + "\n")
            _dernier = entree["h"]
    except Exception as exc:
        journal.exception("audit_reseau", exc)


def activer(dossier=None) -> bool:
    global _fichier, _dernier, _retirer
    desactiver()
    try:
        d = Path(dossier) if dossier else journal.dossier_defaut()
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    _fichier, _dernier = d / "connexions.jsonl", ""
    anciennes = _lignes(_fichier)
    if anciennes:
        try:
            _dernier = json.loads(anciennes[-1])["h"]
        except (ValueError, KeyError, TypeError) as exc:
            journal.exception("audit_reseau_dernier", exc)
    _retirer = reseau.observer(noter)
    return True


def desactiver() -> None:
    global _fichier, _retirer
    if _retirer:
        _retirer()
    _fichier, _retirer = None, None


def lire() -> tuple[list[dict], bool]:
    """(entrees du fichier courant, chaine intacte)."""
    if _fichier is None:
        return [], True
    entrees, intacte, precedent = [], True, None
    for ligne in _lignes(_fichier):
        try:
            e = json.loads(ligne)
            intacte &= e["h"] == _empreinte(e)
            intacte &= precedent is None or e["precedent"] == precedent
            precedent = e["h"]
            entrees.append(e)
        except (ValueError, KeyError, TypeError):
            intacte = False
    return entrees, intacte


def _taille(octets: int) -> str:
    return f"{octets} o" if octets < 1024 else f"{octets / 1024:.1f} Ko"


def resume(traduire=lambda s: s, recentes: int = 8) -> str:
    """Texte Markdown affiche par la commande /reseau."""
    t = traduire
    if _fichier is None:
        return t("Le journal des connexions n'est pas actif.")
    entrees, intacte = lire()
    titre = f"### {t('Connexions sortantes')}\n\n"
    if not entrees:
        return titre + t("Aucune connexion externe enregistrée.")
    par_hote = collections.Counter(e["hote"] for e in entrees)
    volume = collections.Counter()
    for e in entrees:
        volume[e["hote"]] += e["octets"]
    sortie = [f"| {t('Destination')} | {t('Requêtes')} | {t('Envoyé')} |", "|---|---|---|"]
    sortie += [f"| {h} | {n} | {_taille(volume[h])} |" for h, n in par_hote.most_common()]
    sortie += ["", f"**{t('Dernières')}**", ""]
    sortie += [
        f"- {e['t'].replace('T', ' ')} · {e['methode']} · {e['hote']}"
        for e in reversed(entrees[-recentes:])
    ]
    sortie += [
        "",
        t("Journal intact." if intacte else "Attention : le journal a été modifié ou abîmé."),
    ]
    return titre + "\n".join(sortie)
