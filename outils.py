"""Reponses exactes donnees sans le modele : calcul, heure, date,
conversions, pourcentages et comptage de texte.

Un modele 1B se trompe souvent sur ces questions.
"""

import ast
import datetime
import math
import operator
import re
import unicodedata
from fractions import Fraction

JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
MOIS = (
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre"
).split()
OPERATIONS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}


def _evaluer(n):
    if isinstance(n, ast.Constant) and type(n.value) in (int, float):
        return n.value
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        v = _evaluer(n.operand)
        return -v if isinstance(n.op, ast.USub) else v
    if isinstance(n, ast.BinOp) and type(n.op) in OPERATIONS:
        a, b = _evaluer(n.left), _evaluer(n.right)
        if isinstance(n.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
            raise ValueError("puissance trop grande")
        v = OPERATIONS[type(n.op)](a, b)
        if isinstance(v, complex) or abs(v) > 1e18:
            raise ValueError("hors limites")
        return v
    raise ValueError("expression refusee")


def calcul(question):
    q = question.lower().strip().rstrip("?=. ")
    q = re.sub(r"^(combien (font|fait|vaut)|calcule[rz]?|que vaut)\s*:?", "", q)
    q = q.strip()
    if len(q) > 100 or re.search(r"\d+/\d+/\d+", q):  # une date
        return None
    # mots en toutes lettres : "3 puissance 12", "2 au carre", "5 fois 4"
    affiche = q
    q = re.sub(r"\bau\s+carre\b", "^2", q)
    q = re.sub(r"\bau\s+cube\b", "^3", q)
    q = re.sub(r"\bpuissance\s+", "^", q)
    q = re.sub(r"\bmultiplie\s+par\b|\bfois\b", "*", q)
    q = re.sub(r"\bdivise\s+par\b", "/", q)
    q = re.sub(r"\bplus\b", "+", q)
    q = re.sub(r"\bmoins\b", "-", q)
    e = re.sub(r"(\d+(?:[.,]\d+)?)\s*%\s*de\s+", r"(\1/100)*", q)
    e = re.sub(r"(?<=[\d)])\s*[x×]\s*(?=[\d(])", "*", e)
    e = e.replace("÷", "/").replace("^", "**").replace(",", ".")
    if not re.fullmatch(r"[\d\s.+\-*/()%]+", e) or not re.search(r"\d\s*\)*\s*[+\-*/%]", e):
        return None
    try:
        v = _evaluer(ast.parse(e.strip(), mode="eval").body)
    except ZeroDivisionError:
        return "La division par zéro est impossible."
    except (ValueError, SyntaxError, OverflowError, RecursionError):
        return None
    if isinstance(v, float):
        v = int(v) if v.is_integer() else round(v, 8)
    return "%s = **%s**" % (affiche.replace("*", "×"), str(v).replace(".", ","))


def moment(question, maintenant=None):
    m = maintenant or datetime.datetime.now()
    q = question.lower().replace("’", "'").strip(" ?!.")
    if re.fullmatch(
        r"(quelle heure (est[- ]il|il est)|il est quelle heure|"
        r"donne[- ]moi l'heure)",
        q,
    ):
        return "Il est **%d h %02d**." % (m.hour, m.minute)
    if re.fullmatch(
        r"(quel jour (sommes[- ]nous|on est|est[- ]on)( aujourd'hui)?|"
        r"on est quel jour|quelle (est la date|date sommes[- ]nous)"
        r"( d'aujourd'hui| aujourd'hui)?|quelle est la date du jour)",
        q,
    ):
        return "Nous sommes le **%s %s %s %d**." % (
            JOURS[m.weekday()],
            "1er" if m.day == 1 else m.day,
            MOIS[m.month - 1],
            m.year,
        )
    return None


# --- unites : (famille, valeur ramenee a l'unite de base) ---------------
_UNITES = {
    # longueur -> metre
    "mm": ("longueur", 0.001),
    "millimetre": ("longueur", 0.001),
    "cm": ("longueur", 0.01),
    "centimetre": ("longueur", 0.01),
    "m": ("longueur", 1.0),
    "metre": ("longueur", 1.0),
    "km": ("longueur", 1000.0),
    "kilometre": ("longueur", 1000.0),
    "pouce": ("longueur", 0.0254),
    "inch": ("longueur", 0.0254),
    "pied": ("longueur", 0.3048),
    "foot": ("longueur", 0.3048),
    "feet": ("longueur", 0.3048),
    "yard": ("longueur", 0.9144),
    "mile": ("longueur", 1609.344),
    # masse -> gramme
    "mg": ("masse", 0.001),
    "milligramme": ("masse", 0.001),
    "g": ("masse", 1.0),
    "gramme": ("masse", 1.0),
    "kg": ("masse", 1000.0),
    "kilogramme": ("masse", 1000.0),
    "kilo": ("masse", 1000.0),
    "kilos": ("masse", 1000.0),
    "tonne": ("masse", 1e6),
    "livre": ("masse", 453.59237),
    "lb": ("masse", 453.59237),
    "once": ("masse", 28.349523),
    # volume -> litre
    "ml": ("volume", 0.001),
    "cl": ("volume", 0.01),
    "dl": ("volume", 0.1),
    "l": ("volume", 1.0),
    "litre": ("volume", 1.0),
    "gallon": ("volume", 3.785411784),
    "pinte": ("volume", 0.473176473),
    # duree -> seconde
    "s": ("duree", 1.0),
    "seconde": ("duree", 1.0),
    "min": ("duree", 60.0),
    "minute": ("duree", 60.0),
    "h": ("duree", 3600.0),
    "heure": ("duree", 3600.0),
    "jour": ("duree", 86400.0),
    "semaine": ("duree", 604800.0),
    # surface -> metre carre
    "m2": ("surface", 1.0),
    "metre carre": ("surface", 1.0),
    "km2": ("surface", 1e6),
    "hectare": ("surface", 1e4),
    "are": ("surface", 100.0),
    "acre": ("surface", 4046.8564224),
    # vitesse -> km/h
    "km/h": ("vitesse", 1.0),
    "m/s": ("vitesse", 3.6),
    "mph": ("vitesse", 1.609344),
    "noeud": ("vitesse", 1.852),
}
_ANGLES = ("c", "celsius", "f", "fahrenheit", "k", "kelvin")


def _simple(texte):
    texte = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    return "".join(c for c in texte if not unicodedata.combining(c))


def _nombre(texte):
    """Nombre a la francaise (virgule), arrondi et sans zeros inutiles."""
    v = float(texte)
    a = abs(v)
    dec = 0 if a >= 1000 else (2 if a >= 1 else 4)
    v = round(v, dec)
    if v == int(v):
        return "%d" % v
    return ("%.*f" % (dec, v)).rstrip("0").replace(".", ",")


def _unite(mot):
    m = re.sub(r"[.°\s]+", " ", _simple(mot)).strip()
    if m.endswith("s") and m[:-1] in _UNITES:
        m = m[:-1]
    if m in _UNITES:
        return _UNITES[m]
    return None


def conversion(question):
    q = _simple(question).strip(" ?!.")
    q = re.sub(
        r"^(combien (font|fait|vaut)|converti\w*|transforme[rz]?|calcule[rz]?|"
        r"donne[- ]moi|que vaut|ca fait combien)\s*:?\s*",
        "",
        q,
    )
    m = re.fullmatch(r"(-?\d+(?:[.,]\d+)?)\s*(\S+)\s+(?:en|vers|=>?)\s+(\S+)", q)
    if not m:
        return None
    valeur, de, vers = m[1].replace(",", "."), _simple(m[2]), _simple(m[3])
    de, vers = de.strip("°"), vers.strip("°")
    if de in _ANGLES and vers in _ANGLES:  # temperatures : decalage
        x = float(valeur)
        celsius = {"c": x, "f": (x - 32) * 5 / 9, "k": x - 273.15}[de]
        r = {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[vers]
        return "%s °%s = **%s °%s**" % (_nombre(valeur), de[0].upper(), _nombre(r), vers[0].upper())
    a, b = _unite(de), _unite(vers)
    if not a or not b or a[0] != b[0]:
        return None
    r = float(valeur) * a[1] / b[1]
    return "%s %s = **%s %s**" % (_nombre(valeur), m[2], _nombre(r), m[3])


def pourcentage(question):
    q = _simple(question).strip(" ?!.")
    q = re.sub(
        r"^(combien (font|fait|vaut)|calcule[rz]?|que vaut|donne[- ]moi|quel est)\s*:?\s*", "", q
    )
    m = re.fullmatch(
        r"(?:la\s+)?tva(?:\s+a)?\s*(\d+(?:[.,]\d+)?)\s*%\s*(?:sur|de)\s*(\d+(?:[.,]\d+)?)", q
    )
    if m:
        taux, base = float(m[1].replace(",", ".")), float(m[2].replace(",", "."))
        montant = base * taux / 100
        return "TVA à %s %% sur %s : **%s** de TVA, soit **%s** TTC." % (
            _nombre(m[1]),
            _nombre(m[2]),
            _nombre(montant),
            _nombre(base + montant),
        )
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:de)?\s*(\d+(?:[.,]\d+)?)", q)
    if m:
        taux, base = float(m[1].replace(",", ".")), float(m[2].replace(",", "."))
        return "%s %% de %s = **%s**" % (_nombre(m[1]), _nombre(m[2]), _nombre(base * taux / 100))
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*([+-])\s*(\d+(?:[.,]\d+)?)\s*%", q)
    if m:
        base, taux = float(m[1].replace(",", ".")), float(m[3].replace(",", "."))
        r = base + base * taux / 100 if m[2] == "+" else base - base * taux / 100
        mot = "augmenté" if m[2] == "+" else "diminué"
        return "%s %s de %s %% = **%s**" % (_nombre(m[1]), mot, _nombre(m[3]), _nombre(r))
    return None


def _date_lisible(d):
    return "%s %s %s %d" % (
        JOURS[d.weekday()],
        "1er" if d.day == 1 else d.day,
        MOIS[d.month - 1],
        d.year,
    )


def date_calculee(question, maintenant=None):
    m0 = maintenant or datetime.datetime.now()
    q = _simple(question).strip(" ?!.")
    # quel jour le 25/12/2026 ?
    m = re.fullmatch(
        r"quel jour (?:de la semaine )?(?:est[- ]ce |c'etait |etait |sera |"
        r"sommes[- ]nous |on est )?(?:le |au )?(\d{1,2})[/\-.](\d{1,2})"
        r"(?:[/\-.](\d{2,4}))?",
        q,
    )
    if m:
        annee = int(m[3]) if m[3] else m0.year
        if annee < 100:
            annee += 2000
        try:
            d = datetime.date(annee, int(m[2]), int(m[1]))
        except ValueError:
            return "Cette date n'existe pas."
        return (
            "C'était le **%s**." % _date_lisible(d)
            if d < m0.date()
            else "Ce sera le **%s**." % _date_lisible(d)
        )
    # dans 3 semaines / il y a 5 jours
    m = re.fullmatch(
        r"(dans|il y a)\s+(\d{1,3}|un|une)\s+"
        r"(jour|semaine)s?",
        q,
    )
    if m:
        n = 1 if m[2] in ("un", "une") else int(m[2])
        n *= 7 if m[3] == "semaine" else 1
        d = m0.date() + datetime.timedelta(days=n if m[1] == "dans" else -n)
        return (
            "Dans %d jour%s, ce sera le **%s**." % (n, "s" if n > 1 else "", _date_lisible(d))
            if m[1] == "dans"
            else "Il y a %d jour%s, c'était le **%s**."
            % (n, "s" if n > 1 else "", _date_lisible(d))
        )
    return None


def duree_entre_dates(question, maintenant=None):
    """Nombre de jours / semaines entre deux dates."""
    m0 = maintenant or datetime.datetime.now()
    q = _simple(question).strip(" ?!.")
    if not re.search(r"\b(jours?|semaines?|mois|heures?)\b", q):
        return None
    trouve = list(re.finditer(r"\b(\d{1,2})[/\-.](\d{1,2})(?:[/\-.](\d{2,4}))?", q))
    if not trouve and "aujourd" not in q:
        return None
    dates = []
    for m in trouve[:2]:
        annee = int(m.group(3)) if m.group(3) else m0.year
        if annee < 100:
            annee += 2000
        try:
            dates.append(datetime.date(annee, int(m.group(2)), int(m.group(1))))
        except ValueError:
            return "Cette date n'existe pas."
    if len(dates) == 1 and "aujourd" in q:
        dates.append(m0.date())
    if len(dates) < 2:
        return None
    d1, d2 = dates[0], dates[1]
    n = abs((d2 - d1).days)
    plus = ""
    if n >= 7:
        sem, reste = divmod(n, 7)
        plus = " (soit %d semaine%s%s)" % (
            sem,
            "s" if sem > 1 else "",
            " et %d jour%s" % (reste, "s" if reste > 1 else "") if reste else "",
        )
    return "Du **%s** au **%s** : **%d jour%s**%s." % (
        _date_lisible(d1),
        _date_lisible(d2),
        n,
        "s" if n > 1 else "",
        plus,
    )


_RANGS = ("as", "roi", "dame", "valet", "10", "9", "8", "7", "6", "5", "4", "3", "2")
_COULEURS = ("coeur", "carreau", "trefle", "pique")


def probabilite(question):
    """Tirages de cartes et de des."""
    q = _simple(question).strip(" ?!.")
    if not re.search(r"\b(probabilit|chance)", q):
        return None
    if "carte" in q or "jeu de" in q:
        m_jeu = re.search(r"jeu de (\d+)", q)
        total = int(m_jeu.group(1)) if m_jeu else 52
        if total < 4 or total % 4:
            return None
        rang = next((r for r in _RANGS if re.search(r"\b%s\b" % r, q)), None)
        couleur = next((c for c in _COULEURS if re.search(r"\b%s\b" % c, q)), None)
        if not rang and not couleur:
            return None
        if rang and couleur:
            favorables = 1
        elif rang:
            favorables = 4
        else:
            favorables = total // 4
        p = Fraction(favorables, total)
        return "**Probabilité :** %d chance%s sur %d = %d/%d = **%s %%**" % (
            favorables,
            "s" if favorables > 1 else "",
            total,
            p.numerator,
            p.denominator,
            _nombre(float(p) * 100),
        )
    m_de = re.search(r"obtenir un (\d+)", q)
    if m_de and re.search(r"\bde\b", q):
        faces = 6
        m_faces = re.search(r"de (\d+) faces", q)
        if m_faces:
            faces = int(m_faces.group(1))
        k = int(m_de.group(1))
        if 1 <= k <= faces:
            return "**Probabilité :** 1 chance sur %d = 1/%d = **%s %%**" % (
                faces,
                faces,
                _nombre(100.0 / faces),
            )
    return None


def pgcd_ppcm(question):
    q = _simple(question)
    m = re.search(
        r"\b(pgcd|ppcm|plus grand commun diviseur|"
        r"plus petit commun multiple)\b",
        q,
    )
    if not m:
        return None
    n = [int(v) for v in re.findall(r"\d+", q)]
    n = [v for v in n if v > 0]
    if len(n) < 2 or len(n) > 12:
        return None
    if m.group(1).startswith("pgcd") or "grand" in m.group(1):
        return "PGCD de %s : **%d**" % (", ".join(map(str, n)), math.gcd(*n))
    return "PPCM de %s : **%d**" % (", ".join(map(str, n)), math.lcm(*n))


def tva(question):
    """Prix HT a partir du TTC (et inversement) avec un taux de TVA."""
    q = _simple(question).strip(" ?!.")
    if not re.search(r"\b(ht|hors taxe)\b", q) or "%" not in q:
        return None
    m_taux = re.search(r"(\d+(?:[.,]\d+)?)\s*%", q)
    if not m_taux:
        return None
    taux = float(m_taux.group(1).replace(",", "."))
    if not 0 < taux < 100:
        return None
    montants = [
        float(v.replace(",", "."))
        for v in re.findall(r"\d+(?:[.,]\d+)?", q.replace(m_taux.group(0), " "))
    ]
    if not montants:
        return None
    montant = montants[0]
    pos_ht = q.find("ht")
    if pos_ht == -1:
        pos_ht = q.find("hors taxe")
    pos_ttc = q.find("ttc")
    if pos_ttc != -1 and (pos_ht == -1 or pos_ht < pos_ttc):
        ht = montant / (1 + taux / 100)
        return "Prix HT : **%s** (TVA %s %% : %s, soit **%s TTC**)." % (
            _nombre(ht),
            _nombre(taux),
            _nombre(montant - ht),
            _nombre(montant),
        )
    ttc = montant * (1 + taux / 100)
    return "Prix TTC : **%s** (TVA %s %% : %s, à partir de **%s HT**)." % (
        _nombre(ttc),
        _nombre(taux),
        _nombre(ttc - montant),
        _nombre(montant),
    )


def geometrie(question):
    """Aires, perimetres, volumes et Pythagore."""
    q = _simple(question).strip(" ?!.")
    q = re.sub(
        r"^(combien (font|fait|vaut)|calcule[rz]?|que vaut|donne[- ]moi|"
        r"quel est)\s*:?\s*",
        "",
        q,
    )
    if not re.search(
        r"\b(aire|surface|perimetre|volume|circonference|"
        r"hypotenuse|diagonale|pythagore)\b",
        q,
    ):
        return None
    if re.search(r"\b(pgcd|ppcm|derivee|integrale|limite|equation)\b", q):
        return None
    n = [float(v.replace(",", ".")) for v in re.findall(r"\d+(?:[.,]\d+)?", q)]
    if not n:
        return None
    pi = math.pi

    def rep(libelle, formule, valeur):
        return "%s : `%s` = **%s**" % (libelle, formule, _nombre(valeur))

    if "pythagore" in q or "hypotenuse" in q:
        if len(n) >= 2:
            return rep(
                "Hypoténuse (Pythagore)",
                "√(%s² + %s²)" % (_nombre(n[0]), _nombre(n[1])),
                math.hypot(n[0], n[1]),
            )
        return None
    if "cercle" in q or "disque" in q:
        r = n[0] / 2.0 if "diametre" in q else n[0]
        if "aire" in q or "surface" in q:
            return rep(
                "Aire du cercle de rayon %s" % _nombre(r), "π × %s²" % _nombre(r), pi * r * r
            )
        return rep(
            "Périmètre du cercle de rayon %s" % _nombre(r), "2 × π × %s" % _nombre(r), 2 * pi * r
        )
    if "sphere" in q or "boule" in q:
        r = n[0] / 2.0 if "diametre" in q else n[0]
        if "volume" in q:
            return rep(
                "Volume de la sphère de rayon %s" % _nombre(r),
                "4/3 × π × %s³" % _nombre(r),
                4 / 3 * pi * r**3,
            )
        return rep(
            "Aire de la sphère de rayon %s" % _nombre(r), "4 × π × %s²" % _nombre(r), 4 * pi * r**2
        )
    if "cylindre" in q and len(n) >= 2:
        return rep(
            "Volume du cylindre",
            "π × %s² × %s" % (_nombre(n[0]), _nombre(n[1])),
            pi * n[0] * n[0] * n[1],
        )
    if "cone" in q and len(n) >= 2:
        return rep(
            "Volume du cône",
            "π × %s² × %s ÷ 3" % (_nombre(n[0]), _nombre(n[1])),
            pi * n[0] * n[0] * n[1] / 3,
        )
    if "cube" in q:
        c = n[0]
        if "volume" in q:
            return rep("Volume du cube", "%s³" % _nombre(c), c**3)
        return rep("Aire du cube", "6 × %s²" % _nombre(c), 6 * c * c)
    if any(m in q for m in ("rectangle", "pave", "boite", "parallelepipede")):
        if len(n) >= 3:
            return rep(
                "Volume du pavé",
                "%s × %s × %s" % tuple(_nombre(v) for v in n[:3]),
                n[0] * n[1] * n[2],
            )
        if len(n) >= 2:
            a, b = n[0], n[1]
            if "perimetre" in q:
                return rep(
                    "Périmètre du rectangle",
                    "2 × (%s + %s)" % (_nombre(a), _nombre(b)),
                    2 * (a + b),
                )
            if "diagonale" in q:
                return rep(
                    "Diagonale du rectangle",
                    "√(%s² + %s²)" % (_nombre(a), _nombre(b)),
                    math.hypot(a, b),
                )
            if "volume" in q:
                return None
            return rep("Aire du rectangle", "%s × %s" % (_nombre(a), _nombre(b)), a * b)
        return None
    if "carre" in q:
        c = n[0]
        if "perimetre" in q:
            return rep("Périmètre du carré", "4 × %s" % _nombre(c), 4 * c)
        if "diagonale" in q:
            return rep("Diagonale du carré", "%s × √2" % _nombre(c), c * math.sqrt(2))
        return rep("Aire du carré", "%s²" % _nombre(c), c * c)
    if "triangle" in q and len(n) >= 2:
        return rep(
            "Aire du triangle", "%s × %s ÷ 2" % (_nombre(n[0]), _nombre(n[1])), n[0] * n[1] / 2
        )
    return None


def compte(question):
    m = re.match(
        r"(?is)combien de (mots|lettres|caracteres|caractères)\b"
        r"\s*(?:dans|du|:)?\s*(.*)",
        question.strip(),
    )
    if not m:
        return None
    texte = m[2].strip(" ?!.:«»\"'")
    if not texte:
        return None
    genre = _simple(m[1])
    n = (
        len(texte.split())
        if genre == "mots"
        else sum(1 for c in texte if c.isalpha())
        if genre == "lettres"
        else len(texte)
    )
    return "Ce texte contient **%d %s**." % (n, genre)


def repondre(question):
    return (
        moment(question)
        or duree_entre_dates(question)
        or date_calculee(question)
        or tva(question)
        or pourcentage(question)
        or geometrie(question)
        or probabilite(question)
        or pgcd_ppcm(question)
        or conversion(question)
        or compte(question)
        or calcul(question)
    )
