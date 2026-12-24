"""Sauvegarde et repli verifie des donnees de Sigma (reglages, memoire, quota).

Module sans Qt : les reglages arrivent et repartent sous forme de dict.

Principe :
- au demarrage, quand tout est sain, Sigma garde un instantane dans
  `.sauvegarde/donnees-AAAAMMJJ-HHMMSS/` (au plus un par jour, trois conserves) ;
  chaque instantane contient `MANIFESTE.json` avec le SHA-256 de chaque fichier ;
- si un fichier suivi est absent ou corrompu alors qu'un instantane sain le connait, Sigma
  PROPOSE de le restaurer ; rien n'est restaure sans accord (`accord=True`) ;
- avant de copier, le SHA-256 du fichier de l'instantane est recontrole ; le fichier
  abime est mis de cote dans `.sauvegarde/corrompus/`, jamais supprime ;
- la cle d'API (NVIDIA...) n'entre jamais dans un instantane.

Les notes `.md` de la memoire ne sont pas copiees : ce sont les fichiers de l'utilisateur.
"""

from __future__ import annotations
import journal

import datetime
import hashlib
import json
import re
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path

PREFIXE = "donnees-"
GARDES = 3
MANIFESTE = "MANIFESTE.json"
REGLAGES = "reglages"
_SECRET = re.compile(r"cle|key|token|secret|passw", re.I)
_NOM_INSTANTANE = re.compile(r"donnees-\d{8}-\d{6}")


@dataclass(frozen=True)
class Probleme:
    nom: str  # cle interne ("reglages", "memoire", ...)
    libelle: str  # texte francais traduit par l'appelant si besoin
    etat: str  # "absent" ou "abime"


@dataclass(frozen=True)
class Suivi:
    nom: str  # cle interne ("index", "corbeille", "quota", "modele")
    chemin: Path
    libelle: str


def est_secret(cle: str) -> bool:
    return bool(_SECRET.search(str(cle or "")))


def fichiers_suivis(vault, quota=None, dossier_modeles=None) -> list[Suivi]:
    vault = Path(vault)
    suivis = [
        Suivi("index", vault / ".memoire.db", "l'index de ta mémoire"),
        Suivi("corbeille", vault / ".corbeille.md", "la corbeille de ta mémoire"),
    ]
    if quota:
        suivis.append(Suivi("quota", Path(quota), "le compteur d'appels en ligne"))
    if dossier_modeles:
        suivis.append(
            Suivi("modele", Path(dossier_modeles) / "choisi.txt", "le choix du modèle local")
        )
    return suivis


def _empreinte(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(65536), b""):
            h.update(bloc)
    return h.hexdigest()


def instantanes(racine) -> list[Path]:
    racine = Path(racine)
    try:
        return sorted(
            p for p in racine.iterdir() if p.is_dir() and _NOM_INSTANTANE.fullmatch(p.name)
        )
    except OSError:
        return []


def _lire_manifeste(dossier: Path) -> dict | None:
    try:
        data = json.loads((dossier / MANIFESTE).read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("fichiers"), dict):
            return data
    except Exception as exc:
        journal.exception("sauvegarde_lire_manifeste", exc)
    return None


def _instantane_sain(dossier: Path) -> bool:
    manifeste = _lire_manifeste(dossier)
    if manifeste is None:
        return False
    for nom, info in manifeste["fichiers"].items():
        if nom == REGLAGES:
            continue
        copie = dossier / nom
        if not copie.is_file():
            return False
        if info.get("sha256") and _empreinte(copie) != info["sha256"]:
            return False
    return True


def creer_instantane(racine, suivis, valeurs_reglages=None, aujourdhui=None) -> Path | None:
    """Garde un instantane (au plus un par jour). Rend le dossier cree, ou None."""
    racine = Path(racine)
    jour = (aujourdhui or datetime.date.today()).strftime("%Y%m%d")
    for existant in instantanes(racine):
        if existant.name.startswith(PREFIXE + jour):
            return None
    racine.mkdir(parents=True, exist_ok=True)
    maintenant = datetime.datetime.now()
    if aujourdhui is not None:  # date imposee (tests) : le nom suit le meme jour
        maintenant = datetime.datetime.combine(aujourdhui, maintenant.time())
    dossier = racine / (PREFIXE + maintenant.strftime("%Y%m%d-%H%M%S"))
    if dossier.exists():
        return None
    dossier.mkdir(parents=True)
    manifeste = {"version": 1, "cree": maintenant.isoformat(timespec="seconds"), "fichiers": {}}
    for suivi in suivis:
        try:
            if suivi.chemin.is_file():
                shutil.copy2(suivi.chemin, dossier / suivi.nom)
                manifeste["fichiers"][suivi.nom] = {
                    "sha256": _empreinte(dossier / suivi.nom),
                    "libelle": suivi.libelle,
                }
        except OSError:
            continue
    if valeurs_reglages:
        propres = {k: v for k, v in valeurs_reglages.items() if not est_secret(k)}
        if propres:
            (dossier / REGLAGES).write_text(
                json.dumps(propres, ensure_ascii=False, default=str), encoding="utf-8"
            )
            manifeste["fichiers"][REGLAGES] = {"sha256": "", "libelle": "tes réglages"}
    (dossier / MANIFESTE).write_text(json.dumps(manifeste, ensure_ascii=False), encoding="utf-8")
    # elaguer : on garde les instantanes les plus recents
    for vieux in instantanes(racine)[:-GARDES]:
        shutil.rmtree(vieux, ignore_errors=True)
    return dossier


def _dernier_sain(racine: Path) -> Path | None:
    for dossier in reversed(instantanes(racine)):
        if _instantane_sain(dossier):
            return dossier
    return None


def _index_valide(chemin: Path) -> bool:
    if not chemin.exists():
        return False
    conn = None
    try:
        conn = sqlite3.connect(f"file:{chemin}?mode=ro", uri=True, timeout=1.0)
        conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as exc:
                journal.exception("sauvegarde_fermeture", exc)


def problemes(racine, suivis, etat_reglages="ok") -> list[Probleme]:
    """Fichiers absents ou abimes qu'un instantane sain sait restaurer."""
    racine = Path(racine)
    sain = _dernier_sain(racine)
    if sain is None:
        return []
    manifeste = _lire_manifeste(sain) or {"fichiers": {}}
    trouves = []
    for suivi in suivis:
        if suivi.nom not in manifeste["fichiers"]:
            continue
        if not suivi.chemin.exists():
            trouves.append(Probleme(suivi.nom, suivi.libelle, "absent"))
        elif suivi.nom == "index" and not _index_valide(suivi.chemin):
            trouves.append(Probleme(suivi.nom, suivi.libelle, "abime"))
    if etat_reglages in ("absent", "corrompu") and REGLAGES in manifeste["fichiers"]:
        trouves.append(
            Probleme(REGLAGES, "tes réglages", "absent" if etat_reglages == "absent" else "abime")
        )
    return trouves


def restaurer(racine, problemes_, suivis, accord=False, valeurs_reglages=None) -> list[str]:
    """Restaure les fichiers apres accord. Le fichier abime part dans `corrompus/`.

    `valeurs_reglages` recoit les reglages de l'instantane (dict, modifie sur place).
    Rend la liste des elements restaures.
    """
    if not accord:
        return []
    racine = Path(racine)
    sain = _dernier_sain(racine)
    if sain is None:
        return []
    manifeste = _lire_manifeste(sain) or {"fichiers": {}}
    par_nom = {s.nom: s for s in suivis}
    restaures = []
    corrompus = racine / "corrompus"
    for probleme in problemes_:
        if probleme.nom not in manifeste["fichiers"]:
            continue
        if probleme.nom == REGLAGES:
            try:
                data = json.loads((sain / REGLAGES).read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict) and valeurs_reglages is not None:
                for cle, valeur in data.items():
                    if not est_secret(cle):
                        valeurs_reglages[cle] = valeur
            restaures.append(REGLAGES)
            continue
        suivi = par_nom.get(probleme.nom)
        if suivi is None:
            continue
        source = sain / suivi.nom
        attendu = manifeste["fichiers"][suivi.nom].get("sha256", "")
        try:
            if not source.is_file() or (attendu and _empreinte(source) != attendu):
                continue
            if suivi.chemin.exists():
                corrompus.mkdir(parents=True, exist_ok=True)
                horodatage = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                suivi.chemin.replace(corrompus / f"{suivi.nom}-{horodatage}")
            suivi.chemin.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, suivi.chemin)
            restaures.append(suivi.nom)
        except OSError:
            continue
    return restaures


def resume(problemes_, t=lambda texte: texte) -> str:
    """Liste destinee a la boite de confirmation (`t` : traduction du texte d'interface)."""
    lignes = [
        f"- {t(p.libelle)} : {t('absent' if p.etat == 'absent' else 'abîmé')}" for p in problemes_
    ]
    return "\n".join(lignes)
