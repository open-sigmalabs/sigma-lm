"""Journal local de Sigma : diagnostiquer un incident sans lire la vie privee.

Chaque ligne est un objet JSON : timestamp, trace_id, module, latence_ms, provider,
modele, tokens_in, tokens_out, erreur, niveau et evenement. Ce qui n'est JAMAIS
ecrit : questions, reponses, messages d'exception (ils peuvent citer
l'utilisateur), cles. Le journal reste sur la machine ; il ne part que si
l'utilisateur exporte un rapport.
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import sys
import threading
import traceback
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

TAILLE_MAX, ARCHIVES = 512 * 1024, 3
_VALEUR_SURE = re.compile(r"^[\w./:@+-]{1,160}$")
_TRACE = contextvars.ContextVar("sigma_trace_id", default="")
_TRACE_DEFAUT = uuid.uuid4().hex[:16]

_journal = logging.getLogger("sigma")
_journal.propagate = False
_journal.addHandler(logging.NullHandler())


def dossier_defaut() -> Path:
    force = os.environ.get("SIGMA_JOURNAL")
    if force:
        return Path(force)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "Sigma" / "journal"
    return Path.home() / ".sigma" / "journal"


def chemin() -> Path | None:
    for h in _journal.handlers:
        if isinstance(h, RotatingFileHandler):
            return Path(h.baseFilename)
    return None


def fermer() -> None:
    for h in list(_journal.handlers):
        if isinstance(h, RotatingFileHandler):
            _journal.removeHandler(h)
            h.close()


def ouvrir(dossier=None) -> bool:
    """Branche le fichier. Un disque refuse l'ecriture : Sigma continue sans journal."""
    fermer()
    try:
        d = Path(dossier) if dossier else dossier_defaut()
        d.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(
            d / "sigma.log", maxBytes=TAILLE_MAX, backupCount=ARCHIVES, encoding="utf-8"
        )
    except OSError:
        return False
    h.setFormatter(logging.Formatter("%(message)s"))
    _journal.addHandler(h)
    _journal.setLevel(logging.INFO)
    return True


def trace_id() -> str:
    """Identifiant de trace courant. Un identifiant par defaut existe hors requete."""
    return _TRACE.get() or _TRACE_DEFAUT


def nouveau_trace() -> str:
    """Ouvre une trace pour une requete et renvoie son identifiant."""
    ident = uuid.uuid4().hex[:16]
    _TRACE.set(ident)
    return ident


def effacer_trace() -> None:
    """Oublie la trace de la requete courante."""
    _TRACE.set("")


def estimer_tokens(texte: str) -> int:
    return estimer_tokens_longueur(len(texte or ""))


def estimer_tokens_longueur(longueur: int) -> int:
    return max(1, (longueur + 3) // 4) if longueur > 0 else 0


def estimer_tokens_messages(messages) -> int:
    return estimer_tokens_longueur(sum(len(str(m.get("content") or "")) for m in messages))


def _module_appelant(profondeur: int = 1) -> str:
    try:
        nom = sys._getframe(profondeur).f_globals.get("__name__", "sigma")
    except (ValueError, AttributeError):
        return "sigma"
    return str(nom).rsplit(".", 1)[-1] or "sigma"


def _sur(valeur):
    if valeur is None or isinstance(valeur, (bool, int, float)):
        return valeur
    texte = str(valeur)
    return texte if _VALEUR_SURE.match(texte) else "[masque]"


def _horodatage() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _enregistrer(niveau: int, nom: str, module: str | None, champs: dict, erreur=None) -> None:
    record = {
        "timestamp": _horodatage(),
        "niveau": "ERROR" if niveau >= logging.ERROR else "INFO",
        "evenement": nom,
        "trace_id": trace_id(),
        "module": module or "sigma",
        "latence_ms": None,
        "provider": None,
        "modele": None,
        "tokens_in": None,
        "tokens_out": None,
        "erreur": erreur,
    }
    for cle, valeur in champs.items():
        if cle in ("timestamp", "niveau", "evenement", "module"):
            continue
        record[cle] = _sur(valeur)
    _journal.log(niveau, json.dumps(record, ensure_ascii=False, default=str))


def evenement(nom: str, *, module: str | None = None, **champs) -> None:
    """Trace un fait. Seuls nombres, booleens et identifiants courts passent."""
    module = module or _module_appelant(2)
    _enregistrer(logging.INFO, nom, module, champs)


def decrire(erreur: BaseException) -> str:
    """Type, code HTTP et pile d'appels, sans le message."""
    texte = type(erreur).__name__
    code = getattr(erreur, "code", None)
    if isinstance(code, int):
        texte += f" code={code}"
    pile = traceback.extract_tb(erreur.__traceback__)
    if pile:
        texte += " pile=" + " > ".join(
            f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in pile[-8:]
        )
    return texte


def exception(contexte: str, erreur) -> None:
    """A appeler depuis un `except` qui ne remonte pas l'erreur."""
    module = _module_appelant(2)
    if isinstance(erreur, BaseException):
        _enregistrer(logging.ERROR, contexte, module, {}, erreur=decrire(erreur))
    else:
        _enregistrer(logging.ERROR, contexte, module, {}, erreur="erreur")


def console(texte: str, *, module: str | None = None, **champs) -> None:
    """Sortie CLI : trace l'evenement en JSON et ecrit le texte pour l'utilisateur."""
    module = module or _module_appelant(2)
    _enregistrer(logging.INFO, "console", module, champs)
    flux = sys.stdout
    if flux is None:
        return
    contenu = f"{texte}\n"
    try:
        flux.write(contenu)
        flux.flush()
    except UnicodeEncodeError:
        data = contenu.encode(flux.encoding or "utf-8", errors="replace")
        tampon = getattr(flux, "buffer", None)
        if tampon is not None:
            tampon.write(data)
            tampon.flush()
        else:
            flux.write(data.decode("ascii", errors="replace"))


def installer(dossier=None) -> None:
    """Journal + capture de tout ce qui n'est attrape nulle part (Qt et fils compris)."""
    ouvrir(dossier)
    precedent, precedent_fil = sys.excepthook, threading.excepthook

    def principal(genre, valeur, pile):
        if not issubclass(genre, KeyboardInterrupt):
            exception("non_attrapee", valeur.with_traceback(pile))
        precedent(genre, valeur, pile)

    def fil(args):
        if args.exc_value is not None:
            exception("fil_non_attrapee", args.exc_value)
        precedent_fil(args)

    sys.excepthook, threading.excepthook = principal, fil


def dernieres_lignes(maximum: int = 200) -> list[str]:
    fichier = chemin()
    if fichier is None or not fichier.exists():
        return []
    try:
        return fichier.read_text(encoding="utf-8", errors="replace").splitlines()[-maximum:]
    except OSError:
        return []
