# Architecture de Sigma

Ce document décrit la structure réelle du code, la chaîne complète d'une demande
et le contrat d'imports entre modules. Il est vérifié par `tests_architecture.py` :
si un import change sans que ce fichier change, le test échoue.

## Vue d'ensemble

Sigma est une application Windows locale, sans serveur. Le code tient à plat à
la racine du dépôt : un module = une responsabilité. Il n'y a pas de paquet
`sigma/` (voir la dette en fin de document).

Trois règles structurent le code :

1. **Une demande suit toujours la même chaîne.** Entrée (`barre_envoi.py`), filtres
   de données personnelles (`filtre_pii.py`, `filtre_sensible.py`), aiguillage local
   (`routage.py`), décision local/en ligne (`en_ligne.py`, `choix_modele.py`),
   appel du modèle (`routeur_nim.py`, `routeur_gemini.py`, `serveur_local.py`,
   `colab_sigma.py`), rendu (`markdown_vue.py`).
2. **Les modules `barre_*` sont des mixins de `Sigma`** dans `sigma.pyw`. Une méthode
   n'existe que dans un seul mixin (testé par `tests_architecture.py`). Ils
   n'importent jamais `sigma.pyw`.
3. **Le réseau ne part que par `urllib`** (ou `ddgs` pour la recherche web, qui se
   déclare dans `audit_reseau.py`). Aucun autre client HTTP n'est importé
   (`tests_audit.py`).

## Modules par domaine

| Module | Rôle |
| --- | --- |
| `sigma.pyw` | fenêtre `Sigma`, état, câblage des widgets, fil de génération, point d'entrée |
| `sigma_demande.py` | helpers de `sigma.pyw` : messages, demande locale en flux, police |
| `barre_disposition.py` | tailles, positions, visibilité, transitions, déplacement |
| `barre_peinture.py` | dessin de la barre, de la carte de réponse et de l'écran d'écoute |
| `barre_envoi.py` | pièces jointes, saisie, commandes `/`, aiguillage d'une demande |
| `barre_reponse.py` | lecture du flux, arrêt, finalisation, actions sur la réponse |
| `barre_voix.py` | packs optionnels, dictée, lecture à voix haute |
| `barre_texte.py` | copie en texte brut du Markdown |
| `barre_telechargement.py` | barre de progression d'un téléchargement |
| `palette.py` | palette de commandes `/` (filtre, complétion) |
| `design.py` | rayons, ombres, anneau de focus |
| `theme.py` / `interface.py` | couleurs clair/sombre, rôles et widgets de base |
| `transitions.py`, `widgets_ui.py`, `icones.py` | animations, cadran et icônes |
| `langue.py`, `locales/*.json` | choix de la langue et textes traduits FR/EN |
| `dialogue_base.py`, `dialogue_accueil.py`, `dialogue_colab.py`, `dialogue_statut.py` | pages de réglages : base commune, accueil, Colab, état |
| `fenetre_dialogue.py` | fenêtre de réglages (assemble les pages `dialogue_*`) |
| `fenetre_menu.py`, `fenetre_modes.py`, `fenetre_reglages.py`, `fenetre_cloud.py`, `fenetre_maj.py` | panneau du menu, modes, réglages, confirmation en ligne, mise à jour |
| `filtre_sensible.py` | détection des données personnelles, pseudonymisation à l'envoi |
| `filtre_pii.py`, `piily_onnx.py`, `installer_filtre.py` | modèle ONNX local `piily-small` et son installation |
| `pseudonymisation.py` | jetons `[PERSONNE_n]`, `[SECRET_n]`… en mémoire vive seulement |
| `securite.py` | chiffrement ML-KEM + DPAPI, garde-fous (demesure, blocs non fiables) |
| `documents.py` | lecture `.txt`, `.md`, `.pdf`, `.docx` et isolation du texte |
| `routage.py` | qui répond : commande, app, refus, carte, devise, maths, outils, problème, modèle |
| `apps_controle.py`, `cartes.py`, `devises.py`, `outils.py`, `problemes_texte.py` | réponses exactes sans modèle (applications, lieux, taux, calculs, problèmes) |
| `calcul.py`, `maths_numworks.py`, `maths_base.py`, `maths_algebre.py`, `maths_analyse.py`, `maths_donnees.py` | calcul dans un processus séparé, solveur Symbolic |
| `en_ligne.py` | décision local / demander / en ligne et raisons de rester local |
| `choix_modele.py` | fonction pure : modèle Sigma choisi (Auto, Nano 3, Flex 4, …) |
| `routeur_nim.py` | envoi vers NVIDIA NIM (clé chiffrée, quota, catégories) |
| `routeur_libre.py` | modèles en ligne gratuits sans clé (OVHcloud puis Kilo), bascule entre modèles |
| `generation_en_ligne.py` | fil de génération en ligne (NVIDIA ou service gratuit) |
| `lancement.py` | démarrage de l'application |
| `routeur_tor.py` | Tor, pour cacher l'IP à OVHcloud (option) |
| `dialogue_tor.py` | section Tor des réglages |
| `dialogue_maj.py` | fenêtre de recherche et d'installation des mises à jour |
| `routeur_gemini.py` | envoi vers Gemini, quota Google, repli local |
| `serveur_local.py` | démarrage de `llama-server.exe` et modèle servi |
| `colab_sigma.py`, `colab_oauth.py`, `colab_mcp.py`, `colab_moteur.py`, `colab_chiffre.py` | session Colab T4 gratuite : façade, auth OAuth et Google Cloud, transport MCP, moteur d'exécution, chiffrement des échanges ; secret hors du code |
| `ia.py`, `modeles_locaux.py`, `packs.py`, `voix.py` | modèle local simple, catalogue de modèles, packs optionnels, voix cloud |
| `web.py`, `image_web.py` | recherche web et création d'image |
| `mcp.py` | client MCP : serveurs locaux (stdio) et distants (HTTPS), accord obligatoire |
| `agent.py`, `coding.py` | mode Agent (outils locaux) et mode Coding (fichiers d'un dossier) |
| `memoire_obsidian.py`, `skills.py`, `modes.py`, `entreprise.py` | mémoire, skills locales, modes, politique d'entreprise |
| `reseau.py`, `audit_reseau.py` | coupure réseau, circuit-breaker sur timeouts API, file d'attente locale persistante et journal chaîné des connexions sortantes |
| `journal.py`, `diagnostic.py`, `rapport_support.py`, `messages_erreur.py` | journal local sûr, diagnostic, rapport de support, messages lisibles |
| `config.py`, `chemins.py`, `racines.py`, `raccourcis.py` | constantes, dossiers, racines de lecture, raccourcis clavier |
| `mise_a_jour.py`, `cles_maj.py`, `sbom.py` | mise à jour signée Ed25519, trousseau et rotation des clés, SBOM |
| `migration.py`, `sauvegarde_donnees.py`, `export_md.py`, `etapes.py`, `apercu.py` | migration des anciennes versions, sauvegarde, export, étapes, aperçu d'envoi |
| `capture.py`, `carte_statique.py`, `bloc_carte.py`, `formules.py` | capture d'écran, cartes statiques et blocs de rendu |
| `markdown_vue.py`, `markdown_parser.py`, `markdown_styles.py`, `markdown_blocs.py`, `markdown_renderer.py` | façade, parser, styles, blocs et renderer Markdown : texte, blocs carte, formules, graphiques |
| `demarrage.py`, `verificateur.py`, `verif_windows.py` | contrôles de démarrage et vérification Windows |

## Diagramme de séquence : une demande de bout en bout

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant B as sigma.pyw + barre_envoi.py
    participant FS as filtre_sensible.py
    participant FP as filtre_pii.py
    participant R as routage.py
    participant O as outils.py + apps_controle.py, cartes.py, devises.py, problemes_texte.py
    participant EL as en_ligne.py + choix_modele.py
    participant PS as pseudonymisation.py
    participant FC as fenetre_cloud.py
    participant NIM as routeur_nim.py
    participant GEM as routeur_gemini.py
    participant LOC as serveur_local.py
    participant COL as colab_sigma.py
    participant MCP as mcp.py
    participant REP as barre_reponse.py
    participant MV as markdown_vue.py

    U->>B: texte, image ou document
    B->>FS: detecter(contenu) et epurer(messages)
    FS->>FP: detecter(texte) (modèle piily-small local)
    FP-->>FS: spans de données personnelles
    FS-->>B: sensible, raison

    alt commande / (route /mcp, /reseau, /image, ...)
        B->>B: commande directe (palette.py, skills.py, audit_reseau.py)
    else pièce jointe ou historique
        B->>B: documents.lire / memoire_obsidian.chercher
    else question normale
        B->>R: aiguiller(contenu, calculer, taux)
        R->>O: apps_controle, cartes, devises, maths, outils, problemes_texte
        O-->>R: réponse exacte ou rien
        alt outil exact trouvé
            R-->>B: Aiguillage(outil, reponse)
            B-->>U: réponse sans modèle
        else modele
            R-->>B: Aiguillage("modele")
            B->>EL: decider(...) puis resoudre(choix)
            EL-->>B: local / demander / en_ligne / refus
            alt local
                B->>LOC: demarrer_en_fond() puis flux SSE 127.0.0.1
                LOC-->>B: morceaux de texte
            else Colab prêt
                B->>COL: demander(messages)
                COL-->>B: morceaux de texte
            else en ligne (accord ou auto)
                B->>PS: preparer(messages, table) et appliquer
                PS->>FP: detecter(texte) pour les jetons
                PS-->>B: messages pseudo + table en RAM
                B->>FC: _proposer_cloud(...) si accord requis
                FC-->>U: texte exact envoyé, quota, confidentialité
                FC->>NIM: demander_nim(messages, cle, categorie)
                NIM->>GEM: quota, catégorie, repli (routeur_gemini.py)
                GEM-->>NIM: quota et modèle
                NIM-->>FC: flux de morceaux
                FC-->>B: morceaux réinjectés (pseudonymisation.reinjecter)
            end
        end
    end

    opt appel MCP demandé (/mcp ou agent)
        B->>MCP: appeler_outil(serveur, outil, arguments, consentement=True)
        MCP-->>B: résultat borné (200 Ko), noté dans mcp_journal.jsonl
    end

    B->>REP: file de messages (texte, statut, sources, fin)
    REP->>REP: securite.neutraliser_blocs(texte)
    REP->>MV: Vue.rendre(markdown, couleur, sources)
    MV-->>REP: blocs texte, carte, formule, graphique
    REP-->>U: réponse affichée et parlée si demandé
    REP->>PS: purger la table de pseudonymisation (toujours)
```

### Points de passage obligatoires

| Étape | Module | Ce qui est garanti |
| --- | --- | --- |
| Entrée | `barre_envoi.py` | une seule pièce jointe, historique court, commandes `/` |
| Filtres | `filtre_sensible.py` → `filtre_pii.py` | détection regex + modèle ONNX local ; jamais de réseau |
| Aiguillage | `routage.py` | ordre fixe : commande, app, refus, carte, devise, maths, outils, problème, modèle |
| Décision | `en_ligne.py`, `choix_modele.py` | interdits entreprise et réseau, circuit-breaker, clé, quota, modèle choisi ; bascule locale en mode dégradé |
| Pseudonymisation | `pseudonymisation.py` | table en RAM seulement, purgée à la fin du tour |
| Modèle en ligne | `routeur_nim.py` → `routeur_gemini.py` | clé NVIDIA chiffrée, quota, accord si mode « demander » |
| Modèle local | `serveur_local.py`, `colab_sigma.py` | serveur sur `127.0.0.1` ; Colab par HTTPS avec jeton chiffré |
| Outils MCP | `mcp.py`, `permissions.py` | manifeste explicite (lecture/écriture, réseau, confirmation), hôtes autorisés, sortie bornée, journal sans jeton |
| Rendu | `markdown_vue.py` | seuls les outils locaux créent une carte ou un graphique |

## Contrat des imports

Chaque ligne donne les modules du dépôt importés directement par le fichier.
`—` veut dire aucun import local. Cette table est comparée au code réel par
`tests_architecture.py` (test `test_contrat_imports_aligné_sur_le_code`) : un
import ajouté, retiré ou déplacé doit être répercuté ici.

| Module | Importe (modules du dépôt) |
| --- | --- |
| `agent.py` | `modes` |
| `apercu.py` | — |
| `apps_controle.py` | `permissions` |
| `audit_reseau.py` | `journal`, `reseau` |
| `barre_disposition.py` | `config`, `interface`, `langue`, `theme`, `transitions` |
| `barre_envoi.py` | `audit_reseau`, `barre_envoi_pieces`, `calcul`, `choix_modele`, `colab_sigma`, `config`, `devises`, `documents`, `en_fond`, `filtre_sensible`, `image_web`, `interface`, `journal`, `langue`, `maths_numworks`, `mcp`, `memoire_obsidian`, `messages_erreur`, `reseau`, `routage`, `skills` |
| `barre_envoi_pieces.py` | `capture`, `config`, `documents`, `interface`, `skills` |
| `barre_peinture.py` | `design`, `interface`, `langue` |
| `barre_reponse.py` | `barre_texte`, `colab_sigma`, `config`, `etapes`, `interface`, `journal`, `langue`, `memoire_obsidian`, `messages_erreur`, `reseau`, `securite`, `verificateur` |
| `barre_telechargement.py` | `theme` |
| `barre_texte.py` | `markdown_vue` |
| `barre_voix.py` | `barre_texte`, `chemins`, `filtre_sensible`, `interface`, `langue`, `packs`, `reseau`, `routeur_gemini`, `securite`, `serveur_local`, `voix` |
| `bloc_carte.py` | `carte_statique`, `en_fond`, `journal`, `theme` |
| `calcul.py` | `journal`, `maths_numworks` |
| `capture.py` | — |
| `carte_statique.py` | `reseau`, `theme` |
| `cartes.py` | — |
| `chemins.py` | — |
| `choix_modele.py` | `config` |
| `cles_maj.py` | `journal` |
| `coding.py` | — |
| `colab_mcp.py` | `colab_oauth` |
| `colab_chiffre.py` | — |
| `colab_moteur.py` | `colab_chiffre`, `colab_mcp`, `colab_oauth`, `journal` |
| `colab_oauth.py` | `chemins`, `journal`, `securite` |
| `colab_sigma.py` | `colab_mcp`, `colab_moteur`, `colab_oauth` |
| `config.py` | `langue` |
| `demarrage.py` | `apps_controle`, `cartes`, `chemins`, `design`, `journal`, `maths_numworks`, `outils`, `problemes_texte`, `routeur_gemini`, `routeur_nim`, `securite`, `theme`, `verificateur` |
| `design.py` | `theme` |
| `devises.py` | — |
| `diagnostic.py` | `chemins`, `config`, `journal`, `memoire_obsidian`, `modeles_locaux`, `reseau`, `securite` |
| `dialogue_accueil.py` | `barre_telechargement`, `chemins`, `config`, `dialogue_base`, `en_ligne`, `filtre_pii`, `filtre_sensible`, `installer_filtre`, `interface`, `journal`, `langue`, `mcp`, `memoire_obsidian`, `modeles_locaux`, `packs`, `securite`, `serveur_local` |
| `dialogue_base.py` | `design`, `icones`, `interface`, `langue`, `theme`, `transitions` |
| `dialogue_colab.py` | `colab_sigma`, `config`, `dialogue_base`, `interface`, `journal`, `langue`, `theme`, `widgets_ui` |
| `dialogue_extras.py` | `config`, `dialogue_base`, `interface`, `langue`, `mcp`, `raccourcis`, `securite`, `theme` |
| `dialogue_maj.py` | `config`, `dialogue_base`, `interface`, `langue`, `theme` |
| `dialogue_statut.py` | `config`, `dialogue_base`, `en_fond`, `interface`, `journal`, `langue`, `messages_erreur`, `reseau`, `routeur_nim`, `widgets_ui` |
| `dialogue_tor.py` | `langue`, `routeur_tor`, `theme` |
| `documents.py` | `filtre_sensible` |
| `en_fond.py` | `journal` |
| `en_ligne.py` | `filtre_sensible`, `reseau` |
| `entreprise.py` | `modes` |
| `etapes.py` | — |
| `export_md.py` | — |
| `fenetre_cloud.py` | `apercu`, `apps_controle`, `config`, `filtre_sensible`, `interface`, `langue`, `memoire_obsidian`, `pseudonymisation`, `reseau`, `routeur_gemini`, `routeur_nim` |
| `fenetre_dialogue.py` | `barre_telechargement`, `chemins`, `colab_sigma`, `config`, `design`, `dialogue_accueil`, `dialogue_base`, `dialogue_colab`, `dialogue_extras`, `dialogue_statut`, `dialogue_tor`, `en_fond`, `en_ligne`, `filtre_pii`, `filtre_sensible`, `icones`, `installer_filtre`, `interface`, `journal`, `langue`, `mcp`, `memoire_obsidian`, `messages_erreur`, `modeles_locaux`, `modes`, `packs`, `raccourcis`, `rapport_support`, `routeur_nim`, `securite`, `serveur_local`, `theme`, `transitions`, `voix`, `widgets_ui` |
| `fenetre_maj.py` | `chemins`, `config`, `dialogue_maj`, `en_fond`, `interface`, `mise_a_jour`, `securite` |
| `fenetre_menu.py` | `config`, `fenetre_dialogue`, `icones`, `interface`, `langue`, `modes`, `theme`, `transitions`, `widgets_ui` |
| `fenetre_modes.py` | `agent`, `coding`, `documents`, `entreprise`, `fenetre_dialogue`, `filtre_sensible`, `interface`, `maths_numworks`, `mcp`, `memoire_obsidian`, `modes`, `pseudonymisation`, `securite`, `skills`, `web` |
| `fenetre_reglages.py` | `chemins`, `colab_sigma`, `config`, `diagnostic`, `en_fond`, `en_ligne`, `export_md`, `fenetre_dialogue`, `fenetre_menu`, `filtre_sensible`, `interface`, `journal`, `langue`, `mcp`, `memoire_obsidian`, `messages_erreur`, `modes`, `routeur_nim`, `sauvegarde_donnees`, `securite`, `skills`, `theme` |
| `filtre_pii.py` | `chemins`, `piily_onnx` |
| `filtre_sensible.py` | `filtre_pii` |
| `formules.py` | — |
| `generation_en_ligne.py` | `pseudonymisation`, `reseau`, `routeur_libre`, `routeur_nim`, `sigma_demande` |
| `ia.py` | `config`, `journal`, `serveur_local` |
| `icones.py` | — |
| `image_web.py` | `chemins`, `reseau` |
| `installer_filtre.py` | `chemins`, `journal` |
| `interface.py` | `chemins`, `design`, `langue`, `theme`, `transitions` |
| `journal.py` | — |
| `lancement.py` | `audit_reseau`, `chemins`, `config`, `demarrage`, `interface`, `journal`, `memoire_obsidian`, `migration`, `packs`, `routeur_nim`, `routeur_tor`, `serveur_local`, `sigma_demande` |
| `langue.py` | `chemins`, `journal` |
| `markdown_blocs.py` | `markdown_parser`, `markdown_styles`, `theme` |
| `markdown_parser.py` | `journal`, `racines` |
| `markdown_renderer.py` | `bloc_carte`, `formules`, `langue`, `markdown_blocs`, `markdown_parser`, `markdown_styles`, `theme` |
| `markdown_styles.py` | `theme` |
| `markdown_vue.py` | `bloc_carte`, `formules`, `markdown_blocs`, `markdown_parser`, `markdown_renderer`, `markdown_styles` |
| `maths_algebre.py` | `journal`, `maths_arith`, `maths_base` |
| `maths_analyse.py` | `journal`, `maths_base`, `maths_etude` |
| `maths_arith.py` | `maths_base`, `racines` |
| `maths_base.py` | `journal`, `racines` |
| `maths_donnees.py` | `maths_base` |
| `maths_etude.py` | `journal`, `maths_base` |
| `maths_numworks.py` | `maths_algebre`, `maths_analyse`, `maths_base`, `maths_donnees` |
| `mcp.py` | `chemins`, `config`, `journal`, `permissions` |
| `memoire_obsidian.py` | `chemins`, `config`, `journal`, `memoire_recherche`, `memoire_texte` |
| `memoire_recherche.py` | `config`, `memoire_texte` |
| `memoire_texte.py` | — |
| `messages_erreur.py` | `journal`, `langue`, `modeles_locaux` |
| `migration.py` | `journal` |
| `mise_a_jour.py` | `cles_maj`, `journal` |
| `modeles_locaux.py` | `chemins`, `journal` |
| `modes.py` | `chemins` |
| `outils.py` | — |
| `packs.py` | `chemins`, `filtre_pii`, `installer_filtre`, `journal`, `modeles_locaux`, `serveur_local` |
| `palette.py` | `design`, `interface`, `langue` |
| `piily_onnx.py` | — |
| `problemes_texte.py` | `maths_numworks` |
| `permissions.py` | — |
| `pseudonymisation.py` | `filtre_pii`, `filtre_sensible` |
| `raccourcis.py` | — |
| `racines.py` | — |
| `rapport_support.py` | `config`, `diagnostic`, `journal` |
| `reseau.py` | `journal`, `securite` |
| `routage.py` | `apps_controle`, `cartes`, `devises`, `en_ligne`, `filtre_pii`, `filtre_sensible`, `journal`, `modeles_locaux`, `outils`, `problemes_texte`, `reseau`, `routeur_gemini`, `routeur_nim`, `securite` |
| `routeur_gemini.py` | `chemins`, `journal`, `securite` |
| `routeur_libre.py` | `config`, `journal`, `routeur_tor` |
| `routeur_nim.py` | `chemins`, `config`, `journal`, `routeur_gemini` |
| `routeur_tor.py` | `chemins`, `journal` |
| `sauvegarde_donnees.py` | `journal` |
| `sbom.py` | `config`, `journal` |
| `securite.py` | — |
| `serveur_local.py` | `chemins`, `journal` |
| `sigma_demande.py` | `config`, `interface`, `journal`, `reseau`, `serveur_local`, `theme` |
| `skills.py` | `chemins`, `permissions` |
| `theme.py` | — |
| `transitions.py` | — |
| `verif_windows.py` | `apps_controle`, `calcul`, `journal`, `markdown_vue`, `maths_numworks`, `securite` |
| `verificateur.py` | — |
| `verifier_version.py` | `journal` |
| `voix.py` | `journal`, `reseau` |
| `web.py` | `audit_reseau`, `filtre_sensible`, `reseau` |
| `widgets_ui.py` | `langue`, `theme` |
| `sigma.pyw` | `audit_reseau`, `barre_disposition`, `barre_envoi`, `barre_peinture`, `barre_reponse`, `barre_voix`, `calcul`, `colab_sigma`, `config`, `demarrage`, `diagnostic`, `en_fond`, `en_ligne`, `fenetre_cloud`, `fenetre_maj`, `fenetre_modes`, `fenetre_reglages`, `filtre_pii`, `filtre_sensible`, `generation_en_ligne`, `interface`, `journal`, `lancement`, `langue`, `markdown_vue`, `memoire_obsidian`, `packs`, `palette`, `pseudonymisation`, `reseau`, `routeur_libre`, `routeur_nim`, `serveur_local`, `sigma_demande`, `theme`, `transitions`, `voix`, `web` |

## Règles de dépendance

- Les modules `barre_*` sont des mixins de `Sigma` : une méthode n'existe que dans
  un seul (vérifié par `tests_architecture.py`).
- Ils n'importent jamais `sigma.pyw`. Un état global de ce fichier se lit par une
  méthode (exemple : `self._hors_ligne_force()`). `demander` et `_travailler`
  restent dans `sigma.pyw` parce que les tests les remplacent à cet endroit.
- Les modules « purs » (`outils.py`, `cartes.py`, `devises.py`, `securite.py`,
  `journal.py`, `en_fond.py`, `etapes.py`, `formules.py`, `racines.py`,
  `verificateur.py`, `reseau.py`, `piily_onnx.py`) n'importent
  aucun autre module du dépôt : ils se testent sans interface ni réseau.
  `cles_maj.py` n'importe que `journal.py` (sans Qt ni réseau).
- `filtre_pii.py` appelle `piily_onnx.py` et lit des fichiers par `chemins.py` :
  aucun accès réseau dans le filtre.
- `routage.py` ne dépend ni de Qt ni d'un appel cloud : il décide seul avec des
  fonctions pures (`apps_controle`, `cartes`, `devises`, `outils`,
  `problemes_texte`), `securite.calcul_demesure`, le score ONNX local via
  `filtre_pii`/`filtre_sensible`, et les catalogues `modeles_locaux`,
  `routeur_gemini`, `routeur_nim` (sans requête réseau).
- `en_ligne.py` ne connaît que `filtre_sensible` et `reseau` : il ne parle à aucun
  modèle.
- `routeur_nim.py` s'appuie sur `routeur_gemini.py` pour le quota et la capacité ;
  il ne dépend pas de Qt.
- `serveur_local.py` ne dépend que de `chemins.py` ; il lance `llama-server.exe`
  sur `127.0.0.1`.
- `markdown_vue.py` n'importe pas les modèles de réponse : il reçoit du texte et
  produit des blocs (`bloc_carte`, `formules`) avec `racines.py` et `theme.py`.
- Ombres et rayons viennent de `design.py`.
- Une nouvelle commande `/` s'ajoute dans `palette.COMMANDES`, avec sa traduction
  dans `langue.py`.
- Le réseau passe uniquement par `urllib` (ou `ddgs` dans `web.py`, déclaré dans
  `audit_reseau.py`). `tests_audit.py` refuse `requests`, `httpx`, `aiohttp`,
  `urllib3` et `websockets`.

## Journal : la règle

Chaque ligne de `sigma.log` est un objet JSON avec `timestamp`, `trace_id`,
`module`, `latence_ms`, `provider`, `modele`, `tokens_in`, `tokens_out` et
`erreur` (plus `niveau`, `evenement` et les champs courts du contexte).
On n'écrit jamais de question, de réponse, de message d'exception ni de clé. Utiliser
`journal.exception("contexte_fixe", exc)` et `journal.evenement(nom, champ=valeur)`.
`journal.nouveau_trace()` ouvre une trace pour une requête ; `journal.console()`
écrit le texte des scripts CLI et diagnostic (les 17 `print()` sont remplacés).
Aucun module n'utilise `print()` ; `tests/test_observabilite.py` le vérifie.
`audit_reseau.py` note les connexions sortantes (hôte, heure, taille) sans contenu
et avec une chaîne de hachage.

## Vérifier

    python -m ruff format --check .
    python -m ruff check .
    python -m mypy
    python evals/eval_runner.py --check-regression
    python -m coverage run -m unittest tests_assistant tests_architecture tests_entreprise tests_audit
    python -m coverage report --show-missing --fail-under=65

mypy vérifie en mode strict les modules cœur listés dans `[tool.mypy]` de
`pyproject.toml`. Les autres modules seront ajoutés progressivement.

La CI (`.github/workflows/ci.yml`) lance ces contrôles sur chaque push et chaque
pull request : lint et format ruff, vérification AST, scan gitleaks et tests.
Le détail de la CI est dans `CHANGELOG.md` (section Unreleased).

## Dette restante

- Beaucoup de `except Exception: pass` ne sont pas encore journalisés.
- La disposition à plat à la racine : un vrai paquet `sigma/` demande d'adapter en
  même temps l'installateur, la mise à jour et le build.
- Les mixins partagent encore tout l'état de `Sigma` : l'étape suivante est un objet
  « conversation » indépendant de Qt.
- Le contrat d'imports couvre les modules du dépôt, pas les bibliothèques tierces
  (Qt, `cryptography`, `numpy`, `sympy`…).
- Pas de déploiement MSI ni de stratégie de groupe ; `Sigma.exe` est signé
  Authenticode et signé Ed25519 dans les notes de release.
