"""Memoire persistante de Sigma : coffre Obsidian + index SQLite + recherche semantique.

- chaque echange est ajoute a la note du jour (Markdown lisible dans Obsidian) ;
- l'index garde les mots-cles (avec racines) et les vecteurs (embeddings locaux, serveur compatible OpenAI) ;
- la recherche hybride combine BM25 et embeddings denses locaux par fusion RRF ;
- la matrice dense est chargee paresseusement avec un budget RAM configurable ;
- `consolider()` fait le menage au repos : vecteurs manquants, doublons,
  reponses inutiles, notes trop longues. Tout part dans `.corbeille.md`.
"""

from __future__ import annotations
import journal

import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np

import config
from chemins import DOSSIER_APP

# SIGMA_MEMOIRE place le coffre hors du dossier du code (notes a l'abri d'un partage du depot)
VAULT = (
    Path(os.environ["SIGMA_MEMOIRE"]).expanduser()
    if os.environ.get("SIGMA_MEMOIRE")
    else DOSSIER_APP / "Memoire"
)
BASE = VAULT / ".memoire.db"
CORBEILLE = VAULT / ".corbeille.md"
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

from memoire_recherche import (  # noqa: E402,F401
    EMB_LOT,
    EMB_MAX_CAR,
    EMB_MODELE,
    EMB_URL,
    _CACHE,
    _VERROU,
    _embeddings,
    _matrice,
    _scores_bm25,
    _scores_lexicaux,
    _scores_semantiques,
    _vecteur_question,
    budget_octets,
    chercher as _chercher_hybride,
    embedding_dense_local,
    fusion_rrf,
    reinitialiser_cache,
    serveur_embeddings,
    taille_cache_octets,
)
from memoire_texte import (  # noqa: E402,F401
    _sans_accents,
    _racine,
    jetons,
    _titre,
    _empreinte,
    _est_dechet,
    _valeur,
)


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
    reinitialiser_cache()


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
        "titre TEXT, extrait TEXT, cle TEXT, sigma INTEGER DEFAULT 1, usages INTEGER DEFAULT 0, "
        "longueur INTEGER DEFAULT 0)"
    )
    conn.execute("CREATE TABLE IF NOT EXISTS mots(doc_id INTEGER, mot TEXT, tf INTEGER DEFAULT 1)")
    colonnes_m = {ligne[1] for ligne in conn.execute("PRAGMA table_info(mots)")}
    if "tf" not in colonnes_m:
        conn.execute("ALTER TABLE mots ADD COLUMN tf INTEGER DEFAULT 1")
    colonnes_d = {ligne[1] for ligne in conn.execute("PRAGMA table_info(docs)")}
    if "longueur" not in colonnes_d:
        conn.execute("ALTER TABLE docs ADD COLUMN longueur INTEGER DEFAULT 0")
    conn.execute(
        "UPDATE docs SET longueur = (SELECT COALESCE(SUM(tf), 0) FROM mots WHERE mots.doc_id = docs.id) "
        "WHERE longueur IS NULL OR longueur = 0"
    )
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
    liste = jetons(_titre(titre) + " " + corps[:4000])
    compte: dict[str, int] = {}
    for mot in liste:
        compte[mot] = compte.get(mot, 0) + 1
    curseur = conn.execute(
        "INSERT INTO docs(fichier, pos, titre, extrait, cle, sigma, usages, longueur) "
        "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
        (fichier, pos, _titre(titre), extrait, cle, sigma, len(liste)),
    )
    doc_id = curseur.lastrowid
    mots = sorted(compte.items())[:120]
    conn.executemany(
        "INSERT INTO mots(doc_id, mot, tf) VALUES (?, ?, ?)",
        [(doc_id, mot, tf) for mot, tf in mots],
    )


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


def precharger() -> bool:
    """Indexe les notes ; la matrice dense n'est chargee qu'au premier besoin (P2-3)."""
    conn = _connexion()
    if conn is None:
        return False
    try:
        _maj(conn)
        if not bool(getattr(config, "MEMOIRE_LAZY_LOADING", True)):
            _matrice(conn)
        return True
    except Exception:
        return False
    finally:
        conn.close()


def chercher(question: str, k: int = MAX_CARTES) -> list[dict]:
    """Recherche hybride BM25 + dense avec fusion RRF ; sans appeler le gros modele."""
    conn = _connexion()
    if conn is None:
        return []
    try:
        _maj(conn)
        return _chercher_hybride(conn, question, k)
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
    except Exception as exc:
        journal.exception("memoire_obsidian_corbeille", exc)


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
        reinitialiser_cache()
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
