"""Tests du typage statique progressif : configuration mypy et CI."""

import unittest
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES_COEUR = (
    "agent.py",
    "routage.py",
    "routeur_gemini.py",
    "routeur_nim.py",
    "mcp.py",
    "securite.py",
    "filtre_pii.py",
    "filtre_sensible.py",
)


class TestTypage(unittest.TestCase):
    def test_mypy_strict_sur_les_modules_coeur(self):
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        mypy = config["tool"]["mypy"]
        self.assertIs(mypy["strict"], True)
        self.assertEqual(tuple(mypy["files"]), MODULES_COEUR)
        for module in MODULES_COEUR:
            self.assertTrue((ROOT / module).is_file(), module)

    def test_ci_lance_mypy(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("mypy==", ci)
        self.assertIn("python -m mypy", ci)

    def test_type_ignore_justifies_dans_les_modules_sensibles(self):
        sensibles = ("securite.py", "filtre_sensible.py", "filtre_pii.py", "mcp.py", "agent.py")
        for nom in sensibles:
            for numero, ligne in enumerate(
                (ROOT / nom).read_text(encoding="utf-8").splitlines(), 1
            ):
                if "type: ignore" not in ligne:
                    continue
                apres = ligne.split("type: ignore", 1)[1]
                self.assertIn("#", apres, f"{nom}:{numero} : type: ignore sans justification")
