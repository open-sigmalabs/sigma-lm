# Architecture de la fenêtre principale

`sigma.pyw` assemble la fenêtre `Sigma` : état, câblage des widgets, fil de génération
et point d'entrée. Le reste du comportement est réparti par responsabilité.

| Module | Rôle |
| --- | --- |
| `barre_disposition.py` | tailles, positions, visibilité, transitions, déplacement |
| `barre_peinture.py` | rendu de la barre, de la carte de réponse et de l'écran d'écoute |
| `barre_envoi.py` | pièces jointes et aiguillage d'une demande (outils, local, en ligne) |
| `barre_reponse.py` | lecture du flux, arrêt, finalisation, actions sur la réponse |
| `barre_voix.py` | packs optionnels, dictée, lecture à voix haute |
| `barre_texte.py` | mise à plat du Markdown pour le presse-papiers |
| `palette.py` | palette de commandes `/` |
| `choix_modele.py` | qui répond (fonction pure, sans interface) |
| `journal.py` | journal local sûr et capture des plantages |
| `audit_reseau.py` | journal chaîné des connexions sortantes (`/reseau`) |
| `rapport_support.py` | rapport à joindre à un ticket |
| `fenetre_dialogue.py` + `dialogue_*.py` | réglages ; accueil, Colab, statut ; base commune |
| `design.py` | rayons, ombres, anneau de focus |
| `theme.py` / `interface.py` | couleurs clair/sombre, rôles et widgets de base |

## Règles

- Les modules `barre_*` sont des mixins de `Sigma` : une méthode n'existe que dans un seul
  (vérifié par `tests_architecture.py`).
- Ils n'importent jamais `sigma.pyw`. Un état global de ce fichier se lit par une méthode
  (exemple : `self._hors_ligne_force()`). `demander` et `_travailler` restent dans
  `sigma.pyw` parce que les tests les remplacent à cet endroit.
- Ombres et rayons viennent de `design.py`.
- Une nouvelle commande `/` s'ajoute dans `palette.COMMANDES`, avec sa traduction dans
  `langue.py`.

## Vérifier

    python -m ruff format --check .
    python -m ruff check .
    python -m unittest tests_assistant tests_architecture tests_entreprise tests_audit

La CI (`.github/workflows/ci.yml`) lance ces controles sur chaque push et chaque
pull request : lint et format ruff, verification AST, scan gitleaks et tests.

## Journal : la règle

On n'écrit jamais de question, de réponse, de message d'exception ni de clé. Utiliser
`journal.exception("contexte_fixe", exc)` et `journal.evenement(nom, champ=valeur)`.

## Dette restante

- Beaucoup de `except Exception: pass` ne sont pas encore journalisés.
- La disposition à plat à la racine : un vrai paquet `sigma/` demande d'adapter en même
  temps l'installateur, la mise à jour et le build.
- Les mixins partagent encore tout l'état de `Sigma` : l'étape suivante est un objet
  « conversation » indépendant de Qt.
- Exécutable non signé, pas de déploiement MSI ni de stratégie de groupe.
