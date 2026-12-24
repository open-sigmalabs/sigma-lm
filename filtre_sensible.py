"""Aiguilleur de confidentialite : repere les donnees personnelles avant tout
envoi vers un service cloud (NVIDIA). Si quelque chose de sensible est detecte,
la question reste sur le modele local.

Le choix est volontairement prudent : mieux vaut garder une question banale en
local que d'envoyer une adresse ou un numero chez un tiers.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import Any

import filtre_pii

# Formats qui ne trompent pas : on les repere tels quels.
MOTIFS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("adresse e-mail", re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")),
    # l'IBAN passe avant le telephone : un IBAN commence souvent par des
    # chiffres qu'un motif de telephone prendrait pour un numero
    ("IBAN", re.compile(r"\b(?:FR|DE|BE|CH|LU|ES|IT|NL|GB)\d{2}(?:\s?[A-Z0-9]{4}){2,7}\b")),
    ("numéro de téléphone", re.compile(r"(?:\+33|0)\s?[1-9](?:[\s.\-]?\d{2}){4}")),
    ("numéro de carte bancaire", re.compile(r"\b\d{4}(?:[\s-]?\d{4}){3}\b")),
    (
        "adresse postale",
        re.compile(
            r"\b\d{1,4}\s+(?:rue|avenue|av\.|boulevard|bd|impasse|chemin|place|route|"
            r"all[ée]e|quai|cours|square)\s+\w",
            re.I,
        ),
    ),
    ("code postal et ville", re.compile(r"\b\d{5}\s+[A-ZÉÈÊÀÇ][\w'’\- éèêàç]{2,}")),
    (
        "date de naissance",
        re.compile(
            r"\b(?:n[ée]{1,2}\s+le|date\s+de\s+naissance)\s*:?\s*\d{1,2}[/\s.-]\d{1,2}[/\s.-]\d{2,4}",
            re.I,
        ),
    ),
    (
        "clé d'API",
        re.compile(
            r"\b(?:sk|nvapi|ghp|gho|xox[abp])[-_][A-Za-z0-9_\-]{12,}|\bAIza[0-9A-Za-z_\-]{20,}"
        ),
    ),
)

# Tournures qui trahissent une information personnelle sans format fixe.
INDICES: tuple[str, ...] = (
    "je m'appelle",
    "mon nom",
    "mon prenom",
    "ma date de naissance",
    "mon adresse",
    "mon domicile",
    "j'habite",
    "mon telephone",
    "mon portable",
    "mon numero",
    "mon mail",
    "mon email",
    "mon compte bancaire",
    "mon iban",
    "ma banque",
    "mon salaire",
    "ma paie",
    "ma fiche de paie",
    "mon mot de passe",
    "mon code pin",
    "mon passeport",
    "ma carte d'identite",
    "ma securite sociale",
    "mon medecin",
    "mon ordonnance",
    "ma maladie",
    "mon diagnostic",
    "mon traitement",
    "mon dossier medical",
    "mon fils",
    "ma fille",
    "mon enfant",
    "ma femme",
    "mon mari",
    "mon conjoint",
    "mon employeur",
    "je travaille chez",
    "mes impots",
    "mon releve",
    "mon avocat",
    "mon notaire",
    # memes tournures en anglais (0.0.4) : la langue ne doit pas contourner le filtre
    "my name is",
    "my home address",
    "my address",
    "i live at",
    "my phone",
    "my mobile",
    "my email",
    "my e-mail",
    "my password",
    "my passcode",
    "my pin",
    "my iban",
    "my bank",
    "my salary",
    "my payslip",
    "my passport",
    "my id card",
    "social security",
    "my ssn",
    "date of birth",
    "my birthday",
    "my doctor",
    "my diagnosis",
    "my prescription",
    "my medical",
    "my lawyer",
    "my son",
    "my daughter",
    "my wife",
    "my husband",
    "my employer",
    "i work at",
    "my tax",
)

# Parmi les indices, ceux dont la valeur suit la tournure (« mon adresse est... ») : la
# pseudonymisation remplace la valeur, la tournure seule ne trahit plus rien. Les autres
# (sante, famille, droit, impots...) disent quelque chose par leur sens : rien ne les masque.
INDICES_MASQUABLES: tuple[str, ...] = (
    "je m'appelle",
    "mon nom",
    "mon prenom",
    "ma date de naissance",
    "mon adresse",
    "mon domicile",
    "j'habite",
    "mon telephone",
    "mon portable",
    "mon numero",
    "mon mail",
    "mon email",
    "mon iban",
    "mon salaire",
    "ma paie",
    "mon mot de passe",
    "mon code pin",
    "mon passeport",
    "ma carte d'identite",
    "ma securite sociale",
    "mon compte bancaire",
)

_ESPACES = re.compile(r"\s+")

# Lettres d'autres alphabets qui ressemblent a des lettres latines (contournement classique).
_SOSIES = str.maketrans("аеорсхуіјѕԁɡⅼ", "aeopcxyijsdgl")


def normaliser(texte: str) -> str:
    """Texte « a plat » pour la detection : formes pleine chasse, espaces insecables,
    caracteres invisibles et sosies cyrilliques ramenes a l'ecriture latine."""
    norm = unicodedata.normalize("NFKC", str(texte or ""))
    norm = "".join(
        ch for ch in norm if unicodedata.category(ch) not in ("Cf", "Cs", "Co") or ch in "\n\t"
    )
    norm = norm.replace("\u00ad", "").replace("\u200b", "").replace("\ufeff", "")
    norm = norm.translate(_SOSIES)
    return re.sub(r"[ 	]{2,}", " ", norm)  # espaces doubles (ex. fine + normale) : un seul


_MOTS_PRIVES: tuple[str, ...] = ()


def regler_mots_prives(mots: Iterable[str] | None) -> None:
    """Mots ou expressions choisis par l'utilisateur : toute question qui en
    contient un reste en local (noms de projets, de clients, de proches...)."""
    global _MOTS_PRIVES
    propres = {_ESPACES.sub(" ", _plat(str(m)).strip()) for m in (mots or ())}
    _MOTS_PRIVES = tuple(sorted(m for m in propres if len(m) >= 2))


def activer_modele_pii(actif: bool) -> None:
    """Active ou desactive le modele local en seconde barriere (regex toujours active)."""
    filtre_pii.activer(actif)


def _plat(texte: str) -> str:
    """Minuscules, sans accents, apostrophes uniformes, espaces simples."""
    norm = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    sans = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return _ESPACES.sub(" ", sans)


def _indice_present(indice: str, plat: str) -> bool:
    """Tournure presente dans le texte a plat. Les tournures anglaises demandent une fin
    de mot (« my pin » ne doit pas reperer « my pink car »)."""
    if indice not in plat:
        return False
    if indice.split(" ")[0] in ("my", "i", "social", "date"):
        return re.search(re.escape(indice) + r"(?!\w)", plat) is not None
    return True


def detecter(texte: str) -> tuple[bool, str]:
    """Retourne (donnee_sensible, raison lisible). La raison sert au statut."""
    if not texte or not texte.strip():
        return False, ""
    lisible = normaliser(texte)
    for nom, motif in MOTIFS:
        trouve = motif.search(lisible)
        if trouve:
            return True, nom
    plat = _plat(lisible)
    for mot in _MOTS_PRIVES:
        if re.search(r"(?<!\w)" + re.escape(mot) + r"(?!\w)", plat):
            return True, f"mot privé « {mot} »"
    for indice in INDICES:
        if _indice_present(indice, plat):
            return True, f"« {indice} »"
    spans = filtre_pii.detecter(texte)
    if spans:
        _debut, _fin, classe = spans[0]
        return True, f"donnée personnelle ({filtre_pii.libelle(classe)})"
    return False, ""


def detecter_residuel(texte: str) -> tuple[bool, str]:
    """Comme `detecter`, sans les tournures dont la valeur a deja ete pseudonymisee.

    Sert au second controle apres pseudonymisation : il ne reste « sensible » que ce
    que la pseudonymisation ne sait pas cacher (formats, mots prives, modele PII, sens).
    """
    if not texte or not texte.strip():
        return False, ""
    lisible = normaliser(texte)
    for nom, motif in MOTIFS:
        if motif.search(lisible):
            return True, nom
    plat = _plat(lisible)
    for mot in _MOTS_PRIVES:
        if re.search(r"(?<!\w)" + re.escape(mot) + r"(?!\w)", plat):
            return True, f"mot privé « {mot} »"
    for indice in INDICES:
        if indice not in INDICES_MASQUABLES and _indice_present(indice, plat):
            return True, f"« {indice} »"
    spans = filtre_pii.detecter(texte)
    if spans:
        return True, f"donnée personnelle ({filtre_pii.libelle(spans[0][2])})"
    return False, ""


def spans_mots_prives(texte: str) -> list[tuple[int, int]]:
    """Positions (dans le texte d'origine) des mots prives choisis par l'utilisateur."""
    if not _MOTS_PRIVES or not texte:
        return []
    plat, index = [], []
    for position, car in enumerate(texte):
        norm = unicodedata.normalize("NFD", car.lower().replace("’", "'"))
        for c in norm:
            if not unicodedata.combining(c):
                plat.append(c)
                index.append(position)
    chaine = "".join(plat)
    trouves = []
    for mot in _MOTS_PRIVES:
        for m in re.finditer(r"(?<!\w)" + re.escape(mot) + r"(?!\w)", chaine):
            trouves.append((index[m.start()], index[m.end() - 1] + 1))
    return trouves


def masquer(texte: str) -> str:
    """Remplace les formats sensibles et les mots prives par un repere neutre.

    Sert aux extraits de pages web : une page peut contenir un e-mail ou un
    telephone d'un tiers ; mieux vaut ne pas le transmettre.
    """
    for _nom, motif in MOTIFS:
        texte = motif.sub("[masqué]", texte)
    for mot in _MOTS_PRIVES:
        texte = re.sub(r"(?<!\w)" + re.escape(mot) + r"(?!\w)", "[mot privé]", texte, flags=re.I)
    spans = filtre_pii.detecter(texte)
    for debut, fin, _classe in sorted(spans, reverse=True):
        texte = texte[:debut] + "[masqué]" + texte[fin:]
    return texte


def epurer(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Retire de l'historique les echanges qui contiennent une donnee personnelle.

    La consigne systeme et la demande en cours restent : la demande est verifiee
    a part, avant d'etre proposee au cloud. Une question et sa reponse partent
    ensemble ou pas du tout. Tout autre message systeme (skill, lecon, note) avec une
    donnee personnelle est retire : derniere barriere, apres les filtres en amont.
    """
    if len(messages) < 2:
        return list(messages)
    propres: list[dict[str, Any]] = []
    tour: list[dict[str, Any]] = []

    def vider() -> None:
        if not any(detecter(str(m.get("content", "")))[0] for m in tour):
            propres.extend(tour)
        tour.clear()

    for rang, message in enumerate(messages[:-1]):
        if message.get("role") == "system":
            vider()
            # la consigne de base (rang 0) reste ; un message système ajouté plus tard
            # (skill, leçon, note, document) est retiré s'il contient une donnée personnelle
            if rang == 0 or not detecter(str(message.get("content", "")))[0]:
                propres.append(message)
            continue
        if message.get("role") == "user":
            vider()
        tour.append(message)
    vider()
    return propres + [messages[-1]]


def raison_courte(texte: str, maximum: int = 40) -> str:
    """Raison seule, tronquee pour la barre de statut."""
    sensible, raison = detecter(texte)
    return raison[:maximum] if sensible else ""
