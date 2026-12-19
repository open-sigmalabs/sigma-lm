"""Qui repond a une phrase : un outil local ou le modele.

Un seul endroit, utilise par la fenetre et par le corpus de tests
(tests_corpus.tsv) : une phrase detournee par erreur se voit la.

Ordre de verification (le premier qui reconnait la phrase gagne) :
  1. commande  : « /mode », « /lecons », « /skill »... (mot entier, apres normalisation)
  2. app       : ouvrir / fermer une application
  3. refus     : calcul demesure
  4. carte     : lieu, itineraire, commerce
  5. devise    : conversion avec un vrai taux
  6. maths     : calculs et exercices
  7. outils    : pourcentage, unites, date
  8. probleme  : petit probleme en texte
  9. modele    : tout le reste
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

import apps_controle
import cartes
import devises
import outils
import problemes_texte
import securite


@dataclass
class Aiguillage:
    outil: str  # commande, app, refus, carte, devise, maths, outils, probleme, modele, arret
    reponse: str | None = None
    application: Any = None  # ResultatControleApp
    etat: str = "ok"         # annule ou trop_long quand outil == "arret"


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, apostrophes droites, espaces simples."""
    t = unicodedata.normalize("NFD", (texte or "").lower().replace("\u2019", "'").replace("\u2018", "'"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.split())


# Commandes de la barre. Mot entier : « /mode » oui, « /modele » non.
COMMANDES = (
    "mode",                # voir ou changer de mode
    "lecons", "lecon",     # mode Apprentissage
    "fichiers", "lire", "ecrire",  # mode Coding
    "skill", "skills",     # skills locales (5.5)
    "mcp",                 # outils MCP
)
_COMMANDE = re.compile(r"/(?:" + "|".join(COMMANDES) + r")(?=\s|$)")


def est_commande(question: str) -> bool:
    return bool(_COMMANDE.match(normaliser(question)))


def canonique(question: str) -> str:
    """« /Leçon x » → « /lecon x » : seul le mot de la commande est normalisé, le reste est gardé."""
    if not est_commande(question):
        return question
    debut, _, reste = question.strip().partition(" ")
    return normaliser(debut) + (" " + reste if reste else "")


def aiguiller(
    question: str,
    calculer: Callable[[str], tuple[str, str | None]],
    taux: Callable[[str, str], tuple[float, str] | None],
    simuler: bool = False,
) -> Aiguillage:
    """`calculer` rend (etat, reponse) ; `taux` rend (valeur, date) ou None."""
    if est_commande(question):
        return Aiguillage("commande")
    application = apps_controle.executer_demande(question, dry_run=simuler)
    if application is not None:
        return Aiguillage("app", application.message, application)
    if securite.calcul_demesure(question):
        return Aiguillage("refus")
    reponse = cartes.repondre(question)
    if reponse:
        return Aiguillage("carte", reponse)
    conversion = devises.analyser(question)
    if conversion:
        montant, de, vers = conversion
        return Aiguillage("devise", devises.rediger(montant, de, vers, taux(de, vers)))
    etat, reponse = calculer(question)
    if etat in ("annule", "trop_long"):
        return Aiguillage("arret", etat=etat)
    if reponse:
        return Aiguillage("maths", reponse)
    for nom, module in (("outils", outils), ("probleme", problemes_texte)):
        reponse = module.repondre(question)
        if reponse:
            return Aiguillage(nom, reponse)
    return Aiguillage("modele")
