"""Mode entreprise simple, sans serveur : un fichier lu une seule fois au demarrage.

`C:\\ProgramData\\Sigma\\entreprise.json` (modifiable par un administrateur seulement).
L'application ne modifie jamais ce fichier et n'ecrit rien dans C:\\ProgramData.
Fichier absent, invalide, trop gros ou aux droits trop larges : le mode est
indisponible, avec un message clair, et le reste de Sigma continue.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import modes

TAILLE_MAX = 64 * 1024
LISTE_MAX = 100
OPTIONS = ("mode", "en_ligne", "dossier_coding", "apprentissage", "mcp")
CLES = {"version", "mode", "en_ligne", "dossier_coding", "apprentissage", "mcp", "verrouille"}


def chemin_defaut() -> Path:
    base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
    return Path(base) / "Sigma" / "entreprise.json"


@dataclass
class Entreprise:
    etat: str = "absent"  # absent | invalide | droits | ok
    message: str = ""
    avertissements: list[str] = field(default_factory=list)
    mode: str | None = None  # impose
    en_ligne: bool | None = None  # impose (False = interdit)
    dossier_coding: str | None = None
    apprentissage: bool | None = None
    mcp_outils: list[str] | None = None  # « serveur/outil » autorises
    mcp_hotes: list[str] | None = None  # hotes distants autorises
    verrouille: tuple[str, ...] = ()

    @property
    def actif(self) -> bool:
        return self.etat == "ok"

    def est_verrouille(self, option: str) -> bool:
        """Une option imposee ou listee dans `verrouille` ne se change plus dans Reglages."""
        if not self.actif:
            return False
        impose = {
            "mode": self.mode,
            "en_ligne": self.en_ligne,
            "dossier_coding": self.dossier_coding,
            "apprentissage": self.apprentissage,
            "mcp": self.mcp_outils if self.mcp_outils is not None else self.mcp_hotes,
        }
        return impose.get(option) is not None or option in self.verrouille

    def mcp_autorise(self, serveur: str, outil: str, hote: str = "") -> tuple[bool, str]:
        """Liste blanche imposee (outils et hotes). Sans liste imposee : rien de plus."""
        if not self.actif:
            return True, ""
        if self.mcp_outils is not None and f"{serveur}/{outil}" not in self.mcp_outils:
            return False, "Cet outil MCP n'est pas autorisé par ton entreprise."
        if self.mcp_hotes is not None and hote and hote.lower() not in self.mcp_hotes:
            return False, "Cet hôte MCP n'est pas autorisé par ton entreprise."
        return True, ""


# ------------------------------------------------------------------ droits
_PRINCIPAUX_SURS = (
    "system",
    "système",
    "systeme",
    "autorite nt\\système",
    "autorite nt\\systeme",
    "nt authority\\system",
    "administrators",
    "administrateurs",
    "builtin\\administrators",
    "builtin\\administrateurs",
    "trustedinstaller",
    "nt service\\trustedinstaller",
    "creator owner",
    "createur proprietaire",
    "créateur propriétaire",
)
_DROITS_ECRITURE = {"F", "M", "W", "WD", "AD", "WEA", "WA", "D", "DC", "WDAC", "WO", "GW", "GA"}


def droits_trop_larges(sortie_icacls: str) -> list[str]:
    """Principaux non administrateurs qui ont un droit d'ecriture (analyse pure de `icacls`).

    Une ligne ressemble a `BUILTIN\\Users:(I)(RX)` ; on ignore les refus et les
    drapeaux d'heritage (I)(OI)(CI)(IO)(NP). Les noms sont localises : un nom
    inconnu avec un droit d'ecriture est refuse (on prefere refuser a laisser passer).
    """
    coupables = []
    for ligne in sortie_icacls.splitlines():
        m = re.search(r"(\S[^:]*?):((?:\([^)]*\))+)\s*$", ligne.strip())
        if not m:
            continue
        principal, droits = m.group(1).strip(), re.findall(r"\(([^)]*)\)", m.group(2))
        if any(d.upper() == "DENY" for d in droits):
            continue
        ecrit = {x.strip().upper() for d in droits for x in d.split(",")} & _DROITS_ECRITURE
        if not ecrit:
            continue
        nom = principal.split(" ", 1)[-1] if principal.lower().startswith("c:") else principal
        nom = nom.lower()
        if nom in _PRINCIPAUX_SURS or nom.split("\\")[-1] in _PRINCIPAUX_SURS:
            continue
        coupables.append(principal)
    return coupables


def _droits_windows(chemin: Path) -> list[str] | None:
    """Principaux coupables, ou None si icacls est inutilisable (on refuse alors)."""
    coupables = []
    for cible in (chemin, chemin.parent):
        try:
            r = subprocess.run(
                ["icacls", str(cible)], capture_output=True, text=True, timeout=10, errors="replace"
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:
            return None
        coupables += droits_trop_larges(r.stdout)
    return coupables


def verifier_droits(chemin: Path) -> str:
    """ "" si le fichier n'est modifiable que par un administrateur, sinon la raison du refus."""
    if sys.platform == "win32":
        coupables = _droits_windows(chemin)
        if coupables is None:
            return "Impossible de vérifier les droits Windows du fichier (icacls)."
        if coupables:
            return (
                "Les droits du fichier ou de son dossier permettent à un autre utilisateur "
                "de l'écrire : " + ", ".join(sorted(set(coupables))[:3]) + "."
            )
        return ""
    try:  # hors Windows (developpement, tests) : pas d'ecriture pour le groupe ni les autres
        for cible in (chemin, chemin.parent):
            if cible.stat().st_mode & 0o022:
                return "Le fichier ou son dossier est modifiable par un autre utilisateur."
    except OSError:
        return "Droits du fichier illisibles."
    return ""


# ---------------------------------------------------------------- lecture
def _liste_chaines(valeur, nom, avert, minuscule=False) -> list[str] | None:
    if not isinstance(valeur, list):
        avert.append(f"« {nom} » ignoré : une liste est attendue.")
        return None
    propres = [str(x).strip()[:200] for x in valeur[:LISTE_MAX] if isinstance(x, str) and x.strip()]
    if len(valeur) > LISTE_MAX:
        avert.append(f"« {nom} » tronqué à {LISTE_MAX} entrées.")
    return [p.lower() for p in propres] if minuscule else propres


def valider(donnees) -> Entreprise:
    """Valide le contenu deja decode (schema borne). Cles inconnues : avertissement."""
    if not isinstance(donnees, dict):
        return Entreprise("invalide", "Le fichier entreprise.json doit contenir un objet JSON.")
    avert: list[str] = []
    e = Entreprise("ok", "", avert)
    for cle in donnees:
        if cle not in CLES and not str(cle).startswith("_"):  # « _commentaire » : libre
            avert.append(f"Clé inconnue ignorée : « {str(cle)[:40]} ».")
    version = donnees.get("version", 1)
    if "version" in donnees and (type(version) is not int or version != 1):  # ni true, ni 1.0
        return Entreprise("invalide", "Version de fichier non prise en charge (1 attendue).")
    if "mode" in donnees:
        if donnees["mode"] in modes.MODES:
            e.mode = donnees["mode"]
        else:
            return Entreprise("invalide", "Fichier entreprise.json refusé : « mode » inconnu.")
    for cle in ("en_ligne", "apprentissage"):
        if cle in donnees:
            if isinstance(donnees[cle], bool):
                setattr(e, cle, donnees[cle])
            else:
                return Entreprise(
                    "invalide",
                    f"Fichier entreprise.json refusé : « {cle} » doit être vrai ou faux.",
                )
    if "dossier_coding" in donnees:
        d = donnees["dossier_coding"]
        if isinstance(d, str) and d.strip() and len(d) <= 260:
            e.dossier_coding = d.strip()
        else:
            return Entreprise(
                "invalide", "Fichier entreprise.json refusé : « dossier_coding » invalide."
            )
    mcp = donnees.get("mcp")
    if "mcp" in donnees:
        if isinstance(mcp, dict):
            if "outils" in mcp:
                e.mcp_outils = _liste_chaines(mcp["outils"], "mcp.outils", avert)
                if e.mcp_outils is None:  # liste mal formée : ne jamais lever la restriction
                    return Entreprise(
                        "invalide",
                        "Fichier entreprise.json refusé : « mcp.outils » doit être une liste.",
                    )
            if "hotes" in mcp:
                e.mcp_hotes = _liste_chaines(mcp["hotes"], "mcp.hotes", avert, True)
                if e.mcp_hotes is None:
                    return Entreprise(
                        "invalide",
                        "Fichier entreprise.json refusé : « mcp.hotes » doit être une liste.",
                    )
        else:
            return Entreprise(
                "invalide", "Fichier entreprise.json refusé : « mcp » doit être un objet."
            )
    if "verrouille" in donnees:
        liste = _liste_chaines(donnees["verrouille"], "verrouille", avert) or []
        e.verrouille = tuple(o for o in liste if o in OPTIONS)
        if len(e.verrouille) != len(liste):
            avert.append("Options de « verrouille » inconnues ignorées.")
    return e


def lire(chemin: Path | None = None) -> Entreprise:
    """Lecture unique. Ne modifie jamais le fichier, n'ecrit rien dans ProgramData."""
    chemin = Path(chemin) if chemin else chemin_defaut()
    try:
        if chemin.is_dir():
            return Entreprise("invalide", "entreprise.json doit être un fichier, pas un dossier.")
        if not chemin.is_file():
            return Entreprise(
                "absent", "Aucun fichier entreprise.json : le mode entreprise est indisponible."
            )
        if chemin.stat().st_size > TAILLE_MAX:
            return Entreprise(
                "invalide", "Le fichier entreprise.json est trop gros (64 Ko au plus)."
            )
        raison = verifier_droits(chemin)
        if raison:
            return Entreprise("droits", "Fichier entreprise.json refusé. " + raison)
        with open(chemin, "rb") as f:
            brut = f.read(TAILLE_MAX + 1)
    except OSError:
        return Entreprise("invalide", "Le fichier entreprise.json est illisible.")
    try:
        donnees = json.loads(brut.decode("utf-8-sig"))
    except (
        ValueError,
        UnicodeDecodeError,
        RecursionError,
    ):  # JSON trop imbriqué : refusé, pas de plantage
        return Entreprise("invalide", "Le fichier entreprise.json n'est pas un JSON valide.")
    return valider(donnees)
