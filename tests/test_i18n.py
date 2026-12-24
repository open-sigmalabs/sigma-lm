"""Tests d'internationalisation : fichiers locales/fr.json et locales/en.json."""

import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestI18n(unittest.TestCase):
    def charger(self, code):
        return json.loads((ROOT / "locales" / f"{code}.json").read_text(encoding="utf-8"))

    def test_fichiers_valides_et_parite_des_cles(self):
        fr = self.charger("fr")
        en = self.charger("en")
        self.assertEqual(sorted(fr), ["fragments", "prefixes_message", "textes"])
        self.assertEqual(sorted(en), ["fragments", "prefixes_message", "textes"])
        for section in ("textes", "fragments"):
            self.assertTrue(fr[section], section)
            self.assertEqual(set(fr[section]), set(en[section]), section)
            for cle, valeur in fr[section].items():
                self.assertIsInstance(cle, str)
                self.assertTrue(cle, section)
                self.assertEqual(valeur, cle, section)
            for cle, valeur in en[section].items():
                self.assertIsInstance(valeur, str)
                self.assertTrue(valeur, cle)
        self.assertTrue(en["prefixes_message"])
        self.assertEqual(fr["prefixes_message"], en["prefixes_message"])

    def test_aucune_chaine_traduisible_dans_langue(self):
        source = (ROOT / "langue.py").read_text(encoding="utf-8")
        fr = self.charger("fr")
        cles = set(fr["textes"]) | set(fr["fragments"])
        for noeud in ast.walk(ast.parse(source)):
            if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
                self.assertNotIn(noeud.value, cles, noeud.value)

    def test_langue_charge_les_donnees_des_locales(self):
        import langue

        fr = self.charger("fr")
        en = self.charger("en")
        self.assertEqual(langue._EN, en["textes"])
        self.assertEqual(langue._FRAGMENTS, en["fragments"])
        self.assertEqual(langue._locale("en")["prefixes_message"], en["prefixes_message"])
        self.assertEqual(set(langue._locale("fr")["textes"]), set(fr["textes"]))
        self.assertEqual(set(langue._locale("fr")["fragments"]), set(fr["fragments"]))
        self.assertEqual(langue._locale("en")["prefixes_message"], fr["prefixes_message"])
