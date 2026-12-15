"""Qui repond a une phrase : un outil local ou le modele.

Un seul endroit, utilise par la fenetre et par le corpus de tests
(tests_corpus.tsv) : une phrase detournee par erreur se voit la.
"""
from __future__ import annotations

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
    outil: str  # app, refus, carte, devise, maths, outils, probleme, modele, arret
    reponse: str | None = None
    application: Any = None  # ResultatControleApp
    etat: str = "ok"         # annule ou trop_long quand outil == "arret"


def aiguiller(
    question: str,
    calculer: Callable[[str], tuple[str, str | None]],
    taux: Callable[[str, str], tuple[float, str] | None],
    simuler: bool = False,
) -> Aiguillage:
    """`calculer` rend (etat, reponse) ; `taux` rend (valeur, date) ou None."""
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
