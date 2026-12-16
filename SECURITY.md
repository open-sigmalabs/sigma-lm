# Politique de sécurité

## Versions prises en charge

Seule la dernière version publiée reçoit des correctifs de sécurité.

| Version | Prise en charge |
|---|---|
| 5.5.x (dernière version) | Oui |
| Plus ancienne que 5.5 | Non |

## Signaler une vulnérabilité

**Ne pas ouvrir d'issue publique pour une faille de sécurité.**

Utilise le rapport privé de GitHub :

1. Ouvre l'onglet **Security** du dépôt : https://github.com/Simonc44/gemma/security
2. Clique sur **Report a vulnerability** (*Signaler une vulnérabilité*).
3. Décris le problème dans le formulaire privé.

Lien direct : https://github.com/Simonc44/gemma/security/advisories/new

Un rapport utile contient :

- la version de Gemma et de Python, et la version de Windows ;
- les étapes pour reproduire le problème ;
- le résultat obtenu et le résultat attendu ;
- l'impact possible (fuite de donnée, exécution de code, etc.) ;
- une preuve ou un exemple de code, si possible ;
- une piste de correction, si tu en as une.

**Délais.** Le dépôt est maintenu par une seule personne, sans équipe de sécurité
et sans programme de prime. Objectif : accusé de réception sous 7 jours ouvrés.
Aucun délai de correction n'est garanti.

**Divulgation coordonnée.** Merci de ne pas publier les détails avant qu'un
correctif ou une version atténuée soit disponible. Le rapport et la correction
sont discutés dans l'avis de sécurité privé. Le nom du rapporteur est cité dans
l'avis publié, sauf demande contraire.

## Périmètre

Sont dans le périmètre :

- le stockage de la clé API NVIDIA (`securite.py`) et son enveloppe ;
- le filtre de données personnelles (`filtre_sensible.py`, `filtre_pii.py`) et tout
  contournement qui envoie une donnée personnelle vers un service en ligne ;
- le client MCP (`mcp.py`) : commandes locales lancées, serveurs distants HTTPS, liste
  blanche d'hôtes, redirections, certificats TLS, accord obligatoire, liste blanche
  d'outils, journal sans jeton ;
- les documents joints (`documents.py`) : extraction du texte (.txt, .md, .pdf, .docx),
  limites de taille, archives DOCX piégées, isolation du contenu non fiable dans le prompt,
  absence d'action déclenchée par un document, exclusion de l'historique et de `Memoire/` ;
- les skills locales (`skills.py`) : une skill ne doit jamais lever le filtre, l'accord MCP,
  la confirmation d'envoi en ligne ni les règles système ;
- l'envoi de données vers NVIDIA ou la recherche web sans action de l'utilisateur ;
- la mise à jour automatique (`mise_a_jour.py`) : hôtes autorisés, chemins,
  archives, empreinte SHA-256, remplacement de fichiers ;
- l'exécution de code ou de commandes locales (calculs, contrôle d'applications,
  capture d'écran, presse-papiers) ;
- l'affichage de contenu non fiable (Markdown, réponses web) et l'injection de
  HTML ou de commandes ;
- l'accès aux notes locales (`Memoire/`) et aux fichiers du poste.

Ne sont pas dans le périmètre :

- la qualité ou l'exactitude des réponses du modèle, sauf si elles entraînent un
  problème de sécurité ;
- un accès local qui suppose déjà une session Windows ouverte ou des droits
  administrateur ;
- les failles des services tiers (LM Studio, NVIDIA, DuckDuckGo, Wikipédia) et des
  dépendances : signale-les à leur éditeur ;
- les données que l'utilisateur choisit d'envoyer lui-même à un modèle en ligne
  après confirmation.

## Comportement attendu du produit

Ces points sont des choix de conception, pas des failles :

- En mode « Automatique », une question sans donnée personnelle détectée part vers
  un modèle NVIDIA. Le filtre est heuristique : il peut manquer une donnée.
- NVIDIA (essai) conserve les échanges envoyés. Le mode « Jamais » et `/local`
  gardent tout en local.
- Les mises à jour ne sont pas signées : une empreinte SHA-256 lue dans la release est
  vérifiée avant extraction, mais la confiance repose sur le compte GitHub `Simonc44`.
- Le modèle local `piily-small` est heuristique : il peut manquer une donnée ou signaler
  un nom public. C'est le seul détecteur : s'il est absent ou désactivé, aucune donnée
  n'est détectée et le filtre ne bloque plus aucun envoi.
- Les appels MCP locaux lancent un processus choisi par l'utilisateur, après confirmation
  explicite. Les appels MCP distants envoient l'outil et ses arguments, après confirmation
  explicite, uniquement à un hôte HTTPS de `hotes_autorises`. Les jetons lus dans les
  variables d'environnement ne sont ni journalisés ni affichés. L'utilisateur est
  responsable des serveurs qu'il configure dans `mcp.json`.
- Un document joint reste une donnée non fiable : le modèle peut quand même être influencé
  dans le texte de sa réponse par une phrase piégée (l'isolation réduit ce risque, elle ne
  l'élimine pas), mais Gemma ne lance ni commande, ni outil MCP, ni recherche web à cause
  de lui. Un envoi en ligne d'un document demande toujours une confirmation, même en mode
  « Automatique ». Les skills sont écrites par l'utilisateur ; elles ne sont pas un moyen
  d'exécuter quoi que ce soit.
- L'accueil guidé ne fait aucun appel réseau et le mode local reste le choix par défaut.
- Le modèle local et les notes restent sur la machine ; `Memoire/` et `.env` ne
  sont jamais versionnés.

## Mesures déjà en place

- Filtre de données personnelles à trois points du parcours, épuration de
  l'historique avant envoi (`filtre_sensible.epurer`) : modèle ONNX local `piily-small`
  seul (révision figée, SHA-256 vérifié par `installer_filtre.py`). Sans modèle installé
  ou activé, rien n'est filtré. Les règles par expressions régulières et les mots privés
  ont été retirés.
- Clé API stockée chiffrée : ML-KEM-1024 (FIPS 203), HKDF-SHA256, AES-256-GCM,
  clé ML-KEM scellée par DPAPI, préfixe `pq:`.
- Mise à jour limitée à HTTPS vers les hôtes GitHub, archive refusée sans
  `gemma.pyw` ou sans empreinte SHA-256 valide, sauvegarde dans `.sauvegarde/`.
- MCP local en stdio et distant en HTTPS : aucun serveur lancé au démarrage, accord
  explicite avant chaque appel, liste blanche d'outils par serveur, liste blanche d'hôtes
  et redirections contrôlées, certificats TLS vérifiés, réponse limitée à 200 Ko, jeton
  jamais journalisé, journal local `mcp_journal.jsonl`.
- Documents : 10 Mo et 20 000 caractères au plus, fichiers chiffrés ou corrompus refusés,
  archive DOCX lue sans extraction sur disque (seul `word/document.xml` est lu, taille
  décompressée et taux de compression limités, DTD et entités XML refusées), PDF lu par
  QtPdf, texte isolé par des balises à jeton aléatoire, filtre de données personnelles
  appliqué au texte extrait.
- Calculs dans un processus séparé, plafond de 15 s.
- `.gitignore` exclut `.env`, `Memoire/`, `.venv/`, `.sauvegarde/`, `modele_pii/`,
  `mcp.json`, `mcp_journal.jsonl`, `skills/` et les logs.
- Suite de tests (163 tests) lancée par la CI GitHub à chaque envoi sur `main`.

## Bonnes pratiques pour l'utilisateur

- Ne pas mettre de données personnelles dans une question envoyée en ligne.
- Garder le mode « Jamais » ou « Demander à chaque fois » pour un usage sensible.
- Ne pas partager le dossier `Memoire/`, le fichier `.env` ni une capture d'écran
  qui les contient.
- Mettre à jour vers la dernière version publiée.
