"""Recherche hybride de la memoire locale : BM25 + embeddings denses + fusion RRF.

Le lexique BM25 utilise la table `mots` (racines et frequences). Les vecteurs
denses viennent du serveur d'embeddings local quand ils existent ; sinon un
embedding dense local deterministe (hachage de racines et de n-grammes de
caracteres) sert de repli, sans reseau. La matrice SQLite est chargee paresseusement
et son cache RAM est borne par `config.MEMOIRE_RAM_MAX_MB` (ou SIGMA_MEMOIRE_RAM_MB).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import urllib.request
from typing import Any

import numpy as np

import config
from memoire_texte import _MOTS_VIDES, _racine, _sans_accents, jetons

EMB_URL = "http://127.0.0.1:1234/v1/embeddings"
EMB_MODELE = "text-embedding-nomic-embed-text-v1.5"
EMB_LOT = 8
EMB_MAX_CAR = 1500
DIM_LOCAL = 512

_CACHE: dict[str, Any] = {"cle": None, "ids": None, "mat": None, "octets": 0}
_VERROU = threading.Lock()


def reinitialiser_cache() -> None:
    """Vide le cache de la matrice dense (changement de dossier ou consolidation)."""
    with _VERROU:
        _CACHE.update({"cle": None, "ids": None, "mat": None, "octets": 0})


def budget_octets() -> int:
    """Budget RAM du cache dense, en octets (0 = pas de matrice en cache)."""
    brut = os.environ.get("SIGMA_MEMOIRE_RAM_MB")
    valeur = config.MEMOIRE_RAM_MAX_MB if brut is None else brut
    try:
        mo = float(valeur)
    except (TypeError, ValueError):
        mo = float(config.MEMOIRE_RAM_MAX_MB)
    return max(0, int(mo * 1024 * 1024))


def taille_cache_octets() -> int:
    return int(_CACHE.get("octets") or 0)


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


def embedding_dense_local(texte: str, dimension: int = DIM_LOCAL) -> np.ndarray:
    """Embedding dense local deterministe, normalise L2, sans reseau ni modele."""
    vecteur = np.zeros(dimension, dtype=np.float32)
    propre = _sans_accents((texte or "").lower())
    for racine in jetons(texte):
        _ajouter(vecteur, "r:" + racine, 1.0, dimension)
        for taille in (4, 5, 6):
            if len(racine) > taille:
                _ajouter(vecteur, f"rp{taille}:" + racine[:taille], 0.6, dimension)
    for mot in re.findall(r"[a-z]{3,}[a-z0-9]*|[0-9]{2,}", propre):
        if mot in _MOTS_VIDES:
            continue
        racine = _racine(mot)
        _ajouter(vecteur, "m:" + racine, 0.4, dimension)
        for taille in (4, 5, 6):
            if len(mot) > taille:
                _ajouter(vecteur, f"mp{taille}:" + mot[:taille], 0.6, dimension)
        rembourre = f"^{mot}$"
        for taille in (3, 4):
            for i in range(len(rembourre) - taille + 1):
                _ajouter(vecteur, f"c{taille}:" + rembourre[i : i + taille], 0.25, dimension)
    norme = float(np.linalg.norm(vecteur))
    return vecteur / norme if norme > 1e-9 else vecteur


def _ajouter(vecteur: np.ndarray, trait: str, poids: float, dimension: int) -> None:
    empreinte = hashlib.blake2b(trait.encode("utf-8"), digest_size=8).digest()
    entier = int.from_bytes(empreinte, "big")
    index = entier % dimension
    signe = 1.0 if (entier >> 32) & 1 else -1.0
    vecteur[index] += np.float32(signe * poids)


def _vecteur_question(question: str) -> np.ndarray | None:
    vecteurs = _embeddings([question], delai=2.5)
    if not vecteurs:
        return None
    vecteur = np.asarray(vecteurs[0], dtype=np.float32)
    norme = float(np.linalg.norm(vecteur))
    return vecteur / norme if norme > 1e-9 else None


def _matrice(conn: sqlite3.Connection) -> tuple[Any, Any]:
    """Matrice normalisee des vecteurs disponibles, chargee seulement au besoin.

    Si la taille depasse le budget RAM, la matrice n'est pas gardee en memoire ;
    `_scores_semantiques` lit alors les vecteurs par petits lots.
    """
    try:
        cle = tuple(
            conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(dim), 0), COALESCE(SUM(LENGTH(data)), 0) "
                "FROM vecteurs"
            ).fetchone()
        )
    except Exception:
        return None, None
    with _VERROU:
        if _CACHE["cle"] == cle and _CACHE["mat"] is not None:
            return _CACHE["ids"], _CACHE["mat"]

    ids: list[int] = []
    lignes: list[np.ndarray] = []
    octets = 0
    limite = budget_octets()
    try:
        lignes_db = conn.execute(
            "SELECT d.id, v.dim, v.data FROM docs d JOIN vecteurs v ON v.cle = d.cle"
        ).fetchall()
    except Exception:
        lignes_db = []
    for doc_id, dim, data in lignes_db:
        try:
            octets += len(data)
            if octets > limite:
                reinitialiser_cache()
                _CACHE["cle"] = cle
                return None, None
            lignes.append(np.frombuffer(data, dtype=np.float32, count=dim))
            ids.append(int(doc_id))
        except Exception:
            continue
    if not lignes:
        with _VERROU:
            _CACHE.update({"cle": cle, "ids": None, "mat": None, "octets": 0})
        return None, None
    matrice = np.vstack(lignes).astype(np.float32)
    normes = np.linalg.norm(matrice, axis=1, keepdims=True)
    matrice = matrice / np.maximum(normes, 1e-9)
    with _VERROU:
        _CACHE.update(
            {"cle": cle, "ids": np.array(ids), "mat": matrice, "octets": int(matrice.nbytes)}
        )
    return np.array(ids), matrice


def _scores_bm25(conn: sqlite3.Connection, mots: list[str]) -> dict[int, float]:
    """Scores BM25 des documents qui contiennent au moins un mot de la question."""
    termes = list(dict.fromkeys(mot for mot in mots if mot))
    if not termes:
        return {}
    total = conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    if not total:
        return {}
    k1 = float(getattr(config, "MEMOIRE_BM25_K1", 1.5))
    b = float(getattr(config, "MEMOIRE_BM25_B", 0.75))
    marques = ",".join("?" * len(termes))
    frequences = dict(
        conn.execute(
            f"SELECT mot, COUNT(DISTINCT doc_id) FROM mots WHERE mot IN ({marques}) GROUP BY mot",
            termes,
        )
    )
    if not frequences:
        return {}
    lignes = conn.execute(
        f"SELECT m.doc_id, m.mot, COALESCE(m.tf, 1), COALESCE(d.longueur, 0) "
        f"FROM mots m JOIN docs d ON d.id = m.doc_id WHERE m.mot IN ({marques})",
        termes,
    ).fetchall()
    longueur_moy = float(
        conn.execute(
            "SELECT COALESCE(AVG(CASE WHEN longueur > 0 THEN longueur ELSE 1 END), 1) FROM docs"
        ).fetchone()[0]
        or 1.0
    )
    scores: dict[int, float] = {}
    for doc_id, mot, tf, longueur in lignes:
        df = int(frequences.get(mot, 1))
        idf = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
        frequence = float(tf or 1)
        dl = float(longueur or 1)
        denominateur = frequence + k1 * (1.0 - b + b * dl / max(longueur_moy, 1e-9))
        scores[int(doc_id)] = scores.get(int(doc_id), 0.0) + idf * (
            frequence * (k1 + 1.0) / max(denominateur, 1e-9)
        )
    return scores


def _scores_semantiques(conn: sqlite3.Connection, question: str) -> dict[int, float] | None:
    """Similarites denses : vecteurs stockes si disponibles, sinon repli local."""
    try:
        nb_vecteurs = int(conn.execute("SELECT COUNT(*) FROM vecteurs").fetchone()[0])
    except Exception:
        nb_vecteurs = 0
    if nb_vecteurs:
        ids, matrice = _matrice(conn)
        vecteur = _vecteur_question(question)
        if ids is not None and matrice is not None:
            if vecteur is None or vecteur.shape[0] != matrice.shape[1]:
                return _scores_denses_locales(conn, question)
            similarites = matrice @ vecteur
            return {int(doc_id): float(sim) for doc_id, sim in zip(ids, similarites)}
        if vecteur is not None:
            scores: dict[int, float] = {}
            curseur = conn.execute(
                "SELECT d.id, v.dim, v.data FROM docs d JOIN vecteurs v ON v.cle = d.cle"
            )
            while True:
                lot = curseur.fetchmany(128)
                if not lot:
                    break
                for doc_id, dim, data in lot:
                    try:
                        tableau = np.frombuffer(data, dtype=np.float32, count=dim)
                        if tableau.shape[0] != vecteur.shape[0]:
                            continue
                        norme = float(np.linalg.norm(tableau))
                        if norme > 1e-9:
                            scores[int(doc_id)] = float(np.dot(tableau, vecteur) / norme)
                    except Exception:
                        continue
            if scores:
                return scores
    return _scores_denses_locales(conn, question)


def _scores_denses_locales(conn: sqlite3.Connection, question: str) -> dict[int, float]:
    """Repli dense local : embeddings deterministes calcules sans reseau."""
    lignes = conn.execute("SELECT id, titre, extrait FROM docs").fetchall()
    if not lignes:
        return {}
    vecteur_question = embedding_dense_local(question)
    scores: dict[int, float] = {}
    for doc_id, titre, extrait in lignes:
        vecteur_doc = embedding_dense_local(f"{titre}. {extrait}")
        scores[int(doc_id)] = float(np.dot(vecteur_question, vecteur_doc))
    return scores


def _scores_lexicaux(conn: sqlite3.Connection, mots: list[str]) -> dict[int, float]:
    """Alias historique : le lexique est maintenant BM25."""
    return _scores_bm25(conn, mots)


def fusion_rrf(
    lexicaux: dict[int, float],
    denses: dict[int, float],
    k: int | None = None,
) -> dict[int, float]:
    """Fusion Reciprocal Rank Fusion des classements lexical et dense."""
    k_rrf = int(config.MEMOIRE_RRF_K if k is None else k)
    seuil = float(config.MEMOIRE_SEUIL_DENSE)
    classement_lex = [
        doc_id
        for doc_id, score in sorted(lexicaux.items(), key=lambda item: (-item[1], item[0]))
        if score > 0
    ]
    classement_dense = [
        doc_id
        for doc_id, score in sorted(denses.items(), key=lambda item: (-item[1], item[0]))
        if score >= seuil
    ][:50]
    cumul: dict[int, float] = {}
    for rang, doc_id in enumerate(classement_lex, 1):
        cumul[int(doc_id)] = cumul.get(int(doc_id), 0.0) + 1.0 / (k_rrf + rang)
    for rang, doc_id in enumerate(classement_dense, 1):
        cumul[int(doc_id)] = cumul.get(int(doc_id), 0.0) + 1.0 / (k_rrf + rang)
    return cumul


def chercher(conn: sqlite3.Connection, question: str, k: int = 3) -> list[dict[str, Any]]:
    """Recherche hybride BM25 + dense avec fusion RRF (connexion deja ouverte)."""
    try:
        if not conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]:
            return []
        lexicaux = _scores_bm25(conn, jetons(question))
        if not bool(getattr(config, "MEMOIRE_HYBRIDE", True)):
            candidats = sorted(lexicaux.items(), key=lambda item: (-item[1], item[0]))[:k]
            scores = {doc_id: score for doc_id, score in candidats}
        else:
            denses = _scores_semantiques(conn, question) or {}
            scores = fusion_rrf(lexicaux, denses)
        if not scores:
            return []
        gardes = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:k]
        resultats = []
        for doc_id, score in gardes:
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
                    "score": round(float(score), 4),
                }
            )
        conn.executemany(
            "UPDATE docs SET usages = COALESCE(usages, 0) + 1 WHERE id = ?",
            [(doc_id,) for doc_id, _score in gardes],
        )
        conn.commit()
        return resultats
    except Exception:
        return []
