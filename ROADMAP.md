# Feuille de route Sigma

État au 18 décembre 2026. Les versions 5.5, 5.6 et 5.7 sont publiées.

Les notes sont **estimées**, pas mesurées. Elles restent des projections.

| Version | Contenu principal | Note estimée / 100 |
| --- | --- | --- |
| 5.3 | Corrections, ergonomie, MCP local et vérification SHA-256 des mises à jour | — |
| 5.4 | MCP distant (HTTPS strict, liste blanche d'hôtes) et accueil guidé | — |
| 5.5 | Publiée : documents (.txt, .md, .pdf, .docx) et skills locales, contenus lus traités comme non fiables | — |
| 5.6 | Publiée : quatre modes (Agent borné, Apprentissage, Coding restreint à un dossier, Entreprise simple via `C:\ProgramData\Sigma\entreprise.json`) et aiguilleur Python amélioré | — |
| 5.7 | Publiée : fiabilisation, en Python seulement : nombres en lettres dans les devises, durcissement des modes (agent, coding, apprentissage, entreprise), dernière barrière du filtre sur les messages système, messages d'erreur et documentation ; aucune dépendance ajoutée | — |
| À décider | Passage en Rust : seulement si un benchmark chiffré montre un gain réel, avec secours Python et parité sur corpus | 83 |
| 5.8 | Mises à jour signées (minisign / cosign), dépendances figées + SBOM, bac à sable Windows, tests d'attaque en CI et revue externe | 86–87 |
| 5.9 | Rotation et révocation des clés, repli vérifié de `.sauvegarde/`, diagnostic `sigma --verif`, provenance SLSA et tests de migration depuis 5.2 | 87–88 |
| 6.0 | Serveur d'équipe auto-hébergé séparé (`sigma-serveur`), OIDC + mTLS, relais MCP/modèles et journal d'audit chaîné, avec mode solo conservé | 88–89 |

## Points de vigilance

- **Rust** : aucune mesure n'a été faite en 5.7, donc rien n'est décidé. Fixer le critère avant de coder (par exemple un gain de latence ou de mémoire au-dessus d'un seuil sur le corpus). Sinon, rester en Python.
- **5.8** : version lourde (signature, dépendances figées, SBOM, bac à sable, tests d'attaque, revue externe). Elle peut demander deux versions.
- **5.9** : la révocation des clés dépend de la signature livrée en 5.8.
- **5.6 (Entreprise)** : fait, avec un contrôle des droits par `icacls`. À essayer sur une vraie machine Windows avant publication.
- **5.7** : fait, y compris les nombres écrits en lettres. À refaire sur une vraie machine Windows : le contrôle des droits (`icacls`) de `entreprise.json` et le rendu de la barre.
- **Entreprise** : `en_ligne: false` interdit l'envoi aux modèles en ligne et la recherche web de l'agent ; la recherche web ordinaire suit le réglage « Web ». À trancher avec les utilisateurs d'entreprise.
- **6.0** : le serveur est séparé du client. Le mode solo reste le défaut.

## Règles du projet

- Local par défaut, filtre sensible, licence MIT.
- Pas de pousser ni de publier sans accord.
- Ne pas promettre de gain chiffré sans mesure.
