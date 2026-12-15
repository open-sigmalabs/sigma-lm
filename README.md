# Gemma

Assistant personnel pour Windows : une barre flottante discrète (`Ctrl+Alt+G`),
un petit modèle **exécuté en local**, des maths exactes, et le cloud seulement
quand tu le demandes explicitement.

- Version : **1.1**
- Interface : français
- Plateforme : Windows 10/11, Python 3.12, PySide6
- Licence : MIT (voir `LICENSE`)

## Points forts

- **Local par défaut.** `gemma-3-1b-it` tourne dans LM Studio, sur la machine.
  Par défaut (mode **automatique**), les grands modèles NVIDIA répondent à ce qui n'est ni
  simple, ni personnel, ni un calcul exact ; le réglage « Modèle en ligne » permet de
  demander l'accord à chaque fois ou de tout garder en local. « Voir l'envoi » montre le texte exact.
  Certains outils vont sur Internet d'eux-mêmes : la recherche web en mode
  automatique, les cartes et les taux de change (`Recherche web → Jamais` coupe la
  recherche et les taux).
- **Données personnelles jamais envoyées.** Un filtre (e-mail, IBAN, téléphone,
  carte bancaire, adresse, code postal, date de naissance, clé d'API) bloque
  l'envoi vers le cloud et vers la recherche web, à trois endroits du parcours.
- **Maths exactes.** Arithmétique, factorisation, algèbre, matrices, statistiques,
  intégrales, dérivées, limites, suites, équations, systèmes — calculés par SymPy,
  pas devinés par un modèle de langage.
- **Calculs isolés.** Les calculs lourds tournent dans un processus séparé
  (plafond 15 s, interruption par `Échap`) : la fenêtre ne se fige jamais.
- **Vérificateur anti-invention.** Toute égalité `a op b = c` d'une réponse libre
  est recalculée ; une erreur est signalée et corrigée à l'écran.
- **Trois modèles NVIDIA, un par usage** (généraliste, code, rapide), avec
  confirmation avant chaque appel, 40 requêtes/minute, plafond journalier illimité.
- **Vision.** Une image peut être jointe (PNG, JPG, JPEG, WEBP, GIF, 8 Mo max) ;
  elle est analysée par le modèle vision de NVIDIA.
- **Recherche web** DuckDuckGo avec repli Wikipédia, résultats datés et sourcés.
- **Mémoire locale** en notes Markdown + recherche vectorielle, préchargée au
  démarrage pour que la première question soit rapide.
- **Sécurité post-quantique** pour la clé NVIDIA : ML-KEM-1024 (FIPS 203),
  HKDF-SHA256, AES-256-GCM, clé ML-KEM scellée par DPAPI.
- **Écran de démarrage** avec quatre diagnostics : maths, Apps & Google Maps,
  quota NVIDIA, accès NVIDIA.

## Prérequis

1. **Python 3.12** (testé avec 3.12.10).
2. **LM Studio** avec le modèle `gemma-3-1b-it`, serveur local démarré sur
   `http://127.0.0.1:1234`.
3. *(Facultatif)* une **clé API NVIDIA** pour les modèles distants et la vision.

## Installation

Double-clique sur `installer.bat` : il crée un environnement `.venv`, installe les
dépendances et pose un raccourci « Gemma » sur le Bureau. À la main :

```bat
py -3.12 -m pip install -r requirements.txt
```

Dépendances : PySide6, pygments, ddgs, sympy, numpy, psutil, cryptography.

## Lancement

```bat
pythonw gemma.pyw
```

- `pythonw gemma.pyw --no-splash` : sans l'écran de démarrage.
- La barre se bascule avec `Ctrl+Alt+G` ; une icône reste dans la zone de
  notification. Une seule instance tourne à la fois : relancer le raccourci
  ramène la fenêtre au premier plan.
- Démarrage automatique à l'ouverture de session : menu → « Démarrage auto ».
- Ligne de commande, sans interface : `ia.py "ta question"`.

## Utilisation

- « 100 euros en dollars » : taux de référence réel, jamais deviné.
- « restaurants près de Clisson » : recherche sur la carte.
- `Ctrl+Maj+S` : capturer une zone de l'écran pour la joindre.
- « Étapes » : déplier le détail d'une réponse de maths.
- `Entrée` envoie, `Échap` arrête la génération ou interrompt un calcul.
- `/web ta question` force une recherche web.
- Menu : joindre une image, recherche web (auto / toujours / jamais), choix du
  modèle NVIDIA, configuration de la clé, diagnostics, démarrage automatique.
- Le menu « Actions rapides » propose des demandes prêtes à l'emploi.

## Architecture

| Fichier | Rôle |
|---|---|
| `gemma.pyw` | Fenêtre, déroulé d'une question, historique |
| `fenetre_cloud.py`, `fenetre_reglages.py` | Envoi NVIDIA ; menu, clé, statut |
| `interface.py`, `config.py` | Couleurs et petits widgets ; réglages fixes |
| `routage.py` | Quel outil local répond, ou le modèle |
| `devises.py`, `capture.py`, `apercu.py`, `etapes.py`, `en_fond.py` | Taux, capture, aperçu, détail replié, appels en arrière-plan |
| `routeur_nim.py` | Client NVIDIA NIM, choix des modèles, quota 40/min |
| `routeur_gemini.py` | Détection de complexité et de capacité locale (nom historique) |
| `maths_numworks.py` | Point d'entrée des solveurs exacts |
| `maths_base/algebre/analyse/donnees.py` | Socle ; algèbre ; analyse ; matrices et statistiques |
| `calcul.py` | Exécution des calculs dans un processus séparé |
| `verificateur.py` | Recalcul des égalités citées, alertes anti-invention |
| `filtre_sensible.py` | Détection des données personnelles, épuration de l'historique |
| `securite.py` | Enveloppe post-quantique de la clé, neutralisation des blocs |
| `memoire_obsidian.py` | Notes Markdown, vecteurs, reprise de contexte |
| `web.py` | Recherche DuckDuckGo, repli Wikipédia, mise en forme des sources |
| `formules.py` | Composition de formules (fractions, racines, matrices) au QPainter |
| `markdown_vue.py` | Rendu Markdown, coloration, graphiques |
| `demarrage.py` | Écran de démarrage et diagnostics |
| `theme.py` | Thème clair/sombre selon Windows |
| `apps_controle.py`, `cartes.py`, `outils.py`, `problemes_texte.py` | Outils locaux déterministes |
| `ia.py` | Utilisation en ligne de commande |
| `tests_assistant.py` | Suite de tests |

## Confidentialité

- Qui répond : les outils exacts (calcul, heure, cartes, apps) d'abord ; le **local**
  pour les salutations et le bavardage, les données personnelles, les mots privés
  (menu) et les questions préfixées par `/local` ; les **grands modèles en ligne** pour
  le reste. Menu → Modèle en ligne : Automatique (défaut), Demander à chaque fois, Jamais.
- Même en mode automatique, un avis est montré au premier envoi, et un clic est
  demandé pour une image ou un texte pris dans le presse-papiers ou une sélection
  (le filtre ne peut pas lire une image, et tu n'as pas relu ce texte).
- Les grands modèles reçoivent les 12 derniers échanges et jusqu'à 8 résultats web (5 pages lues), sans ceux marqués privés ni
  les notes de mémoire. NVIDIA (essai) enregistre les échanges : n'y mets rien de personnel.
- Une question contenant une donnée personnelle reste locale, même si tu
  demandes NVIDIA ou la recherche web.
- Avant un envoi cloud, les échanges de l'historique qui contiennent une donnée
  personnelle sont retirés par paires (`filtre_sensible.epurer`).
- Les notes de mémoire ne quittent jamais la machine.
- La clé API est stockée chiffrée (préfixe `pq:`), jamais en clair sur le disque.

## Tests

```bat
py -3.12 -m unittest tests_assistant
```

`tests_corpus.tsv` liste des phrases et l'outil attendu : ajoute toute phrase mal
aiguillée avant de la corriger. Sur ta machine, `py -3.12 verif_windows.py`
contrôle le chiffrement, `pythonw`, la fermeture d'applications, la capture et le rendu.

73 tests couvrent les solveurs, la sécurité, le filtre, le routage, le quota,
la vision, la recherche web, l'historique, le démarrage et le rendu hors écran.

## Limites connues

- Le modèle local (1 milliard de paramètres) est faible en culture générale :
  c'est pour les maths, le code et les tâches cadrées qu'il est utile.
- La vision passe obligatoirement par NVIDIA (le modèle local ne voit pas les
  images), donc elle est indisponible hors ligne.
- La recherche web prend 1,5 à 4 s et ne vérifie pas le contenu des pages.
- `installer.bat` suppose Python 3.12 et LM Studio déjà installés.
- Le rendu des racines est limité aux racines carrées et cubiques
  (`x^4 - 2` affiche encore `2^(1/4)`).

## Licence et crédits

Le code est sous licence **MIT** (voir `LICENSE`).

- `fonts/` : police fournie avec son propre `OFL.txt` — cette licence s'applique
  à la police, pas au code.
- `assets/leaflet.*` : Leaflet, licence BSD-2-Clause.
- PySide6 (LGPL), SymPy (BSD), cryptography (Apache-2.0 / BSD), numpy (BSD),
  psutil (BSD), Pygments (BSD), ddgs (MIT).

## Mises à jour

Gemma interroge `api.github.com` (dépôt `DEPOT_GITHUB` dans `config.py`) : une version plus récente que
`VERSION` fait apparaître un bouton « Mettre à jour ». Le téléchargement n'accepte que les hôtes GitHub en
HTTPS, refuse les chemins piégés et une archive sans `gemma.pyw`, et garde l'ancienne version dans
`.sauvegarde/`. Il n'y a pas de signature : la confiance repose sur ton compte GitHub. Pour publier,
crée une *release* dont l'étiquette (ex. `v1.2`) est supérieure à `VERSION`.
