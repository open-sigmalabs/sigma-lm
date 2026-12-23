"""Journal local de Sigma : diagnostiquer un incident sans lire la vie privee.

Ce qui est ecrit : l'heure, un contexte fixe choisi par le code, le type d'erreur,
le code HTTP eventuel et les emplacements dans le code. Ce qui ne l'est JAMAIS :
questions, reponses, messages d'exception (ils peuvent citer l'utilisateur), cles.
Le journal reste sur la machine ; il ne part que si l'utilisateur exporte un rapport.
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

TAILLE_MAX, ARCHIVES = 512 * 1024, 3
_VALEUR_SURE = re.compile(r"^[\w.+-]{1,60}$")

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
        h = RotatingFileHandler(d / "sigma.log", maxBytes=TAILLE_MAX,
                                backupCount=ARCHIVES, encoding="utf-8")
    except OSError:
        return False
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    _journal.addHandler(h)
    _journal.setLevel(logging.INFO)
    return True


def evenement(nom: str, **champs) -> None:
    """Trace un fait. Seuls nombres, booleens et identifiants courts passent."""
    morceaux = [nom]
    for cle, valeur in champs.items():
        sur = isinstance(valeur, (bool, int, float)) or bool(_VALEUR_SURE.match(str(valeur)))
        morceaux.append(f"{cle}={valeur if sur else '[masque]'}")
    _journal.info(" ".join(morceaux))


def decrire(erreur: BaseException) -> str:
    """Type, code HTTP et pile d'appels, sans le message."""
    texte = type(erreur).__name__
    code = getattr(erreur, "code", None)
    if isinstance(code, int):
        texte += f" code={code}"
    pile = traceback.extract_tb(erreur.__traceback__)
    if pile:
        texte += " pile=" + " > ".join(
            f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in pile[-8:])
    return texte


def exception(contexte: str, erreur) -> None:
    """A appeler depuis un `except` qui ne remonte pas l'erreur."""
    if isinstance(erreur, BaseException):
        _journal.error(f"{contexte} {decrire(erreur)}")
    else:
        _journal.error(f"{contexte} erreur")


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
