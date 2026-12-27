"""Enonces en texte : mise en equation et resolution exacte.

Familles couvertes (les plus frequentes au college/lycee) :
- vitesse / distance / duree ;
- regle de trois (proportionnalite simple) ;
- partage proportionnel (ratio, prorata) ;
- interets simples ;
- aire et perimetre (rectangle, carre, cercle).

Chaque reponse suit la meme structure que les autres solveurs :
phrase de resultat, phrase de methode, calcul affiche.
"""

from __future__ import annotations

import math
import re
from fractions import Fraction


# --------------------------------------------------------------------- outils
# maths_numworks charge SymPy : seulement quand un probleme est traite
def _aff(*args, **kwargs):
    from maths_numworks import _aff as afficher

    return afficher(*args, **kwargs)


def _sans_accents(texte: str) -> str:
    from maths_numworks import _sans_accents as sans_accents

    return sans_accents(texte)


def _nombre(texte: str) -> Fraction | None:
    try:
        propre = texte.replace(" ", "").replace("\u202f", "").replace("\u00a0", "")
        return Fraction(propre.replace(",", "."))
    except Exception:
        return None


def _écrit(valeur: Fraction | float, unite: str = "") -> str:
    """Ecriture francaise : entier si possible, sinon 2 a 4 decimales."""
    if isinstance(valeur, Fraction) and valeur.denominator == 1:
        texte = str(valeur.numerator)
    else:
        decimal = float(valeur)
        if abs(decimal - round(decimal)) < 1e-9:
            texte = str(int(round(decimal)))
        else:
            texte = f"{decimal:.4f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{texte} {unite}".strip()


def _duree_heures(texte: str) -> Fraction | None:
    """'2 h 30', '1h30', '2,5 h', '45 min', '90 minutes' -> duree en heures."""
    propre = texte.replace(",", ".").strip()
    trouve = re.search(r"(\d+)\s*h(?:eures?)?\s*(\d{1,2})?\s*(?:min|minutes?)?", propre)
    if trouve:
        heures = Fraction(int(trouve.group(1)))
        if trouve.group(2):
            heures += Fraction(int(trouve.group(2)), 60)
        return heures
    trouve = re.search(r"(\d+(?:\.\d+)?)\s*(?:h|heures?)", propre)
    if trouve:
        return Fraction(trouve.group(1))
    trouve = re.search(r"(\d+(?:\.\d+)?)\s*(?:min|minutes?)", propre)
    if trouve:
        return Fraction(trouve.group(1)) / 60
    return None


def _unite_longueur(texte: str) -> str:
    trouve = re.search(r"\b(km|m|cm|mm)\b", texte.lower())
    return trouve.group(1) if trouve else ""


# ------------------------------------------------------------------- vitesse
def _argent(valeur: Fraction | float, unite: str = "€") -> str:
    """Ecriture monetaire : 1 500,00 €."""
    texte = f"{float(valeur):,.2f}".replace(",", "\u202f").replace(".", ",")
    return f"{texte} {unite}"


def _vitesse(question: str, q_s: str) -> str | None:
    # 1. vitesse + duree -> distance
    trouve = re.search(
        r"(?:à|a|roule a|roule à)?\s*(\d+(?:[.,]\d+)?)\s*(km/h|kmh)\s*(?:pendant|durant)\s*([^?,.]+)",
        question,
        re.I,
    )
    if trouve and re.search(r"\b(distance|parcourt|combien de km|quelle distance)\b", q_s):
        vitesse = _nombre(trouve.group(1))
        duree = _duree_heures(trouve.group(3))
        if vitesse and duree:
            distance = vitesse * duree
            return "\n\n".join(
                [
                    f"En roulant à {_écrit(vitesse, 'km/h')} pendant {_écrit(duree, 'h')}, "
                    f"il parcourt **{_écrit(distance, 'km')}**.",
                    "On multiplie la vitesse par la durée, après avoir converti la durée en heures :",
                    _aff(
                        f"d = v \\times t = {_écrit(vitesse)} \\times {_écrit(duree)} = {_écrit(distance)} \\text{{km}}"
                    ),
                ]
            )

    # 2. distance + duree -> vitesse
    trouve = re.search(r"(\d+(?:[.,]\d+)?)\s*(km|m)\s*en\s*([^?,.]+)", question, re.I)
    if trouve and re.search(r"\b(vitesse|combien de km/h|quelle vitesse)\b", q_s):
        distance = _nombre(trouve.group(1))
        unite = trouve.group(2)
        duree = _duree_heures(trouve.group(3))
        if distance and duree:
            vitesse = distance / duree
            return "\n\n".join(
                [
                    f"Pour parcourir {_écrit(distance, unite)} en {_écrit(duree, 'h')}, "
                    f"la vitesse moyenne est **{_écrit(vitesse, 'km/h')}**.",
                    "On divise la distance par la durée du trajet :",
                    _aff(
                        f"v = \\frac{{d}}{{t}} = \\frac{{{_écrit(distance)}}}{{{_écrit(duree)}}} = {_écrit(vitesse)} \\text{{km/h}}"
                    ),
                ]
            )

    # 3. distance + vitesse -> duree
    trouve = re.search(
        r"(\d+(?:[.,]\d+)?)\s*km\s*(?:à|a)\s*(\d+(?:[.,]\d+)?)\s*(?:km/h|kmh)", question, re.I
    )
    if trouve and re.search(r"\b(combien de temps|quelle dur[eé]e|dure combien)\b", q_s):
        distance = _nombre(trouve.group(1))
        vitesse = _nombre(trouve.group(2))
        if distance and vitesse:
            duree = distance / vitesse
            return "\n\n".join(
                [
                    f"À {_écrit(vitesse, 'km/h')}, il faut **{_écrit(duree, 'h')}** pour parcourir "
                    f"{_écrit(distance, 'km')}.",
                    "On divise la distance par la vitesse :",
                    _aff(
                        f"t = \\frac{{d}}{{v}} = \\frac{{{_écrit(distance)}}}{{{_écrit(vitesse)}}} = {_écrit(duree)} \\text{{h}}"
                    ),
                ]
            )
    return None


# ------------------------------------------------------ regle de trois
def _proportionnalite(question: str, q_s: str) -> str | None:
    if "combien" not in q_s:
        return None
    trouve = re.search(
        r"(\d+(?:[.,]\d+)?)\s+([a-zéèêàùçîô'’\- ]{3,20}?)\s+"
        r"(?:co[uû]tent|valent|p[eè]sent|reviennent a|reviennent à|font)\s+"
        r"(\d+(?:[.,]\d+)?)",
        question,
        re.I,
    )
    if not trouve:
        return None
    quantite, objet, total = trouve.group(1), trouve.group(2).strip(), trouve.group(3)
    cible = re.search(
        r"(?:combien\s+(?:co[uû]tent|valent|p[eè]sent|font)?\s*(?:pour\s+)?|pour\s+)"
        r"(\d+(?:[.,]\d+)?)",
        question,
        re.I,
    )
    if not cible:
        return None
    n1, c_tot, n2 = _nombre(quantite), _nombre(total), _nombre(cible.group(1))
    if not (n1 and c_tot and n2) or n1 == 0:
        return None
    assert isinstance(n1, Fraction) and isinstance(c_tot, Fraction) and isinstance(n2, Fraction)
    unitaire = c_tot / n1
    reponse = unitaire * n2
    return "\n\n".join(
        [
            f"{_écrit(n2)} {objet} coûtent **{_argent(reponse)}**.",
            "On cherche d'abord le prix d'un seul exemplaire (règle de trois), puis on multiplie :",
            _aff(
                f"\\frac{{{_écrit(c_tot)}}}{{{_écrit(n1)}}} \\times {_écrit(n2)} = "
                f"{_écrit(unitaire)} \\times {_écrit(n2)} = {_écrit(reponse)}"
            ),
        ]
    )


# --------------------------------------------------------- partage proportionnel
def _partage(question: str, q_s: str) -> str | None:
    if not re.search(r"\b(partag\w*|r[eé]parti\w*|distribu\w*)\b", q_s):
        return None
    if not re.search(r"\b(ratio|prorata|proportion|parts?)\b", q_s):
        return None
    total = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:€|euros?)", question, re.I)
    parts = re.search(
        r"\b(?:ratio|prorata|proportion)\b\D{0,15}"
        r"([\d.,]+(?:\s*(?:[:;/,]|et)\s*[\d.,]+)+)",
        question,
        re.I,
    )
    if not total or not parts:
        return None
    montant = _nombre(total.group(1))
    ratios = [r for r in (_nombre(x) for x in re.findall(r"\d+(?:[.,]\d+)?", parts.group(1))) if r]
    ratios = [r for r in ratios if not (isinstance(r, Fraction) and r == montant)]
    if not montant or len(ratios) < 2:
        return None
    assert isinstance(montant, Fraction)
    somme = sum((r for r in ratios if isinstance(r, Fraction)), Fraction(0))
    if somme == 0:
        return None
    parts_calculees = [montant * r / somme for r in ratios if isinstance(r, Fraction)]
    liste = ", ".join(f"**{_argent(p)}**" for p in parts_calculees)
    detail = " ; ".join(
        f"{_écrit(p)} = {_écrit(montant)} \\times \\frac{{{_écrit(r)}}}{{{_écrit(somme)}}}"
        for p, r in zip(parts_calculees, [r for r in ratios if isinstance(r, Fraction)])
    )
    return "\n\n".join(
        [
            f"Le partage de {_argent(montant)} donne {liste}.",
            "On additionne les parts du ratio, puis on donne à chacune sa fraction du total :",
            _aff(detail),
        ]
    )


# ----------------------------------------------------------------- interets
def _interets(question: str, q_s: str) -> str | None:
    if not re.search(r"\b(inter[eê]ts?|plac[eé]\w*|placement|rapporte)\b", q_s):
        return None
    capital = re.search(r"(\d[\d\s.,]*)\s*(?:€|euros?)", question, re.I)
    taux = re.search(r"(\d+(?:[.,]\d+)?)\s*%", question)
    duree = re.search(r"pendant\s+(\d+(?:[.,]\d+)?)\s*(?:ans?|ann[eé]es?|mois)", question, re.I)
    if not (capital and taux and duree):
        return None
    montant = _nombre(capital.group(1).replace(" ", ""))
    t = _nombre(taux.group(1))
    annees = _nombre(duree.group(1))
    if not (montant and t and annees):
        return None
    assert (
        isinstance(montant, Fraction) and isinstance(t, Fraction) and isinstance(annees, Fraction)
    )
    if re.search(r"mois", duree.group(0), re.I):
        annees = annees / 12
    interets = montant * t / 100 * annees
    total = montant + interets
    return "\n\n".join(
        [
            f"Les intérêts s'élèvent à **{_argent(interets)}**, pour un total de "
            f"**{_argent(total)}**.",
            "On applique la formule des intérêts simples : capital × taux × durée (en années) :",
            _aff(
                f"I = {_écrit(montant)} \\times \\frac{{{_écrit(t)}}}{{100}} \\times {_écrit(annees)} "
                f"= {_écrit(interets)}"
            ),
        ]
    )


# -------------------------------------------------------------- aires/perimetres
def _geometrie(question: str, q_s: str) -> str | None:
    aire = bool(re.search(r"\b(aire|surface)\b", q_s))
    perimetre = bool(re.search(r"\bp[eé]rim[eè]tre\b", q_s))
    if not (aire or perimetre):
        return None

    trouve = re.search(
        r"rectangle\D{0,12}(\d+(?:[.,]\d+)?)\s*(cm|m|mm|km)?\s*(?:sur|x|par)\s*(\d+(?:[.,]\d+)?)\s*(cm|m|mm|km)?",
        question,
        re.I,
    )
    if trouve:
        long, larg = _nombre(trouve.group(1)), _nombre(trouve.group(3))
        unite = trouve.group(2) or trouve.group(4) or ""
        if long and larg:
            assert isinstance(long, Fraction) and isinstance(larg, Fraction)
            if aire:
                resultat = long * larg
                return "\n\n".join(
                    [
                        f"L'aire du rectangle est **{_écrit(resultat, unite + '²')}**.",
                        "On multiplie la longueur par la largeur :",
                        _aff(
                            f"A = L \\times l = {_écrit(long)} \\times {_écrit(larg)} = {_écrit(resultat)} \\text{{{unite}}}^2"
                        ),
                    ]
                )
            resultat = 2 * (long + larg)
            return "\n\n".join(
                [
                    f"Le périmètre du rectangle est **{_écrit(resultat, unite)}**.",
                    "On additionne deux fois la longueur et deux fois la largeur :",
                    _aff(
                        f"P = 2 \\times ({_écrit(long)} + {_écrit(larg)}) = {_écrit(resultat)} \\text{{{unite}}}"
                    ),
                ]
            )

    trouve = re.search(r"carr[eé]\D{0,12}(\d+(?:[.,]\d+)?)\s*(cm|m|mm|km)?", question, re.I)
    if trouve:
        cote = _nombre(trouve.group(1))
        unite = trouve.group(2) or ""
        if cote:
            assert isinstance(cote, Fraction)
            if aire:
                resultat = cote * cote
                return "\n\n".join(
                    [
                        f"L'aire du carré est **{_écrit(resultat, unite + '²')}**.",
                        "On multiplie le côté par lui-même :",
                        _aff(
                            f"A = c^2 = {_écrit(cote)}^2 = {_écrit(resultat)} \\text{{{unite}}}^2"
                        ),
                    ]
                )
            resultat = 4 * cote
            return "\n\n".join(
                [
                    f"Le périmètre du carré est **{_écrit(resultat, unite)}**.",
                    "On multiplie le côté par quatre :",
                    _aff(
                        f"P = 4 \\times c = 4 \\times {_écrit(cote)} = {_écrit(resultat)} \\text{{{unite}}}"
                    ),
                ]
            )

    trouve = re.search(
        r"(?:cercle|disque)\D{0,15}(\d+(?:[.,]\d+)?)\s*(cm|m|mm|km)?", question, re.I
    )
    if trouve:
        rayon = _nombre(trouve.group(1))
        unite = trouve.group(2) or ""
        if rayon:
            assert isinstance(rayon, Fraction)
            r = float(rayon)
            if aire:
                exact = float(rayon * rayon)
                resultat = round(math.pi * exact, 2)
                return "\n\n".join(
                    [
                        f"L'aire du disque est **{_écrit(resultat, unite + '²')}** (soit "
                        f"{_écrit(Fraction(exact).limit_denominator(1000))}π).",
                        "On applique la formule de l'aire d'un disque, π × rayon² :",
                        _aff(
                            f"A = \\pi \\times r^2 = \\pi \\times {_écrit(rayon)}^2 \\approx {_écrit(resultat)} \\text{{{unite}}}^2"
                        ),
                    ]
                )
            resultat = round(2 * math.pi * r, 2)
            return "\n\n".join(
                [
                    f"Le périmètre du cercle est **{_écrit(resultat, unite)}** (soit "
                    f"{_écrit(2 * rayon)}π).",
                    "On applique la formule du périmètre d'un cercle, 2 × π × rayon :",
                    _aff(
                        f"P = 2 \\times \\pi \\times r = 2 \\times \\pi \\times {_écrit(rayon)} \\approx {_écrit(resultat)} \\text{{{unite}}}"
                    ),
                ]
            )
    return None


# ------------------------------------------------------------------- entree
def repondre(question: str) -> str | None:
    """Point d'entree : essaie chaque famille d'enonces."""
    if not question or not question.strip() or len(question) > 400:
        return None
    q_s = _sans_accents(question.lower())
    for solveur in (_vitesse, _proportionnalite, _partage, _interets, _geometrie):
        try:
            reponse = solveur(question, q_s)
        except Exception:
            continue
        if reponse:
            return reponse
    return None


def verifier_integrite() -> tuple[bool, str]:
    """Auto-test rapide des familles d'enonces."""
    cas = [
        ("Un train roule à 90 km/h pendant 2 h 30. Quelle distance parcourt-il ?", "225"),
        ("Un cycliste parcourt 45 km en 1 h 30. Quelle est sa vitesse ?", "30"),
        ("Combien de temps pour 150 km à 75 km/h ?", "2"),
        ("3 stylos coûtent 4,50 €. Combien coûtent 7 stylos ?", "10,5"),
        ("Partager 120 € entre trois personnes selon le ratio 2:3:5", "24"),
        ("10 000 € placés à 3 % pendant 5 ans, quels intérêts ?", "1 500"),
        ("Un rectangle de 5 m sur 3 m, quelle est son aire ?", "15"),
        ("Un rectangle mesure 5 m sur 3 m, quel est son périmètre ?", "16"),
        ("Un carré de côté 7 cm, quel périmètre ?", "28"),
    ]
    for question, attendu in cas:
        reponse = repondre(question)
        if not reponse:
            return False, f"Énoncé non reconnu : {question}"
        if attendu.replace(" ", "") not in reponse.replace(" ", "").replace("\u202f", ""):
            return False, f"Résultat inattendu pour : {question}"
    return True, f"{len(cas)} familles d'énoncés opérationnelles"
