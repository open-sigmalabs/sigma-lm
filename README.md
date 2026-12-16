<p align="center">
  <img src="logo.png" alt="Logo Gemma" width="120">
</p>

<h1 align="center">Gemma</h1>

<p align="center">
  <b>Assistant IA personnel pour Windows, local d'abord : réponses par LM Studio, maths exactes avec SymPy et confidentialité des données.</b>
</p>

<p align="center">
  <a href="https://github.com/Simonc44/gemma/actions/workflows/ci.yml"><img src="https://github.com/Simonc44/gemma/actions/workflows/ci.yml/badge.svg?branch=main" alt="État de la CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-blue.svg" alt="Licence MIT"></a>
  <img src="https://img.shields.io/badge/version-5.2-success.svg" alt="Version 5.2">
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6.svg" alt="Windows 10 et 11">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB.svg" alt="Python 3.12">
</p>

---

Gemma est un assistant IA de bureau pour Windows 10 et 11. Il répond en local avec
LM Studio quand la question est simple ou contient une donnée personnelle. Les
mathématiques passent par SymPy, pas par un modèle. Le cloud (NVIDIA) est
facultatif et demande ton accord.

## En bref

| | |
|---|---|
| Interface | barre flottante, raccourci `Ctrl+Alt+G` |
| Modèle local | `gemma-3-1b-it`, dans LM Studio, sur la machine |
| Modèles en ligne | trois modèles NVIDIA : généraliste, code, rapide |
| Mathématiques | calculées par SymPy, pas devinées par un modèle |
| Confidentialité | les données personnelles ne partent jamais |
| Coût | aucun abonnement ; seul le compte NVIDIA est facultatif |
| Licence | MIT |

## Démarrage rapide

### Prérequis

1. **Python 3.12** (testé avec 3.12.10).
2. **LM Studio** avec le modèle `gemma-3-1b-it`, serveur local sur `http://127.0.0.1:1234`.
3. *(Facultatif)* une **clé API NVIDIA** pour les modèles distants et la vision.

### Installation

Double-clique sur `installer.bat` : il crée un environnement `.venv`, installe les
dépendances et pose un raccourci « Gemma » sur le Bureau. À la main :

```bat
py -3.12 -m pip install -r requirements.txt
```

Dépendances : PySide6, pygments, ddgs, sympy, numpy, psutil, cryptography
(voir `requirements.txt`).

### Lancement

```bat
pythonw gemma.pyw
```

- `pythonw gemma.pyw --no-splash` : sans l'écran de démarrage.
- La barre se bascule avec `Ctrl+Alt+G` ; une icône reste dans la zone de notification.
- Une seule instance tourne à la fois : relancer le raccourci ramène la fenêtre au premier plan.
- Démarrage automatique : menu → « Démarrage auto ».
- Sans interface : `ia.py "ta question"` (ou `ia.cmd`).

## Ce qu'il sait faire

- **Répondre en local.** Le petit modèle tourne sur la machine. Les salutations,
  les demandes simples et tout ce qui contient une donnée personnelle restent à la maison.
- **Calculer juste.** Arithmétique, factorisation, algèbre, matrices, statistiques,
  intégrales, dérivées, limites, suites, équations et systèmes passent par SymPy,
  dans un processus séparé (plafond 15 s, interruption par `Échap`).
- **Vérifier ses réponses.** Toute égalité `a op b = c` citée dans une réponse libre
  est recalculée ; une erreur est signalée et corrigée à l'écran.
- **Chercher sur le web.** DuckDuckGo, avec repli Wikipédia, résultats datés et sourcés.
  Le niveau de contexte (Small, Medium ou High) règle le nombre de résultats reçus et de
  pages lues. Les extraits sont masqués (e-mail, téléphone, IBAN, mots privés) et isolés
  comme données non fiables.
- **Faire les tâches quotidiennes.** Heure, cartes et lieux, taux de change réels,
  pourcentages, comptage de texte, contrôles d'applications.
- **Voir une image.** Une image jointe (PNG, JPG, JPEG, WEBP, GIF, 8 Mo max) est
  analysée par le modèle vision de NVIDIA. Une zone de l'écran se capture avec `Ctrl+Maj+S`.
- **Se souvenir.** Notes Markdown locales, recherche vectorielle, préchargement au démarrage.
- **Protéger la clé.** Enveloppe post-quantique pour la clé NVIDIA : ML-KEM-1024 (FIPS 203),
  HKDF-SHA256, AES-256-GCM, clé ML-KEM scellée par DPAPI.

## Utilisation

| Geste | Effet |
|---|---|
| `Ctrl+Alt+G` | montrer ou masquer la barre |
| `Ctrl+Maj+S` | capturer une zone de l'écran pour la joindre |
| `Entrée` | envoyer |
| `Échap` | arrêter la génération ou interrompre un calcul |
| `/web ta question` | forcer une recherche web |
| `/local ta question` | forcer le modèle local |
| « Étapes » | déplier le détail d'une réponse de maths |

- « 100 euros en dollars » : taux de référence réel, jamais deviné.
- « restaurants près de Clisson » : recherche sur la carte.
- Le menu propose : joindre une image, recherche web (auto / toujours / jamais),
  niveau de contexte en ligne (Small / Medium / High) et notes, choix du modèle NVIDIA,
  clé, diagnostics, démarrage auto, actions rapides, export Markdown.

## Comment il choisit qui répond

1. **Les outils exacts d'abord** : applications, maths, cartes, taux, texte.
2. **Le filtre de données personnelles** : e-mail, IBAN, téléphone, carte bancaire,
   adresse, code postal, date de naissance, clé d'API. Si une donnée est détectée,
   la question reste en local, à trois endroits du parcours.
3. **Une question simple** (salutation, remerciement, bavardage) : le local répond.
4. **Sinon, le réglage « Modèle en ligne »** :
   - *Automatique* (défaut) : un grand modèle NVIDIA répond ;
   - *Demander à chaque fois* : un clic confirme l'envoi ;
   - *Jamais* : tout reste en local.
5. **Une image ou un texte pris dans le presse-papiers** demande toujours un clic,
   car le filtre ne peut pas lire une image et tu n'as pas relu ce texte.
6. `/local` force le local ; les mots privés du menu aussi.
   « Voir l'envoi » montre le texte exact qui part.

Même en mode automatique, un avis est montré au premier envoi.

## Confidentialité et sécurité

- Les notes de mémoire restent sur la machine, sauf si tu actives « Joindre mes notes
  pertinentes » (niveaux Medium et High) : jamais celles d'un échange privé.
- Une question contenant une donnée personnelle reste locale, même si tu demandes NVIDIA
  ou la recherche web.
- Avant un envoi cloud, les échanges de l'historique qui contiennent une donnée
  personnelle sont retirés par paires (`filtre_sensible.epurer`).
- Le niveau de contexte (Small / Medium / High) fixe ce que reçoit le grand modèle :
  3, 6 ou 12 échanges et 3, 5 ou 8 résultats web. Les échanges marqués privés ne partent jamais.
- Les extraits web envoyés au grand modèle sont masqués et présentés comme des données non fiables.
- NVIDIA (essai) enregistre les échanges : n'y mets rien de personnel.
- La clé API est stockée chiffrée (préfixe `pq:`), jamais en clair sur le disque.
- Les mises à jour ne sont pas signées : la confiance repose sur le compte GitHub
  `Simonc44`.

**Signaler une faille : ne pas ouvrir d'issue publique.** Utilise le formulaire privé
de GitHub décrit dans [SECURITY.md](SECURITY.md) :
https://github.com/Simonc44/gemma/security/advisories/new

## Limites connues

- Le modèle local (1 milliard de paramètres) est faible en culture générale : il est
  utile pour les maths, le code et les tâches cadrées.
- La vision passe obligatoirement par NVIDIA (le modèle local ne voit pas les images),
  donc elle est indisponible hors ligne.
- Aucune pièce jointe de document (PDF, Word, texte) : seules les images et le texte
  de la barre sont acceptés.
- La recherche web prend 1,5 à 4 s et ne vérifie pas le contenu des pages.
- `installer.bat` suppose Python 3.12 et LM Studio déjà installés.
- Le rendu des racines est limité aux racines carrées et cubiques
  (`x^4 - 2` affiche encore `2^(1/4)`).

## Architecture

| Fichier | Rôle |
|---|---|
| `gemma.pyw` | fenêtre, déroulé d'une question, historique |
| `routage.py` | aiguillage unique : outil local ou modèle |
| `en_ligne.py` | local, demande ou cloud (fonctions pures, testables) |
| `fenetre_cloud.py`, `fenetre_reglages.py`, `fenetre_maj.py` | envoi NVIDIA ; menu, clé, statut ; mise à jour |
| `interface.py`, `config.py`, `theme.py` | styles, petits widgets, réglages fixes, thème clair/sombre |
| `devises.py`, `capture.py`, `apercu.py`, `etapes.py`, `en_fond.py` | taux, capture, aperçu, détail replié, appels en arrière-plan |
| `routeur_nim.py` | client NVIDIA NIM, choix des modèles, quota 40/min |
| `routeur_gemini.py` | détection de complexité et de capacité locale (nom historique) |
| `maths_numworks.py` + `maths_base/algebre/analyse/donnees.py` | solveurs exacts |
| `calcul.py` | calculs dans un processus séparé |
| `verificateur.py` | recalcul des égalités citées, alertes anti-invention |
| `filtre_sensible.py` | détection des données personnelles, épuration de l'historique |
| `securite.py` | enveloppe post-quantique de la clé, neutralisation des blocs |
| `memoire_obsidian.py` | notes Markdown, vecteurs, reprise de contexte |
| `web.py`, `cartes.py`, `outils.py`, `apps_controle.py`, `problemes_texte.py` | recherche, outils locaux déterministes |
| `formules.py`, `markdown_vue.py` | formules au QPainter, rendu Markdown |
| `demarrage.py`, `verif_windows.py` | écran de démarrage, vérifications Windows |
| `mise_a_jour.py`, `export_md.py`, `ia.py` | mise à jour GitHub, export, ligne de commande |
| `tests_assistant.py`, `tests_corpus.tsv` | suite de tests et corpus de phrases |

## Tests et intégration continue

```bat
py -3.12 -m unittest tests_assistant
```

La suite compte **87 tests** : solveurs, sécurité, filtre, routage, quota, vision,
recherche web, niveaux de contexte, historique, démarrage, rendu hors écran et mise à jour.

Le workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) compile tous les
fichiers et lance la suite sur `windows-latest` à chaque `push` sur `main` et à
chaque `pull_request`. `tests_corpus.tsv` liste des phrases et l'outil attendu :
ajoute toute phrase mal aiguillée avant de la corriger. `verif_windows.py` contrôle
le chiffrement, `pythonw`, la fermeture d'applications, la capture et le rendu.

## Mises à jour

Gemma interroge `api.github.com` (dépôt `DEPOT_GITHUB` dans `config.py`) : une version
plus récente que `VERSION` fait apparaître un bouton « Mettre à jour ». Le téléchargement
n'accepte que les hôtes GitHub en HTTPS, refuse les chemins piégés et une archive sans
`gemma.pyw`, et garde l'ancienne version dans `.sauvegarde/`. Tes notes (`Memoire/`),
ta clé (`.env`) et ton environnement (`.venv`) ne sont jamais touchés. Il n'y a pas de
signature : la confiance repose sur ton compte GitHub.

Pour publier, crée une *release* dont l'étiquette (ex. `v5.2`) est supérieure à `VERSION`.
Versions publiées : https://github.com/Simonc44/gemma/releases

## Aide et contribution

- **Questions et bugs** : ouvre une [issue](https://github.com/Simonc44/gemma/issues).
  Donne la version de Gemma, la version de Python, la version de Windows et les étapes
  pour reproduire le problème.
- **Faille de sécurité** : ne pas ouvrir d'issue. Voir [SECURITY.md](SECURITY.md) et
  utiliser le signalement privé GitHub.
- **Contribuer** : duplique le dépôt (*fork*), crée une branche, fais des commits
  courts et ouvre une *pull request*. La CI doit rester verte.
  Les tests se lancent avec `py -3.12 -m unittest tests_assistant`.
- **Historique** : les changements sont listés dans [CHANGELOG.md](CHANGELOG.md).
- **Mainteneur** : [Simonc44](https://github.com/Simonc44).

## Licence et crédits

Le code est sous licence **MIT** (voir [LICENSE](LICENSE)).

- `fonts/` : police fournie avec son propre `OFL.txt` — cette licence s'applique à la police, pas au code.
- `assets/leaflet.*` : Leaflet, licence BSD-2-Clause.
- PySide6 (LGPL), SymPy (BSD), cryptography (Apache-2.0 / BSD), numpy (BSD),
  psutil (BSD), Pygments (BSD), ddgs (MIT).
