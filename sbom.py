"""Dependances figees et SBOM, sans reseau.

    python sbom.py --check               echoue (code 1) si une dependance n'est pas figee
    python sbom.py --cyclonedx [fichier]  ecrit un SBOM CycloneDX 1.5 (JSON) ; stdout sans fichier
    python sbom.py --spdx [fichier]       ecrit un SBOM SPDX 2.3 (JSON) ; stdout sans fichier

`requirements.txt` dit ce que Sigma accepte (bornes) ; `requirements.lock` dit ce qui est
installe (versions exactes + SHA-256 des archives, pour `pip --require-hashes`). Le SBOM
est fabrique a partir du fichier lock : meme entree, meme sortie (octet pour octet), sauf
l'horodatage si `SOURCE_DATE_EPOCH` n'est pas donne.

Module sans dependance : bibliotheque standard seulement.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import journal

ICI = Path(__file__).resolve().parent
_LIGNE_PAQUET = re.compile(r"^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)\s*(?:\\\s*)?$")
_HASH = re.compile(r"--hash=sha256:([0-9a-fA-F]{64})")
_NOM = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*(.*)$")


@dataclass
class Paquet:
    nom: str
    version: str
    hashes: list[str] = field(default_factory=list)


def normaliser(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", (nom or "").strip().lower())


def lire_exigences(texte: str) -> list[tuple[str, str]]:
    """[(nom, bornes)] depuis requirements.txt (commentaires et lignes vides ignores)."""
    resultat = []
    for brute in (texte or "").splitlines():
        ligne = brute.split("#", 1)[0].strip()
        if not ligne or ligne.startswith("-"):
            continue
        m = _NOM.match(ligne)
        if m:
            resultat.append((m.group(1), m.group(2).strip()))
    return resultat


def lire_lock(texte: str) -> tuple[list[Paquet], list[str]]:
    """Paquets du fichier lock et erreurs de format (ligne sans version exacte ou sans hash)."""
    paquets: list[Paquet] = []
    erreurs: list[str] = []
    courant: Paquet | None = None
    for brute in (texte or "").splitlines():
        ligne = brute.split("#", 1)[0].rstrip()
        if not ligne.strip():
            continue
        m = _LIGNE_PAQUET.match(ligne.strip())
        if m is None:
            m2 = re.match(r"^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)(.*)$", ligne.strip())
            if m2 and _HASH.search(ligne):
                m = m2
        if m:
            courant = Paquet(m.group(1), m.group(2))
            paquets.append(courant)
            for h in _HASH.findall(ligne):
                courant.hashes.append(h.lower())
            continue
        if ligne.startswith((" ", "\t")) and _HASH.search(ligne):
            if courant is None:
                erreurs.append("hash sans paquet")
            else:
                for h in _HASH.findall(ligne):
                    courant.hashes.append(h.lower())
            continue
        if courant is not None and ligne.strip() == "\\":
            continue
        erreurs.append(f"ligne de lock invalide : {brute.strip()[:60]}")
    for p in paquets:
        if not p.hashes:
            erreurs.append(f"{p.nom}=={p.version} n'a pas de hash SHA-256")
        for h in p.hashes:
            if not re.fullmatch(r"[0-9a-f]{64}", h):
                erreurs.append(f"{p.nom} : hash invalide")
    return paquets, erreurs


def verifier(exigences: str, lock: str) -> list[str]:
    """Liste des problemes : dependance non figee, version inexacte, hash manquant."""
    problemes = []
    paquets, erreurs = lire_lock(lock)
    problemes.extend(erreurs)
    par_nom = {normaliser(p.nom): p for p in paquets}
    for nom, bornes in lire_exigences(exigences):
        cle = normaliser(nom)
        p = par_nom.get(cle)
        if p is None:
            problemes.append(f"{nom} n'est pas fige dans requirements.lock")
            continue
        if not re.fullmatch(r"[0-9]+(?:\.[0-9A-Za-z]+)*", p.version):
            problemes.append(f"{nom} : version non exacte ({p.version})")
        if not p.hashes:
            problemes.append(f"{nom} : hash SHA-256 manquant")
        else:
            for h in p.hashes:
                if not re.fullmatch(r"[0-9a-f]{64}", h):
                    problemes.append(f"{nom} : hash SHA-256 invalide")
        # les bornes simples >= et < du requirements.txt doivent couvrir la version figee
        try:
            from packaging.version import Version  # installation locale seulement
        except Exception:
            Version = None
        if Version is not None and bornes:
            try:
                v = Version(p.version)
                for m in re.finditer(r"(>=|<=|==|>|<)\s*([0-9A-Za-z_.+-]+)", bornes):
                    op, cible = m.group(1), Version(m.group(2))
                    ok = {
                        ">=": v >= cible,
                        "<=": v <= cible,
                        "==": v == cible,
                        ">": v > cible,
                        "<": v < cible,
                    }[op]
                    if not ok:
                        problemes.append(f"{nom}=={p.version} ne respecte pas {op}{cible}")
            except Exception as exc:
                journal.exception("sbom_contrainte", exc)
    for nom in par_nom:
        if nom not in {normaliser(n) for n, _ in lire_exigences(exigences)}:
            # dependance transitive du lock : autorisee, mais doit rester figee
            pass
    return problemes


def _version_sigma() -> str:
    try:
        import config

        return config.VERSION
    except Exception:
        return "0.0.0"


def _horodatage() -> str:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.strip().isdigit():
        dt = datetime.datetime.fromtimestamp(int(epoch.strip()), datetime.timezone.utc)
    else:
        dt = datetime.datetime.now(datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def cyclonedx(
    paquets: list[Paquet], version: str | None = None, horodatage: str | None = None
) -> dict:
    version = version or _version_sigma()
    bom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": horodatage or _horodatage(),
            "component": {
                "type": "application",
                "bom-ref": "sigma",
                "name": "Sigma",
                "version": version,
                "licenses": [{"license": {"id": "MIT"}}],
            },
            "tools": [{"name": "sbom.py (Sigma)"}],
        },
        "components": [],
    }
    for p in sorted(paquets, key=lambda x: normaliser(x.nom)):
        ref = f"pkg:pypi/{normaliser(p.nom)}@{p.version}"
        composant = {
            "type": "library",
            "bom-ref": ref,
            "name": normaliser(p.nom),
            "version": p.version,
            "purl": ref,
        }
        if p.hashes:
            composant["hashes"] = [{"alg": "SHA-256", "content": h} for h in sorted(set(p.hashes))]
        bom["components"].append(composant)
    graine = json.dumps(bom["components"], sort_keys=True)
    ident = uuid.uuid5(
        uuid.NAMESPACE_URL, "sigma-sbom:" + hashlib.sha256(graine.encode()).hexdigest()
    )
    bom["serialNumber"] = f"urn:uuid:{ident}"
    return {
        "bomFormat": bom["bomFormat"],
        "specVersion": bom["specVersion"],
        "serialNumber": bom["serialNumber"],
        "version": 1,
        "metadata": bom["metadata"],
        "components": bom["components"],
    }


def spdx(paquets: list[Paquet], version: str | None = None, horodatage: str | None = None) -> dict:
    """SBOM SPDX 2.3 (JSON) deterministe a partir du fichier lock."""
    version = version or _version_sigma()
    tries = sorted(paquets, key=lambda x: (normaliser(x.nom), x.version))
    packages = [
        {
            "SPDXID": "SPDXRef-Package-sigma",
            "name": "Sigma",
            "versionInfo": version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "MIT",
            "licenseDeclared": "MIT",
            "copyrightText": "NOASSERTION",
            "supplier": "Organization: open-sigmalabs",
        }
    ]
    relationships = [
        {
            "spdxElementId": "SPDXRef-DOCUMENT",
            "relationshipType": "DESCRIBES",
            "relatedSpdxElement": "SPDXRef-Package-sigma",
        }
    ]
    vus: dict[str, int] = {}
    for p in tries:
        nom = normaliser(p.nom)
        slug = re.sub(r"[^A-Za-z0-9.-]+", "-", f"{nom}-{p.version}")
        base = f"SPDXRef-Package-{slug}"
        vus[base] = vus.get(base, 0) + 1
        identifiant = base if vus[base] == 1 else f"{base}-{vus[base]}"
        purl = f"pkg:pypi/{nom}@{p.version}"
        paquet: dict[str, object] = {
            "SPDXID": identifiant,
            "name": nom,
            "versionInfo": p.version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "NOASSERTION",
            "copyrightText": "NOASSERTION",
            "supplier": "NOASSERTION",
            "externalRefs": [
                {
                    "referenceCategory": "PACKAGE-MANAGER",
                    "referenceType": "purl",
                    "referenceLocator": purl,
                }
            ],
        }
        if p.hashes:
            paquet["checksums"] = [
                {"algorithm": "SHA256", "checksumValue": h} for h in sorted(set(p.hashes))
            ]
        packages.append(paquet)
        relationships.append(
            {
                "spdxElementId": "SPDXRef-Package-sigma",
                "relationshipType": "DEPENDS_ON",
                "relatedSpdxElement": identifiant,
            }
        )
    graine = json.dumps(
        {
            "version": version,
            "packages": [
                {"name": normaliser(p.nom), "version": p.version, "hashes": sorted(set(p.hashes))}
                for p in tries
            ],
        },
        sort_keys=True,
    )
    empreinte = hashlib.sha256(graine.encode()).hexdigest()
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"Sigma-{version}",
        "documentNamespace": (
            f"https://github.com/open-sigmalabs/sigma-lm/sbom/spdx/{version}/{empreinte}"
        ),
        "creationInfo": {
            "created": horodatage or _horodatage(),
            "creators": ["Tool: sbom.py (Sigma)"],
        },
        "documentDescribes": ["SPDXRef-Package-sigma"],
        "packages": packages,
        "relationships": relationships,
    }


def main(argv=None, racine=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    racine = Path(racine) if racine else ICI
    try:
        exigences = (racine / "requirements.txt").read_text(encoding="utf-8")
        lock = (racine / "requirements.lock").read_text(encoding="utf-8")
    except OSError as err:
        journal.console(f"erreur : {err}", module="sbom", action="lecture")
        return 1
    paquets, erreurs = lire_lock(lock)
    if "--check" in argv:
        problemes = verifier(exigences, lock)
        if problemes:
            for p in problemes:
                journal.console("ECHEC : " + p, module="sbom", action="echec")
            return 1
        journal.console(
            f"OK : toutes les dépendances sont figées ({len(paquets)} paquets, hashes SHA-256).",
            module="sbom",
            action="ok",
        )
        return 0
    fichiers = [a for a in argv if not a.startswith("--")]
    if "--cyclonedx" in argv:
        bom = cyclonedx(paquets)
        texte = json.dumps(bom, ensure_ascii=False, indent=2) + "\n"
        if fichiers:
            Path(fichiers[0]).write_text(texte, encoding="utf-8")
        else:
            sys.stdout.write(texte)
        return 0
    if "--spdx" in argv or "--spdx-json" in argv:
        bom = spdx(paquets)
        texte = json.dumps(bom, ensure_ascii=False, indent=2) + "\n"
        if fichiers:
            Path(fichiers[0]).write_text(texte, encoding="utf-8")
        else:
            sys.stdout.write(texte)
        return 0
    journal.console(
        "usage : python sbom.py --check | --cyclonedx [fichier] | --spdx [fichier]",
        module="sbom",
        action="usage",
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
