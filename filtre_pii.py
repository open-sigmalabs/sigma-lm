"""Modele local de detection des donnees personnelles (piily-small, ONNX int8).

Deuxieme barriere apres la regex de `filtre_sensible.py` : repere les noms,
adresses et numeros sans format fixe. Tout reste sur la machine : le modele et le
tokenizer sont lus dans `modele_pii/` (voir `installer_filtre.py`).

Si le modele ou les dependances (onnxruntime, tokenizers) manquent, le filtre
regex continue de fonctionner seul : aucune erreur.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from chemins import DOSSIER_APP

DOSSIER = DOSSIER_APP
DOSSIER_MODELE = DOSSIER / "modele_pii"
FICHIER_ONNX = "onnx/model_int8.onnx"
FICHIERS_REQUIS = ("config.json", "tokenizer.json", FICHIER_ONNX)

_LIBELLES = {
    "PERSON_NAME": "nom de personne",
    "EMAIL": "adresse e-mail",
    "PHONE": "numéro de téléphone",
    "STREET_ADDRESS": "adresse postale",
    "CITY": "ville",
    "POSTAL_CODE": "code postal",
    "DATE_OF_BIRTH": "date de naissance",
    "SOCIAL_SECURITY_NUMBER": "numéro de sécurité sociale",
    "BANK_ACCOUNT": "compte bancaire",
    "CREDIT_CARD": "carte bancaire",
    "PIN_OR_CODE": "code confidentiel",
    "IP_ADDRESS": "adresse IP",
    "PLACE_OF_BIRTH": "lieu de naissance",
    "ORGANIZATION": "organisation",
}

_actif = os.environ.get("SIGMA_FILTRE_PII", "1") != "0"
_modele: Any = None
_essaye = False
_verrou = threading.Lock()
_verrou_appel = threading.Lock()


def modele_present(dossier: str | Path | None = None) -> bool:
    d = Path(dossier or DOSSIER_MODELE)
    return all((d / f).is_file() for f in FICHIERS_REQUIS)


def activer(actif: bool) -> None:
    """Active ou desactive le modele (la regex reste toujours active)."""
    global _actif, _modele, _essaye
    _actif = bool(actif)
    with _verrou:
        if not _actif:
            _modele = None
            _essaye = False


def actif() -> bool:
    return _actif


def disponible() -> bool:
    if not _actif or not modele_present():
        return False
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
    except Exception:
        return False
    return True


def _charger() -> Any:
    global _modele, _essaye
    if not _actif or not modele_present():
        return None
    if _modele is not None:
        return _modele
    with _verrou:
        if _modele is not None:
            return _modele
        if _essaye:
            return None
        _essaye = True
        try:
            from piily_onnx import PiiLy

            _modele = PiiLy(  # type: ignore[no-untyped-call]  # PiiLy (piily_onnx) nest pas type
                str(DOSSIER_MODELE), onnx_file=FICHIER_ONNX
            )
        except Exception:
            _modele = None
    return _modele


def precharger() -> bool:
    """Charge le modele a l'avance (au demarrage, dans un fil de fond)."""
    return _charger() is not None


def detecter(texte: str) -> list[tuple[int, int, str]]:
    """Spans (debut, fin, classe) trouves par le modele ; liste vide s'il est absent."""
    if not texte or not _actif:
        return []
    modele = _charger()
    if modele is None:
        return []
    try:
        with _verrou_appel:
            spans = modele.detect(texte)
    except Exception:
        return []
    # bruit connu du modele : un seul caractere isole (ex. le « V » de « Vingt »),
    # ou une longue suite d'un seul caractere repete (« xxxxx » n'est ni un nom ni une cle)
    propres = []
    for s, e, c in spans:
        s, e = int(s), int(e)
        if e - s < 2:
            continue
        morceau = texte[s:e].strip().lower()
        if len(set(morceau)) < 2:
            continue
        propres.append((s, e, str(c)))
    return propres


def score(texte: str) -> float:
    """Score de confidentialité ONNX local dans [0, 1] ; 0.0 si le modèle est absent."""
    if not texte or not _actif:
        return 0.0
    modele = _charger()
    if modele is None:
        return 0.0
    try:
        with _verrou_appel:
            return float(modele.score(texte))
    except Exception:
        return 0.0


def libelle(classe: str) -> str:
    return _LIBELLES.get(classe, "donnée personnelle")
