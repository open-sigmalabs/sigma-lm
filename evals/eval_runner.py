"""Harnais d'evaluation Sigma : routage, maths (EM) et filtres PII (F1)."""

from __future__ import annotations
import argparse
import json
import math
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MESURES = (
    "routing_accuracy",
    "maths_em",
    "pii_f1",
    "filtre_pii_f1",
    "cascade_decision_accuracy",
    "cascade_cloud_reduction",
    "memoire_recall_at_5",
)
SEUIL_REGRESSION_DEFAUT = 2.0  # points de pourcentage


def charger_tsv(chemin: Path) -> list[list[str]]:
    lignes = []
    for ligne in Path(chemin).read_text(encoding="utf-8").splitlines():
        if not ligne.strip() or ligne.startswith("#"):
            continue
        lignes.append(ligne.split("\t", 1))
    return lignes


def evaluer_routage(chemin: Path | None = None) -> dict:
    import apps_controle
    import maths_numworks
    import routage

    chemin = Path(chemin) if chemin else ROOT / "tests_corpus.tsv"
    cas = [(attendu, phrase) for attendu, phrase in charger_tsv(chemin)]
    exacts = 0
    ecarts = []
    par_outil: dict[str, list[int]] = {}

    def calculer(q):
        return "ok", maths_numworks.repondre(q)

    with (
        patch.object(apps_controle, "resoudre_ouverture", return_value=(None, "")),
        patch.object(apps_controle.psutil, "process_iter", return_value=[]),
    ):
        for attendu, phrase in cas:
            obtenu = routage.aiguiller(
                phrase, calculer, lambda d, v: (1.1, "2026-12-11"), simuler=True
            ).outil
            if obtenu == attendu:
                exacts += 1
            else:
                ecarts.append({"attendu": attendu, "obtenu": obtenu, "phrase": phrase})
            compteur = par_outil.setdefault(attendu, [0, 0])
            compteur[1] += 1
            if obtenu == attendu:
                compteur[0] += 1
    total = len(cas)
    return {
        "total": total,
        "exacts": exacts,
        "routing_accuracy": exacts / total if total else 0.0,
        "par_outil": {nom: {"exacts": v[0], "total": v[1]} for nom, v in sorted(par_outil.items())},
        "ecarts": ecarts[:20],
    }


def normaliser_reponse_maths(texte: str) -> str:
    return " ".join(str(texte or "").replace("$", " ").split())


def extraire_reponse_maths(markdown: str | None) -> str:
    texte = (markdown or "").split("```sigma-graph")[0]
    segments = re.findall(r"\*\*(.+?)\*\*", texte, re.S)
    if not segments:
        return ""
    return normaliser_reponse_maths(segments[-1])


def _reponses_maths_calcul(questions: list[str], delai: float = 300.0) -> list[str | None]:
    script = ROOT / "calcul.py"
    entree = "\n".join(json.dumps(q, ensure_ascii=False) for q in questions) + "\n"
    resultat = subprocess.run(
        [sys.executable, str(script)],
        input=entree,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=delai,
        cwd=str(ROOT),
    )
    if resultat.returncode != 0:
        raise RuntimeError(f"calcul.py a echoue (code {resultat.returncode})")
    reponses = []
    for ligne in resultat.stdout.splitlines():
        if not ligne.strip():
            continue
        try:
            reponses.append(json.loads(ligne))
        except ValueError:
            reponses.append(None)
    if len(reponses) != len(questions):
        raise RuntimeError(
            f"calcul.py a rendu {len(reponses)} reponses pour {len(questions)} questions"
        )
    return reponses


def evaluer_maths(
    chemin: Path | None = None, *, moteur: str = "calcul", limite: int | None = None
) -> dict:
    chemin = Path(chemin) if chemin else ROOT / "evals" / "maths_eval.tsv"
    cas = charger_tsv(chemin)
    if limite is not None:
        cas = cas[:limite]
    questions = [q for q, _ in cas]
    mode = moteur
    try:
        if moteur == "calcul":
            reponses = _reponses_maths_calcul(questions)
        else:
            import maths_numworks

            reponses = [maths_numworks.repondre(q) for q in questions]
    except Exception as exc:
        import maths_numworks

        mode = "direct (secours)"
        reponses = [maths_numworks.repondre(q) for q in questions]
        print(
            f"Avertissement maths : {type(exc).__name__} ({exc}), moteur direct.", file=sys.stderr
        )
    exacts = 0
    for (question, attendu), reponse in zip(cas, reponses):
        obtenu = extraire_reponse_maths(reponse)
        if obtenu == normaliser_reponse_maths(attendu):
            exacts += 1
    total = len(cas)
    return {
        "total": total,
        "exacts": exacts,
        "maths_em": exacts / total if total else 0.0,
        "moteur": mode,
    }


def f1_score(paires: list[tuple[bool, bool]]) -> dict:
    vrais_positifs = sum(1 for attendu, predit in paires if attendu and predit)
    faux_positifs = sum(1 for attendu, predit in paires if not attendu and predit)
    faux_negatifs = sum(1 for attendu, predit in paires if attendu and not predit)
    vrais_negatifs = sum(1 for attendu, predit in paires if not attendu and not predit)
    precision = (
        vrais_positifs / (vrais_positifs + faux_positifs) if vrais_positifs + faux_positifs else 0.0
    )
    rappel = (
        vrais_positifs / (vrais_positifs + faux_negatifs) if vrais_positifs + faux_negatifs else 0.0
    )
    f1 = 2 * precision * rappel / (precision + rappel) if precision + rappel else 0.0
    if not math.isfinite(f1):
        f1 = 0.0
    return {
        "f1": f1,
        "precision": precision,
        "rappel": rappel,
        "vrais_positifs": vrais_positifs,
        "faux_positifs": faux_positifs,
        "faux_negatifs": faux_negatifs,
        "vrais_negatifs": vrais_negatifs,
    }


def evaluer_pii(chemin: Path | None = None) -> dict:
    import filtre_pii
    import filtre_sensible

    chemin = Path(chemin) if chemin else ROOT / "evals" / "pii_eval.tsv"
    cas = [(texte, label.strip() == "1") for texte, label in charger_tsv(chemin)]
    paires_sensible = [(label, filtre_sensible.detecter(texte)[0]) for texte, label in cas]
    mesure_sensible = f1_score(paires_sensible)
    resultat = {
        "total": len(cas),
        "pii_f1": mesure_sensible["f1"],
        "pii_precision": mesure_sensible["precision"],
        "pii_rappel": mesure_sensible["rappel"],
        "pii_detail": mesure_sensible,
        "filtre_pii_disponible": bool(filtre_pii.disponible()),
        "filtre_pii_f1": None,
        "filtre_pii_detail": None,
    }
    if resultat["filtre_pii_disponible"]:
        paires_pii = [(label, bool(filtre_pii.detecter(texte))) for texte, label in cas]
        mesure_pii = f1_score(paires_pii)
        resultat["filtre_pii_f1"] = mesure_pii["f1"]
        resultat["filtre_pii_detail"] = mesure_pii
    return resultat


def evaluer_cascade(chemin: Path | None = None) -> dict:
    """Cascade N0->N1->N2 : justesse locale/cloud et baisse des appels cloud."""
    import apps_controle
    import en_ligne
    import routage

    class QuotaDispo:
        disponible = True
        raison_blocage = ""

    chemin = Path(chemin) if chemin else ROOT / "evals" / "cascade_eval.tsv"
    cas = [(attendu.strip(), phrase) for attendu, phrase in charger_tsv(chemin)]

    def calculer(q):
        return "ok", None

    def taux(de, vers):
        return 1.1, "2026-12-11"

    exacts = 0
    cloud_avant = 0
    cloud_apres = 0
    ecarts = []
    with (
        patch.object(apps_controle, "resoudre_ouverture", return_value=(None, "")),
        patch.object(apps_controle.psutil, "process_iter", return_value=[]),
    ):
        for attendu, phrase in cas:
            n0 = routage.aiguiller(phrase, calculer, taux, simuler=True)
            if n0.outil != "modele":
                avant = "local"
            else:
                action, _ = en_ligne.decider(
                    phrase, mode="auto", cle=True, quota=QuotaDispo(), pseudo=True
                )
                avant = "cloud" if action == "en_ligne" else "local"
            resultat = routage.cascade(
                phrase, calculer, taux, n0=n0, quota=QuotaDispo(), pseudo=True
            )
            apres = "cloud" if resultat.decision == "cloud" else "local"
            cloud_avant += int(avant == "cloud")
            cloud_apres += int(apres == "cloud")
            if apres == attendu:
                exacts += 1
            else:
                ecarts.append(
                    {"attendu": attendu, "obtenu": apres, "etage": resultat.etage, "phrase": phrase}
                )
    total = len(cas)
    reduction = (cloud_avant - cloud_apres) / cloud_avant if cloud_avant else 0.0
    return {
        "total": total,
        "exacts": exacts,
        "cascade_decision_accuracy": exacts / total if total else 0.0,
        "cloud_avant": cloud_avant,
        "cloud_apres": cloud_apres,
        "cloud_avant_pct": cloud_avant / total if total else 0.0,
        "cloud_apres_pct": cloud_apres / total if total else 0.0,
        "cascade_cloud_reduction": reduction,
        "ecarts": ecarts[:20],
    }


def _mots_simples(texte: str) -> set[str]:
    """Recherche textuelle simple : mots exacts, sans racine ni sens."""
    import unicodedata

    plat = unicodedata.normalize("NFD", (texte or "").lower())
    plat = "".join(c for c in plat if unicodedata.category(c) != "Mn")
    return set(re.findall(r"[a-z0-9]{3,}", plat))


def recherche_textuelle_simple(documents: list[dict], question: str, k: int = 5) -> list[str]:
    """Classement simple par nombre de mots exacts communs."""
    mots = _mots_simples(question)
    classement = []
    for index, doc in enumerate(documents):
        communs = mots & _mots_simples(str(doc.get("titre", "")) + " " + str(doc.get("texte", "")))
        if communs:
            classement.append((-len(communs), index, str(doc.get("titre", ""))))
    classement.sort()
    return [titre for _score, _index, titre in classement[:k]]


def evaluer_memoire(chemin: Path | None = None) -> dict:
    """Recall@5 de la memoire hybride (BM25 + dense + RRF) contre texte simple."""
    import tempfile

    import memoire_obsidian
    import memoire_recherche

    chemin = Path(chemin) if chemin else ROOT / "evals" / "memoire_rag_eval.json"
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    documents = donnees.get("documents", [])
    requetes = donnees.get("requetes", [])
    rappel_hybride = []
    rappel_simple = []
    details = []
    ancien_vault = memoire_obsidian.VAULT
    with tempfile.TemporaryDirectory() as tmp:
        try:
            memoire_obsidian.regler_dossier(tmp)
            vault = Path(tmp)
            for index, doc in enumerate(documents):
                nom = f"doc{index:02d}.md"
                texte = f"# Notes\n\n## {doc['titre']}\n\n{doc['texte']}\n"
                (vault / nom).write_text(texte, encoding="utf-8", newline="\n")
            with patch("memoire_recherche._embeddings", return_value=None):
                memoire_obsidian.precharger()
                for requete in requetes:
                    question = str(requete.get("question", ""))
                    pertinents = set(str(t) for t in requete.get("pertinents", []))
                    hybrides = [str(r["titre"]) for r in memoire_obsidian.chercher(question, k=5)]
                    simples = recherche_textuelle_simple(documents, question, k=5)
                    rh = len(pertinents & set(hybrides)) / len(pertinents) if pertinents else 0.0
                    rs = len(pertinents & set(simples)) / len(pertinents) if pertinents else 0.0
                    rappel_hybride.append(rh)
                    rappel_simple.append(rs)
                    details.append(
                        {
                            "question": question,
                            "rappel_hybride": round(rh, 4),
                            "rappel_simple": round(rs, 4),
                            "hybride": hybrides,
                            "simple": simples,
                        }
                    )
        finally:
            memoire_obsidian.regler_dossier(ancien_vault)
            memoire_recherche.reinitialiser_cache()
    total = len(requetes)
    moyenne_hybride = sum(rappel_hybride) / total if total else 0.0
    moyenne_simple = sum(rappel_simple) / total if total else 0.0
    return {
        "total_requetes": total,
        "memoire_recall_at_5": moyenne_hybride,
        "recall_at_5_textuel_simple": moyenne_simple,
        "gain_recall_at_5": moyenne_hybride - moyenne_simple,
        "details": details,
    }


def verifier_regression(
    courant: dict, baseline: dict, seuil: float = SEUIL_REGRESSION_DEFAUT
) -> list[dict]:
    """Alerte si une mesure baisse de plus de `seuil` points par rapport au baseline."""
    regressions = []
    for nom in MESURES:
        valeur_base = baseline.get(nom)
        valeur_courante = courant.get(nom)
        if valeur_base is None or valeur_courante is None:
            continue
        baisse_points = (float(valeur_base) - float(valeur_courante)) * 100.0
        if baisse_points > seuil + 1e-9:
            regressions.append(
                {
                    "metrique": nom,
                    "baseline": float(valeur_base),
                    "courant": float(valeur_courante),
                    "baisse_points": round(baisse_points, 3),
                    "seuil_points": seuil,
                }
            )
    return regressions


def evaluer(
    corpus=None,
    maths=None,
    pii=None,
    cascade=None,
    memoire=None,
    *,
    moteur_maths: str = "calcul",
) -> dict:
    routage = evaluer_routage(corpus)
    resultat_maths = evaluer_maths(maths, moteur=moteur_maths)
    resultat_pii = evaluer_pii(pii)
    resultat_cascade = evaluer_cascade(cascade)
    resultat_memoire = evaluer_memoire(memoire)
    return {
        "routing_accuracy": routage["routing_accuracy"],
        "maths_em": resultat_maths["maths_em"],
        "pii_f1": resultat_pii["pii_f1"],
        "filtre_pii_f1": resultat_pii["filtre_pii_f1"],
        "cascade_decision_accuracy": resultat_cascade["cascade_decision_accuracy"],
        "cascade_cloud_reduction": resultat_cascade["cascade_cloud_reduction"],
        "memoire_recall_at_5": resultat_memoire["memoire_recall_at_5"],
        "details": {
            "routage": routage,
            "maths": resultat_maths,
            "pii": resultat_pii,
            "cascade": resultat_cascade,
            "memoire": resultat_memoire,
        },
    }


def _markdown(rapport: dict, regressions: list[dict]) -> str:
    lignes = [
        "# Rapport d'évaluation Sigma",
        "",
        f"- Date : {rapport['date']}",
        f"- Cas de routage : {rapport['details']['routage']['total']} "
        f"(exactitude {rapport['routing_accuracy'] * 100:.2f} %)",
        f"- Cas de maths : {rapport['details']['maths']['total']} "
        f"(EM {rapport['maths_em'] * 100:.2f} %, moteur {rapport['details']['maths']['moteur']})",
        f"- Cas PII : {rapport['details']['pii']['total']} "
        f"(F1 filtres {rapport['pii_f1'] * 100:.2f} %)",
    ]
    if rapport["filtre_pii_f1"] is None:
        lignes.append("- F1 filtre_pii : non mesuré (modèle local absent)")
    else:
        lignes.append(f"- F1 filtre_pii : {rapport['filtre_pii_f1'] * 100:.2f} %")
    lignes.append(f"- Seuil de régression : {rapport['seuil_regression']} points")
    if regressions:
        lignes += ["", "## Alerte régression > seuil", ""]
        for r in regressions:
            lignes.append(
                f"- **{r['metrique']}** : {r['baseline'] * 100:.2f} % -> "
                f"{r['courant'] * 100:.2f} % (-{r['baisse_points']} points)"
            )
    else:
        lignes += ["", "Aucune régression au-dessus du seuil."]
    return "\n".join(lignes) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark d'évaluation Sigma")
    parser.add_argument("--corpus", default=str(ROOT / "tests_corpus.tsv"))
    parser.add_argument("--maths", default=str(ROOT / "evals" / "maths_eval.tsv"))
    parser.add_argument("--pii", default=str(ROOT / "evals" / "pii_eval.tsv"))
    parser.add_argument("--cascade", default=str(ROOT / "evals" / "cascade_eval.tsv"))
    parser.add_argument("--memoire", default=str(ROOT / "evals" / "memoire_rag_eval.json"))
    parser.add_argument("--baseline", default=str(ROOT / "evals" / "baseline.json"))
    parser.add_argument("--moteur-maths", choices=("calcul", "direct"), default="calcul")
    parser.add_argument("--seuil-regression", type=float, default=SEUIL_REGRESSION_DEFAUT)
    parser.add_argument("--rapport", default="")
    parser.add_argument("--maj-baseline", action="store_true")
    parser.add_argument("--check-regression", action="store_true")
    args = parser.parse_args(argv)

    resultat = evaluer(
        args.corpus,
        args.maths,
        args.pii,
        args.cascade,
        args.memoire,
        moteur_maths=args.moteur_maths,
    )
    mesures = {nom: resultat[nom] for nom in MESURES}
    regressions: list[dict] = []
    if args.maj_baseline:
        Path(args.baseline).write_text(
            json.dumps(mesures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Baseline écrite : {args.baseline}")
    if args.check_regression:
        chemin_base = Path(args.baseline)
        if not chemin_base.exists():
            print(f"Baseline introuvable : {chemin_base}", file=sys.stderr)
            return 2
        baseline = json.loads(chemin_base.read_text(encoding="utf-8"))
        regressions = verifier_regression(mesures, baseline, args.seuil_regression)
    rapport = {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **mesures,
        "seuil_regression": args.seuil_regression,
        "regressions": regressions,
        "details": resultat["details"],
    }
    print(f"Routage : {mesures['routing_accuracy'] * 100:.2f} %")
    print(f"Maths EM : {mesures['maths_em'] * 100:.2f} %")
    print(f"PII F1 : {mesures['pii_f1'] * 100:.2f} %")
    if mesures["filtre_pii_f1"] is None:
        print("Filtre PII local : non mesuré (modèle absent)")
    else:
        print(f"Filtre PII local F1 : {mesures['filtre_pii_f1'] * 100:.2f} %")
    print(f"Cascade justesse : {mesures['cascade_decision_accuracy'] * 100:.2f} %")
    print(f"Cascade baisse appels cloud : {mesures['cascade_cloud_reduction'] * 100:.2f} %")
    print(f"Mémoire Recall@5 : {mesures['memoire_recall_at_5'] * 100:.2f} %")
    if args.rapport:
        chemin_rapport = Path(args.rapport)
        chemin_rapport.write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        chemin_rapport.with_suffix(".md").write_text(
            _markdown(rapport, regressions), encoding="utf-8"
        )
    if args.check_regression:
        if regressions:
            for r in regressions:
                print(
                    f"ALERTE REGRESSION : {r['metrique']} {r['baseline'] * 100:.2f} % -> "
                    f"{r['courant'] * 100:.2f} % (-{r['baisse_points']} points > "
                    f"{args.seuil_regression} points)",
                    file=sys.stderr,
                )
            return 3
        print("Aucune régression > seuil.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
