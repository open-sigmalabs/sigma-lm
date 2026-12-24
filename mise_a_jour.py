"""Mises a jour depuis GitHub : detection, telechargement, installation prudente.

Rien ne s'installe sans clic. Garanties (verifiees par les tests, hors Windows reel) :
- telechargement : HTTPS, hotes GitHub uniquement, a chaque redirection ;
- archive : signature Ed25519 verifiee avec la cle publique de ce module, puis SHA-256,
  avant toute extraction ;
- archive : aucun chemin absolu, `..`, lien symbolique, nom Windows piege
  (deux-points, point final, nom court `~1`, peripherique reserve), sigma.pyw present ;
- installation en deux temps : tout est d'abord extrait dans `.maj_staging/`,
  puis chaque fichier est remplace apres sauvegarde dans `.sauvegarde/`. Si une etape
  echoue (fichier verrouille, disque plein...), tout est remis comme avant ;
- jamais touches : Memoire/, .env*, .venv/, .git/, .sauvegarde/, bases et cles.
"""

from __future__ import annotations
import journal as journal_systeme

import base64
import datetime
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

import cles_maj

HOTES = {"api.github.com", "github.com", "codeload.github.com"}
LIMITE_ARCHIVE = 60 * 1024 * 1024
LIMITE_FICHIER = 8 * 1024 * 1024
EXTENSIONS = {
    ".py",
    ".pyw",
    ".md",
    ".txt",
    ".tsv",
    ".bat",
    ".cmd",
    ".yml",
    ".yaml",
    ".ttf",
    ".png",
    ".ico",
    ".js",
    ".css",
    ".json",
    "",
}
PROTEGES = {
    "memoire",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".sauvegarde",
    ".maj_staging",
    # donnees locales de l'utilisateur : une mise a jour n'y touche jamais (0.0.5)
    "skills",
    "modele_pii",
    "modeles",
    "llama",
}
SUFFIXES_PROTEGES = (".db", ".sqlite", ".sqlite3", ".pem", ".key")
RESERVES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
AGENT = "SigmaBarre-MAJ/1.0"
SAUVEGARDES_GARDEES = 3
# Cle publique Ed25519 (base64). La cle privee reste chez l'auteur, hors depot.
# Pour changer de cle, remplacer cette valeur dans une nouvelle release.
CLE_PUBLIQUE_MAJ = "Qipf8EXn7mNhbeDt4b4qHh7biWQ2F+GBNFL14El4ou8="
# Rotation et revocation (0.0.4) : voir SECURITY.md, « Rotating the update signing key ».
# ANCIENNES_CLES : cles qui ont signe des versions publiees et qu'on accepte encore
#   (`cles_maj.Cle(publique, fin="AAAA-MM-JJ")` pour une date limite).
# CLES_REVOQUEES : id (8 hexa) -> raison. Une cle revoquee est refusee, meme si elle est
#   connue ; la liste ne fait que grandir. Les notes d'une release peuvent aussi en ajouter
#   avec une ligne `REVOKED: <id>[, <id>...]` (voir `revoquees_publiees`).
# VERSION_PLANCHER : aucune release plus ancienne n'est acceptee (anti-retour en arriere).
ANCIENNES_CLES: tuple = ()
CLES_REVOQUEES: dict[str, str] = {}
VERSION_PLANCHER = ""
_DEPOT = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_ETIQUETTE = re.compile(r"[vV]?\d+(?:\.\d+)*[\w.+-]{0,20}")


class ErreurMiseAJour(Exception):
    pass


# ----------------------------------------------------------------- versions
def numeros(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", str(version).split("-")[0])) or (0,)


def est_plus_recente(distante: str, locale: str) -> bool:
    a, b = numeros(distante), numeros(locale)
    taille = max(len(a), len(b))
    return a + (0,) * (taille - len(a)) > b + (0,) * (taille - len(b))


# ------------------------------------------------------------------ reseau
def hote_autorise(url: str) -> bool:
    parties = urllib.parse.urlsplit(url)
    return parties.scheme == "https" and (parties.hostname or "") in HOTES


class _Redirection(urllib.request.HTTPRedirectHandler):
    """Chaque saut de redirection doit rester sur GitHub en HTTPS."""

    def redirect_request(self, req, fp, code, msg, entetes, nouvelle):
        if not hote_autorise(nouvelle):
            raise ErreurMiseAJour("redirection refusée (hors de GitHub)")
        return super().redirect_request(req, fp, code, msg, entetes, nouvelle)


def _ouvrir(req, timeout):
    return urllib.request.build_opener(_Redirection).open(req, timeout=timeout)


def _json(url: str, timeout: float):
    if not hote_autorise(url):
        raise ErreurMiseAJour("adresse refusée")
    req = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": AGENT}
    )
    with _ouvrir(req, timeout) as r:
        return json.load(r)


def _etiquette(tag) -> str:
    tag = str(tag or "")
    if not _ETIQUETTE.fullmatch(tag):
        raise ErreurMiseAJour("étiquette de version invalide")
    return tag


_LIGNE_EMPREINTE = re.compile(
    r"^[ \t]*SHA256[ \t]*:[ \t]*([0-9a-fA-F]{64})[ \t]*$", re.IGNORECASE | re.MULTILINE
)
_LIGNE_SIGNATURE = re.compile(
    r"^[ \t]*SIGNATURE[ \t]*:[ \t]*([A-Za-z0-9+/=_:-]+)[ \t]*$", re.IGNORECASE | re.MULTILINE
)
_LIGNE_REVOQUEE = re.compile(
    r"^[ \t]*REVOKED[ \t]*:[ \t]*([0-9A-Fa-f, \t]+)[ \t]*$", re.IGNORECASE | re.MULTILINE
)


def empreinte_publiee(texte: str) -> str:
    """Empreinte SHA-256 annoncee dans le texte de la release, en minuscules.

    Cherche une ligne `SHA256: <64 caracteres hexadecimaux>`. Rend "" si la ligne
    manque, ou si le texte en donne plusieurs differentes (ambigu : on ne choisit pas).
    """
    trouvees = {m.group(1).lower() for m in _LIGNE_EMPREINTE.finditer(texte or "")}
    return trouvees.pop() if len(trouvees) == 1 else ""


def verifier_empreinte(octets: bytes, attendue: str) -> None:
    """Refuse l'archive si son SHA-256 n'est pas celui annonce par la release."""
    if not re.fullmatch(r"[0-9a-f]{64}", attendue or ""):
        raise ErreurMiseAJour(
            "la release ne donne pas d'empreinte (ligne « SHA256: … » absente) : "
            "mise à jour refusée"
        )
    obtenue = hashlib.sha256(octets).hexdigest()
    if not hmac.compare_digest(obtenue, attendue):
        raise ErreurMiseAJour(
            "l'empreinte SHA-256 de l'archive ne correspond pas à celle de la release : "
            "mise à jour refusée"
        )


def signature_publiee(texte: str) -> str:
    """Signature Ed25519 annoncee dans le texte de la release :

    Cherche une ligne `SIGNATURE: <base64>`. Rend "" si la ligne manque,
    ou si le texte en donne plusieurs differentes (ambigu : on ne choisit pas).
    """
    trouvees = {m.group(1) for m in _LIGNE_SIGNATURE.finditer(texte or "")}
    return trouvees.pop() if len(trouvees) == 1 else ""


def revoquees_publiees(texte: str) -> dict[str, str]:
    """Cles revoquees annoncees dans le texte d'une release (`REVOKED: id, id`)."""
    revoquees = {}
    for m in _LIGNE_REVOQUEE.finditer(texte or ""):
        for identifiant in re.split(r"[,\s]+", m.group(1)):
            identifiant = identifiant.strip().lower()
            if re.fullmatch(r"[0-9a-f]{8}", identifiant):
                revoquees[identifiant] = "révoquée par la release"
    return revoquees


def controler_signature(
    signature: str, version: str | None = None, revoquees_publiees_=()
) -> cles_maj.Cle:
    """Choisit et controle la cle de cette signature (revoquee, inconnue, expiree...)."""
    try:
        identifiant, _brut = cles_maj.analyser(signature)
        active = cles_maj.Cle(CLE_PUBLIQUE_MAJ)
        revoquees = dict(CLES_REVOQUEES)
        revoquees.update(revoquees_publiees_ or {})
        return cles_maj.choisir(
            identifiant, version, active, ANCIENNES_CLES, revoquees, VERSION_PLANCHER
        )
    except cles_maj.ErreurCle as err:
        raise ErreurMiseAJour(str(err)) from None


def verifier_signature(octets: bytes, signature: str, cle: str | None = None) -> None:
    """Refuse l'archive si sa signature Ed25519 n'est pas valide pour la cle publique."""
    if not signature:
        raise ErreurMiseAJour(
            "la release ne donne pas de signature (ligne « SIGNATURE: … » absente) : "
            "mise à jour refusée"
        )
    choisie = controler_signature(signature)
    try:
        identifiant, brut = cles_maj.analyser(signature)
    except cles_maj.ErreurCle as err:
        raise ErreurMiseAJour(str(err)) from None
    if not identifiant and cle is not None:
        choisie = cles_maj.Cle(cle)  # test ou appelant avec une cle explicite
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        publique = Ed25519PublicKey.from_public_bytes(base64.b64decode(choisie.publique))
        publique.verify(base64.b64decode(brut), octets)
    except InvalidSignature:
        raise ErreurMiseAJour(
            "la signature de l'archive ne correspond pas à la clé publique : mise à jour refusée"
        ) from None
    except Exception:
        raise ErreurMiseAJour("signature ou clé publique illisible : mise à jour refusée") from None


def lire_derniere(depot: str, timeout: float = 6.0) -> dict | None:
    """Derniere version publiee (release, sinon tag) ; None si le depot n'en a pas."""
    if not _DEPOT.fullmatch(depot or ""):
        raise ErreurMiseAJour("nom de dépôt GitHub invalide")
    base = f"https://api.github.com/repos/{depot}"
    try:
        d = _json(base + "/releases/latest", timeout)
        version = _etiquette(d.get("tag_name"))
        corps = str(d.get("body") or "").strip()
        return {
            "version": version,
            "titre": str(d.get("name") or version)[:80],
            "notes": corps[:1500],
            "sha256": empreinte_publiee(corps),
            "signature": signature_publiee(corps),
            "revoquees": revoquees_publiees(corps),
            "page": str(d.get("html_url", "")),
            "zip": str(d["zipball_url"]),
        }
    except urllib.error.HTTPError as err:
        if err.code != 404:
            raise
    tags = _json(base + "/tags", timeout)
    valides = [t for t in tags if _ETIQUETTE.fullmatch(str(t.get("name", "")))]
    if not valides:
        return None
    t = max(valides, key=lambda x: numeros(x["name"]))
    return {
        "version": t["name"],
        "titre": t["name"],
        "notes": "",
        "sha256": "",
        "signature": "",
        "page": f"https://github.com/{depot}/releases/tag/{t['name']}",
        "zip": str(t["zipball_url"]),
    }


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
    with _ouvrir(req, timeout) as r:
        if not hote_autorise(r.geturl()):
            raise ErreurMiseAJour("redirection refusée")
        donnees = r.read(LIMITE_ARCHIVE + 1)
    if len(donnees) > LIMITE_ARCHIVE:
        raise ErreurMiseAJour("archive trop volumineuse")
    return donnees


# ----------------------------------------------------------------- archive
def _nom_sain(partie: str) -> bool:
    """Refuse ce que Windows interprete autrement que prevu."""
    if not partie or ":" in partie or "\\" in partie or partie.endswith((".", " ")):
        return False
    if re.search(r"~\d", partie) or any(ord(c) < 32 for c in partie):
        return False
    return partie.split(".")[0].lower() not in RESERVES


def _protege(partie: str) -> bool:
    bas = partie.lower()
    return bas in PROTEGES or bas.startswith(".env") or bas.endswith(SUFFIXES_PROTEGES)


def _fichiers_sains(archive: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    """Chemins relatifs a la racine du programme -> entrees a installer."""
    entrees = [i for i in archive.infolist() if not i.is_dir()]
    chemins = []
    for info in entrees:
        nom = info.filename
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise ErreurMiseAJour("archive refusée (lien symbolique)")
        if nom.startswith(("/", "\\\\")) or "\\" in nom or re.match(r"^[A-Za-z]:", nom):
            raise ErreurMiseAJour("archive refusée (chemin absolu ou Windows)")
        parties = PurePosixPath(nom).parts
        if ".." in parties or not all(_nom_sain(p) for p in parties):
            raise ErreurMiseAJour(f"archive refusée (nom interdit : {nom})")
        chemins.append(parties)
    candidats = [p[:-1] for p in chemins if p[-1] == "sigma.pyw"]
    if not candidats:
        raise ErreurMiseAJour("sigma.pyw est absent de l'archive : mise à jour refusée")
    base = min(candidats, key=len)  # avec ou sans dossier bin/
    sains = {}
    for info, parties in zip(entrees, chemins):
        if parties[: len(base)] != base:
            continue
        rel = parties[len(base) :]
        if not rel or any(_protege(p) for p in rel):
            continue
        if (
            PurePosixPath(rel[-1]).suffix.lower() not in EXTENSIONS
            or info.file_size > LIMITE_FICHIER
        ):
            continue
        sains["/".join(rel)] = info
    return sains


def _dans_dossier(dossier: Path, cible: Path) -> None:
    """La cible reste sous le dossier, sans lien symbolique ni jonction sur le chemin."""
    racine = dossier.resolve()
    courant = dossier
    for partie in cible.relative_to(dossier).parts[:-1]:
        courant = courant / partie
        if courant.is_symlink():
            raise ErreurMiseAJour(f"dossier lié refusé : {partie}")
    if cible.is_symlink() or not cible.resolve().is_relative_to(racine):
        raise ErreurMiseAJour(f"chemin hors du programme refusé : {cible.name}")


# ------------------------------------------------------------ installation
def _remplacer(source: Path, cible: Path, essais: int = 6, pause: float = 0.4) -> None:
    """os.replace avec nouvelles tentatives : sous Windows un fichier ouvert refuse."""
    for tentative in range(essais):
        try:
            os.replace(source, cible)
            return
        except PermissionError:
            if tentative == essais - 1:
                raise ErreurMiseAJour(
                    f"fichier verrouillé : {cible.name} (ferme les programmes qui "
                    "l'utilisent, puis réessaie)"
                ) from None
            time.sleep(pause)


def _restaurer(journal, dossier: Path, remplacer=_remplacer) -> list[str]:
    """Remet chaque fichier comme avant ; rend la liste de ceux qu'on n'a pas pu remettre."""
    echecs = []
    for cible, copie in reversed(journal):
        try:
            if copie is None:  # fichier cree par la mise a jour
                cible.unlink(missing_ok=True)
            else:
                tmp = cible.with_name(cible.name + ".retour")
                shutil.copy2(copie, tmp)
                remplacer(tmp, cible)
        except Exception:
            echecs.append(cible.relative_to(dossier).as_posix())
    return echecs


def appliquer(octets: bytes, dossier: Path, sauvegarde: Path, remplacer=_remplacer) -> dict:
    """Installe l'archive ; tout ou rien. Rend le compte rendu ou leve ErreurMiseAJour."""
    dossier = Path(dossier)
    try:
        archive = zipfile.ZipFile(io.BytesIO(octets))
        sains = _fichiers_sains(archive)
        mauvais = archive.testzip()
    except zipfile.BadZipFile:
        raise ErreurMiseAJour("archive illisible") from None
    if mauvais:
        raise ErreurMiseAJour(f"archive corrompue ({mauvais})")

    staging = dossier / ".maj_staging" / sauvegarde.name
    journal: list[tuple[Path, Path | None]] = []
    try:
        # 1. tout extraire a part : une archive abimee n'abime pas le programme
        prets = []
        for rel, info in sorted(sains.items()):
            contenu = archive.read(info)
            if len(contenu) != info.file_size:
                raise ErreurMiseAJour(f"taille inattendue : {rel}")
            cible = dossier.joinpath(*rel.split("/"))
            _dans_dossier(dossier, cible)
            if cible.exists() and cible.read_bytes() == contenu:
                continue
            etape = staging.joinpath(*rel.split("/"))
            etape.parent.mkdir(parents=True, exist_ok=True)
            etape.write_bytes(contenu)
            prets.append((rel, etape, cible))
        ancien_req = _lire_texte(dossier / "requirements.txt")
        # 2. remplacer un a un, apres sauvegarde, avec journal pour revenir en arriere
        for rel, etape, cible in prets:
            copie = None
            if cible.exists():
                copie = sauvegarde.joinpath(*rel.split("/"))
                copie.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(cible, copie)
            journal.append((cible, copie))
            cible.parent.mkdir(parents=True, exist_ok=True)
            remplacer(etape, cible)
        nouveau_req = _lire_texte(dossier / "requirements.txt")
    except Exception as exc:
        echecs = _restaurer(journal, dossier)
        message = str(exc) if isinstance(exc, ErreurMiseAJour) else f"{type(exc).__name__} : {exc}"
        if echecs:
            raise ErreurMiseAJour(
                f"{message}. Retour arrière incomplet pour : {', '.join(echecs[:5])} ; "
                f"les anciennes copies sont dans {sauvegarde}."
            ) from None
        shutil.rmtree(sauvegarde, ignore_errors=True)  # rien n'a change : pas de copies inutiles
        raise ErreurMiseAJour(f"{message}. Rien n'a été modifié.") from None
    finally:
        shutil.rmtree(staging.parent, ignore_errors=True)
    _elaguer(dossier / ".sauvegarde")
    return {
        "fichiers": len(prets),
        "sauvegarde": str(sauvegarde) if prets else "",
        "dependances": ancien_req != nouveau_req,
    }


def _elaguer(racine: Path, garder: int = SAUVEGARDES_GARDEES) -> None:
    try:
        anciennes = sorted(
            p for p in racine.iterdir() if p.is_dir() and re.fullmatch(r"\d{8}-\d{6}", p.name)
        )
        for p in anciennes[:-garder]:
            shutil.rmtree(p, ignore_errors=True)
    except OSError as exc:
        journal_systeme.exception("mise_a_jour_nettoyage", exc)


def _lire_texte(chemin: Path) -> str:
    try:
        return chemin.read_text(encoding="utf-8")
    except OSError:
        return ""


def installer(info: dict, dossier: Path, telecharger_fn=None, remplacer=_remplacer) -> dict:
    telecharger_fn = telecharger_fn or telecharger  # resolu a l'appel (substituable en test)
    dossier = Path(dossier)
    sauvegarde = dossier / ".sauvegarde" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    attendue = str(info.get("sha256") or "").lower()
    signature = str(info.get("signature") or "").strip()
    if not attendue:  # empreinte absente : on ne telecharge meme pas
        verifier_empreinte(b"", attendue)
    if not signature:  # signature absente : on ne telecharge pas non plus
        verifier_signature(b"", signature)
    octets = telecharger_fn(info["zip"])
    verifier_signature(octets, signature)  # avant toute lecture de l'archive
    verifier_empreinte(octets, attendue)
    resultat = appliquer(octets, dossier, sauvegarde, remplacer)
    resultat["version"] = info["version"]
    return resultat
