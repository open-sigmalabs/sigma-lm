"""Creation d'images gratuite via le web (Pollinations, sans cle ni compte).

Le service public https://image.pollinations.ai repond a une simple adresse GET :
l'image (JPEG, PNG ou WEBP) est renvoyee directement. Aucune cle, aucun compte,
aucune limite de credit : la creation est gratuite et illimitee.

Module sans Qt : importable partout, testable sans fenetre.
"""
from __future__ import annotations

import datetime
import secrets
import urllib.parse
import urllib.request
from pathlib import Path

import reseau
from chemins import DOSSIER_APP

SERVICE = "https://image.pollinations.ai/prompt/"
DELAI = 120.0
TAILLE_MAX = 30 * 1024 * 1024   # octets : au-dela, l'image est refusee
DOSSIER_DEFAUT = DOSSIER_APP / "Images"
AGENT = "Sigma/1.0"
EXTENSIONS = {"image/jpeg": ".jpg", "image/jpg": ".jpg",
              "image/png": ".png", "image/webp": ".webp"}


class ErreurImage(Exception):
    """La creation d'image a echoue (message lisible par l'utilisateur)."""


def adresse(description, largeur=1024, hauteur=1024, graine=None):
    """Adresse du service pour une description ; levee ErreurImage si elle est vide."""
    texte = " ".join(str(description or "").split())[:800]
    if not texte:
        raise ErreurImage("Décris l'image à créer.")
    params = {
        "width": max(64, int(largeur)),
        "height": max(64, int(hauteur)),
        "nologo": "true",
        "model": "flux",
        "seed": int(graine) if graine is not None else secrets.randbelow(1_000_000),
    }
    return (SERVICE + urllib.parse.quote(texte, safe="") + "?"
            + urllib.parse.urlencode(params))


def est_image(octets):
    """Type MIME reel d'apres les premiers octets, ou chaine vide."""
    octets = octets or b""
    if octets[:2] == b"\xff\xd8":
        return "image/jpeg"
    if octets[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "image/webp"
    return ""


def generer(description, largeur=1024, hauteur=1024, graine=None, stop=None,
            delai=DELAI):
    """Telecharge l'image decrite. Rend (octets, type_mime).

    `stop` (threading.Event) permet d'abandonner avant et apres le telechargement.
    Leve ErreurImage pour un probleme simple, ou l'erreur reseau d'origine
    (HTTPError, URLError...) pour les autres.
    """
    if stop is not None and stop.is_set():
        raise ErreurImage("Annulé.")
    reseau.verifier(SERVICE)
    url = adresse(description, largeur, hauteur, graine)
    requete = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        octets = reponse.read(TAILLE_MAX + 1)
    if stop is not None and stop.is_set():
        raise ErreurImage("Annulé.")
    if len(octets) > TAILLE_MAX:
        raise ErreurImage("L'image reçue est trop lourde.")
    type_mime = est_image(octets)
    if not type_mime:
        raise ErreurImage("Le service n'a pas renvoyé d'image. Réessaie dans un instant.")
    return octets, type_mime


def enregistrer(octets, type_mime="", dossier=None):
    """Ecrit l'image dans Images/ (ou `dossier`) et rend le chemin du fichier."""
    base = Path(dossier) if dossier else DOSSIER_DEFAUT
    base.mkdir(parents=True, exist_ok=True)
    extension = EXTENSIONS.get((type_mime or "").lower(), ".jpg")
    nom = (f"sigma-{datetime.datetime.now():%Y%m%d-%H%M%S}-"
           f"{secrets.token_hex(2)}{extension}")
    chemin = base / nom
    partiel = base / (nom + ".part")
    partiel.write_bytes(octets)
    partiel.replace(chemin)
    return chemin
