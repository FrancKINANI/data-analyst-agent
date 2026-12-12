# Responsabilités des composants — v0.1 (validée)

> **Statut : référence validée le 2026-12-12 par le porteur du projet.** Une
> responsabilité sans limite explicite devient une responsabilité floue. Chaque
> ligne indique aussi ce que le composant **ne doit pas** faire.

## Légende

`livré` = existe et testé · `partiel` = existe incomplètement · `prévu` = conçu,
non construit.

## Experience Layer

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| API FastAPI | exposer découverte, analyse, conversation, monitoring | calculer un chiffre, écrire en base | orchestration, registre | HTTP/JSON | livré |
| Application Next.js | afficher réponses, preuves, traces, états | recalculer, filtrer ou agréger côté client | API | HTTP/JSON | prévu |
| Monitoring UI | rendre runs, spans, coûts, erreurs lisibles | modifier un run | API monitoring | HTTP/JSON | prévu |

## Agent Orchestration Layer

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| Runner | exécuter des étapes typées, router, reprendre, budgéter | connaître un domaine, décider de la sémantique métier | étapes, store, télémétrie | `StepOutcome` | livré |
| `resolve_followup` | réécrire une question de suivi en question autoportante | inventer une période, produire des paramètres | LLM, mémoire conversationnelle | texte réécrit | livré |
| `interpret_question` | transformer une question en paramètres validés | écrire du SQL, calculer un montant | LLM, schéma du pack | `PeriodsRequest` / `Clarification` | livré |
| Sélection de capacité | choisir l'outil ou l'analyse adaptée | exécuter un outil non autorisé | registre, semantic layer | catalogue fermé validé | **livré** — catalogue fermé sélectionnable |
| Planificateur général | décomposer une question non couverte | générer du SQL exécuté sans validation | outils, niveau 2 | plan | prévu |
| Vérificateur | contrôler cohérence et preuve avant restitution | modifier un résultat sans le signaler | traces, réconciliation | verdict | prévu |

## Data Intelligence Layer

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| Registre de sources | déclarer sources, tables autorisées, mesures, vocabulaires | découvrir des objets non déclarés | packs | `DataSource`, `ToolSpec` | livré |
| Introspection de schéma | lire tables, colonnes, types, clés d'une source autorisée | lire des lignes métier, scanner tout le serveur | registre, PostgreSQL | métadonnées | prévu |
| Linter SQL | refuser écritures, multi-instructions, tables hors allowlist | garantir seul l'absence d'écriture | allowlist de la source | accepter/refuser | livré (lexical) |
| Exécution PostgreSQL | appliquer `READ ONLY`, timeout, plafond, trace | exposer la chaîne de connexion | DSN, linter | `ToolResult` | livré |
| Outils Olist | calculer les indicateurs approuvés | accepter un filtre hors vocabulaire | source, schema | `ToolResult` | livré (4 outils) |
| Analyse US1 | comparer deux périodes, réconcilier, rédiger | utiliser un mois incomplet sans le signaler | outils, définitions | comparaison | livré |
| Analyse US2 | décomposer par catégorie / État | perdre des lignes non classées | outils | décomposition | **livré** — réconciliation au centime, seau inconnu conservé, mois complets |
| SQL généré contrôlé | répondre hors outils avec validation renforcée | exécuter sans AST ni rôle dédié | linter renforcé, rôle PG | `ToolResult` | prévu |

## Enterprise Knowledge Layer

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| Catalogue de données | décrire les objets physiques et leurs relations | définir une règle métier | introspection, packs | entités, colonnes, clés | partiel — introspection livrée |
| Semantic layer | définir indicateurs, dimensions, grains, filtres, statuts | stocker des documents | propriétaire métier | définition versionnée | partiel — registre livré |
| Base documentaire | ingérer, indexer, citer, versionner | fournir un chiffre, exécuter une instruction | stockage, permissions | passages cités | prévu |
| Glossaire | aligner les termes métier et synonymes | remplacer une définition exécutable | semantic layer | entrées | prévu |

## Verification & Evaluation Layer

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| Tests | verrouiller contrats, sécurité, domaine | dépendre du réseau ou d'une clé | code | pytest | livré |
| CI | exécuter unitaires et intégration | déployer sans cible | GitHub Actions | workflow | livré |
| Réconciliation | vérifier sommes, couverture, contributions | masquer un écart | résultats, définitions | écart | partiel |
| Évaluation | mesurer justesse, groundedness, latence, coût | noter une réponse sans vérité terrain | jeu de référence | scores | **livré** — harnais automatisé, oracle SQL, seuils CI |
| Jeu de référence | fournir questions et résultats attendus | contenir des données réelles non maîtrisées | données de test | corpus | **livré** — 7 cas KPI/US2 + 2 cas comportement, tolérance 0.01 BRL |

## Security & Governance

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| Lecture seule | rendre l'écriture impossible côté serveur | dépendre du linter | PostgreSQL | rôle / transaction | livré (transaction) |
| Hygiène des secrets | lire l'environnement, assainir traces et erreurs | lire `.env` | environnement | `sanitize` | livré |
| Rôle PostgreSQL dédié | limiter les privilèges, séparer ingestion et lecture | réutiliser le rôle d'administration | PostgreSQL | grants | prévu |
| Authn / authz API | principal statique local, isolation tenant/user, rôles | confondre authentification et permissions | variables serveur | `Principal` / politique | livré localement (ADR-015) |
| Permissions documentaires | limiter l'accès aux documents | indexer sans contrôle d'accès | base documentaire | ACL | prévu |
| Audit | conserver qui a demandé quoi, avec quelles preuves | stocker des secrets | runs, spans | journal | partiel |

## Sources

| Composant | Responsabilité | Ne doit pas | Dépend de | Contrat | Statut |
|---|---|---|---|---|---|
| Pack Olist | déclarer le domaine, ses outils et ses limites | être connu du cœur | core | `packs/olist/` | livré |
| Pack PMO (futur) | prouver l'extensibilité sans toucher au cœur | réutiliser les tables Olist | core | `packs/pmo/` | prévu |
| Autres sources | bases, fichiers, APIs | contourner le registre | connecteurs | `DataSource` | prévu |
