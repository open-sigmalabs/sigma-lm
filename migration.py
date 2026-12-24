"""Migration des donnees d'une ancienne version (Gemma 5.x, Sigma 0.0.1) vers la courante.

Ce qui a change au passage de Gemma a Sigma :
- reglages : QSettings("Gemma", "barre") -> QSettings("Sigma", "barre") ;
- compteur d'appels : dossier %LOCALAPPDATA%/GemmaBarre -> SigmaBarre ;
- index de la memoire : colonne `docs.gemma` -> `docs.sigma` ;
- notes : etiquettes `#gemma`, `#gemma/jour` ; blocs ```gemma-graph / ```gemma-map ;
- variables d'environnement GEMMA_MEMOIRE et GEMMA_THEME.

Regles : rien n'est perdu, rien n'est ecrase. Un reglage deja present n'est pas remplace ;
un fichier deja present n'est pas ecrase ; un index de format inconnu est copie avant
d'etre refait. Module sans Qt : les reglages arrivent sous forme d'objets « comme
QSettings » (allKeys, value, contains, setValue).
"""

from __future__ import annotations
import journal as journal_systeme

import datetime
import os
import shutil
import sqlite3
from pathlib import Path

ANCIEN_NOM = "Gemma"
ANCIEN_DOSSIER = "GemmaBarre"
NOUVEAU_DOSSIER = "SigmaBarre"
MARQUEUR = "migration_gemma_faite"
ANCIENNES_ETIQUETTES = ("#gemma",)
ANCIENS_BLOCS = ("gemma-graph", "gemma-map")


def variable(nouvelle: str, ancienne: str, defaut: str = "") -> str:
    """Valeur d'une variable d'environnement, avec repli sur son ancien nom."""
    return os.environ.get(nouvelle) or os.environ.get(ancienne) or defaut


def migrer_reglages(nouveau, ancien, marqueur=None) -> list[str]:
    """Copie dans `nouveau` les reglages absents de l'ancien. Rend la liste des cles copiees.

    `marqueur` (objet comme QSettings, optionnel) evite de refaire la copie deux fois.
    """
    if marqueur is None:
        marqueur = nouveau
    try:
        if str(marqueur.value(MARQUEUR, "")).lower() in ("true", "1"):
            return []
    except Exception as exc:
        journal_systeme.exception("migration_reglages_marqueur", exc)
    copiees = []
    try:
        cles = list(ancien.allKeys())
    except Exception:
        cles = []
    for cle in cles:
        if cle == MARQUEUR:
            continue
        try:
            if nouveau.contains(cle):
                continue
            valeur = ancien.value(cle)
            if valeur is None or valeur == "":
                continue
            nouveau.setValue(cle, valeur)
            copiees.append(cle)
        except Exception:
            continue
    if marqueur is not None:
        try:
            marqueur.setValue(MARQUEUR, True)
        except Exception as exc:
            journal_systeme.exception("migration_reglages_ecriture", exc)
    return copiees


def migrer_quota(ancien_dossier=None, nouveau_dossier=None) -> bool:
    """Copie `nim_quota.json` de GemmaBarre vers SigmaBarre s'il n'existe pas deja."""
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    ancien = Path(ancien_dossier) if ancien_dossier else base / ANCIEN_DOSSIER
    nouveau = Path(nouveau_dossier) if nouveau_dossier else base / NOUVEAU_DOSSIER
    source, cible = ancien / "nim_quota.json", nouveau / "nim_quota.json"
    if not source.is_file() or cible.exists():
        return False
    try:
        nouveau.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, cible)
        return True
    except OSError:
        return False


def migrer_index(vault) -> str:
    """Met l'index de memoire au format courant.

    Rend : "absent", "ok", "migre" (colonne gemma -> sigma), "sauvegarde" (format inconnu
    copie avant reconstruction) ou "erreur".
    """
    vault = Path(vault)
    base = vault / ".memoire.db"
    if not base.is_file():
        return "absent"
    try:
        conn = sqlite3.connect(base, timeout=3.0)
        colonnes = {ligne[1] for ligne in conn.execute("PRAGMA table_info(docs)")}
        if not colonnes:
            conn.close()
            return "ok"
        if "gemma" in colonnes and "sigma" not in colonnes:
            conn.execute("ALTER TABLE docs RENAME COLUMN gemma TO sigma")
            conn.commit()
            conn.close()
            return "migre"
        if "sigma" in colonnes:
            conn.close()
            return "ok"
        conn.close()
        copie = vault / (
            "(.memoire.db.format-inconnu-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + ")"
        )
        shutil.copy2(base, copie)
        return "sauvegarde"
    except Exception:
        return "erreur"


def _note_migree(texte: str) -> str:
    for bloc in ANCIENS_BLOCS:
        texte = texte.replace(bloc, bloc.replace("gemma", "sigma"))
    texte = texte.replace("#gemma", "#sigma")
    return texte


def migrer_notes(vault) -> int:
    """Remplace les anciennes etiquettes et blocs Gemma dans les notes .md. Rend le nombre
    de fichiers modifies. Chaque fichier modifie est d'abord copie en `.bak`."""
    vault = Path(vault)
    if not vault.is_dir():
        return 0
    modifies = 0
    for chemin in sorted(vault.glob("*.md")):
        try:
            texte = chemin.read_text(encoding="utf-8")
        except OSError:
            continue
        nouveau = _note_migree(texte)
        if nouveau == texte:
            continue
        try:
            shutil.copy2(chemin, chemin.with_suffix(chemin.suffix + ".bak"))
            chemin.write_text(nouveau, encoding="utf-8", newline="\n")
            modifies += 1
        except OSError:
            continue
    return modifies


def migrer_memoire(vault, journal=None) -> dict:
    """Index + notes. `journal` (chemin .txt optionnel) note ce qui a ete fait."""
    resultat = {"index": migrer_index(vault), "notes": migrer_notes(vault)}
    if journal:
        try:
            with Path(journal).open("a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {resultat}\n")
        except OSError as exc:
            journal_systeme.exception("migration_memoire_journal", exc)
    return resultat
