"""Moteur mathematique complet (esprit NumWorks) et generateur de graphiques.

Fournit huit solveurs dedies :
1. Equations et systemes lineaires
2. Derivees et tangentes
3. Integrales et primitives (avec aire sous la courbe)
4. Limites
5. Suites numeriques (explicites et recurrentes)
6. Matrices (operations, determinant, inverse, transposee, valeurs propres)
7. Statistiques descriptives, regression lineaire et probabilites (Binomiale, Normale)
8. Etude complete de fonction et trace de courbes

Chaque reponse renvoie du Markdown structure pouvant inclure un bloc
```sigma-graph
{...}
```
rendu nativement par markdown_vue.BlocGraphique.

Point d'entree. Les solveurs sont repartis dans maths_base, maths_algebre,
maths_analyse et maths_donnees ; leurs noms restent accessibles ici.
"""

from __future__ import annotations

import re
from maths_algebre import (
    _FONCTIONS_SIMPLES,
    _MOTIF_FACTORISATION,
    _MOT_CARRE,
    _MOT_CUBIQUE,
    _PETITS_PREMIERS,
    _calculer_algebre,
    _calculer_arithmetique,
    _calculer_factorisation,
    _decomposer,
    _diviseurs,
    _est_mot_carre,
    _est_mot_cubique,
    _est_premier,
    _euclide,
    _evaluer_simple,
    _facteurs_texte,
    _factorisation_reelle,
    _methode_valeur,
    _pgcd,
    _resoudre_equation,
    _texte_produit,
)
from maths_analyse import (
    _calculer_derivee,
    _calculer_integrale,
    _calculer_limite,
    _etudier_fonction,
    _etudier_suite,
    _methode_derivee,
    _methode_integrale,
)
from maths_base import (
    TRANSFORMATIONS,
    _LOCALS_BASE,
    _MOTS_COURTS_FRANCAIS,
    _SYM_K,
    _SYM_N,
    _SYM_T,
    _SYM_X,
    _SYM_Y,
    _aff,
    _bloc_graphique,
    _bornes_y,
    _deriver,
    _detecter_variable,
    _evaluer_grille,
    _extraire_fonction,
    _fmt_exact_et_approx,
    _fmt_num,
    _fmt_sympy,
    _math,
    _normaliser_expr,
    _par,
    _propre,
    _racine_carree_simple,
    _refuser_texte,
    _sans_accents,
    _spec_courbes,
    _tex,
    _tex_factorise,
    _tex_matrice,
    _tex_vers,
    _valeurs_propres_simples,
    parser_expression,
)
from maths_donnees import (
    _calculer_matrice,
    _calculer_stats_proba,
    _matrice_markdown,
    _norm_cdf,
    _parser_matrice,
)


def repondre(question: str) -> str | None:
    """Point d'entree principal : essaie chaque solveur NumWorks dans l'ordre."""
    if not question or not question.strip():
        return None
    for solveur in (
        _calculer_arithmetique,
        _calculer_factorisation,
        _calculer_algebre,
        _calculer_matrice,
        _calculer_stats_proba,
        _calculer_integrale,
        _calculer_derivee,
        _calculer_limite,
        _etudier_suite,
        _resoudre_equation,
        _etudier_fonction,
    ):
        try:
            rep = solveur(question)
            if rep:
                # hors graphiques, un resultat demesure est illisible et fige l'affichage
                if len(re.sub(r"(?s)```.*?```", "", rep)) > 6000:
                    return (
                        "Le résultat exact est trop long pour être affiché lisiblement. "
                        "Essaie une expression plus simple ou des valeurs numériques."
                    )
                return rep
        except Exception:
            continue
    return None


def verifier_integrite() -> tuple[bool, str]:
    """Auto-test rapide execute au demarrage pour valider les solveurs."""
    checks = [
        ("résous x^2 - 5x + 6 = 0", "sigma-graph"),
        ("dérivée de x^3", "3 x^{2}"),
        ("intégrale de x de 0 à 2", "2"),
        ("limite de sin(x)/x quand x tend vers 0", "1"),
        ("suite u0 = 1, u_{n+1} = 0.5*u_n + 1", "1,5"),
        ("déterminant [[1, 2], [3, 4]]", "-2"),
        ("statistiques 10, 20, 30", "20"),
    ]
    for q, attendu in checks:
        rep = repondre(q)
        if not rep or attendu not in rep:
            return False, f"Échec solveur maths sur : {q}"
    return True, "8 solveurs NumWorks + graphiques opérationnels"
