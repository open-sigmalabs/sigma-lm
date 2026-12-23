"""Mode coding : fichiers d'un seul dossier (fonctions pures et testables).

Operations permises : lister, lire, creer, modifier. Jamais d'execution de
commande, jamais de suppression. Chaque chemin est resolu puis verifie dans le
dossier racine ; `..`, chemins absolus hors racine, liens symboliques et points
de jonction qui sortent du dossier sont refuses.
"""

from __future__ import annotations

import datetime
import difflib
import os
import re
from pathlib import Path

LECTURE_MAX = 200 * 1024  # octets lus par fichier
ECRITURE_MAX = 1024 * 1024  # octets ecrits par fichier
LISTE_MAX = 200  # entrees d'un listage
SAUVEGARDE = ".sauvegarde_coding"
DIFF_MAX = 6000  # caracteres de diff montres


class ErreurCoding(Exception):
    """Operation refusee ; le message est une phrase courte, prete a afficher."""


def racine_valide(dossier) -> Path:
    """Dossier de travail utilisable, resolu. Refuse vide, absent, fichier, racine de disque."""
    if not dossier or not str(dossier).strip():
        raise ErreurCoding("Aucun dossier de coding choisi. Choisis-en un dans Réglages.")
    try:
        racine = Path(str(dossier).strip()).expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        raise ErreurCoding("Le dossier de coding est introuvable.") from None
    if not racine.is_dir():
        raise ErreurCoding("Le dossier de coding n'est pas un dossier.")
    if racine.parent == racine:
        raise ErreurCoding("Choisis un sous-dossier, pas la racine du disque.")
    return racine


# Noms de périphériques Windows : jamais un fichier du dossier de coding.
_RESERVES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    "CONIN$",
    "CONOUT$",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def verifier_chemin(racine, chemin, existe: bool | None = None) -> Path:
    """Chemin resolu et garanti dans `racine` (sinon ErreurCoding).

    `existe` : True = doit exister, False = ne doit pas exister, None = indifferent.
    """
    racine = racine_valide(racine)
    brut = str(chemin or "").strip()
    if not brut or "\x00" in brut:
        raise ErreurCoding("Chemin vide ou invalide.")
    parties = re.split(r"[\\/]+", brut)
    if ".." in parties:
        raise ErreurCoding("Le chemin contient « .. » : refusé.")
    if brut.startswith(("\\\\", "//")):
        raise ErreurCoding("Les chemins réseau (\\\\serveur\\partage) sont refusés.")
    for nom in parties:
        # Windows ignore le point ou l'espace final, et « CON », « NUL.txt »... sont des périphériques
        if nom not in ("", ".") and (
            nom != nom.rstrip(" .") or nom.split(".")[0].upper() in _RESERVES
        ):
            raise ErreurCoding(f"Nom de fichier refusé sous Windows : « {nom[:40]} ».")
    if any(":" in p for p in parties[1:]) or (
        ":" in brut and not re.match(r"^[A-Za-z]:[\\/]", brut)
    ):
        raise ErreurCoding("Chemin refusé (caractère « : » non autorisé).")
    candidat = Path(brut)
    if not candidat.is_absolute():
        candidat = racine / candidat
    try:
        resolu = candidat.resolve(strict=False)  # suit les liens et les jonctions
    except (OSError, RuntimeError):
        raise ErreurCoding("Chemin illisible.") from None
    if resolu != racine and not resolu.is_relative_to(racine):
        raise ErreurCoding("Ce chemin sort du dossier de coding : refusé.")
    if SAUVEGARDE.lower() in (p.lower() for p in resolu.relative_to(racine).parts):
        raise ErreurCoding("Le dossier de sauvegardes n'est pas accessible.")
    if existe is True and not resolu.exists():
        raise ErreurCoding("Ce fichier n'existe pas.")
    if existe is False and resolu.exists():
        raise ErreurCoding("Ce fichier existe déjà.")
    return resolu


def lister(racine, sous="") -> list[str]:
    """Noms relatifs (dossiers suivis d'une barre), tries, 200 au plus."""
    racine = racine_valide(racine)
    dossier = verifier_chemin(racine, sous or ".", existe=True)
    if not dossier.is_dir():
        raise ErreurCoding("Ce n'est pas un dossier.")
    sortie = []
    try:
        entrees = sorted(dossier.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        raise ErreurCoding("Dossier illisible.") from None
    for p in entrees:
        if p.name == SAUVEGARDE:
            continue
        try:
            sort = p.resolve(strict=False)
            if sort != racine and not sort.is_relative_to(racine):
                continue  # lien sortant : on ne le montre meme pas
        except (OSError, RuntimeError):
            continue
        sortie.append(str(p.relative_to(racine)).replace("\\", "/") + ("/" if p.is_dir() else ""))
        if len(sortie) >= LISTE_MAX:
            break
    return sortie


def lire(racine, chemin, maximum: int = LECTURE_MAX) -> tuple[str, bool]:
    """(texte, tronque). Refuse un fichier binaire ; lit au plus `maximum` octets."""
    fichier = verifier_chemin(racine, chemin, existe=True)
    if not fichier.is_file():
        raise ErreurCoding("Ce n'est pas un fichier.")
    try:
        with open(fichier, "rb") as f:
            brut = f.read(maximum + 1)
    except OSError:
        raise ErreurCoding("Fichier illisible.") from None
    tronque = len(brut) > maximum
    brut = brut[:maximum]
    if b"\x00" in brut[:4096]:
        raise ErreurCoding("Ce fichier n'est pas du texte.")
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError:
        texte = (
            brut.decode("utf-8", errors="ignore")
            if tronque
            else brut.decode("cp1252", errors="replace")
        )
    return texte.replace("\r\n", "\n").replace("\r", "\n"), tronque


def diff(ancien: str, nouveau: str, nom: str = "fichier") -> str:
    """Diff unifie (ou contenu propose pour un nouveau fichier), borne."""
    if not ancien:
        texte = "Nouveau fichier :\n" + nouveau
    else:
        lignes = difflib.unified_diff(
            ancien.splitlines(),
            nouveau.splitlines(),
            f"{nom} (avant)",
            f"{nom} (après)",
            lineterm="",
        )
        texte = "\n".join(lignes) or "(aucun changement)"
    return texte if len(texte) <= DIFF_MAX else texte[:DIFF_MAX] + "\n… (diff tronqué)"


def ecrire(racine, chemin, contenu: str, horodatage: str | None = None) -> dict:
    """Cree ou remplace un fichier texte du dossier ; sauvegarde l'ancien contenu d'abord.

    L'appelant doit avoir montre `diff()` et obtenu un accord : cette fonction ne demande rien.
    Rend {"chemin", "cree", "sauvegarde"}.
    """
    racine = racine_valide(racine)
    if not isinstance(contenu, str):
        raise ErreurCoding("Contenu invalide.")
    octets = contenu.encode("utf-8")
    if len(octets) > ECRITURE_MAX:
        raise ErreurCoding("Contenu trop long (1 Mo au plus).")
    fichier = verifier_chemin(racine, chemin)
    if fichier == racine or fichier.is_dir():
        raise ErreurCoding("Ce chemin est un dossier.")
    if fichier.exists() and not fichier.is_file():
        raise ErreurCoding("Ce chemin n'est pas un fichier.")
    sauvegarde = None
    cree = not fichier.exists()
    try:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        if not cree:
            stamp = horodatage or datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            cible = racine / SAUVEGARDE / stamp / fichier.relative_to(racine)
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_bytes(fichier.read_bytes())
            sauvegarde = cible
        tmp = fichier.with_name(fichier.name + ".sigma-tmp")
        tmp.write_bytes(octets)
        os.replace(tmp, fichier)
    except OSError:
        raise ErreurCoding("Écriture impossible (droits ou fichier ouvert ailleurs).") from None
    return {"chemin": fichier, "cree": cree, "sauvegarde": sauvegarde}
