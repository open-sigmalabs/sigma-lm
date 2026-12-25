"""Regles d'interface : grille d'espacement de 4 px (voir design.py)."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
APPELS = {"setContentsMargins", "setSpacing", "addSpacing", "insertSpacing"}


class TestGrilleEspacement(unittest.TestCase):
    def test_marges_et_espacements_sur_la_grille(self):
        ecarts = []
        for fichier in [*RACINE.glob("*.py"), *RACINE.glob("*.pyw")]:
            if fichier.name.startswith("tests_"):
                continue
            for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
                if not (
                    isinstance(noeud, ast.Call)
                    and isinstance(noeud.func, ast.Attribute)
                    and noeud.func.attr in APPELS
                ):
                    continue
                # insertSpacing(position, taille) : seule la taille compte
                args = noeud.args[1:] if noeud.func.attr == "insertSpacing" else noeud.args
                for arg in args:
                    # « MARGE + 24 » : MARGE est la place de l'ombre, seul l'ajout compte
                    if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add):
                        arg = arg.right
                    if isinstance(arg, ast.Constant) and arg.value % 4:
                        ecarts.append(f"{fichier.name}:{noeud.lineno} -> {arg.value}")
        self.assertEqual(ecarts, [], "valeurs hors de la grille de 4 px")

    def test_jetons(self):
        import design

        for nom in ("E1", "E2", "E3", "E4", "E6", "E8", "CONTROLE", "COLONNE"):
            self.assertEqual(getattr(design, nom) % 4, 0, nom)


if __name__ == "__main__":
    unittest.main()
