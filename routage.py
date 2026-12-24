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
import journal

import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

import apps_controle
import cartes
import devises
import en_ligne
import filtre_pii
import filtre_sensible
import modeles_locaux
import outils
import problemes_texte
import reseau
import routeur_gemini
import routeur_nim
import securite


@dataclass
class Aiguillage:
    outil: str  # commande, app, refus, carte, devise, maths, outils, probleme, modele, arret
    reponse: str | None = None
    application: Any = None  # ResultatControleApp
    etat: str = "ok"  # annule ou trop_long quand outil == "arret"
    latence_ms: float = 0.0


@dataclass(frozen=True)
class Cascade:
    """Decision complete de la cascade N0 -> N1 -> N2."""

    etage: str  # dernier etage atteint : N0, N1 ou N2
    decision: str  # outil, local, demander ou cloud
    cible: str  # outil, modeles_locaux, routeur_nim ou routeur_gemini
    motif: str = ""
    outil: str = ""
    reponse: str | None = None
    application: Any = None
    etat: str = "ok"
    etages: tuple[str, ...] = ("N0",)
    confidentiel: bool = False
    simple: bool = False
    score_n1: float = 0.0
    latence_ms: float = 0.0
    latence_n0_ms: float = 0.0
    modele_local: str = ""
    modele_cloud: str = ""
    categorie_cloud: str = ""
    capacite_locale_insuffisante: bool = False
    aiguillage: Aiguillage | None = None

    @property
    def niveau(self) -> str:
        """Alias de `etage` (N0, N1, N2)."""
        return self.etage


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, apostrophes droites, espaces simples."""
    t = unicodedata.normalize(
        "NFD", (texte or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    )
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.split())


# Commandes de la barre. Mot entier : « /mode » oui, « /modele » non.
COMMANDES = (
    "mode",  # voir ou changer de mode
    "lecons",
    "lecon",  # mode Apprentissage
    "fichiers",
    "lire",
    "ecrire",  # mode Coding
    "skill",
    "skills",  # skills locales (5.5)
    "mcp",  # outils MCP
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


def _aiguiller_n0(
    question: str,
    calculer: Callable[[str], tuple[str, str | None]],
    taux: Callable[[str, str], tuple[float, str] | None],
    simuler: bool = False,
) -> Aiguillage:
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


def aiguiller(
    question: str,
    calculer: Callable[[str], tuple[str, str | None]],
    taux: Callable[[str, str], tuple[float, str] | None],
    simuler: bool = False,
) -> Aiguillage:
    """`calculer` rend (etat, reponse) ; `taux` rend (valeur, date) ou None."""
    debut = time.perf_counter()
    resultat = _aiguiller_n0(question, calculer, taux, simuler)
    resultat.latence_ms = (time.perf_counter() - debut) * 1000.0
    return resultat


SEUIL_N1_CONFIDENTIEL = 0.5
_ACTION_LOURDE = re.compile(
    r"\b(?:redige|redaction|ecris|ecrire|prepare|preparer|analyse|analyser|corrige|"
    r"corriger|explique|expliquer|resume|resumer|traduis|traduire|compare|comparer|"
    r"code|python|programme|algorithme|genere|generer|cree|creer|developpe|developper|"
    r"planifie|optimise|refactorise|dissertation|rapport|contrat|courrier|document|"
    r"article|poeme)\b"
)


def _calculer_vide(question: str) -> tuple[str, str | None]:
    return "ok", None


def _taux_vide(de: str, vers: str) -> tuple[float, str] | None:
    return None


def _modele_local_defaut() -> str:
    choix = modeles_locaux.lire_choix()
    if choix:
        modele = modeles_locaux.par_cle(choix)
        if modele is not None:
            return str(modele.fichier)
    return str(modeles_locaux.MODELES[0].fichier)


def scorer_n1(question: str, texte_supplementaire: str = "") -> tuple[float, bool, str]:
    """N1 : score de confidentialite local (ONNX si present, regex sinon).

    Rend (score, confidentiel, raison). Le modele `piily_onnx` reste sur la machine.
    """
    texte = question + ("\n" + texte_supplementaire if texte_supplementaire else "")
    sensible, pourquoi = filtre_sensible.detecter(texte)
    score = 1.0 if sensible else 0.0
    if filtre_pii.disponible():
        try:
            score = max(score, float(filtre_pii.score(texte)))
        except Exception as exc:
            journal.exception("routage_score_pii", exc)
    score = min(1.0, max(0.0, score))
    return score, bool(sensible or score >= SEUIL_N1_CONFIDENTIEL), pourquoi


def est_requete_simple(question: str) -> bool:
    """Requete legere : salutation, ou courte demande sans action lourde."""
    if en_ligne.est_simple(question):
        return True
    if _ACTION_LOURDE.search(normaliser(question)):
        return False
    if routeur_gemini.detecter_complexite(question).est_complexe:
        return False
    insuffisant, _ = routeur_gemini.capacite_locale_insuffisante(question)
    return not insuffisant


def cascade(
    question: str,
    calculer: Callable[[str], tuple[str, str | None]] | None = None,
    taux: Callable[[str, str], tuple[float, str] | None] | None = None,
    *,
    n0: Aiguillage | None = None,
    simuler: bool = False,
    mode: str = "auto",
    cle: bool = True,
    cle_refusee: bool = False,
    quota: Any = None,
    forcer_local: bool = False,
    externe: bool = False,
    texte_supplementaire: str = "",
    pseudo: bool = False,
    entreprise_interdit: bool = False,
) -> Cascade:
    """Cascade cout/latence : N0 deterministe -> N1 score local -> N2 local ou cloud.

    N0 (moins de 50 ms hors calcul lourd ou reseau de devise) : commandes, apps,
    refus, cartes, devises, maths, outils, petits problemes.
    N1 : score ONNX local (`piily_onnx`) de confidentialite, repli regex.
    N2 : `modeles_locaux` si local, sinon `routeur_gemini`/`routeur_nim` pour le cloud.
    """
    debut = time.perf_counter()
    if n0 is None:
        n0 = aiguiller(
            question,
            calculer or _calculer_vide,
            taux or _taux_vide,
            simuler,
        )
    latence_n0 = n0.latence_ms
    if n0.outil != "modele":
        return Cascade(
            etage="N0",
            decision="outil",
            cible="outil",
            outil=n0.outil,
            reponse=n0.reponse,
            application=n0.application,
            etat=n0.etat,
            etages=("N0",),
            latence_ms=(time.perf_counter() - debut) * 1000.0,
            latence_n0_ms=latence_n0,
            aiguillage=n0,
        )

    score_n1, confidentiel, _pourquoi = scorer_n1(question, texte_supplementaire)
    simple = est_requete_simple(question)
    accueil = en_ligne.est_simple(question)

    def local(motif: str) -> Cascade:
        return Cascade(
            etage="N2",
            decision="local",
            cible="modeles_locaux",
            motif=motif,
            etages=("N0", "N1", "N2"),
            confidentiel=confidentiel,
            simple=simple,
            score_n1=score_n1,
            latence_ms=(time.perf_counter() - debut) * 1000.0,
            latence_n0_ms=latence_n0,
            modele_local=_modele_local_defaut(),
            aiguillage=n0,
        )

    if forcer_local:
        return local("Local · demandé avec /local")
    if reseau.coupe():
        return local("Local · réseau coupé (--sans-reseau)")
    if mode == "jamais":
        return local("Local · modèle en ligne désactivé")
    if entreprise_interdit:
        return local("Local · envoi en ligne interdit par l'entreprise")
    # N1 : confidentiel et sans action lourde -> local, meme si la pseudonymisation est permise.
    if confidentiel and (not pseudo or simple):
        return local("Confidentiel (N1) · reste en local")
    if accueil:
        return local("Local")
    if not cle:
        return local("NVIDIA non configuré · mode standard")
    if cle_refusee:
        return local("Clé NVIDIA refusée · mode standard")
    if quota is not None and not bool(getattr(quota, "disponible", True)):
        raison = str(getattr(quota, "raison_blocage", "") or "Quota atteint")
        return local(f"{raison} · mode standard"[:90])
    if mode == "demander" or externe:
        motif = (
            "Le texte vient du presse-papiers ou d'une sélection."
            if externe and mode != "demander"
            else "Cette demande demande un grand modèle."
        )
        return Cascade(
            etage="N2",
            decision="demander",
            cible="routeur_gemini",
            motif=motif,
            etages=("N0", "N1", "N2"),
            confidentiel=confidentiel,
            simple=simple,
            score_n1=score_n1,
            latence_ms=(time.perf_counter() - debut) * 1000.0,
            latence_n0_ms=latence_n0,
            aiguillage=n0,
        )

    # N2 cloud : capacite locale (Gemini) puis classement et modele NVIDIA.
    insuffisant, raison_capacite = routeur_gemini.capacite_locale_insuffisante(question)
    categorie = routeur_nim.classer(question)
    modele_cloud = routeur_nim.modele_pour(categorie)
    motif_cloud = "Cloud · " + (raison_capacite or "routeur NIM")
    return Cascade(
        etage="N2",
        decision="cloud",
        cible="routeur_nim",
        motif=motif_cloud,
        etages=("N0", "N1", "N2"),
        confidentiel=confidentiel,
        simple=simple,
        score_n1=score_n1,
        latence_ms=(time.perf_counter() - debut) * 1000.0,
        latence_n0_ms=latence_n0,
        modele_cloud=str(modele_cloud),
        categorie_cloud=str(categorie),
        capacite_locale_insuffisante=bool(insuffisant),
        aiguillage=n0,
    )
