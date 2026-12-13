# Roadmap d’architecture

Cette roadmap sépare les critères initiaux, les capacités effectivement livrées
et le reste du périmètre visé. Les statuts canoniques figurent dans
[implementation-status.md](implementation-status.md). Une tranche livrée ne
signifie pas que toute la capacité cible est terminée. Aucun jalon n’autorise à
lui seul l’activation de nouvelles capacités.

## Incréments

### 0 — Fondation — critères de fondation livrés; extensions restantes

- **Critères initiaux :** pipeline Olist/PostgreSQL, cœur et API, orchestration,
  tests/CI et garde-fous; critères remplis par les migrations, outils, tests et
  workflow CI présents.
- **Livré :** ingestion/transformation Olist, API, outils analytiques initiaux,
  orchestration typée, mémoire, télémétrie et CI Python/frontend/PostgreSQL.
- **Extensions restantes :** rôle PostgreSQL dédié; exploitation et déploiement
  reproductibles; approfondir les contrôles SQL au-delà du linter lexical.
- **Dépendances/blocages :** données Olist locales pour intégration; rôle dédié
  requis avant ouverture de capacités SQL plus générales.

### 1 — PostgreSQL Query Agent — socle borné livré; preuve des critères partielle

- **Critères initiaux :** introspection des seules tables autorisées sans lire
  les lignes métier; sélection de capacités fermées; refus honnête hors
  couverture; cas couverts/non couverts dans les références. Le SQL de niveau 2
  est explicitement conditionné aux six exigences ADR-005.
- **État des critères :** métadonnées-only, allowlist et sélection fermée sont
  testées. Le critère précis « une question sur une colonne non déclarée
  produit une réponse explicite » n’a pas de preuve dédiée identifiable dans
  les tests actuels; il n’est donc pas déclaré atteint.
- **Livré :** introspection de colonnes/types/clés/commentaires,
  `GET /api/sources/{id}/schema`, catalogue fermé incluant introspection,
  découverte et sélection/validation de capacités.
- **Extensions restantes :** cache/enrichissement du catalogue, estimation du
  coût, davantage de questions hors couverture testées. Un agent capable de
  rédiger et exécuter une requête ad hoc n’est pas livré.
- **Dépendances/blocages :** pour le niveau 2 contrôlé : validation AST,
  rôle PostgreSQL dédié, bornes, tests adverses, évaluation et approbation selon
  ADR-005. Aucune génération SQL du modèle ne s’exécute actuellement.

### 2 — Enterprise Knowledge — prévu

- **Critères initiaux :** ingestion/versionnement, recherche avec citations,
  permissions avant récupération, signalement des contradictions, résistance
  aux instructions hostiles et évaluation de recherche.
- **Livré :** séparation architecturale entre Data Catalog, Semantic Layer,
  mémoire et futur corpus documentaire; aucun RAG.
- **Extensions restantes :** ingestion, indexation, recherche, citations,
  ACL, fraîcheur documentaire et benchmark.
- **Dépendances/blocages :** corpus de référence, identité/permissions et choix
  d’index justifié par une mesure. Ne pas choisir une base vectorielle sans
  corpus et évaluation.

### 3 — Semantic Layer — mesures et dimensions livrées, gouvernance élargie partielle

- **Critères initiaux :** définitions versionnées, génération de contexte,
  validation à l’exécution, exposition API, statut honnête, tests de cohérence.
- **Livré :** registre JSON versionné de mesures et dimensions Olist, formules
  SQL dérivées pour les mesures prises en charge, API `/api/metrics`, refus des
  définitions non implémentées et version citée dans les preuves.
- **Extensions restantes :** processus durable de propriété/approbation,
  gouvernance documentaire et extension multi-domaine. `average_ticket` est
  défini mais ses règles restent ouvertes; `payments_total` validé mais sans
  outil; marge brute et retours indisponibles.
- **Dépendances/blocages :** arbitrages métier pour les définitions incomplètes;
  le catalogue documentaire dépend de cette distinction mais l’inverse non.

### 4 — Analytical Engine — US1/US2 livrés, analyse plus générale partielle

- **Critères initiaux :** comparaison et décomposition, réconciliation,
  conservation des inconnus, restitutions déclaratives sans code exécuté.
- **Livré :** US1 comparaison de revenu; US2 décomposition par catégorie/État,
  seau inconnu, réconciliation et graphiques déclaratifs simples rendus par
  l’interface.
- **Extensions restantes :** autres mesures/dimensions, sélection du parcours
  analytique plus large, couverture des graphiques et vérification indépendante.
  La décomposition indique où la variation se trouve, pas pourquoi.
- **Dépendances/blocages :** définitions sémantiques et jointures au grain
  corrects; de nouveaux parcours nécessitent des tests et références dédiés.

### 5 — Verification & Evaluation — déterministe livré, cadre complet partiel

- **Critères initiaux :** oracle, jeu de référence, seuils bloquants, sécurité,
  groundedness, latence/coût et revue insight.
- **Livré :** oracle SQL indépendant et tests DB pour chiffres, réconciliation,
  preuves et refus; constantes/seuils décrits dans
  [`evaluation_framework.md`](../evaluation_framework.md).
- **Extensions restantes :** vrai modèle en mode opt-in seulement; revue
  humaine non automatisée; notation qualité des insights et mesure de coût
  réelle ne font pas partie du CI.
- **Dépendances/blocages :** PostgreSQL pour tests DB; fournisseur et tarifs
  optionnels pour essai réel; protocole et annotateurs pour évaluation humaine.

### 6 — Interface complète — prototype partiel

- **Critères initiaux :** assistant, tableau de bord, monitoring, états
  d’erreur/chargement/vide/tronqué, preuves visibles et aucun calcul client.
- **Livré :** application Next.js avec vues d'analyse, décomposition,
  monitoring, proxy API, composants de preuve/graphiques, états
  idle/loading/empty/error/truncated, catalogue de capacités et état de santé
  de l'API lus en direct.
- **Extensions restantes :** reprise d'une conversation après rechargement,
  visualisations au-delà du seul type `bar`, export, et parcours d'erreur
  d'authentification explicite.
- **Dépendances/blocages :** contrats API stables; les capacités affichées
  doivent avoir des résultats et preuves fiables.

### 7 — Enterprise Readiness — prévu

- **Critères initiaux :** moindre privilège, refus traçable, déploiement
  reproductible et secrets hors artefacts.
- **Livré :** authentification statique locale, isolation des conversations,
  rôle admin local et budget d’appels selon ADR-015.
- **Extensions restantes :** OIDC, autorisation granulaire, rôle DB dédié,
  permissions documentaires, sources/domaines multiples, sauvegardes, TLS,
  audit/exploitation.
- **Dépendances/blocages :** modèle d’identité et permissions; incréments de
  données et expérience stabilisés; procédure de déploiement documentée.

## Jalons et décisions

| Jalon | Condition de progression | État |
|---|---|---|
| J1 — SQL niveau 2 | Six conditions ADR-005 satisfaites et approuvées | bloqué; génération non activée |
| J2 — RAG | Corpus réel, jeu de questions, mesure du rappel et précision des citations | bloqué; retrieval non livré |
| J3 — Multi-agent | Seuils ADR-003 mesurés pour routage, planification, vérification, latence et coût | option conditionnelle, aucun orchestrateur multi-agent requis |
| J4 — Frontend complet | Parcours API couverts de bout en bout avec preuves et erreurs | partiel |
| J5 — Multi-domaine | Second pack sans modification du cœur | non démarré |

Les statuts et preuves détaillés sont dans [la référence d’implémentation](implementation-status.md).
