"""Pseudonymisation locale avant un envoi en ligne (Sigma).

Module pur : ni Qt, ni reseau, ni disque. Chaque donnee sensible est remplacee par un
jeton stable et type (« [PERSONNE_1] »). La table jeton -> valeur n'existe qu'en memoire
vive, le temps d'une reponse : `Table.purger()` la vide, et rien ne l'ecrit jamais.

Trois regles :
  1. si plus de 30 % du texte devient masque, ou s'il reste une donnee sensible apres
     masquage, le texte reste en local (`preparer` rend une raison) ;
  2. l'apercu montre le texte pseudonymise exact (les vraies valeurs n'y sont jamais) ;
  3. la table est purgee des que la reponse est affichee, ou en cas d'erreur / d'annulation.

Limite connue : sans le modele PII, un nom de famille seul (« Dupont ») n'est reconnu que
s'il suit un prenom courant, une civilite ou une tournure (« je m'appelle »).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import filtre_pii
import filtre_sensible

SEUIL = 0.30  # strictement superieur : au-dela, le texte masque devient illisible

# Jeton dans une reponse du modele : tolere espaces et casse (« [ personne_1 ] »).
_TYPES = (
    "PERSONNE",
    "SECRET",
    "CHEMIN",
    "MONTANT",
    "EMAIL",
    "TEL",
    "IBAN",
    "ADRESSE",
    "DATE",
    "CARTE",
    "ORGANISATION",
    "PRIVE",
)
_JETON = re.compile(r"\[\s*(" + "|".join(_TYPES) + r")_(\d+)\s*\]", re.I)
_DEBUT_JETON = re.compile(r"\[[A-Za-z_0-9 ]{0,20}$")  # jeton possiblement coupe en fin de morceau
INCONNU = "(valeur masquée)"

CONSIGNE_JETONS = (
    " Le texte contient des jetons entre crochets, comme [PERSONNE_1] ou [MONTANT_1] : "
    "ce sont des valeurs masquées. Reprends-les tels quels, sans les deviner ni les modifier."
)


class Table:
    """Correspondance jeton <-> valeur, en memoire vive seulement."""

    def __init__(self) -> None:
        self._jetons: dict[tuple[str, str], str] = {}
        self._valeurs: dict[str, str] = {}
        self._compte: dict[str, int] = {}
        self.purgee = False

    def __len__(self) -> int:
        return len(self._valeurs)

    @staticmethod
    def _cle(valeur: str) -> str:
        return " ".join(valeur.split()).casefold()

    def jeton(self, type_: str, valeur: str) -> str:
        """Meme valeur, meme jeton ; valeur differente, numero suivant."""
        cle = (type_, self._cle(valeur))
        if cle not in self._jetons:
            self._compte[type_] = self._compte.get(type_, 0) + 1
            jeton = f"[{type_}_{self._compte[type_]}]"
            self._jetons[cle] = jeton
            self._valeurs[jeton] = valeur
        return self._jetons[cle]

    def valeur(self, jeton: str) -> str | None:
        return self._valeurs.get(jeton)

    def purger(self) -> None:
        self._jetons.clear()
        self._valeurs.clear()
        self._compte.clear()
        self.purgee = True


def reinjecter(texte: str, table: Table | None) -> str:
    """Remet les vraies valeurs ; un jeton inconnu (ou table purgee) n'est jamais affiche."""

    def remplacer(m: re.Match) -> str:
        valeur = table.valeur(f"[{m.group(1).upper()}_{m.group(2)}]") if table else None
        return valeur if valeur is not None else INCONNU

    return _JETON.sub(remplacer, texte)


class Reinjecteur:
    """Reinjection en flux : garde en tampon un jeton coupe entre deux morceaux."""

    def __init__(self, table: Table) -> None:
        self.table = table
        self._tampon = ""

    def pousser(self, morceau: str) -> str:
        texte = self._tampon + morceau
        self._tampon = ""
        coupe = _DEBUT_JETON.search(texte)
        if coupe:
            self._tampon, texte = texte[coupe.start() :], texte[: coupe.start()]
        return reinjecter(texte, self.table)

    def vider(self) -> str:
        """Fin de flux : un jeton reste incomplet = jamais affiche tel quel."""
        reste, self._tampon = self._tampon, ""
        return "" if _DEBUT_JETON.fullmatch(reste) else reinjecter(reste, self.table)


# --------------------------------------------------------------------------- detection

# Les 5 types de motifs de filtre_sensible, par nom de motif.
_TYPE_MOTIF = {
    "adresse e-mail": "EMAIL",
    "IBAN": "IBAN",
    "numéro de téléphone": "TEL",
    "numéro de carte bancaire": "CARTE",
    "clé d'API": "SECRET",
}
_TYPE_PII = {
    "PERSON_NAME": "PERSONNE",
    "EMAIL": "EMAIL",
    "PHONE": "TEL",
    "STREET_ADDRESS": "ADRESSE",
    "CITY": "ADRESSE",
    "POSTAL_CODE": "ADRESSE",
    "PLACE_OF_BIRTH": "ADRESSE",
    "IP_ADDRESS": "ADRESSE",
    "DATE_OF_BIRTH": "DATE",
    "SOCIAL_SECURITY_NUMBER": "SECRET",
    "PIN_OR_CODE": "SECRET",
    "BANK_ACCOUNT": "IBAN",
    "CREDIT_CARD": "CARTE",
    "ORGANIZATION": "ORGANISATION",
}

_NOM = r"[A-ZÉÈÊÀÇ][\w'’\-éèêàçùûôîï]+"
_FIN = r"[^\s\"'<>|?*\n]"

# Secrets : valeur seule (groupe 1) quand une etiquette la precede.
_SECRETS = (
    re.compile(r"\beyJ[\w\-]{8,}\.[\w\-]{8,}\.[\w\-]{8,}"),  # jeton JWT
    re.compile(r"(?i)\bbearer\s+([\w.\-]{16,})"),  # en-tete Bearer
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),  # empreinte, cle hex
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"),
)
_ETIQUETTE_SECRET = re.compile(
    r"(?i)\b(?:mot de passe|mdp|password|passwd|pwd|token|jeton|secret|api[_ -]?key|"
    r"cl[ée] (?:d')?api|code pin|pin)\b\s*(:|=|est|is)?\s*[\"']?([^\s\"',;]{4,})"
)

_MONTANT = re.compile(
    r"(?<![\d.,])\d+(?:[ \u202f.]\d{3})*(?:[.,]\d+)?\s?(?:k\s?)?(?:€|euros?|eur\b|\$|dollars?|£)",
    re.I,
)
_LIEN_PERSONNE = re.compile(
    r"(?i)\b(?:salaires?|paie|paye|r[ée]mun[ée]ration|revenus?|prime|bonus|honoraires|appointements)\b"
)

_CHEMINS = (
    re.compile(r"\b[A-Za-z]:[\\/]" + _FIN + r"*"),  # C:\Users\Jean\...
    re.compile(r"\\\\[\w.$\-]+\\" + _FIN + r"+"),  # \\serveur\partage
    re.compile(r"(?<![\w.])/(?:home|Users|root|mnt|Volumes)/" + _FIN + r"+"),  # /home/jean/...
    re.compile(r"(?<![\w.])~[\\/]" + _FIN + r"+"),
    re.compile(r"%(?:USERPROFILE|APPDATA|LOCALAPPDATA|HOMEPATH)%(?:[\\/]" + _FIN + r"*)?", re.I),
)

# IBAN complet : le motif de filtre_sensible s'arrete avant un dernier groupe de 1 a 3 caracteres
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,3})?\b")

_ADRESSE = re.compile(
    r"\b\d{1,4}\s+(?:bis\s+|ter\s+)?(?:rue|avenue|av\.|boulevard|bd|impasse|chemin|place|route|"
    r"all[ée]e|quai|cours|square)\s+[\w'’\- ]{2,50}?(?=[,;\n.]|\s+\d{5}\b|$)"
    r"|\b\d{5}\s+" + _NOM + r"(?:[ \-]" + _NOM + r"){0,2}",
    re.I,
)
_NAISSANCE = re.compile(
    r"(?i)\b(?:n[ée]{1,2}\s+le|date\s+de\s+naissance)\s*:?\s*(\d{1,2}[/\s.-]\d{1,2}[/\s.-]\d{2,4})"
)

# Personnes : civilite + nom, tournure d'identite, prenom courant (+ nom qui le suit).
_CIVILITE = re.compile(
    r"\b(?:M\.|Mme|Mlle|Monsieur|Madame|Mademoiselle|Dr|Docteur|Pr|Professeur|Ma[iî]tre)\s+("
    + _NOM
    + r"(?:\s+"
    + _NOM
    + r"){0,2})"
)
_IDENTITE = re.compile(
    r"(?i:\b(?:je m'appelle|je m’appelle|mon nom est|mon nom c'est|s'appelle|s’appelle|"
    r"pr[ée]nomm[ée]e?|nomm[ée]e?)\s+)(" + _NOM + r"(?:\s+" + _NOM + r"){0,2})"
)
_PRENOMS = frozenset(
    """
Adam Adrien Agathe Alain Albert Alexandre Alexis Alice Alicia Amandine Amélie Anaïs André
Andrée Angélique Anne Annie Antoine Antonin Arthur Aurélie Aurore Axel Baptiste Barbara
Béatrice Benjamin Benoît Bernard Bertrand Brigitte Bruno Camille Carole Caroline Catherine
Cécile Cédric Céline Charles Charlotte Chloé Christian Christine Christophe Claire Clara
Clémence Clément Colette Corinne Cyril Damien Daniel David Delphine Denis Didier Dominique
Édouard Élise Élodie Émile Emma Emmanuel Émilie Éric Étienne Eugénie Fabien Fabrice Fanny
Florence Florent Francis François Françoise Frédéric Gabriel Gaëlle Gaspard Geneviève Georges
Gérard Gilbert Gilles Guillaume Gustave Hélène Henri Hugo Hugues Inès Isabelle Jacques
Jean Jeanne Jérémy Jérôme Joëlle Joseph Josette Julie Julien Juliette Justine Karine
Laetitia Laure Laurence Laurent Léa Léo Léon Léonie Lucas Lucie Lucien Ludovic Madeleine
Manon Marc Marcel Margaux Margot Marguerite Marie Marine Mario Marion Marthe Martin Mathieu
Mathilde Matthieu Maurice Maxime Mélanie Michel Michèle Mickaël Mireille Monique Nadine
Nathalie Nicolas Nina Noémie Océane Odile Olivier Oscar Pascal Pascale Patrice Patricia
Patrick Paul Paulette Pauline Philippe Pierre Quentin Raphaël Raymond Rémi Rémy Renaud
René Richard Robert Roger Romain Sabine Samuel Sandrine Sarah Sébastien Serge Séverine
Sidonie Simon Simone Sophie Stéphane Stéphanie Suzanne Sylvain Sylvie Théo Thérèse Thibaut
Thierry Thomas Timothée Tristan Valentin Valérie Vanessa Véronique Victor Victoire Vincent
Virginie Xavier Yann Yves Yvette Yvonne Zoé
Ahmed Ali Aïcha Fatima Karim Mohamed Mohammed Nadia Samir Sofia Youssef
Alex Anna Ben Daniela Elena Elizabeth James Jennifer John Jessica Linda Mary Michael
Peter Robert Sara Susan William
""".split()
)
_MOTS_NON_NOM = frozenset(
    """
Le La Les Un Une Des Du De Pour Et Ou Au Aux Si Mais Dans Sur Avec Chez Par En Ce Cette Ces
Je Tu Il Elle On Nous Vous Ils Elles Mon Ma Mes Ton Ta Tes Son Sa Ses Notre Votre Leur
Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche Janvier Février Mars Avril Mai Juin
Juillet Août Septembre Octobre Novembre Décembre Python Windows Linux Excel Word Google
""".split()
)
_MOT_CAPITALE = re.compile(_NOM)

# priorite de resolution des chevauchements : plus petit = plus fort
_PRIORITE = {
    "SECRET": 0,
    "CHEMIN": 1,
    "EMAIL": 2,
    "IBAN": 2,
    "TEL": 2,
    "CARTE": 2,
    "ADRESSE": 3,
    "DATE": 3,
    "MONTANT": 4,
    "PRIVE": 5,
    "ORGANISATION": 6,
    "PERSONNE": 7,
}


def _chemins(texte: str):
    for motif in _CHEMINS:
        for m in motif.finditer(texte):
            fin = m.end()
            while fin > m.start() and texte[fin - 1] in ".,;:)]}":  # ponctuation de phrase
                fin -= 1
            yield m.start(), fin, "CHEMIN"


def _secrets(texte: str):
    for m in filtre_sensible.MOTIFS:
        if m[0] == "clé d'API":
            for t in m[1].finditer(texte):
                yield t.start(), t.end(), "SECRET"
    for motif in _SECRETS:
        for m in motif.finditer(texte):
            g = 1 if motif.groups else 0
            yield m.start(g), m.end(g), "SECRET"
    for m in _ETIQUETTE_SECRET.finditer(texte):
        separateur, valeur = m.group(1) or "", m.group(2)
        # « mon mot de passe est oublie » : sans « : » ni « = », il faut un chiffre ou un symbole
        if separateur in ("", "est", "is") and not re.search(r"[\d\W_]", valeur):
            continue
        yield m.start(2), m.end(2), "SECRET"


def _montants(texte: str):
    """Montant d'argent lie a une personne : salaire, paie... dans la meme phrase."""
    for m in _MONTANT.finditer(texte):
        debut = (
            max(
                texte.rfind(".", 0, m.start()),
                texte.rfind("\n", 0, m.start()),
                texte.rfind("!", 0, m.start()),
                texte.rfind("?", 0, m.start()),
            )
            + 1
        )
        fin_phrase = [i for i in (texte.find(c, m.end()) for c in ".!?\n") if i >= 0]
        fin = min(fin_phrase) if fin_phrase else len(texte)
        if _LIEN_PERSONNE.search(texte[max(debut, m.start() - 80) : min(fin, m.end() + 80)]):
            yield m.start(), m.end(), "MONTANT"


def _personnes(texte: str):
    for motif in (_CIVILITE, _IDENTITE):
        for m in motif.finditer(texte):
            yield m.start(1), m.end(1), "PERSONNE"
    for m in _MOT_CAPITALE.finditer(texte):
        if m.group(0) not in _PRENOMS or (m.start() > 0 and texte[m.start() - 1] in "-'’"):
            continue
        fin = m.end()
        for _ in range(2):  # le nom de famille qui suit : « Jean Dupont », « Marie Le Goff »
            suite = re.match(r"\s+(" + _NOM + r")", texte[fin:])
            if not suite or suite.group(1) in _MOTS_NON_NOM or suite.group(1) in _PRENOMS:
                break
            fin += suite.end()
        yield m.start(), fin, "PERSONNE"


def trouver(texte: str) -> list[tuple[int, int, str]]:
    """Toutes les donnees sensibles reperees : (debut, fin, type), sans chevauchement."""
    if not texte:
        return []
    brut: list[tuple[int, int, str]] = []
    brut += _chemins(texte)
    brut += _secrets(texte)
    for nom, motif in filtre_sensible.MOTIFS:
        type_ = _TYPE_MOTIF.get(nom)
        if type_:
            brut += [(m.start(), m.end(), type_) for m in motif.finditer(texte)]
    brut += [(m.start(), m.end(), "IBAN") for m in _IBAN.finditer(texte)]
    brut += [(m.start(), m.end(), "ADRESSE") for m in _ADRESSE.finditer(texte)]
    brut += [(m.start(1), m.end(1), "DATE") for m in _NAISSANCE.finditer(texte)]
    brut += _montants(texte)
    brut += [(d, f, "PRIVE") for d, f in filtre_sensible.spans_mots_prives(texte)]
    brut += [(d, f, _TYPE_PII.get(c, "PERSONNE")) for d, f, c in filtre_pii.detecter(texte)]
    brut += _personnes(texte)
    # un detecteur peut rendre un span vide : on l'ignore
    brut = [s for s in brut if s[1] > s[0]]
    retenus: list[tuple[int, int, str]] = []
    for debut, fin, type_ in sorted(brut, key=lambda s: (_PRIORITE[s[2]], -(s[1] - s[0]), s[0])):
        if all(fin <= d or debut >= f for d, f, _t in retenus):
            retenus.append((debut, fin, type_))
    return sorted(retenus)


def _non_blancs(texte: str) -> int:
    return sum(1 for c in texte if not c.isspace())


def pseudonymiser(texte: str, table: Table) -> tuple[str, int]:
    """Rend (texte pseudonymise, nombre de caracteres non blancs d'origine remplaces)."""
    sortie, curseur, remplaces = [], 0, 0
    for debut, fin, type_ in trouver(texte):
        sortie.append(texte[curseur:debut])
        sortie.append(table.jeton(type_, texte[debut:fin]))
        remplaces += _non_blancs(texte[debut:fin])
        curseur = fin
    sortie.append(texte[curseur:])
    return "".join(sortie), remplaces


def appliquer(texte: str, table: Table) -> str:
    """Pseudonymise un texte avec une table existante (memes valeurs, memes jetons)."""
    return pseudonymiser(texte, table)[0]


def taux_depasse(remplaces: int, total: int) -> bool:
    """Vrai si le masquage est strictement superieur a 30 % (calcul entier, sans arrondi)."""
    return total > 0 and remplaces * 100 > int(SEUIL * 100) * total


def reste_sensible(texte: str) -> str:
    """Raison s'il reste une donnee sensible dans un texte deja pseudonymise, sinon « »."""
    sensible, raison = filtre_sensible.detecter_residuel(texte)
    if sensible:
        return raison
    return "donnée sensible restante" if trouver(texte) else ""


@dataclass
class Preparation:
    messages: list[dict]
    taux: float = 0.0
    remplaces: int = 0
    raison_locale: str = ""  # non vide : rester en local, et pourquoi (texte court)
    jetons: int = field(default=0)


def _texte(message: dict) -> str:
    contenu = message.get("content", "")
    return contenu if isinstance(contenu, str) else ""


def preparer(messages: list[dict], table: Table) -> Preparation:
    """Pseudonymise tout ce qui part (sauf la consigne de base, rang 0) et applique les regles.

    Le taux de masquage = caracteres non blancs remplaces / caracteres non blancs de tout le
    texte d'origine qui partirait : consigne de base, demande, historique, documents, skills,
    lecons et notes.
    """
    sortie, remplaces, total = [], 0, 0
    for rang, message in enumerate(messages):
        texte = _texte(message)
        if not texte:
            sortie.append(dict(message))
            continue
        if (
            rang == 0 and message.get("role") == "system"
        ):  # consigne de base : comptee, jamais masquee
            total += _non_blancs(texte)
            sortie.append(dict(message))
            continue
        nouveau, nb = pseudonymiser(texte, table)
        total += _non_blancs(texte)
        remplaces += nb
        sortie.append({**message, "content": nouveau})
    taux = remplaces / total if total else 0.0
    prep = Preparation(sortie, taux, remplaces, jetons=len(table))
    if taux_depasse(remplaces, total):
        prep.raison_locale = f"masquage trop élevé ({round(taux * 100)} %)"
        return prep
    for rang, message in enumerate(sortie):
        if rang == 0 and message.get("role") == "system":
            continue
        raison = reste_sensible(_texte(message))
        if raison:
            prep.raison_locale = f"reste sensible : {raison}"[:80]
            return prep
    if len(table) and sortie and sortie[0].get("role") == "system":
        sortie[0]["content"] = _texte(sortie[0]) + CONSIGNE_JETONS
    return prep
