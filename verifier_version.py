"""Verifie que la version publiee est la meme partout.

Source unique : VERSION dans config.py.
Fichiers verifies : README.md, SECURITY.md et le manifeste de build
(dist/build-manifest.json). Code retour 0 si tout est coherent, 1 sinon.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import journal

RACINE = Path(__file__).resolve().parent
_VERSION = re.compile(r'^\s*VERSION\s*=\s*"([^"]+)"', re.M)


def version_source(racine: Path = RACINE) -> str:
    texte = (racine / "config.py").read_text(encoding="utf-8")
    m = _VERSION.search(texte)
    if m is None:
        raise ValueError("VERSION absente de config.py")
    return m.group(1)


def verifier(racine: Path = RACINE, manifeste: Path | None = None) -> list[str]:
    version = version_source(racine)
    erreurs: list[str] = []
    readme = (racine / "README.md").read_text(encoding="utf-8")
    if f"Latest release: v{version}" not in readme:
        erreurs.append(f"README.md : badge de version different de v{version}")
    if f"Sigma-Setup-{version}.exe" not in readme:
        erreurs.append(f"README.md : Sigma-Setup-{version}.exe absent")
    security = (racine / "SECURITY.md").read_text(encoding="utf-8")
    if f"| {version} (latest release) | Yes |" not in security:
        erreurs.append(f"SECURITY.md : ligne de version differente de {version}")
    if f"Older than {version}" not in security:
        erreurs.append(f"SECURITY.md : ligne « Older than {version} » absente")
    chemin = manifeste or racine / "dist" / "build-manifest.json"
    if not chemin.exists():
        erreurs.append(f"manifeste de build absent : {chemin}")
    else:
        try:
            data = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            erreurs.append(f"manifeste de build illisible : {exc}")
        else:
            trouvee = data.get("version") if isinstance(data, dict) else None
            if trouvee != version:
                erreurs.append(
                    f"build-manifest.json : version {trouvee!r} differente de {version!r}"
                )
    return erreurs


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    manifeste = Path(args[0]) if args else None
    try:
        erreurs = verifier(manifeste=manifeste)
    except (OSError, ValueError) as exc:
        journal.console(f"ECHEC version : {exc}", module="verifier_version", action="erreur")
        return 1
    if erreurs:
        journal.console("ECHEC coherence des versions :", module="verifier_version", action="echec")
        for erreur in erreurs:
            journal.console(f"- {erreur}", module="verifier_version", action="detail")
        return 1
    journal.console(
        f"Versions coherentes : {version_source()} "
        "(config.py, README.md, SECURITY.md, build-manifest.json)",
        module="verifier_version",
        action="controle",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
