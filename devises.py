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
NOMS = {"EUR": "€", "USD": "$ US", "GBP": "£", "CHF": "CHF", "JPY": "¥", "CNY": "CNY",
        "CAD": "$ CA", "AUD": "$ AU", "SEK": "SEK", "NOK": "NOK", "DKK": "DKK", "PLN": "PLN"}

_M = "|".join(f"(?:{motif})" for _, motif in _MONNAIES)
_N = r"\d{1,3}(?:[  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_DIRECT = re.compile(
    rf"(?:(?:convertis(?:[- ]moi)?|convertir|combien (?:font|fait|valent|vaut))\s+)?"
    rf"(?P<n>{_N})\s*(?P<de>{_M})\s+(?:en|vers)\s+(?P<vers>{_M})")
_INVERSE = re.compile(
    rf"combien (?:de |d')(?P<vers>{_M})\s+(?:pour|font|valent|dans)\s+(?P<n>{_N})\s*(?P<de>{_M})")


def _code(mot: str) -> str:
    return next(code for code, motif in _MONNAIES if re.fullmatch(motif, mot))


def analyser(question: str) -> tuple[float, str, str] | None:
    """(montant, de, vers), seulement si la phrase entiere est une conversion."""
    q = unicodedata.normalize("NFD", question.lower().replace("’", "'"))
    q = "".join(c for c in q if not unicodedata.combining(c)).strip(" ?.!")
    m = _DIRECT.fullmatch(q) or _INVERSE.fullmatch(q)
    if not m:
        return None
    de, vers = _code(m["de"]), _code(m["vers"])
    if de == vers:
        return None
    return float(re.sub(r"[  ]", "", m["n"]).replace(",", ".")), de, vers


def lire_taux(de: str, vers: str) -> tuple[float, str]:
    """(taux, date du taux) ; leve une erreur si le service ne repond pas."""
    requete = urllib.request.Request(
        URL.format(de=de.lower(), vers=vers.lower()), headers={"User-Agent": "GemmaBarre/2.0"})
    with urllib.request.urlopen(requete, timeout=5) as reponse:
        donnees = json.load(reponse)
    return float(donnees["rate"]), str(donnees.get("date", ""))


def _nombre(valeur: float) -> str:
    return f"{valeur:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")


def rediger(montant: float, de: str, vers: str, taux: tuple[float, str] | None) -> str:
    if not taux:
        return ("Je n'ai pas pu obtenir le taux de change : je préfère ne pas "
                "l'inventer. Vérifie la connexion puis réessaie.")
    valeur, date = taux
    quand = f" du {'/'.join(reversed(date.split('-')))}" if date else ""
    exact = f"{valeur:.4f}".replace(".", ",")
    return (f"{_nombre(montant)} {NOMS[de]} = **{_nombre(montant * valeur)} {NOMS[vers]}**\n\n"
            f"Taux de référence{quand} : 1 {NOMS[de]} = {exact} {NOMS[vers]} (Frankfurter). "
            "Ta banque appliquera le sien.")
