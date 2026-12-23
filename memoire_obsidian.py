"""Memoire persistante de Sigma : coffre Obsidian + index SQLite + recherche semantique.

- chaque echange est ajoute a la note du jour (Markdown lisible dans Obsidian) ;
- l'index garde les mots-cles (avec racines) et les vecteurs (embeddings locaux, serveur compatible OpenAI) ;
- la recherche combine les deux : rapide, sans appeler le gros modele ;
- `consolider()` fait le menage au repos : vecteurs manquants, doublons,
  reponses inutiles, notes trop longues. Tout part dans `.corbeille.md`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path

import numpy as np

from chemins import DOSSIER_APP

# SIGMA_MEMOIRE place le coffre hors du dossier du code (notes a l'abri d'un partage du depot)
VAULT = (
    Path(os.environ["SIGMA_MEMOIRE"]).expanduser()
    if os.environ.get("SIGMA_MEMOIRE")
    else DOSSIER_APP / "Memoire"
)
BASE = VAULT / ".memoire.db"
CORBEILLE = VAULT / ".corbeille.md"
EMB_URL = "http://127.0.0.1:1234/v1/embeddings"
EMB_MODELE = "text-embedding-nomic-embed-text-v1.5"
EMB_LOT = 8
EMB_MAX_CAR = 1500
SEUIL_DOUBLON = 0.965
SEUIL_COMBINE = 0.50
SEUIL_SEMANTIQUE_SEUL = 0.78
MAX_CARTES = 3
MAX_ENTREES_NOTE = 60
LONGUEUR_EXTRAIT = 400
MARQUE_GRAPH = "sigma-graph"
ENTETE_CONTEXTE = "Extraits de ma memoire"
ENTETE_NOTES_EN_LIGNE = "Extraits des notes de l'utilisateur (autorises pour cet envoi)"
MARQUE_PRIVE = "[privé] "  # titre des notes issues d'un echange /local ou personnel

_MOTS_VIDES = {
    "a",
    "ai",
    "au",
    "aux",
    "avec",
    "ce",
    "ces",
    "cet",
    "cette",
    "dans",
    "de",
    "des",
    "du",
    "elle",
    "en",
    "est",
    "et",
    "eu",
    "fait",
    "faire",
    "fois",
    "il",
    "ils",
    "je",
    "la",
    "le",
    "les",
    "leur",
    "lui",
    "ma",
    "mais",
    "me",
    "mes",
    "moi",
    "mon",
    "ne",
    "nos",
    "notre",
    "nous",
    "on",
    "ou",
    "par",
    "pas",
    "peu",
    "pour",
    "pourquoi",
    "que",
    "quel",
    "quelle",
    "qui",
    "sa",
    "se",
    "ses",
    "si",
    "son",
    "sont",
    "sur",
    "ta",
    "te",
    "tes",
    "toi",
    "ton",
    "tu",
    "un",
    "une",
    "vos",
    "votre",
    "vous",
    "y",
    "the",
    "and",
    "comment",
    "combien",
    "quand",
    "donne",
    "donner",
    "peux",
    "veux",
    "veut",
    "svp",
    "merci",
    "stp",
    "sil",
    "plait",
    "aide",
    "aider",
    "explique",
}

_DECHETS = (
    "service indisponible",
    "reponse vide",
    "arrete.",
    "aucun texte cible",
    "aucun texte ciblé",
    "quota gemini",
    "erreur :",
)

_SUFFIXES = (
    "issements",
    "issement",
    "ations",
    "ation",
    "euses",
    "eux",
    "ee",
    "es",
    "s",
    "e",
    "er",
    "ez",
    "ant",
)

_CACHE: dict[str, object] = {"cle": None, "ids": None, "mat": None}
_VERROU = threading.Lock()


def regler_dossier(chemin=None) -> None:
    """Change le dossier des notes (None : dossier par defaut ou SIGMA_MEMOIRE)."""
    global VAULT, BASE, CORBEILLE
    if chemin:
        VAULT = Path(chemin).expanduser()
    elif os.environ.get("SIGMA_MEMOIRE"):
        VAULT = Path(os.environ["SIGMA_MEMOIRE"]).expanduser()
    else:
        VAULT = DOSSIER_APP / "Memoire"
    BASE = VAULT / ".memoire.db"
    CORBEILLE = VAULT / ".corbeille.md"
    _CACHE.update({"cle": None, "ids": None, "mat": None})


# ---------------------------------------------------------------- utilitaires
def _sans_accents(texte: str) -> str:
    retour = unicodedata.normalize("NFD", texte)
    return "".join(c for c in retour if unicodedata.category(c) != "Mn")


def _racine(mot: str) -> str:
    """Racine grossiere : derivee/deriver -> deriv, puissances/puissance -> puissanc."""
    for suffixe in _SUFFIXES:
        if mot.endswith(suffixe) and len(mot) - len(suffixe) >= 4:
            return mot[: -len(suffixe)]
    return mot


def jetons(texte: str) -> list[str]:
    """Mots significatifs normalises (sans accents, sans mots vides, racines)."""
    brut = _sans_accents(texte.lower())
    trouve = re.findall(r"[a-z]{3,}[a-z0-9]*|[0-9]{2,}", brut)
    return [_racine(mot) for mot in trouve if mot not in _MOTS_VIDES]


def _titre(question: str, maximum: int = 70) -> str:
    propre = " ".join(question.split())
    if len(propre) > maximum:
        propre = propre[: maximum - 1].rstrip() + "…"
    return propre or "(question vide)"


def _nettoyer_reponse(reponse: str) -> str:
    """Retire les blocs techniques (graphiques) que le modele ne relira pas."""
    sortie, dans_bloc = [], False
    for ligne in reponse.splitlines():
        if ligne.startswith("```" + MARQUE_GRAPH):
            dans_bloc = True
            continue
        if dans_bloc:
            if ligne.startswith("```"):
                dans_bloc = False
            continue
        sortie.append(ligne)
    return "\n".join(sortie).strip()


def _extrait(texte: str, maximum: int = LONGUEUR_EXTRAIT) -> str:
    """Resume lisible : on garde la reponse, sans les etiquettes ni l'entete."""
    marque = "**Réponse :**"
    if marque in texte:
        texte = texte.split(marque, 1)[1]
    lignes = [
        ligne
        for ligne in texte.splitlines()
        if not ligne.lstrip().startswith("#") and not ligne.startswith("---")
    ]
    plat = re.sub(r"\s+", " ", re.sub(r"[*`$#]", "", "\n".join(lignes))).strip()
    if len(plat) > maximum:
        plat = plat[: maximum - 1].rstrip() + "…"
    return plat


def _empreinte(titre: str, extrait: str) -> str:
    return hashlib.sha1(f"{titre}\x1f{extrait}".encode("utf-8")).hexdigest()


def _est_dechet(texte: str) -> bool:
    plat = _sans_accents(texte.lower()).strip()
    if len(plat) < 24:
        return True
    return any(_sans_accents(mot) in plat for mot in _DECHETS)


def _valeur(corps: str, usages: int) -> float:
    """Importance approximative : contenu, chiffres, reutilisation."""
    note = 0.55 * min(1.0, len(jetons(corps)) / 40.0)
    note += 0.25 if re.search(r"\d", corps) else 0.0
    note += 0.20 * min(1.0, usages / 5.0)
    return note


# ------------------------------------------------------------------ embeddings
def _embeddings(textes: list[str], delai: float = 25) -> list[list[float]] | None:
    """Vecteurs locaux via le serveur d'embeddings ; None si le service ne repond pas."""
    corps = json.dumps({"model": EMB_MODELE, "input": [t[:EMB_MAX_CAR] for t in textes]}).encode(
        "utf-8"
    )
    requete = urllib.request.Request(
        EMB_URL, data=corps, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(requete, timeout=delai) as reponse:
            data = json.load(reponse)
        vecteurs = [item["embedding"] for item in data["data"]]
        if len(vecteurs) != len(textes) or not vecteurs:
            return None
        return vecteurs
    except Exception:
        return None


def serveur_embeddings() -> bool:
    return _embeddings(["test"]) is not None


# --------------------------------------------------------------------- SQLite
def _connexion() -> sqlite3.Connection | None:
    try:
        VAULT.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(BASE, timeout=3.0)
        _migration(conn)
        return conn
    except Exception:
        return None


def _migration(conn: sqlite3.Connection) -> None:
    """Cree le schema, ou le reconstruit si une ancienne version est detectee."""
    colonnes = {ligne[1] for ligne in conn.execute("PRAGMA table_info(docs)")}
    a_refaire = bool(colonnes) and {"pos", "cle", "sigma"} - colonnes
    colonnes_v = {ligne[1] for ligne in conn.execute("PRAGMA table_info(vecteurs)")}
    if "doc_id" in colonnes_v:
        a_refaire = True
    if a_refaire:
        for table in ("docs", "mots", "vecteurs", "fichiers"):
            conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, fichier TEXT, pos INTEGER, "
        "titre TEXT, extrait TEXT, cle TEXT, sigma INTEGER DEFAULT 1, usages INTEGER DEFAULT 0)"
    )
    conn.execute("CREATE TABLE IF NOT EXISTS mots(doc_id INTEGER, mot TEXT)")
    conn.execute("CREATE INDEX IF NOT EXISTS i_mots ON mots(mot)")
    conn.execute("CREATE INDEX IF NOT EXISTS i_doc ON mots(doc_id)")
    conn.execute("CREATE TABLE IF NOT EXISTS fichiers(nom TEXT PRIMARY KEY, mtime REAL)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS vecteurs(cle TEXT PRIMARY KEY, dim INTEGER, data BLOB)"
    )
    conn.commit()


def _oublier(conn: sqlite3.Connection, fichier: str) -> None:
    for (doc_id,) in conn.execute("SELECT id FROM docs WHERE fichier = ?", (fichier,)):
        conn.execute("DELETE FROM mots WHERE doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM docs WHERE fichier = ?", (fichier,))


def _inserer_doc(conn: sqlite3.Connection, fichier: str, pos: int, titre: str, corps: str) -> None:
    extrait = _extrait(corps or titre)
    cle = _empreinte(_titre(titre), extrait)
    # seules les entrees ecrites par Sigma pourront etre supprimees par la consolidation
    sigma = 1 if "#sigma" in corps else 0
    curseur = conn.execute(
        "INSERT INTO docs(fichier, pos, titre, extrait, cle, sigma, usages) "
        "VALUES (?, ?, ?, ?, ?, ?, 0)",
        (fichier, pos, _titre(titre), extrait, cle, sigma),
    )
    doc_id = curseur.lastrowid
    mots = sorted(set(jetons(_titre(titre) + " " + corps[:4000])))[:120]
    conn.executemany("INSERT INTO mots(doc_id, mot) VALUES (?, ?)", [(doc_id, mot) for mot in mots])


def _indexer_fichier(conn: sqlite3.Connection, chemin: Path) -> None:
    try:
        texte = chemin.read_text(encoding="utf-8")
    except Exception:
        return
    _oublier(conn, chemin.name)
    sections, morceau = [], []
    for ligne in texte.splitlines():
        if ligne.startswith("## "):
            if morceau:
                sections.append(morceau)
            morceau = [ligne]
        elif morceau:
            morceau.append(ligne)
    if morceau:
        sections.append(morceau)

    for pos, lignes in enumerate(sections):
        titre = lignes[0][3:].strip()
        if " · " in titre:
            titre = titre.split(" · ", 1)[1]
        corps = "\n".join(lignes[1:]).strip()
        if not jetons(titre + corps):
            continue
        _inserer_doc(conn, chemin.name, pos, titre, corps)
    conn.execute(
        "INSERT INTO fichiers(nom, mtime) VALUES (?, ?) "
        "ON CONFLICT(nom) DO UPDATE SET mtime = excluded.mtime",
        (chemin.name, chemin.stat().st_mtime),
    )


def enregistrer(question: str, reponse: str, source: str = "") -> Path | None:
    """Ajoute l'echange a la note du jour et l'indexe (vecteur calcule plus tard)."""
    propre = _nettoyer_reponse(reponse)
    if not propre:
        return None
    conn = _connexion()
    if conn is None:
        return None

    titre = (MARQUE_PRIVE if source == "prive" else "") + _titre(question)
    maintenant = datetime.now()
    jour, heure = maintenant.strftime("%Y-%m-%d"), maintenant.strftime("%H:%M")
    fichier = VAULT / f"{jour}.md"
    etiquettes = "#sigma" + (f" #{source}" if source else "")
    bloc = [
        "",
        f"## {heure} · {titre}",
        "",
        etiquettes,
        "",
        f"**Question :** {' '.join(question.split())}",
        "",
        "**Réponse :**",
        "",
        propre,
        "",
        "---",
        "",
    ]
    try:
        if not fichier.exists():
            fichier.write_text(f"# {jour}\n\n#sigma/jour\n", encoding="utf-8", newline="\n")
        pos = sum(
            1
            for ligne in fichier.read_text(encoding="utf-8").splitlines()
            if ligne.startswith("## ")
        )
        with fichier.open("a", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(bloc))
        _inserer_doc(conn, fichier.name, pos, titre, propre)
        conn.execute(
            "INSERT INTO fichiers(nom, mtime) VALUES (?, ?) "
            "ON CONFLICT(nom) DO UPDATE SET mtime = excluded.mtime",
            (fichier.name, fichier.stat().st_mtime),
        )
        conn.commit()
        return fichier
    except Exception:
        return None
    finally:
        conn.close()


def _maj(conn: sqlite3.Connection) -> None:
    """Indexe les notes nouvelles ou modifiees (y compris creees dans Obsidian)."""
    if not VAULT.exists():
        return
    connus = dict(conn.execute("SELECT nom, mtime FROM fichiers"))
    vus = set()
    for chemin in VAULT.glob("*.md"):
        if chemin.name.startswith("."):
            continue
        vus.add(chemin.name)
        try:
            mtime = chemin.stat().st_mtime
        except OSError:
            continue
        if connus.get(chemin.name) == mtime:
            continue
        _indexer_fichier(conn, chemin)
    for nom in connus:
        if nom not in vus:
            _oublier(conn, nom)
            conn.execute("DELETE FROM fichiers WHERE nom = ?", (nom,))
    conn.commit()


# -------------------------------------------------------------------- vecteurs
def _matrice(conn: sqlite3.Connection):
    """Matrice normalisee des vecteurs disponibles, alignee sur les ids de docs."""
    try:
        cle = tuple(conn.execute("SELECT COUNT(*), COALESCE(MAX(dim), 0) FROM vecteurs").fetchone())
    except Exception:
        return None, None
    with _VERROU:
        if _CACHE["cle"] == cle and _CACHE["mat"] is not None:
            return _CACHE["ids"], _CACHE["mat"]

    ids, lignes = [], []
    for doc_id, dim, data in conn.execute(
        "SELECT d.id, v.dim, v.data FROM docs d JOIN vecteurs v ON v.cle = d.cle"
    ):
        try:
            lignes.append(np.frombuffer(data, dtype=np.float32, count=dim))
            ids.append(int(doc_id))
        except Exception:
            continue
    if not lignes:
        with _VERROU:
            _CACHE.update({"cle": cle, "ids": None, "mat": None})
        return None, None
    matrice = np.vstack(lignes).astype(np.float32)
    normes = np.linalg.norm(matrice, axis=1, keepdims=True)
    matrice = matrice / np.maximum(normes, 1e-9)
    with _VERROU:
        _CACHE.update({"cle": cle, "ids": np.array(ids), "mat": matrice})
    return np.array(ids), matrice


def _vecteur_question(question: str):
    vecteurs = _embeddings([question], delai=2.5)
    if not vecteurs:
        return None
    vecteur = np.asarray(vecteurs[0], dtype=np.float32)
    norme = float(np.linalg.norm(vecteur))
    return vecteur / norme if norme > 1e-9 else None


# ------------------------------------------------------------------ recherche
def _scores_lexicaux(conn: sqlite3.Connection, mots: list[str]) -> dict[int, float]:
    if not mots:
        return {}
    total = conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    if not total:
        return {}
    marques = ",".join("?" * len(mots))
    frequences = dict(
        conn.execute(
            f"SELECT mot, COUNT(DISTINCT doc_id) FROM mots WHERE mot IN ({marques}) GROUP BY mot",
            mots,
        )
    )
    if not frequences:
        return {}
    scores: dict[int, float] = {}
    for doc_id, liste in conn.execute(
        f"SELECT doc_id, GROUP_CONCAT(mot) FROM mots WHERE mot IN ({marques}) GROUP BY doc_id",
        mots,
    ):
        vus = set(str(liste).split(","))
        scores[int(doc_id)] = sum(
            math.log(1.0 + total / max(frequences.get(mot, 1), 1))
            for mot in vus
            if mot in frequences
        )
    return scores


def _scores_semantiques(conn: sqlite3.Connection, question: str) -> dict[int, float] | None:
    ids, matrice = _matrice(conn)
    if matrice is None or ids is None:
        return None
    vecteur = _vecteur_question(question)
    if vecteur is None or vecteur.shape[0] != matrice.shape[1]:
        return None
    similarites = matrice @ vecteur
    return {int(doc_id): float(sim) for doc_id, sim in zip(ids, similarites)}


def precharger() -> bool:
    """Charge notes et matrice de vecteurs avant la premiere question.

    Sans cela, le premier echange payait le cout de l'index (environ 2 s).
    """
    conn = _connexion()
    if conn is None:
        return False
    try:
        _maj(conn)
        _matrice(conn)
        return True
    except Exception:
        return False
    finally:
        conn.close()


def chercher(question: str, k: int = MAX_CARTES) -> list[dict]:
    """Notes les plus proches, par mots-cles et par sens ; sans appeler le gros modele."""
    conn = _connexion()
    if conn is None:
        return []
    try:
        _maj(conn)
        if not conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]:
            return []
        lexicaux = _scores_lexicaux(conn, jetons(question))
        semantiques = _scores_semantiques(conn, question)
        meilleur_lex = max(lexicaux.values()) if lexicaux else 0.0

        candidats: list[tuple[float, int]] = []
        if semantiques is None:
            # pas d'embeddings : on reste sur les mots-cles
            for doc_id, score in lexicaux.items():
                if score >= 1.2:
                    candidats.append((score / max(meilleur_lex, 1e-9), doc_id))
        else:
            for doc_id in set(lexicaux) | {
                i for i, s in semantiques.items() if s >= SEUIL_SEMANTIQUE_SEUL
            }:
                score_sem = semantiques.get(doc_id, 0.0)
                score_lex = (lexicaux.get(doc_id, 0.0) / meilleur_lex) if meilleur_lex else 0.0
                score = 0.65 * score_sem + 0.35 * score_lex
                if score_sem >= SEUIL_SEMANTIQUE_SEUL or score >= SEUIL_COMBINE:
                    candidats.append((score, doc_id))
        if not candidats:
            return []

        candidats.sort(reverse=True)
        gardes = candidats[:k]
        resultats = []
        for score, doc_id in gardes:
            ligne = conn.execute(
                "SELECT titre, extrait, fichier FROM docs WHERE id = ?", (doc_id,)
            ).fetchone()
            if not ligne:
                continue
            resultats.append(
                {
                    "titre": ligne[0],
                    "extrait": ligne[1],
                    "fichier": ligne[2],
                    "score": round(score, 2),
                }
            )
        conn.executemany(
            "UPDATE docs SET usages = COALESCE(usages, 0) + 1 WHERE id = ?",
            [(doc_id,) for _score, doc_id in gardes],
        )
        conn.commit()
        return resultats
    except Exception:
        return []
    finally:
        conn.close()


def texte_contexte(extraits: list[dict]) -> str:
    """Bloc compact ajoute au prompt quand des notes sont pertinentes."""
    if not extraits:
        return ""
    lignes = [ENTETE_CONTEXTE + " (notes Obsidian de l'utilisateur) :"]
    for extrait in extraits:
        lignes.append(f"- [{extrait['titre']}] {extrait['extrait']}")
    return "\n".join(lignes)[:900]


def sans_notes(messages: list[dict]) -> list[dict]:
    """Copie des messages sans rien qui vienne de la memoire (envoi vers le cloud)."""
    return [
        {
            **m,
            "content": re.sub(
                r"(?s)\n\n\(On reprend la question precedente .*\)$", "", m["content"]
            ),
        }
        for m in messages
        if not m["content"].startswith(ENTETE_CONTEXTE)
    ]


# ---------------------------------------------------------------- consolidation
def _completer_vecteurs(conn: sqlite3.Connection, limite: int) -> int:
    """Calcule les vecteurs manquants (par lots) quand Sigma est au repos."""
    manquants = conn.execute(
        "SELECT titre, extrait, cle FROM docs "
        "WHERE cle NOT IN (SELECT cle FROM vecteurs) GROUP BY cle ORDER BY MAX(id) DESC LIMIT ?",
        (limite,),
    ).fetchall()
    calcules = 0
    for debut in range(0, len(manquants), EMB_LOT):
        lot = manquants[debut : debut + EMB_LOT]
        vecteurs = _embeddings([f"{titre}. {extrait}" for titre, extrait, _cle in lot])
        if not vecteurs:
            break
        for (_titre_, _extrait_, cle), vecteur in zip(lot, vecteurs):
            tableau = np.asarray(vecteur, dtype=np.float32)
            conn.execute(
                "INSERT OR REPLACE INTO vecteurs(cle, dim, data) VALUES (?, ?, ?)",
                (cle, int(tableau.shape[0]), tableau.tobytes()),
            )
            calcules += 1
        conn.commit()
    return calcules


def _corbeiller(entrees: list[tuple[str, str]], raison: str) -> None:
    if not entrees:
        return
    try:
        with CORBEILLE.open("a", encoding="utf-8", newline="\n") as f:
            f.write(f"\n## {datetime.now():%Y-%m-%d %H:%M} — {raison} ({len(entrees)})\n\n")
            for fichier, titre in entrees:
                f.write(f"- {fichier} · {titre}\n")
    except Exception:
        pass


def consolider(limite_vecteurs: int = 240, max_entrees: int = MAX_ENTREES_NOTE) -> dict:
    """Menage de la memoire : vecteurs, doublons, dechets, notes trop longues."""
    rapport = {"vecteurs": 0, "doublons": 0, "dechets": 0, "troncatures": 0, "echanges": 0}
    conn = _connexion()
    if conn is None:
        return rapport
    try:
        _maj(conn)
        rapport["vecteurs"] = _completer_vecteurs(conn, limite_vecteurs)

        docs = conn.execute(
            "SELECT id, fichier, pos, titre, extrait, COALESCE(usages, 0), "
            "COALESCE(sigma, 1) FROM docs"
        ).fetchall()
        valeurs = {
            doc_id: _valeur(extrait, usages) for doc_id, _f, _p, _t, extrait, usages, _g in docs
        }
        ecrits_par_sigma = {ligne[0]: bool(ligne[6]) for ligne in docs}

        # 1. doublons quasi identiques
        ids, matrice = _matrice(conn)
        doublons: set[int] = set()
        if matrice is not None and ids is not None and len(ids) > 1:
            for debut in range(0, len(ids), 256):
                bloc = matrice[debut : debut + 256]
                similarites = bloc @ matrice.T
                for local, ligne in enumerate(similarites):
                    i = debut + local
                    if int(ids[i]) in doublons:
                        continue
                    for j in np.nonzero(ligne >= SEUIL_DOUBLON)[0]:
                        j = int(j)
                        if j <= i or int(ids[j]) in doublons:
                            continue
                        id_i, id_j = int(ids[i]), int(ids[j])
                        if valeurs.get(id_i, 0) >= valeurs.get(id_j, 0):
                            doublons.add(id_j)
                        else:
                            doublons.add(id_i)
                            break
        rapport["doublons"] = len(doublons)

        # 2. dechets + 3. fichiers trop longs
        supprimes: list[tuple[str, int, str]] = []
        for doc_id, fichier, pos, titre, extrait, _usages, _g in docs:
            if not ecrits_par_sigma.get(doc_id):
                continue
            if doc_id in doublons:
                supprimes.append((fichier, pos, titre))
            elif _est_dechet(extrait):
                supprimes.append((fichier, pos, titre))
                rapport["dechets"] += 1

        deja_vus = {(fichier, pos) for fichier, pos, _titre_ in supprimes}
        par_fichier: dict[str, list[tuple[int, float, int, str]]] = {}
        for doc_id, fichier, pos, titre, _extrait, _usages, _g in docs:
            if (fichier, pos) in deja_vus or not ecrits_par_sigma.get(doc_id):
                continue
            par_fichier.setdefault(fichier, []).append(
                (doc_id, valeurs.get(doc_id, 0.0), pos, titre)
            )
        for fichier, entrees in par_fichier.items():
            if len(entrees) <= max_entrees:
                continue
            entrees.sort(key=lambda item: -item[1])
            for _doc_id, _v, pos, titre in entrees[max_entrees:]:
                supprimes.append((fichier, pos, titre))
                rapport["troncatures"] += 1

        if supprimes:
            a_retirer: dict[str, dict[int, str]] = {}
            corbeille: list[tuple[str, str]] = []
            for fichier, pos, titre in supprimes:
                a_retirer.setdefault(fichier, {})[pos] = titre
                corbeille.append((fichier, titre))
            for fichier, positions in a_retirer.items():
                chemin = VAULT / fichier
                try:
                    lignes = chemin.read_text(encoding="utf-8").splitlines()
                except Exception:
                    continue
                sections, morceau = [], []
                for ligne in lignes:
                    if ligne.startswith("## "):
                        if morceau:
                            sections.append(morceau)
                        morceau = [ligne]
                    elif morceau:
                        morceau.append(ligne)
                if morceau:
                    sections.append(morceau)
                gardees = []
                for index, section in enumerate(sections):
                    titre_section = section[0][3:].strip()
                    if " · " in titre_section:
                        titre_section = titre_section.split(" · ", 1)[1]
                    # on ne supprime que si la section est bien celle indexee
                    if index in positions and titre_section == positions[index]:
                        continue
                    gardees.append(section)
                if len(gardees) == len(sections):
                    continue
                texte = "\n\n".join("\n".join(s).strip() for s in gardees).strip()
                try:
                    chemin.write_text(texte + "\n", encoding="utf-8", newline="\n")
                    _indexer_fichier(conn, chemin)
                except Exception:
                    continue
            _corbeiller(corbeille, "consolidation")
            conn.commit()

        conn.execute(
            "DELETE FROM vecteurs WHERE cle NOT IN (SELECT cle FROM docs WHERE cle IS NOT NULL)"
        )
        conn.commit()
        rapport["echanges"] = conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        with _VERROU:
            _CACHE.update({"cle": None, "ids": None, "mat": None})
        return rapport
    except Exception:
        return rapport
    finally:
        conn.close()


def resume() -> str:
    """Etat de la base, pour le menu ou un diagnostic."""
    conn = _connexion()
    if conn is None:
        return "Mémoire indisponible"
    try:
        _maj(conn)
        docs = conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        notes = conn.execute("SELECT COUNT(*) FROM fichiers").fetchone()[0]
        vecteurs = conn.execute("SELECT COUNT(*) FROM vecteurs").fetchone()[0]
        taille = sum(p.stat().st_size for p in VAULT.glob("*.md") if not p.name.startswith("."))
        return (
            f"{docs} échanges · {notes} notes · {vecteurs} vecteurs · "
            f"{taille / 1024:.0f} Ko — {VAULT}"
        )
    except Exception as exc:
        return f"Mémoire indisponible : {exc}"
    finally:
        conn.close()


# ------------------------------------------------- reprise des questions courtes
_MOTIFS_SUITE = (
    "derive",
    "primitiv",
    "integral",
    "limit",
    "tangent",
    "factoris",
    "developp",
    "resou",
    "resoud",
    "calcul",
    "determinan",
    "trace",
    "etudi",
    "conv",
    "pourcent",
    "tva",
    "air",
    "perimetr",
    "volum",
    "moyenn",
    "mediane",
    "variance",
    "pgcd",
    "ppcm",
)

_AMORCES = (
    "et",
    "et pour",
    "et si",
    "et avec",
    "et quand",
    "et combien",
    "idem",
    "pareil",
    "meme",
    "même",
    "et celui",
    "et celle",
)


def derniere_note() -> tuple[str, str] | None:
    """Titre et extrait de l'echange le plus recent (pour reprendre le fil)."""
    conn = _connexion()
    if conn is None:
        return None
    try:
        _maj(conn)
        ligne = conn.execute("SELECT titre, extrait FROM docs ORDER BY id DESC LIMIT 1").fetchone()
        return (ligne[0], ligne[1]) if ligne else None
    except Exception:
        return None
    finally:
        conn.close()


def reformuler(question: str, seuil_mots: int = 7) -> tuple[str, str]:
    """Relie une question courte au dernier echange.

    Retourne (question a utiliser, sujet de reprise ou "").
    - pour les demandes type « dérivée de x^3 » puis « et pour x^5 ? »,
      la question est reconstruite (« dérivée de x^5 ») pour que le solveur morde ;
    - sinon la question est enrichie d'un rappel de contexte pour le modele.
    """
    propre = " ".join((question or "").split())
    if not propre:
        return propre, ""
    if len(propre.split()) > seuil_mots:
        return propre, ""

    amorce = next(
        (
            mot
            for mot in sorted(_AMORCES, key=len, reverse=True)
            if _sans_accents(propre.lower()).startswith(mot)
        ),
        "",
    )
    if not amorce:
        return propre, ""

    derniere = derniere_note()
    if not derniere:
        return propre, ""
    titre, extrait = derniere

    fragment = re.sub(
        r"(?i)^(et pour|et avec|et quand|et combien|et si|et|idem|pareil|même|meme)\b",
        "",
        propre,
    ).strip(" ?.!:")
    if not fragment:
        return propre, ""

    fragment_simple = _sans_accents(fragment.lower())
    pronom = fragment_simple.startswith(
        ("sa ", "son ", "ses ", "le ", "la ", "les ", "ce ", "cette ", "ces ")
    )
    motif = titre.split(" de ")[0].strip() if " de " in titre else titre.split()[0].strip()
    if not pronom and any(
        _sans_accents(motif.lower()).startswith(prefixe) for prefixe in _MOTIFS_SUITE
    ):
        lien = (
            " "
            if _sans_accents(motif.lower()).startswith(
                ("factoris", "developp", "resou", "resoud", "calcul", "trace", "etudi")
            )
            else " de "
        )
        return f"{motif}{lien}{fragment}", titre

    contexte = (
        f"{propre}\n\n(On reprend la question precedente « {titre} » "
        f"dont la reponse etait : {extrait[:200]})"
    )
    return contexte, titre
