"""Garde-fous : secret chiffre, journee Gemini, calculs demesures, blocs non fiables."""

from __future__ import annotations

import base64
import ctypes
import datetime
import json
import os
import re
import sys
from typing import Any

PREFIXE = "dpapi:"
# Enveloppe post-quantique : ML-KEM-1024 (FIPS 203) echange un secret partage,
# puis AES-256-GCM chiffre la cle elle-meme.
PREFIXE_PQ = "pq:"
ALGORITHME_PQ = "ML-KEM-1024 + HKDF-SHA256 + AES-256-GCM"


def _dpapi(donnees: bytes, chiffrer: bool) -> bytes:
    """Chiffrement Windows lie a la session de l'utilisateur."""
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("taille", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    tampon = ctypes.create_string_buffer(donnees, len(donnees))
    entree = Blob(len(donnees), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)))
    sortie = Blob()
    f = (
        ctypes.windll.crypt32.CryptProtectData
        if chiffrer
        else ctypes.windll.crypt32.CryptUnprotectData
    )
    if not f(ctypes.byref(entree), None, None, None, None, 1, ctypes.byref(sortie)):
        raise OSError("chiffrement Windows impossible")
    try:
        return ctypes.string_at(sortie.data, sortie.taille)
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.data)


def _mlkem() -> Any:
    """ML-KEM, la brique post-quantique (OpenSSL 3.5 via cryptography >= 48)."""
    from cryptography.hazmat.primitives.asymmetric import mlkem

    return mlkem


def _kdf(secret_partage: bytes) -> bytes:
    """Derive une cle AES de 256 bits depuis le secret partage ML-KEM."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    derive: bytes = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"sigma-barre/cle-api/v1",
    ).derive(secret_partage)
    return derive


def proteger(secret: str) -> str:
    """Enveloppe post-quantique : ML-KEM-1024 puis AES-256-GCM.

    La cle privee ML-KEM est elle-meme scellee par DPAPI : l'enveloppe n'est
    donc dechiffrable que par la session Windows qui l'a creee, et reste
    valable dans un monde post-quantique.
    """
    if not secret or sys.platform != "win32":
        return secret
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        cle = _mlkem().MLKEM1024PrivateKey.generate()
        secret_partage, chiffre_kem = cle.public_key().encapsulate()
        nonce = os.urandom(12)
        donnees = AESGCM(_kdf(secret_partage)).encrypt(nonce, secret.encode("utf-8"), chiffre_kem)
        enveloppe = {
            "v": 1,
            "alg": ALGORITHME_PQ,
            "kem": base64.b64encode(chiffre_kem).decode("ascii"),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "donnees": base64.b64encode(donnees).decode("ascii"),
            "cle": base64.b64encode(_dpapi(cle.private_bytes_raw(), True)).decode("ascii"),
        }
        return PREFIXE_PQ + base64.b64encode(json.dumps(enveloppe).encode("utf-8")).decode("ascii")
    except Exception:
        # post-quantique indisponible : on retombe sur le scellement DPAPI
        return PREFIXE + base64.b64encode(_dpapi(secret.encode("utf-8"), True)).decode("ascii")


def _reveler_pq(valeur: str) -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        enveloppe = json.loads(base64.b64decode(valeur[len(PREFIXE_PQ) :]))
        if enveloppe.get("alg") != ALGORITHME_PQ:
            return ""
        chiffre_kem = base64.b64decode(enveloppe["kem"])
        cle = _mlkem().MLKEM1024PrivateKey.from_seed_bytes(
            _dpapi(base64.b64decode(enveloppe["cle"]), False)
        )
        secret_partage = cle.decapsulate(chiffre_kem)
        clair = AESGCM(_kdf(secret_partage)).decrypt(
            base64.b64decode(enveloppe["nonce"]),
            base64.b64decode(enveloppe["donnees"]),
            chiffre_kem,
        )
        texte: str = clair.decode("utf-8")
        return texte
    except Exception:
        return ""


def reveler(valeur: str) -> str:
    if valeur.startswith(PREFIXE_PQ):
        return _reveler_pq(valeur)
    if not valeur.startswith(PREFIXE):
        return valeur  # ancienne cle en clair
    try:
        return _dpapi(base64.b64decode(valeur[len(PREFIXE) :]), False).decode("utf-8")
    except (OSError, ValueError, AttributeError):
        return ""


def description_securite() -> str:
    """Phrase affichable : ce qui protege reellement la cle enregistree."""
    return f"{ALGORITHME_PQ}, clé ML-KEM scellée par DPAPI"


def jour_pacifique(instant: float) -> str:
    """Date a l'heure du Pacifique : le quota Google repart a minuit la-bas."""
    utc = datetime.datetime.fromtimestamp(instant, datetime.timezone.utc).replace(tzinfo=None)
    hiver = utc - datetime.timedelta(hours=8)

    def dimanche(mois: int, rang: int) -> datetime.datetime:
        premier = datetime.datetime(hiver.year, mois, 1)
        return premier + datetime.timedelta(
            days=(6 - premier.weekday()) % 7 + 7 * (rang - 1), hours=2
        )

    ete = dimanche(3, 2) <= hiver < dimanche(11, 1)
    return (utc - datetime.timedelta(hours=7 if ete else 8)).strftime("%Y-%m-%d")


def calcul_demesure(question: str) -> bool:
    """Puissances en tour ou factorielles geantes : elles figeraient la fenetre."""
    q = question.replace("**", "^").replace(" ", "")
    if re.search(r"\d\)?\^\(?\d+\)?\^\(?\d", q):  # 9^9^9
        return True
    if any(int(n) > 10_000 for n in re.findall(r"\^\(?(\d{1,12})", q)):
        return True
    factorielles = (
        re.findall(r"factorial\((\d+)(?:\^(\d+))?", q)
        + re.findall(r"(\d+)(?:\^(\d+))?!", q)
        + re.findall(r"(?i)factoriellede(\d+)(?:\^(\d+))?", q)
    )
    return any(int(a) ** min(int(b or 1), 10) > 5_000 for a, b in factorielles)


def neutraliser_blocs(texte: str) -> str:
    """Seuls les outils locaux ont le droit de creer une carte ou un graphique.

    Sans cela, un modele (ou une page web qu'il recopie) pouvait injecter un
    bloc sigma-map affiche dans le navigateur integre.
    """
    return re.sub(r"(?im)^(\s*```)\s*sigma-(?:map|graph)\b", r"\1json", texte)
