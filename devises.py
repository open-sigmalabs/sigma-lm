"""Conversion de devises avec un vrai taux, jamais invente par le modele.

Seuls les codes des deux monnaies sortent de la machine (api.frankfurter.dev,
taux de reference publies par des banques centrales).
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request

URL = "https://api.frankfurter.dev/v2/rate/{de}/{vers}"

_MONNAIES = (
    ("CAD", r"dollars? canadiens?|cad"),
    ("AUD", r"dollars? australiens?|aud"),
    ("USD", r"dollars?(?: americains?| us)?|usd|\$"),
    ("EUR", r"euros?|eur|€"),
    ("GBP", r"livres? sterlings?|gbp|£"),
    ("CHF", r"francs? suisses?|chf"),
    ("JPY", r"yens?(?: japonais)?|jpy"),
    ("CNY", r"yuans?|cny"),
    ("SEK", r"couronnes? suedoises?|sek"),
    ("NOK", r"couronnes? norvegiennes?|nok"),
    ("DKK", r"couronnes? danoises?|dkk"),
    ("PLN", r"zlotys?|pln"),
)
NOMS = {
    "EUR": "€",
    "USD": "$ US",
    "GBP": "£",
    "CHF": "CHF",
    "JPY": "¥",
    "CNY": "CNY",
    "CAD": "$ CA",
    "AUD": "$ AU",
    "SEK": "SEK",
    "NOK": "NOK",
    "DKK": "DKK",
    "PLN": "PLN",
}

_M = "|".join(f"(?:{motif})" for _, motif in _MONNAIES)
_N = r"\d{1,3}(?:[  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_DIRECT = re.compile(
    rf"(?:(?:convertis(?:[- ]moi)?|convertir|combien (?:font|fait|valent|vaut))\s+)?"
    rf"(?P<n>{_N})\s*(?P<de>{_M})\s+(?:en|vers)\s+(?P<vers>{_M})"
)
_INVERSE = re.compile(
    rf"combien (?:de |d')(?P<vers>{_M})\s+(?:pour|font|valent|dans)\s+(?P<n>{_N})\s*(?P<de>{_M})"
)


# Nombres écrits en lettres (français, sans accents), de zéro à 999 999 999.
_UNITES = {
    "zero": 0,
    "un": 1,
    "une": 1,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
    "dix": 10,
    "onze": 11,
    "douze": 12,
    "treize": 13,
    "quatorze": 14,
    "quinze": 15,
    "seize": 16,
}
_DIZAINES = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
_MOTS_NOMBRE = (
    set(_UNITES)
    | set(_DIZAINES)
    | {"cent", "cents", "mille", "million", "millions", "vingts", "quatrevingt", "quatrevingts"}
)


def _valeur_lettres(mots: list[str]) -> int | None:
    """Valeur d'une suite de mots-nombres, ou None si elle n'a pas de sens."""
    total, courant, avant = 0, 0, ""
    for mot in mots:
        if mot == "et":
            continue
        # « deux trois » ou « mille mille » ne sont pas des nombres
        if (
            avant in _UNITES
            and _UNITES[avant] < 10
            and avant != "zero"
            and (mot in _UNITES or mot in _DIZAINES)
        ) or (mot == avant and mot in ("mille", "cent")):
            return None
        avant = mot
        if mot in _UNITES:
            courant += _UNITES[mot]
        elif mot in _DIZAINES:
            courant += _DIZAINES[mot]
        elif mot in ("vingts", "vingt") and courant % 10 == 4:
            courant += 16  # « quatre-vingt(s) » : 4 déjà compté, 4 × 20 = 80
        elif mot in ("quatrevingt", "quatrevingts"):
            courant += 80
        elif mot in ("cent", "cents"):
            courant = (courant or 1) * 100
        elif mot == "mille":
            total, courant = total + (courant or 1) * 1000, 0
        elif mot in ("million", "millions"):
            total, courant = total + (courant or 1) * 1_000_000, 0
        else:
            return None
    return total + courant


def chiffres(q: str) -> str:
    """Remplace les nombres écrits en lettres par des chiffres (« cent euros » → « 100 euros »).

    Une suite de mots qui ne forme pas un nombre vraisemblable est laissée telle quelle.
    """
    mots = re.sub(r"quatre[- ]vingts?", "quatrevingt", q.replace("-", " ")).split()
    sortie, i = [], 0
    while i < len(mots):
        j = i
        while j < len(mots) and (
            mots[j] in _MOTS_NOMBRE
            or (mots[j] == "et" and j > i and j + 1 < len(mots) and mots[j + 1] in _MOTS_NOMBRE)
        ):
            j += 1
        valeur = _valeur_lettres(mots[i:j]) if j > i else None
        if valeur is None:
            sortie.append(mots[i])
            i += 1
            continue
        sortie.append(str(valeur))
        i = j
        if (
            i < len(mots)
            and mots[i] in ("de", "d'")
            and sortie[-1].isdigit()
            and valeur >= 1_000_000
        ):
            i += 1  # « un million de yens »
    return " ".join(sortie)


def _code(mot: str) -> str:
    return next(code for code, motif in _MONNAIES if re.fullmatch(motif, mot))


def analyser(question: str) -> tuple[float, str, str] | None:
    """(montant, de, vers), seulement si la phrase entiere est une conversion."""
    q = unicodedata.normalize("NFD", question.lower().replace("’", "'"))
    q = "".join(c for c in q if not unicodedata.combining(c)).strip(" ?.!")
    q = chiffres(q)
    m = _DIRECT.fullmatch(q) or _INVERSE.fullmatch(q)
    if not m:
        return None
    de, vers = _code(m["de"]), _code(m["vers"])
    if de == vers:
        return None
    return float(re.sub(r"[  ]", "", m["n"]).replace(",", ".")), de, vers


def est_conversion(question: str) -> bool:
    """Vrai si la phrase est une conversion de devise (règle N0, sans réseau)."""
    return analyser(question) is not None


def lire_taux(de: str, vers: str) -> tuple[float, str]:
    """(taux, date du taux) ; leve une erreur si le service ne repond pas."""
    requete = urllib.request.Request(
        URL.format(de=de.lower(), vers=vers.lower()), headers={"User-Agent": "SigmaBarre/2.0"}
    )
    with urllib.request.urlopen(requete, timeout=5) as reponse:
        donnees = json.load(reponse)
    return float(donnees["rate"]), str(donnees.get("date", ""))


def _nombre(valeur: float) -> str:
    return f"{valeur:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")


def rediger(montant: float, de: str, vers: str, taux: tuple[float, str] | None) -> str:
    if not taux:
        return (
            "Je n'ai pas pu obtenir le taux de change : je préfère ne pas "
            "l'inventer. Vérifie la connexion puis réessaie."
        )
    valeur, date = taux
    quand = f" du {'/'.join(reversed(date.split('-')))}" if date else ""
    exact = f"{valeur:.4f}".replace(".", ",")
    return (
        f"{_nombre(montant)} {NOMS[de]} = **{_nombre(montant * valeur)} {NOMS[vers]}**\n\n"
        f"Taux de référence{quand} : 1 {NOMS[de]} = {exact} {NOMS[vers]} (Frankfurter). "
        "Ta banque appliquera le sien."
    )
