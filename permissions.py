"""Manifeste de permissions explicites pour MCP, skills et applications.

Un manifeste declare ce qu'une extension a le droit de faire :

    {
      "lecture": ["notes/"],
      "ecriture": ["sortie/"],
      "reseau": ["mcp.exemple.fr"],
      "confirmation": true
    }

`lecture` et `ecriture` sont des listes de fichiers, de dossiers ou de motifs
(`*.md`) autorises. Les chemins relatifs partent du dossier de l'extension.
`reseau` est la liste blanche des hotes (`*.exemple.fr` accepte les sous-domaines).
Toute action sensible (lecture, ecriture, reseau, application) est refusee sans
permission validee par le manifeste ET confirmation explicite de l'utilisateur.
Un manifeste absent ou invalide ne donne aucun droit.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PISTES_URL = re.compile(r"(?i)\b(?:https?|ftp|wss?)://[^\s\"'<>`]+")
_PISTES_CHEMIN_ABS = re.compile(
    r"(?<![\w:/])(?:[A-Za-z]:[\\/][^\s\"'<>`|]+|file://[^\s\"'<>`]+|/(?:[^\s/\"'<>`]+/)*[^\s/\"'<>`]+)"
)
_CHEMIN_ABSOLU = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|~[\\/]|/)")
_CARACTERES_INTERDITS = re.compile(r"[\x00-\x1f\x7f]")

_ALIAS_CLES = {
    "lecture": "lecture",
    "lire": "lecture",
    "read": "lecture",
    "lecture_fichiers": "lecture",
    "ecriture": "ecriture",
    "écriture": "ecriture",
    "ecrire": "ecriture",
    "write": "ecriture",
    "ecriture_fichiers": "ecriture",
    "reseau": "reseau",
    "réseau": "reseau",
    "network": "reseau",
    "liste_blanche_reseau": "reseau",
    "confirmation": "confirmation",
    "confirm": "confirmation",
    "confirmation_utilisateur": "confirmation",
    "fichiers": "fichiers",
}
_ALIAS_ACTIONS = {
    "lecture": "lecture",
    "lire": "lecture",
    "read": "lecture",
    "ecriture": "ecriture",
    "écriture": "ecriture",
    "ecrire": "ecriture",
    "write": "ecriture",
    "reseau": "reseau",
    "réseau": "reseau",
    "network": "reseau",
    "application": "application",
    "app": "application",
    "ouvrir": "application",
    "fermer": "application",
}
_MOTS_ECRITURE = (
    "ecrire",
    "écrire",
    "write",
    "enregistrer",
    "save",
    "creer",
    "créer",
    "create",
    "supprimer",
    "delete",
    "remove",
    "deplacer",
    "déplacer",
    "move",
    "copier",
    "copy",
    "modifier",
    "edit",
    "append",
    "mkdir",
    "rename",
    "upload",
    "televerser",
    "téléverser",
)
_MOTS_LECTURE = (
    "lire",
    "read",
    "ouvrir",
    "open",
    "charger",
    "load",
    "lister",
    "list",
    "chercher",
    "search",
    "stat",
    "cat",
    "download",
    "telecharger",
    "télécharger",
)
_MOTS_EXECUTION = (
    "shell",
    "exec",
    "execute",
    "executer",
    "exécuter",
    "command",
    "commande",
    "powershell",
    "cmd",
    "subprocess",
)
_CLES_CHEMIN = {
    "chemin",
    "path",
    "file",
    "filename",
    "fichier",
    "fichiers",
    "dossier",
    "directory",
    "dir",
    "source",
    "src",
    "destination",
    "dst",
    "cible",
    "output",
    "sortie",
    "entree",
    "entrée",
    "input",
}
_CLES_ECRITURE = {
    "destination",
    "dst",
    "sortie",
    "output",
    "ecriture",
    "écriture",
    "write",
    "cible_ecriture",
}
_CLES_LECTURE = {"source", "src", "entree", "entrée", "input", "lecture", "read"}


class ErreurPermission(Exception):
    """Manifeste invalide ou permission refusee."""


@dataclass(frozen=True)
class Manifeste:
    lecture: tuple[str, ...] = ()
    ecriture: tuple[str, ...] = ()
    reseau: tuple[str, ...] = ()
    confirmation: bool = True
    declare: bool = False
    base: str = ""

    def en_dict(self) -> dict[str, Any]:
        return {
            "lecture": list(self.lecture),
            "ecriture": list(self.ecriture),
            "reseau": list(self.reseau),
            "confirmation": self.confirmation,
        }

    def permettre_lecture(self, chemin: str) -> bool:
        return _chemin_autorise(chemin, self.lecture, self.base)

    def permettre_ecriture(self, chemin: str) -> bool:
        return _chemin_autorise(chemin, self.ecriture, self.base)

    def permettre_reseau(self, hote: str) -> bool:
        return hote_dans_liste(hote, self.reseau)


def _sans_controle(texte: str, quoi: str) -> str:
    texte = texte.strip()
    if not texte or _CARACTERES_INTERDITS.search(texte):
        raise ErreurPermission(f"{quoi} invalide")
    return texte


def _liste_chaines(valeur: object, quoi: str) -> tuple[str, ...]:
    if isinstance(valeur, str):
        elements: list[object] = [valeur]
    elif isinstance(valeur, (list, tuple)):
        elements = list(valeur)
    else:
        raise ErreurPermission(f"{quoi} doit être une liste de chaînes")
    sortie: list[str] = []
    for element in elements:
        if not isinstance(element, str):
            raise ErreurPermission(f"{quoi} doit être une liste de chaînes")
        propre = _sans_controle(element, quoi)
        if propre not in sortie:
            sortie.append(propre)
    return tuple(sortie)


def _normaliser_chemin(entree: str, base: str) -> str:
    chemin = os.path.expanduser(entree)
    if not os.path.isabs(chemin):
        chemin = os.path.join(base or os.getcwd(), chemin)
    return os.path.abspath(os.path.normpath(chemin))


def _liste_chemins(valeur: object, quoi: str, base: str) -> tuple[str, ...]:
    return tuple(_normaliser_chemin(x, base) for x in _liste_chaines(valeur, quoi))


def normaliser_hote(valeur: object) -> str:
    texte = str(valeur or "").strip().lower()
    if not texte:
        return ""
    if "://" in texte:
        try:
            texte = (urllib.parse.urlsplit(texte).hostname or "").lower()
        except ValueError:
            return ""
    if not texte or texte.endswith(".."):
        return ""
    texte = texte.rstrip(".")
    if (
        any(car in texte for car in " /\\:@\t\r\n")
        or any(ord(car) < 32 for car in texte)
        or texte == "*"
    ):
        return ""
    return texte


def _liste_hotes(valeur: object, quoi: str) -> tuple[str, ...]:
    hotes: list[str] = []
    for brut in _liste_chaines(valeur, quoi):
        if "://" in brut or "/" in brut or "\\" in brut:
            raise ErreurPermission(f"{quoi} : hôte invalide ({brut})")
        hote = normaliser_hote(brut)
        if not hote or (hote.startswith("*.") and len(hote) <= 2) or "*" in hote[2:]:
            raise ErreurPermission(f"{quoi} : hôte invalide ({brut})")
        if hote not in hotes:
            hotes.append(hote)
    return tuple(hotes)


def _resoudre_cible(chemin: str, base: str) -> str:
    cible = os.path.expanduser(str(chemin or "").strip())
    if not cible:
        return ""
    if not os.path.isabs(cible):
        cible = os.path.join(base or os.getcwd(), cible)
    return os.path.abspath(os.path.normpath(cible))


def _resoudre_reel(chemin: str) -> str:
    try:
        return str(Path(chemin).resolve(strict=False))
    except OSError:
        return chemin


def _est_dans(cible: str, racine: str) -> bool:
    c = os.path.normcase(cible)
    r = os.path.normcase(racine)
    if c == r:
        return True
    return c.startswith(r.rstrip("\\/") + os.sep)


def _racine_motif(motif: str) -> str:
    """Dossier (ou prefixe) d'un motif avant le premier joker."""
    positions = [motif.find(car) for car in "*?[" if motif.find(car) >= 0]
    if not positions:
        return motif
    prefixe = motif[: min(positions)]
    separateur = max(prefixe.rfind("\\"), prefixe.rfind("/"))
    if separateur < 0:
        return ""
    return prefixe[: separateur + 1]


def _chemin_autorise(cible: str, entrees: tuple[str, ...], base: str) -> bool:
    absolu = _resoudre_cible(cible, base)
    if not absolu or not entrees:
        return False
    reel = _resoudre_reel(absolu)
    reel_normalise = os.path.normcase(reel).replace("\\", "/")
    for entree in entrees:
        if any(car in entree for car in "*?["):
            racine_motif = _racine_motif(entree)
            if not racine_motif:
                racine_motif = base or os.getcwd()
            racine_reelle = _resoudre_reel(_resoudre_cible(racine_motif, base))
            # Le chemin reel doit rester dans le dossier du motif : un lien
            # symbolique ou une jonction ne peut pas sortir de ce dossier.
            if not _est_dans(reel, racine_reelle):
                continue
            motif = os.path.normcase(entree).replace("\\", "/")
            if fnmatch.fnmatch(reel_normalise, motif):
                return True
            continue
        racine = _resoudre_reel(_resoudre_cible(entree, base))
        if _est_dans(reel, racine):
            return True
    return False


def hote_dans_liste(hote: str, hotes: object) -> bool:
    propre = normaliser_hote(hote)
    if not propre:
        return False
    if isinstance(hotes, str):
        hotes = [hotes]
    if not isinstance(hotes, (list, tuple)):
        return False
    for brut in hotes:
        entree = normaliser_hote(brut)
        if not entree:
            continue
        if propre == entree:
            return True
        if entree.startswith("*.") and (propre == entree[2:] or propre.endswith("." + entree[2:])):
            return True
    return False


def depuis_dict(objet: object, base: str = "", declare: bool = True) -> Manifeste:
    if objet is None:
        return Manifeste(base=base)
    if (
        isinstance(objet, dict)
        and "permissions" in objet
        and isinstance(objet["permissions"], dict)
    ):
        objet = objet["permissions"]
    if not isinstance(objet, dict):
        raise ErreurPermission("manifeste invalide : objet JSON attendu")
    donnees: dict[str, Any] = {}
    for cle_brute, valeur in objet.items():
        cle = str(cle_brute).strip().lower()
        if cle.startswith("_"):
            continue
        if cle not in _ALIAS_CLES:
            raise ErreurPermission(f"manifeste : clé inconnue ({cle_brute})")
        cible = _ALIAS_CLES[cle]
        if cible == "fichiers":
            if not isinstance(valeur, dict):
                raise ErreurPermission("manifeste : fichiers doit être un objet")
            for sclé, svaleur in valeur.items():
                nom = _ALIAS_CLES.get(str(sclé).strip().lower())
                if nom not in ("lecture", "ecriture"):
                    raise ErreurPermission(f"manifeste : clé inconnue ({sclé})")
                donnees[nom] = svaleur
            continue
        donnees[cible] = valeur
    lecture = _liste_chemins(donnees.get("lecture", []), "lecture", base)
    ecriture = _liste_chemins(donnees.get("ecriture", []), "ecriture", base)
    reseau = _liste_hotes(donnees.get("reseau", []), "reseau")
    confirmation = donnees.get("confirmation", True)
    if not isinstance(confirmation, bool):
        raise ErreurPermission("confirmation doit être un booléen (true ou false)")
    return Manifeste(
        lecture=lecture,
        ecriture=ecriture,
        reseau=reseau,
        confirmation=confirmation,
        declare=declare,
        base=base,
    )


def _valeur_entete(valeur: str) -> object:
    texte = valeur.strip()
    if not texte:
        return []
    if texte.startswith(("[", "{", '"')):
        try:
            return json.loads(texte)
        except ValueError:
            raise ErreurPermission(f"valeur JSON invalide : {texte[:40]}") from None
    bas = texte.lower()
    if bas in ("true", "oui"):
        return True
    if bas in ("false", "non"):
        return False
    return [x.strip() for x in texte.split(",") if x.strip()]


def analyser_entete(entete: str, base: str = "") -> Manifeste:
    """Lit un manifeste de frontmatter Markdown (JSON ou clés `nom: valeur`)."""
    brut = entete.strip()
    if not brut:
        return depuis_dict({}, base=base)
    if brut.startswith("{"):
        try:
            objets = json.loads(brut)
        except ValueError as exc:
            raise ErreurPermission(f"JSON invalide ({exc})") from None
        return depuis_dict(objets, base=base)
    donnees: dict[str, object] = {}
    courant: dict[str, object] = donnees
    cle_courante: str | None = None
    for ligne_brute in entete.splitlines():
        ligne = ligne_brute.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith("- "):
            if cle_courante is None:
                raise ErreurPermission("liste sans clé")
            existant = courant.get(cle_courante)
            if existant is None:
                courant[cle_courante] = []
                existant = courant[cle_courante]
            if not isinstance(existant, list):
                raise ErreurPermission(f"liste invalide pour {cle_courante}")
            existant.append(ligne[2:].strip())
            continue
        if ":" not in ligne:
            raise ErreurPermission(f"ligne invalide : {ligne[:40]}")
        cle, valeur = ligne.split(":", 1)
        cle = cle.strip().lower()
        valeur = valeur.strip()
        cle_courante = None
        if valeur == "":
            if cle in ("permissions",):
                courant = donnees
                cle_courante = None
                continue
            if cle in ("fichiers",):
                courant = donnees.setdefault("fichiers", {})  # type: ignore[assignment]
                cle_courante = None
                continue
            cle_courante = cle
            continue
        courant[cle] = _valeur_entete(valeur)
    return depuis_dict(donnees, base=base)


def autoriser_lecture(manifeste: Manifeste, chemin: str) -> tuple[bool, str]:
    if not manifeste.declare:
        return False, "lecture refusée : aucun manifeste de permissions valide"
    if not chemin or not manifeste.permettre_lecture(chemin):
        return False, f"lecture non autorisée par le manifeste : {chemin or '(vide)'}"
    return True, ""


def autoriser_ecriture(manifeste: Manifeste, chemin: str) -> tuple[bool, str]:
    if not manifeste.declare:
        return False, "écriture refusée : aucun manifeste de permissions valide"
    if not chemin or not manifeste.permettre_ecriture(chemin):
        return False, f"écriture non autorisée par le manifeste : {chemin or '(vide)'}"
    return True, ""


def autoriser_reseau(manifeste: Manifeste, hote: str) -> tuple[bool, str]:
    if not manifeste.declare or not manifeste.reseau:
        return False, "accès réseau refusé : aucun hôte autorisé par le manifeste"
    if not manifeste.permettre_reseau(hote):
        return False, f"hôte non autorisé par le manifeste : {hote or '(vide)'}"
    return True, ""


def controler(
    manifeste: Manifeste, action: str, cible: str = "", confirme: bool = False
) -> tuple[bool, str]:
    """Valide une action sensible contre le manifeste et la confirmation utilisateur."""
    nom = _ALIAS_ACTIONS.get(str(action or "").strip().lower())
    if nom is None:
        return False, f"action inconnue : {action}"
    if nom == "lecture":
        ok, raison = autoriser_lecture(manifeste, cible)
    elif nom == "ecriture":
        ok, raison = autoriser_ecriture(manifeste, cible)
    elif nom == "reseau":
        ok, raison = autoriser_reseau(manifeste, cible)
    else:
        if not manifeste.declare:
            return False, "action d'application refusée : aucun manifeste de permissions valide"
        ok, raison = True, ""
    if not ok:
        return False, raison
    if confirme is not True:
        return False, "confirmation de l'utilisateur requise par le manifeste"
    return True, ""


def operations_appel(outil: str, arguments: dict[str, Any]) -> list[tuple[str, str]]:
    """Actions sensibles detectees dans un appel d'outil (nom + arguments)."""
    nom = str(outil or "").strip().lower()
    if any(mot in nom for mot in _MOTS_EXECUTION):
        return [("execution", outil)]
    ecriture_outil = any(mot in nom for mot in _MOTS_ECRITURE)
    lecture_outil = any(mot in nom for mot in _MOTS_LECTURE)
    operations: list[tuple[str, str]] = []

    def ajouter(action: str, cible: str) -> None:
        if (action, cible) not in operations:
            operations.append((action, cible))

    def parcourir(valeur: object, cle: str) -> None:
        if isinstance(valeur, dict):
            for sous_cle, sous_valeur in valeur.items():
                parcourir(sous_valeur, str(sous_cle).strip().lower())
            return
        if isinstance(valeur, (list, tuple)):
            for element in valeur:
                parcourir(element, cle)
            return
        if not isinstance(valeur, str):
            return
        texte = valeur.strip()
        if not texte:
            return
        a_url = False
        for trouve in _PISTES_URL.findall(texte):
            a_url = True
            hote = ""
            try:
                hote = (urllib.parse.urlsplit(trouve).hostname or "").lower()
            except ValueError:
                hote = ""
            ajouter("reseau", hote or trouve)
        if a_url and not _CHEMIN_ABSOLU.match(texte):
            return
        if cle in _CLES_CHEMIN or _CHEMIN_ABSOLU.match(texte):
            if cle in _CLES_ECRITURE:
                action = "ecriture"
            elif cle in _CLES_LECTURE:
                action = "lecture"
            elif ecriture_outil:
                action = "ecriture"
            elif lecture_outil:
                action = "lecture"
            else:
                action = "ecriture"
            ajouter(action, texte)

    for cle, valeur in (arguments or {}).items():
        parcourir(valeur, str(cle).strip().lower())
    return operations


def verifier_appel(
    manifeste: Manifeste, outil: str, arguments: dict[str, Any], confirme: bool = False
) -> tuple[bool, str]:
    """Verifie toutes les actions sensibles d'un appel d'outil MCP."""
    for action, cible in operations_appel(outil, arguments):
        if action == "execution":
            return False, f"outil d'exécution non autorisé par le sandbox : {outil}"
        ok, raison = controler(manifeste, action, cible, confirme=confirme)
        if not ok:
            return False, raison
    return True, ""


def verifier_consigne(manifeste: Manifeste, consigne: str) -> tuple[bool, str]:
    """Refuse une skill qui demande un acces fichier/reseau non declare."""
    texte = str(consigne or "")
    for trouve in _PISTES_URL.findall(texte):
        hote = ""
        try:
            hote = (urllib.parse.urlsplit(trouve).hostname or "").lower()
        except ValueError:
            hote = ""
        ok, raison = autoriser_reseau(manifeste, hote)
        if not ok:
            return False, raison
    sans_url = _PISTES_URL.sub(" ", texte)
    for trouve in _PISTES_CHEMIN_ABS.findall(sans_url):
        chemin = trouve.removeprefix("file://")
        ok, raison = autoriser_lecture(manifeste, chemin)
        if not ok:
            return False, raison
    return True, ""
