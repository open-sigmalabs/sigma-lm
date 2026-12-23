"""Module Google Maps pour Sigma : detection de lieux/itineraires et generation de cartes."""

from __future__ import annotations

import json
import os
import re
import unicodedata
import urllib.parse
from typing import Any


_MODES = (
    (r"\b(a pied|pieton|marche|walking)\b", "walking", "À pied", "w"),
    (r"\b(en velo|a velo|bicyclette|cycliste|bicycling)\b", "bicycling", "À vélo", "b"),
    (
        r"\b(en transports?(?: en commun)?|en metro|en bus|en train|en tram|transit)\b",
        "transit",
        "Transports",
        "r",
    ),
    (r"\b(en voiture|en auto|driving)\b", "driving", "En voiture", "d"),
)

# Mots qui montrent qu'on ne parle pas d'un lieu : on ne trace pas de carte.
_MOTS_NON_GEO = (
    "fichier",
    "dossier",
    "parametre",
    "option",
    "bouton",
    "menu",
    "logiciel",
    "programme",
    "application",
    "mot de passe",
    "wifi",
    "pilote",
    "erreur",
    "probleme",
    "definition",
    "difference",
    "temps",
    "horloge",
    "reste",
)


def _nom_commun(lieu: str) -> bool:
    """« la theorie » : un article suivi d'une minuscule, sans rien de propre."""
    return bool(re.match(r"(?i:la|le|les|l'|l’|un|une)\s*[a-zà-ÿ]", lieu)) and not re.search(
        r"[A-ZÀ-Ý0-9]", lieu
    )


_COMMERCE = re.compile(
    r"(?:(?i:trouve|cherche|montre|affiche)(?:-moi)?\s+|(?i:o[uù]\s+(?:trouver|manger|dormir))\s+)?"
    r"(?:(?i:des|les|un|une)\s+)?"
    r"(?P<quoi>(?i:restaurants?|pizz[eé]rias?|cr[eê]peries?|boulangeries?|pharmacies?|"
    r"h[oô]tels?|caf[eé]s?|bars?|supermarch[eé]s?|stations?[- ]service|parkings?|"
    r"cin[eé]mas?|mus[eé]es?|garages?|campings?|distributeurs?)(?:\s+(?!de\b)[a-zà-ÿ-]+){0,2}?)\s+"
    r"(?P<prep>(?i:pr[eè]s\s+de|autour\s+de|aux\s+alentours\s+de|[aà]|dans|vers))\s+"
    r"(?P<ou>[A-ZÀ-Ý][\w'’ -]{1,60})"
)

_POSITION = {
    "chez moi": "Ma position",
    "ma position": "Ma position",
    "ma maison": "Ma position",
    "ici": "Ma position",
}


def _sans_accents(texte: str) -> str:
    norm = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def _extraire_mode(texte: str) -> tuple[str, str | None, str, str]:
    """Retourne (texte_sans_mode, travelmode, libelle_mode, dirflg)."""
    q_s = _sans_accents(texte)
    for motif, mode, libelle, flg in _MODES:
        m = re.search(motif, q_s)
        if m:
            # Retire la mention du mode de la chaine originale a peu pres au meme endroit
            propre = re.sub(
                r"(?i)\b(?:a|à|en)\s+(?:pied|pi[eé]ton|marche|v[eé]lo|bicyclette|"
                r"transports?(?:\s+en\s+commun)?|m[eé]tro|bus|train|tram|voiture|auto)\b",
                "",
                texte,
            )
            propre = " ".join(propre.split()).strip(" ,.-")
            return propre, mode, libelle, flg
    return texte.strip(), None, "", ""


def _nettoyer_lieu(texte: str) -> str:
    s = re.sub(
        r"(?i)\b(sur\s+(?:google\s+)?maps|sur\s+(?:la\s+)?carte|s'il\s+te\s+pla[iî]t|stp)\b",
        "",
        texte,
    )
    # "la ville de Nice" -> "Nice", "le departement du Rhone" -> "Rhone"
    s = re.sub(
        r"(?i)^\s*(?:la\s+|le\s+|les\s+|l')?"
        r"(?:ville|commune|departement|r[eé]gion|zone|agglom[eé]ration)\s+"
        r"(?:de\s+la\s+|de\s+l'|des\s+|du\s+|de\s+|d')",
        "",
        s,
    )
    return " ".join(s.split()).strip(" ?!.:,\"'")


def _remplacer_position(lieu: str) -> str:
    return _POSITION.get(_sans_accents(lieu).strip(), lieu)


def analyser_demande(question: str) -> dict[str, Any] | None:
    """Analyse une requete et retourne la specification Google Maps ou None."""
    if not question or not question.strip():
        return None
    q = question.strip()
    if q.lower().startswith("/maps "):
        reste = q[6:].strip()
        if not reste:
            return None
        return _construire_spec_ou_itineraire(reste, force=True)
    return _construire_spec_ou_itineraire(q, force=False)


def _construire_spec_ou_itineraire(q: str, force: bool = False) -> dict[str, Any] | None:
    propre, mode, mode_libelle, dirflg = _extraire_mode(q)
    q_s = _sans_accents(propre)
    pres_de_moi = bool(
        re.search(
            r"\b(pres de moi|autour de moi|a proximite|proche de moi|near me|"
            r"pres d'ici|autour d'ici)\b",
            q_s,
        )
    )

    # 0. Aller quelque part depuis un lieu : "je veux aller a Marseille depuis Paris"
    m_go = re.search(
        r"(?i)\b(?:aller|vais|vas|partir|pars|me\s+rendre|rendre)\b\s*"
        r"(?:a|à|vers|pour|jusqu'a|jusqu'à)\s+(.+?)\s+"
        r"(?:depuis|en\s+partant\s+de)\s+(.+)$",
        propre,
    )
    if m_go:
        dest = _nettoyer_lieu(m_go.group(1))
        orig = _nettoyer_lieu(m_go.group(2))
        if dest and orig:
            return _spec_itineraire(_remplacer_position(orig), dest, mode, mode_libelle, dirflg)

    # 1. Fleche : "Nantes -> Bordeaux", "Paris => Lyon"
    sans_mot = re.sub(
        r"(?i)^\s*(?:itin[eé]raire|trajet|route|chemin|aller|distance|temps|dur[eé]e)\b\s*"
        r"(?:de\s+la\s+|de\s+l'|des\s+|du\s+|de\s+|d'|entre\s+)?",
        "",
        propre,
    ).strip()
    m_fleche = re.search(r"^(.+?)\s*(?:→|->|=>|—>)\s*(.+)$", sans_mot)
    if m_fleche:
        orig = _nettoyer_lieu(m_fleche.group(1))
        dest = _nettoyer_lieu(m_fleche.group(2))
        if orig and dest:
            return _spec_itineraire(_remplacer_position(orig), dest, mode, mode_libelle, dirflg)

    # 2. Distance ou duree entre deux lieux
    m_dist = re.search(
        r"(?i)\b(?:distance|dur[eé]e|temps|"
        r"combien\s+de\s+(?:km|kilom[eè]tres?|minutes?|temps|dur[eé]e))\b"
        r".*?\b(?:entre|de)\s+(.+?)\s+(?:et|a|à|vers)\s+(.+)$",
        propre,
    )
    if m_dist:
        orig = _nettoyer_lieu(m_dist.group(1))
        dest = _nettoyer_lieu(m_dist.group(2))
        # « la distance entre la theorie et la pratique » n'a rien de geographique
        # « la distance de freinage a 90 km/h » : un nombre n'est pas un lieu
        chiffre = bool(re.match(r"\d", dest))
        if orig and dest and not chiffre and not (_nom_commun(orig) or _nom_commun(dest)):
            spec = _spec_itineraire(_remplacer_position(orig), dest, mode, mode_libelle, dirflg)
            spec["demande"] = "trajet"
            return spec

    # 3. Itineraire avec origine et destination
    m_de_a = re.search(
        r"(?i)\b(?:itin[eé]raire|trajet|route|chemin|comment\s+aller)\b.*?"
        r"\b(?:de|depuis)\s+(?!fer\b)(.+?)\s+(?:a(?!\s+[eé]t[eé]\b)|à|vers|jusqu'a|jusqu'à|pour)\s+(.+)$",
        propre,
    )
    if m_de_a:
        orig = _nettoyer_lieu(m_de_a.group(1))
        dest = _nettoyer_lieu(m_de_a.group(2))
        if orig and dest:
            return _spec_itineraire(_remplacer_position(orig), dest, mode, mode_libelle, dirflg)

    # 4. Itineraire vers une destination uniquement. Il faut « vers / a / chez... »
    # ou un nom propre : « comment aller mieux » et « trajet de vie » n'en sont pas.
    m_vers = re.search(
        r"(?i)\b(?:itin[eé]raire|trajet|comment\s+(?:aller|se\s+rendre))\b\s*"
        r"(?:(?:vers|pour|a|à|au|aux|en|jusqu'a|jusqu'à|jusqu'au|chez)\s+)(.+)$",
        propre,
    ) or re.search(r"^(?i:itin[eé]raire|trajet)\s+([A-ZÀ-Ý].+)$", propre)
    if m_vers:
        dest = _nettoyer_lieu(m_vers.group(1))
        abstrait = re.match(
            r"(?:la\s+|l')?(?:ligne|essentiel|bout|fond|toilette)\b", _sans_accents(dest)
        )
        if dest and len(dest) >= 2 and not abstrait:
            return _spec_itineraire("", _remplacer_position(dest), mode, mode_libelle, dirflg)

    # 5. Lieu explicite sur carte / Google Maps
    # La demande doit porter sur la carte elle-meme : « traduis la carte de visite »
    # ou « fais-moi un plan de dissertation » n'en sont pas.
    # Prefixes polis ou verbes de demande : « peux-tu me montrer », « génère », etc.
    prefixe = (
        r"(?:(?:ou\s+)?(?:est-ce\s+que\s+)?"
        r"(?:tu\s+peux|peux[- ]tu|pourrais[- ]tu|"
        r"je\s+(?:veux|voudrais|souhaite|aimerais)|j'aimerais|me|nous|"
        r"(?:affiche(?:r)?|montre(?:r)?|ouvre(?:r)?|ouvrir|trouve(?:r)?|localise(?:r)?|"
        r"cherche(?:r)?|donne(?:r)?|g[ée]n[éeè]re(?:r)?|cr[ée]e(?:r)?|dessine(?:r)?|"
        r"fais|faire|voir)(?:-moi|-nous)?|s'il\s+te\s+pla[iî]t|stp)\s+)*"
    )
    m_lieu = re.search(
        r"(?i)^" + prefixe + r"(?:sur\s+)?(?:(?:la\s+|une\s+|l'|ta\s+|ma\s+)?carte"
        r"(?:\s+(?:image|interactive|google))?|(?:le\s+|un\s+)?plan|"
        r"google\s*maps|maps)\s+"
        r"(?:de\s+la\s+|de\s+l'|des\s+|du\s+|de\s+|d'|pour\s+)?(.+)$",
        propre,
    )
    if m_lieu:
        lieu = _nettoyer_lieu(m_lieu.group(1))
        pas_un_lieu = re.match(
            r"(?:visite|voeux|credit|memoire|fidelite|vitale|grise|semaine|dissertation|"
            r"travail|cours|revision|table|bataille|action|marketing)\b",
            _sans_accents(lieu or ""),
        )
        if lieu and len(lieu) >= 2 and not pas_un_lieu:
            return _spec_lieu(lieu)

    # 5 bis. Lieu avant la carte : « Montre-moi Paris sur une carte »
    m_lieu_avant = re.search(
        r"(?i)^" + prefixe + r"(?P<lieu>[A-ZÀ-Ý][^,]{1,60}?)\s+(?:sur|dans)\s+"
        r"(?:une\s+|la\s+|ta\s+|ma\s+|google\s+)?(?:carte|plan|google\s*maps|maps)\s*$",
        propre,
    )
    if m_lieu_avant:
        lieu = _nettoyer_lieu(m_lieu_avant.group("lieu"))
        if lieu and len(lieu) >= 2:
            return _spec_lieu(lieu)

    # 6. "ou est X", "ou se trouve X", "c'est ou X", "situe X"
    m_ou = re.search(
        r"(?i)^(?:o[uù]\s+(?:est|se\s+trouve|se\s+situe|sont)\s+|c'?est\s+o[uù]\s+|"
        r"localise(?:-moi)?\s+|situe[rz]?\s+)(.+?)"
        r"(?:\s+sur\s+(?:google\s+)?maps|\s+sur\s+(?:la\s+)?carte)?$",
        propre,
    )
    if m_ou:
        lieu = _nettoyer_lieu(m_ou.group(1))
        designe = re.match(
            r"(?:ce|cet|cette|ces|mon|ma|mes|ton|ta|tes)\b", _sans_accents(lieu or "")
        )
        # « ... dans cette histoire » : on parle d'autre chose qu'un lieu
        figure = re.search(
            r"\bdans\s+(?:cette|ce|cet|ces|mon|ma|mes|l'histoire)\b", _sans_accents(lieu or "")
        )
        if (
            lieu
            and len(lieu) >= 2
            and not designe
            and not figure
            and not any(w in _sans_accents(lieu) for w in _MOTS_NON_GEO)
        ):
            return _spec_lieu(lieu)

    # 6 bis. Commerce ou lieu public autour d'un nom propre : « restaurants pres de Clisson »
    m_commerce = _COMMERCE.fullmatch(propre.strip(" ?!."))
    if m_commerce:
        return _spec_lieu(
            _nettoyer_lieu(f"{m_commerce['quoi']} {m_commerce['prep']} {m_commerce['ou']}")
        )

    # 7. "restaurant italien pres de moi" : Google Maps utilisera la position du navigateur
    if pres_de_moi:
        lieu = _nettoyer_lieu(propre)
        if lieu:
            spec = _spec_lieu(lieu)
            spec["pres_de_moi"] = True
            return spec

    if force:
        lieu = _nettoyer_lieu(propre)
        if lieu:
            return _spec_lieu(lieu)

    return None


def _spec_lieu(lieu: str) -> dict[str, Any]:
    params = urllib.parse.urlencode({"api": "1", "query": lieu})
    url = f"https://www.google.com/maps/search/?{params}"
    embed_params = urllib.parse.urlencode({"q": lieu, "output": "embed", "hl": "fr"})
    embed_url = f"https://maps.google.com/maps?{embed_params}"
    cle_maps = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    embed_v1_url = ""
    if cle_maps:
        embed_v1_url = "https://www.google.com/maps/embed/v1/place?" + urllib.parse.urlencode(
            {"key": cle_maps, "q": lieu, "language": "fr"}
        )
    return {
        "type": "lieu",
        "titre": lieu,
        "lieu": lieu,
        "url": url,
        "embed_url": embed_url,
        "embed_v1_url": embed_v1_url,
    }


def _spec_itineraire(
    origine: str,
    destination: str,
    mode: str | None,
    mode_libelle: str,
    dirflg: str,
) -> dict[str, Any]:
    params_dict: dict[str, str] = {"api": "1", "destination": destination}
    if origine:
        params_dict["origin"] = origine
    if mode:
        params_dict["travelmode"] = mode
    url = "https://www.google.com/maps/dir/?api=1&" + urllib.parse.urlencode(params_dict)

    if origine:
        embed_dict = {"saddr": origine, "daddr": destination, "output": "embed", "hl": "fr"}
        if dirflg:
            embed_dict["dirflg"] = dirflg
    else:
        embed_dict = {"q": destination, "output": "embed", "hl": "fr"}
    embed_url = "https://maps.google.com/maps?" + urllib.parse.urlencode(embed_dict)

    cle_maps = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    embed_v1_url = ""
    if cle_maps:
        v1_dict = {"key": cle_maps, "destination": destination, "language": "fr"}
        if origine:
            v1_dict["origin"] = origine
        if mode:
            v1_dict["mode"] = mode
        embed_v1_url = "https://www.google.com/maps/embed/v1/directions?" + urllib.parse.urlencode(
            v1_dict
        )

    return {
        "type": "itineraire",
        "titre": f"{origine} → {destination}" if origine else f"Itinéraire vers {destination}",
        "origine": origine,
        "destination": destination,
        "mode": mode or "",
        "mode_libelle": mode_libelle or "Par défaut",
        "url": url,
        "embed_url": embed_url,
        "embed_v1_url": embed_v1_url,
    }


def _de_ou_d(nom: str) -> str:
    n = nom.strip()
    bas = _sans_accents(n)
    for article, contracte in (
        ("le ", "du "),
        ("la ", "de la "),
        ("les ", "des "),
        ("l'", "de l'"),
        ("l’", "de l’"),
    ):
        if bas.startswith(article):
            return f"{contracte}**{n[len(article) :]}**"
    if n and bas[:1] in ("a", "e", "i", "o", "u", "y", "h"):
        return f"d'**{n}**"
    return f"de **{n}**"


def repondre(question: str) -> str | None:
    """Genere la reponse naturelle + bloc carte moderne si applicable."""
    spec = analyser_demande(question)
    if not spec:
        return None
    if spec["type"] == "itineraire":
        mode_txt = f" ({spec['mode_libelle'].lower()})" if spec.get("mode") else ""
        if spec["origine"]:
            entete = f"Voici votre itinéraire de **{spec['origine']}** à **{spec['destination']}**{mode_txt} :"
        else:
            entete = f"Voici votre itinéraire vers **{spec['destination']}**{mode_txt} :"
        if spec.get("demande") == "trajet":
            entete += "\n\nLa distance et la durée exactes du trajet s'affichent sur la carte."
    else:
        entete = f"Voici votre carte {_de_ou_d(spec['lieu'])} :"
        if spec.get("pres_de_moi"):
            entete += "\n\nOuvre le lien : Google Maps utilisera la position de ton navigateur."

    bloc = "```sigma-map\n" + json.dumps(spec, ensure_ascii=False) + "\n```"
    return f"{entete}\n\n{bloc}"


def verifier_integrite() -> tuple[bool, str]:
    """Auto-test rapide au demarrage."""
    s1 = analyser_demande("carte de Tour Eiffel Paris")
    s2 = analyser_demande("itinéraire de Paris à Lyon en train")
    if not s1 or "google.com/maps/search" not in s1["url"]:
        return False, "Échec génération lien lieu Google Maps"
    if not s2 or "google.com/maps/dir" not in s2["url"] or s2.get("mode") != "transit":
        return False, "Échec génération itinéraire Google Maps"
    return True, "Génération de liens et cartes Google Maps opérationnelle"
