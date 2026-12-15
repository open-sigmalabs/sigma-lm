"""Mises a jour depuis GitHub : detection, telechargement, installation prudente.

Rien ne s'installe sans clic. Le telechargement n'accepte que les hotes de
GitHub en HTTPS ; l'archive est verifiee fichier par fichier avant d'ecrire.
Tes notes (Memoire/), ta cle (.env), ton environnement (.venv) ne sont jamais touches.
"""
from __future__ import annotations

import datetime
import io
import json
import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

HOTES = {"api.github.com", "github.com", "codeload.github.com"}
LIMITE_ARCHIVE = 60 * 1024 * 1024
LIMITE_FICHIER = 8 * 1024 * 1024
EXTENSIONS = {".py", ".pyw", ".md", ".txt", ".tsv", ".bat", ".cmd", ".yml", ".yaml",
              ".ttf", ".png", ".ico", ".js", ".css", ".json", ""}
PROTEGES = {"memoire", ".git", ".venv", "venv", "__pycache__", ".sauvegarde", ".env"}
AGENT = "GemmaBarre-MAJ/1.0"


class ErreurMiseAJour(Exception):
    pass


def numeros(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", str(version).split("-")[0])) or (0,)


def est_plus_recente(distante: str, locale: str) -> bool:
    a, b = numeros(distante), numeros(locale)
    taille = max(len(a), len(b))
    return a + (0,) * (taille - len(a)) > b + (0,) * (taille - len(b))


def hote_autorise(url: str) -> bool:
    parties = urllib.parse.urlsplit(url)
    return parties.scheme == "https" and (parties.hostname or "") in HOTES


def _json(url: str, timeout: float):
    if not hote_autorise(url):
        raise ErreurMiseAJour("adresse refusée")
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def lire_derniere(depot: str, timeout: float = 6.0) -> dict | None:
    """Derniere version publiee (release, sinon tag) ; None si le depot n'en a pas."""
    base = f"https://api.github.com/repos/{depot}"
    try:
        d = _json(base + "/releases/latest", timeout)
        return {"version": d["tag_name"], "titre": d.get("name") or d["tag_name"],
                "notes": (d.get("body") or "").strip()[:1500],
                "page": d.get("html_url", ""), "zip": d["zipball_url"]}
    except urllib.error.HTTPError as err:
        if err.code != 404:
            raise
    tags = _json(base + "/tags", timeout)
    if not tags:
        return None
    t = max(tags, key=lambda x: numeros(x["name"]))
    return {"version": t["name"], "titre": t["name"], "notes": "",
            "page": f"https://github.com/{depot}/releases/tag/{t['name']}",
            "zip": t["zipball_url"]}


def verifier(depot: str, version_locale: str, lire=lire_derniere) -> dict | None:
    """La description de la mise a jour si elle est plus recente, sinon None."""
    derniere = lire(depot)
    if derniere and est_plus_recente(derniere["version"], version_locale):
        return derniere
    return None


def telecharger(url: str, timeout: float = 60.0) -> bytes:
    if not hote_autorise(url):
        raise ErreurMiseAJour("adresse de téléchargement refusée")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if not hote_autorise(r.geturl()):  # une redirection ne doit pas sortir de GitHub
            raise ErreurMiseAJour("redirection refusée")
        donnees = r.read(LIMITE_ARCHIVE + 1)
    if len(donnees) > LIMITE_ARCHIVE:
        raise ErreurMiseAJour("archive trop volumineuse")
    return donnees


def _fichiers_sains(archive: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    """Chemins relatifs (a la racine du programme) -> entrees a installer."""
    entrees = [i for i in archive.infolist() if not i.is_dir()]
    racines = [PurePosixPath(i.filename).parts for i in entrees]
    for parties in racines:
        if PurePosixPath(*parties).is_absolute() or ".." in parties or "\\" in "".join(parties):
            raise ErreurMiseAJour("archive suspecte (chemin interdit)")
    base = next((p[:-1] for p in racines if p[-1] == "gemma.pyw"), None)
    if base is None:
        raise ErreurMiseAJour("gemma.pyw est absent de l'archive : mise à jour refusée")
    sains = {}
    for info, parties in zip(entrees, racines):
        if parties[:len(base)] != base:
            continue
        rel = parties[len(base):]
        if not rel or any(p.lower() in PROTEGES for p in rel[:-1]) \
                or rel[-1].lower() in PROTEGES:
            continue
        nom = rel[-1]
        if nom.lower().endswith((".db", ".sqlite", ".sqlite3", ".pem", ".key")):
            continue
        if PurePosixPath(nom).suffix.lower() not in EXTENSIONS or info.file_size > LIMITE_FICHIER:
            continue
        sains["/".join(rel)] = info
    return sains


def appliquer(octets: bytes, dossier: Path, sauvegarde: Path) -> dict:
    """Remplace les fichiers du programme ; l'ancienne version est gardee dans `sauvegarde`."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(octets))
        sains = _fichiers_sains(archive)
        mauvais = archive.testzip()
    except zipfile.BadZipFile:
        raise ErreurMiseAJour("archive illisible") from None
    if mauvais:
        raise ErreurMiseAJour(f"archive corrompue ({mauvais})")
    ancien_req = _lire_texte(dossier / "requirements.txt")
    remplaces = 0
    for rel, info in sorted(sains.items()):
        cible = dossier.joinpath(*rel.split("/"))
        contenu = archive.read(info)
        if cible.exists():
            if cible.read_bytes() == contenu:
                continue
            copie = sauvegarde.joinpath(*rel.split("/"))
            copie.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cible, copie)
        cible.parent.mkdir(parents=True, exist_ok=True)
        tmp = cible.with_name(cible.name + ".maj")
        tmp.write_bytes(contenu)
        os.replace(tmp, cible)
        remplaces += 1
    nouveau_req = _lire_texte(dossier / "requirements.txt")
    return {"fichiers": remplaces, "sauvegarde": str(sauvegarde) if remplaces else "",
            "dependances": ancien_req != nouveau_req}


def _lire_texte(chemin: Path) -> str:
    try:
        return chemin.read_text(encoding="utf-8")
    except OSError:
        return ""


def installer(info: dict, dossier: Path, telecharger_fn=telecharger) -> dict:
    sauvegarde = dossier / ".sauvegarde" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    resultat = appliquer(telecharger_fn(info["zip"]), dossier, sauvegarde)
    resultat["version"] = info["version"]
    return resultat
