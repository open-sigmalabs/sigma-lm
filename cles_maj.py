"""Cles publiques de mise a jour : trousseau, rotation et revocation.

Module pur : ni Qt, ni reseau, ni disque. Tout est decide a partir des arguments, donc
testable hors ligne. `mise_a_jour.py` fournit les listes (cle active, anciennes cles,
cles revoquees, version plancher).

Format de la ligne publiee dans le texte d'une release :
    SIGNATURE: <id>:<base64>     (nouveau, `id` = empreinte courte de la cle, 8 hexa)
    SIGNATURE: <base64>          (ancien format : signee avec la cle ACTIVE)

L'empreinte d'une cle est le debut du SHA-256 de ses 32 octets publics.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import re
from dataclasses import dataclass

import journal


class ErreurCle(Exception):
    """Signature ou cle refusee ; le message est destine a l'utilisateur (francais)."""


@dataclass(frozen=True)
class Cle:
    publique: str  # Ed25519, base64 (32 octets)
    fin: str | None = None  # derniere date d'acceptation (AAAA-MM-JJ) ; None = sans fin
    version_min: str | None = None  # cette cle ne signe que des versions >= celle-ci

    @property
    def id(self) -> str:
        return empreinte(self.publique)


_ID = re.compile(r"[0-9a-f]{8}")


def empreinte(publique: str) -> str:
    """Identifiant court d'une cle publique (base64) : 8 hexa du SHA-256 de ses octets."""
    try:
        brut = base64.b64decode(publique, validate=True)
    except Exception:
        raise ErreurCle("clé publique illisible : mise à jour refusée") from None
    if len(brut) != 32:
        raise ErreurCle("clé publique illisible : mise à jour refusée")
    return hashlib.sha256(brut).hexdigest()[:8]


def numeros(version: str) -> tuple[int, ...]:
    chiffres = re.findall(r"\d+", str(version or "").split("-")[0])
    return tuple(int(n) for n in chiffres) or (0,)


def plus_ancienne(a: str, b: str) -> bool:
    """Vrai si la version `a` est strictement plus ancienne que `b`."""
    x, y = numeros(a), numeros(b)
    taille = max(len(x), len(y))
    return x + (0,) * (taille - len(x)) < y + (0,) * (taille - len(y))


def analyser(ligne: str) -> tuple[str, str]:
    """(identifiant, base64) depuis `<id>:<base64>` ou `<base64>` ; l'id vaut « » sans prefixe."""
    ligne = (ligne or "").strip()
    if not ligne:
        raise ErreurCle(
            "la release ne donne pas de signature "
            "(ligne « SIGNATURE: … » absente) : mise à jour refusée"
        )
    if ":" not in ligne:
        return "", ligne
    identifiant, _, brut = ligne.partition(":")
    identifiant = identifiant.strip().lower()
    if not _ID.fullmatch(identifiant) or not brut.strip():
        raise ErreurCle(
            "identifiant de clé invalide dans la ligne « SIGNATURE: … » : mise à jour refusée"
        )
    return identifiant, brut.strip()


def choisir(
    identifiant: str,
    version: str | None,
    active: Cle,
    anciennes=(),
    revoquees: dict[str, str] | None = None,
    plancher: str = "",
    aujourdhui: datetime.date | None = None,
) -> Cle:
    """La cle qui peut valider cette release, ou ErreurCle (revoquee, inconnue, expiree...).

    Sans identifiant, la cle active est utilisee (releases publiees avant la rotation).
    La revocation passe avant tout : une cle revoquee est refusee meme si elle est connue.
    """
    revoquees = revoquees or {}
    if version and plancher and plus_ancienne(version, plancher):
        raise ErreurCle(
            f"la version {version} est sous la version minimale acceptée "
            f"({plancher}) : mise à jour refusée"
        )
    trousseau = {c.id: c for c in (active, *anciennes)}
    voulu = identifiant or active.id
    if voulu in revoquees:
        raison = f" ({revoquees[voulu]})" if revoquees[voulu] else ""
        raise ErreurCle(f"la clé de signature {voulu} est révoquée{raison} : mise à jour refusée")
    cle = trousseau.get(voulu)
    if cle is None:
        raise ErreurCle(f"clé de signature inconnue ({voulu}) : mise à jour refusée")
    jour = aujourdhui or datetime.date.today()
    if cle.fin:
        try:
            limite = datetime.date.fromisoformat(cle.fin)
        except ValueError:
            raise ErreurCle(
                f"date de fin invalide pour la clé {voulu} : mise à jour refusée"
            ) from None
        if jour > limite:
            raise ErreurCle(
                f"la clé de signature {voulu} a expiré le {cle.fin} : mise à jour refusée"
            )
    if cle.version_min and version and plus_ancienne(version, cle.version_min):
        raise ErreurCle(f"la clé {voulu} ne signe pas la version {version} : mise à jour refusée")
    return cle


def main(argv=None) -> int:
    """`python cles_maj.py id <cle publique base64>` : affiche l'identifiant a publier dans
    `SIGNATURE: <id>:<base64>` et dans la liste des cles revoquees."""
    import sys

    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2 or argv[0] != "id":
        journal.console(
            "usage : python cles_maj.py id <cle publique base64>",
            module="cles_maj",
            action="usage",
        )
        return 2
    try:
        journal.console(empreinte(argv[1]), module="cles_maj", action="empreinte")
    except ErreurCle as err:
        journal.console(str(err), module="cles_maj", action="erreur")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
