# Feuille de route Gemma

État au 16 décembre 2026. La version 5.4 est publiée ; la 5.5 est prête (non publiée).

Les notes sont **estimées**, pas mesurées. Elles restent des projections.

| Version | Contenu principal | Note estimée / 100 |
| --- | --- | --- |
| 5.3 | Corrections, ergonomie, MCP local et vérification SHA-256 des mises à jour | — |
| 5.4 | MCP distant (HTTPS strict, liste blanche d'hôtes) et accueil guidé | — |
| 5.5 | Documents (.txt, .md, .pdf, .docx) et skills locales, contenus lus traités comme non fiables | — |
| 5.6 | Quatre modes : Agent borné, Apprentissage, Coding restreint à un dossier, Entreprise simple via `C:\ProgramData\Gemma\entreprise.json` ; aiguilleur Python amélioré | — |
| 5.7 | Passage conditionnel en Rust si les tests le justifient, avec secours Python et parité sur corpus | 83 |
| 5.8 | Mises à jour signées (minisign / cosign), dépendances figées + SBOM, bac à sable Windows, tests d'attaque en CI et revue externe | 86–87 |
| 5.9 | Rotation et révocation des clés, repli vérifié de `.sauvegarde/`, diagnostic `gemma --verif`, provenance SLSA et tests de migration depuis 5.2 | 87–88 |
| 6.0 | Serveur d'équipe auto-hébergé séparé (`gemma-serveur`), OIDC + mTLS, relais MCP/modèles et journal d'audit chaîné, avec mode solo conservé | 88–89 |

## Points de vigilance

- **5.7 (Rust)** : fixer le critère de décision avant de coder (par exemple un gain de latence ou de mémoire au-dessus d'un seuil sur le corpus). Sinon, rester en Python.
- **5.8** : version lourde (signature, dépendances figées, SBOM, bac à sable, tests d'attaque, revue externe). Elle peut demander deux versions.
- **5.9** : la révocation des clés dépend de la signature livrée en 5.8.
- **5.6 (Entreprise)** : `entreprise.json` doit être modifiable uniquement par un administrateur, même sans serveur.
- **6.0** : le serveur est séparé du client. Le mode solo reste le défaut.

## Règles du projet

- Local par défaut, filtre sensible, licence MIT.
- Pas de pousser ni de publier sans accord.
- Ne pas promettre de gain chiffré sans mesure.
