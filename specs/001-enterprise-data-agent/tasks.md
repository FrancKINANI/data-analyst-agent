# Tâches : agent d’intelligence des données d’entreprise

**Entrée** : documents de conception de specs/001-enterprise-data-agent/  
**Prérequis** : spec.md, plan.md, research.md, data-model.md  
**Tests** : harnais pytest livré le 2026-12-11 (T017–T020) ; les critères de validation manuelle restent dans quickstart.md.

**Périmètre** : cette liste trace le premier incrément Olist et ses extensions
livrées jusqu'au 2026-12-16 (dont la phase 9, feature 003, et la feature 004 de
fiabilité des suivis) ; elle ne représente pas l’ensemble des travaux de la
vision de l’espace conversationnel de science des données. Les exigences produit
FR-011 à FR-017 restent futures et sont séquencées dans
[`docs/architecture/architecture-roadmap.md`](../../docs/architecture/architecture-roadmap.md).
La section « Backlog restant au 2026-12-16 » reprend les travaux que
`implementation-status.md` et la roadmap déclarent non livrés : elle existe pour
que cette liste ne donne pas l’impression d’un périmètre terminé.
Ne pas déduire leur livraison de tâches cochées dans les phases historiques.

## Phase 1 : préparation commune

**But** : rendre les règles du modèle Olist assez solides pour l’analyse.

- [x] T001 [P] Mettre à jour le chargement de product_category pour conserver les catégories de produits sans traduction dans src/pipeline/sql/transform.sql
- [x] T002 Aligner les requêtes de référence de docs/schema.md sur l’indicateur approuvé (prix produit, fret séparé, annulations exclues) et documenter les catégories non traduites
- [x] T003 [P] Produire et examiner le rapport de qualité Olist via src/pipeline/profile_olist.py et consigner les anomalies validées dans docs/data_quality_report.md

## Phase 2 : fondations analytiques

**But** : fournir une couche SQL bornée et traçable avant les parcours agent.

- [x] T004 Définir et documenter l’indicateur approuvé par l’utilisateur dans docs/metrics/revenue.md
- [x] T005 Créer l’accès PostgreSQL analytique en lecture seule dans src/agent/core/postgres.py
- [x] T006 Valider les requêtes et borner les tables, la durée et le volume de résultats dans src/agent/core/guard.py et src/agent/core/postgres.py
- [x] T007 Créer le contexte du schéma et les règles de grain Olist dans src/agent/packs/olist/schema.py
- [x] T007b Fournir la découverte des sources de données multi-provider (registre src/agent/core/registry.py, outils src/agent/core/discovery.py) pour ne pas figer l’agent sur PostgreSQL
- [x] T007c Séparer le cœur générique (src/agent/core/) des packs de domaine (src/agent/packs/), documenté par ADR-009 et docs/security.md
- [x] T007d Fournir l’orchestration maison (étapes typées, routage, budget de tentatives, reprise SQLite) et la télémétrie locale (spans JSONL, assainissement des secrets) dans src/agent/core/orchestration/ et src/agent/core/telemetry/, documenté par ADR-011

## Phase 3 : US1 — Comparer les revenus (P1)

**But** : répondre à une question comparative de bout en bout avec des valeurs reproductibles.

**Vérification indépendante** : comparer une réponse à la requête de référence décrite dans quickstart.md pour les mêmes périodes et filtres.

- [x] T008 [US1] Interpréter l’indicateur, les périodes et les filtres dans src/agent/packs/olist/workflows/interpret_question.py (sortie JSON validée contre le domaine ; clarification demandée plutôt que devinée)
- [x] T009 [US1] Générer, valider et exécuter la requête de comparaison mensuelle dans src/agent/packs/olist/workflows/revenue_change.py
- [x] T010 [US1] Calculer les variations absolue et relative sans inclure les mois incomplets comme périodes complètes dans src/agent/packs/olist/analysis/period_comparison.py
- [x] T011 [US1] Présenter les valeurs, la définition, les filtres et les limites dans src/agent/packs/olist/workflows/revenue_change.py
- [x] T012 [US1] Exposer le parcours US1 par une API FastAPI dans src/api/main.py : `/api/health`, `/api/sources`, `/api/sources/{id}`, `/api/capabilities`, `/api/metrics`, `/api/revenue/compare`, `/api/ask` ; sans clé de modèle, `/api/ask` répond **503** (et non plus 501)
- [x] T008b [US1] Résoudre les questions de suivi à partir de l'historique (réécriture autoportante) dans src/agent/packs/olist/workflows/resolve_followup.py, selon ADR-013 — livré avec T024–T026
- [x] T008c [US1] Créer la mémoire de conversation (tours structurés, résumé de session, thread_id) dans src/agent/core/conversation/ — résumé **branché depuis T030**
- [x] T012c [US1] Construire l'écran de supervision de l’interface (liste des exécutions, chronologie, SQL, indicateurs) selon docs/ui.md et ADR-014 — `web/src/app/monitoring`
- [x] T012b [US1] Construire l’interface Next.js + React + TypeScript (Tailwind) consommant cette API, selon docs/ui.md — `web/`, écrans `/` et `/drivers`

## Phase 4 : US2 — Décomposer les facteurs (P2)

**But** : montrer où la variation descriptive s’est produite.

**Vérification indépendante** : les montants par catégorie/État réconcilient le total de période sous la même définition.

- [x] T013 [US2] Calculer les contributions par catégorie, en préservant les catégories non traduites, dans src/agent/packs/olist/analysis/revenue_drivers.py (outil `get_dimension_distribution`, seau « catégorie inconnue » jamais supprimé)
- [x] T014 [US2] Calculer les contributions par État client sans multiplier les lignes d’articles : jointure `orders → customers` 1:1, agrégation préalable des lignes d'article
- [x] T015 [US2] Rendre les segments triés et expliciter la différence entre décomposition et causalité dans src/agent/packs/olist/workflows/revenue_drivers.py
- [x] T016 [US2] Ajouter les visualisations de comparaison et de contributions dans l’interface Next.js (voir docs/ui.md : règle de choix graphique/texte et badge de preuve) — rendu `bar` ADR-012 dans `web/src/components/bar-chart.tsx`

## Phase 5 : tests automatisés et CI

**But** : rendre l'acquis vérifiable automatiquement avant toute nouvelle fonctionnalité.

- [x] T017 [P] Poser le harnais pytest (`pyproject.toml`, `tests/conftest.py`) : faux client LLM, saut explicite des tests `db` sans `OLIST_TEST_DSN`
- [x] T018 [P] Écrire les tests unitaires du cœur et de l'US1 dans `tests/` : linter, périodes, interprétation, vocabulaires, télémétrie, runner/store, API
- [x] T019 [P] Écrire les tests d'intégration PostgreSQL (transaction READ ONLY, plafond de lignes, couverture) et un jeu de données reproductible dans `tests/fixtures/seed_olist.sql`
- [x] T020 [P] Exécuter tout à chaque push et pull request dans `.github/workflows/ci.yml` : unitaires (Python 3.12 et 3.13), puis intégration PostgreSQL 16

## Phase 6 : mémoire de conversation et traçage LLM

**But** : passer de la question isolée à l'analyse par enchaînements (ADR-013), sans zone aveugle dans les traces (ADR-014).

- [x] T021 [P] Écrire d'abord les tests de la mémoire (`tests/test_conversation_store.py`) : index et ordre des tours, historique borné, isolation des threads, persistance, résumé
- [x] T022 [P] Écrire d'abord les tests de la réécriture (`tests/test_resolve_followup.py`) : prompt depuis l'historique, réécriture valide, déclin sur échec ou sortie vide, pas d'appel au modèle sans historique, interprétation de la question réécrite
- [x] T023 [P] Écrire d'abord les tests de la span LLM (`tests/test_llm_tracing.py`) : modèle, statut, durée, aucun prompt ni secret écrit
- [x] T024 Implémenter `core/conversation/` (store SQLite : tours structurés, bornés, isolés) et `packs/olist/workflows/resolve_followup.py`
- [x] T025 Brancher `thread_id` sur `POST /api/ask`, ajouter `GET /api/conversations/{thread_id}` et `TracedLLM` dans `QuestionInterpreterStep`
- [x] T026 Vérifier en réel avec NVIDIA NIM : suivi réécrit et exécuté, `llm.complete_json` identifie le modèle, aucun secret dans les artefacts

## Note d’exécution — Phase 2 (2026-12-11)

- `src/agent/core/` : registre déclaratif, linter SQL (allowlist **par source**),
  exécution `READ ONLY` avec `statement_timeout` à 10 s et plafond de 500 lignes
  appliqué côté SQL, découverte. Aucun nom de domaine dans ce paquet (ADR-009).
- `src/agent/packs/olist/` : schéma, source déclarée, 4 outils du contrat ADR-006.
- Trace conforme à ADR-006, enrichie d’un champ `provider` (extension nécessaire
  au multi-provider).
- Limite assumée du linter : analyse lexicale, pas syntaxique. La garantie
  d’absence d’écriture vient de la transaction `READ ONLY`, pas du linter.
- Sécurité et secrets : `docs/security.md`.
- Extensibilité vérifiée : ajout d’une seconde source (`staging_postgres`) sans
  modifier le cœur ; refus croisé des tables entre sources confirmé.
- Vérification du 2026-12-11 : `get_monthly_revenue` reproduit la requête de
  référence sur les 24 mois de couverture, écart 0,00 BRL (SC-001) ; la
  décomposition par État reconstitué le total (écart 0,00) ; les 8 cas de refus
  attendus sont refusés (écriture, table hors périmètre, multi-instructions,
  statut, État, dates inversées, hors couverture, catégorie inconnue).

### Note d’exécution — US1 (2026-12-11)

- `compare_revenue_periods()` réutilise les outils, ne calcule aucun montant lui-même
  hors agrégation, et produit une réponse qui énonce valeur, définition, filtres, limites.
- Mois incomplets : détectés via `(année, mois)` et **exclus du total comparable**
  (le total affiché reste visible). Base à zéro → variation relative `None`, jamais 0 %.
- Vérifié : T1 2017 → T1 2018 = 733 398,94 → 2 764 402,78 BRL (+276,93 %),
  **écart 0,0000 BRL** avec la requête de référence SQL ; période tronquée
  (2017-01-15 → 2017-03-31) : janvier exclu du comparable (613 300,67 vs 719 451,41).
- Le parcours s’exécute comme `Step` d’orchestration : statut `done`, spans
  `step.revenue_comparison` et `run` écrites.
- T008b/T008c (questions de suivi, mémoire de conversation) étaient encore
  ouverts à cette date ; ils sont **livrés depuis** (ADR-013, phase 6
  ci-dessous). Cette note est conservée pour l’historique, pas comme état courant.

### Note d’exécution — API (2026-12-11)

- `src/api/main.py` : l’API ne calcule rien, elle sérialise les `ToolResult` et
  filtre les secrets (`sanitize`) avant réponse.
- Vérifié en HTTP : `/api/revenue/compare` retourne 733 398,94 → 2 764 402,78 BRL,
  +276,93 %, deux traces `olist_postgres`, zéro avertissement sur des périodes
  complètes ; `/api/health` 200, `/openapi.json` 200.
- Codes d’erreur vérifiés : dates inversées et statut inconnu → 422, source
  inconnue → 404, `/api/ask` sans clé → **503** (explicite, pas de simulation de compréhension).
- Correction au passage : la détection de mois partiel comparait `end.day != 1`
  au lieu du dernier jour du mois, ce qui signalait à tort `2017-03-31`.
- Dépendances ajoutées : `fastapi`, `uvicorn` (src/api/requirements.txt).

### Note d’exécution — interprétation (2026-12-11)

- `src/agent/core/llm/` : contrat `LLM` + client compatible OpenAI (NVIDIA NIM inclus),
  sans SDK (bibliothèque standard). La clé est lue dans l’environnement, jamais journalisée.
- Le modèle ne produit que des paramètres ; `parse_interpretation()` valide dates,
  couverture et statut. Une sortie hors domaine est refusée, pas corrigée.
- Vérifié avec un faux client (déterministe, sans clé) : chaîne complète
  question → périodes → comparaison → réponse (+276,93 %, 2 étapes) ; clarification
  → `needs_input` ; six sorties invalides refusées (hors couverture, statut inconnu,
  dates inversées, date illisible, périodes incomplètes, clarification sans question) ;
  erreur de transport → 3 tentatives puis échec (ADR-007).
- `/api/ask` : **503** explicite sans clé, **422** si la question est trop courte,
  200 avec réponse, preuves et limites quand le modèle est configuré.
- Reste à faire : essai réel contre NVIDIA NIM, qui exige d’exporter la clé
  (jamais lue depuis `.env` par le code).

### Note d’exécution — tests et CI (2026-12-11)

- `pytest` et `httpx` ajoutés dans `requirements-dev.txt` ; configuration dans
  `pyproject.toml` (`pythonpath = ["src"]`, marqueur `db`).
- 157 tests passent contre la base Olist réelle. Aucun ne lit `.env` ni n’appelle
  le réseau : le client LLM est remplacé par un faux client déterministe.
- Deux limites connues sont encodées en `xfail(strict=True)` : alias de CTE
  réutilisé, `EXTRACT(x FROM y)` lu comme une table. Elles n’affectent pas le SQL
  actuel mais bloqueraient du SQL généré par un modèle.
- Défaut corrigé grâce aux tests : un run terminé ou échoué conservait
  `pending_question`, donc la supervision affichait une clarification déjà résolue.
- CI : unitaires Python 3.12 et 3.13 sans base, puis intégration PostgreSQL 16
  chargée avec `src/pipeline/sql/schema.sql` et `tests/fixtures/seed_olist.sql`.
- Déploiement non branché : aucune cible n’existe encore, rien n’est simulé.
- `on_event` remplacé par un `lifespan` FastAPI (dépréciation levée).

### Note d’exécution — mémoire et traçage LLM (2026-12-11)

- Tests écrits avant le code (T021–T023), puis implémentation (T024–T025).
- 157 tests passent contre la base Olist réelle ; 149 sans base, 8 ignorés.
- Réel vérifié (T026) : `compare le revenu du T1 2017 avec le T1 2018` puis
  `et le trimestre précédent ?` → réécriture `compare le revenu du T4 2016 avec
  le T4 2017`, deux tours conservés dans le thread, deux runs distincts.
- Le vrai modèle a décalé les deux périodes d'un trimestre ; une autre lecture
  (« comparer le T4 2017 au T1 2018 ») serait défendable. C'est pourquoi la trace
  garde question originale et réécrite : l'utilisateur peut contester.
- Coût mesuré : ~13 s pour l'interprétation, ~6 s de plus pour la réécriture.
  L'interface devra afficher une progression.
- Résumé de session : stocké et exposé ; génération branchée plus tard (T030,
  `POST /api/conversations/{id}/summary`).

## Phase 7 : couche sémantique et introspection (incréments 1 et 3)

**But** : une seule définition par indicateur, et une découverte du schéma réel
bornée aux sources autorisées (ADR-004, docs/knowledge/semantic-layer.md).

- [x] T027 [P] Créer le registre unique des définitions (`packs/olist/measures.json`, `core/semantic.py`) : statut, version, propriétaire, formule, grain, colonnes requises, filtres, unité, alias ; faire dériver `schema.MEASURES`, `GET /api/metrics`, le prompt et la validation à l'exécution
- [x] T028 [P] Créer l'introspection de schéma bornée (`core/introspection.py`, `GET /api/sources/{id}/schema`) : `pg_catalog` seulement, tables autorisées, SQL constant, plafond et troncature visibles, aucune ligne métier
- [x] T029 Exposer l'introspection comme capacité sélectionnable par le modèle (`core/capabilities.py`) : catalogue fermé, arguments déclarés et validés, refus des capacités inconnues, exécution par une étape d'orchestration tracée
- [x] T030 Brancher la génération du résumé de session (`core/conversation/summary.py`, `POST /api/conversations/{id}/summary`) : prompt borné, champs structurés seulement, échec sans écraser l'ancien résumé

### Note d’exécution — couche sémantique et introspection (2026-12-12)

- Tests écrits avec le code : `tests/test_semantic.py` (source unique, doublons
  d'identifiant et d'alias, statuts, refus à l'exécution, prompt versionné,
  cohérence mesures/outils) et `tests/test_introspection.py` (refus avant
  connexion, métadonnées seules, filtre de table, troncature).
- Suite complète : **186 tests**, dont 175 sans base et 11 `db` exécutés contre
  PostgreSQL. Les deux `xfail` restent les limites connues du linter.
- Vérifié : `/api/metrics` expose 8 définitions, `revenue` en `implemented` v1 avec
  ses trois outils ; `/api/sources/olist_postgres/schema?table=olist.orders`
  renvoie 8 colonnes, clé primaire et clé étrangère, `sql_generated: null`.
- Refus vérifié : « compare la marge brute du T1 2017 et du T2 2017 » renvoie
  `needs_input` avec la raison, **sans appeler le modèle**.
- Statuts corrigés pour rester honnêtes : `payments_total` est `validated` (aucun
  outil), `average_ticket` `defined` (deux questions métier ouvertes).

### Note d’exécution — sélection de capacité et résumé (2026-12-12)

- Le modèle ne fait pas un appel de sélection supplémentaire : il choisit une
  **capacité** dans le même JSON que l'interprétation. Le coût mesuré (~13 s) ne
  double donc pas. Les périodes ne sont exigées que pour `revenue_comparison`.
- Catalogue fermé : `revenue_comparison` (analyse), `describe_schema`
  (inspection), `list_data_sources`, `describe_data_source`, `list_capabilities`.
  Un nom inconnu est refusé avec la liste des choix ; un argument non déclaré
  (ex. `dsn`) est refusé avant exécution ; une table hors allowlist est refusée
  avant toute connexion.
- Vérifié : « quelles colonnes dans olist.orders ? » → `describe_schema`, 8
  colonnes, clé primaire et clé étrangère, `sql_generated: null`, spans `run`,
  `step.interpret_question`, `step.capability` ; la réponse rappelle que seules
  des métadonnées ont été lues.
- Résumé : `POST /api/conversations/{id}/summary` (503 sans clé, 422 sans tour,
  502 si le modèle ne produit rien). Il est conservé via `set_summary`, relu par
  la réécriture des questions de suivi, et tracé comme `llm.complete_json`.
  La génération n'est **pas** déclenchée à chaque tour : elle reste explicite
  pour ne pas ajouter un appel payant à chaque question.
- Suite complète : 219 tests passent contre PostgreSQL.

### Note d’exécution — définitions exécutables (2026-12-12)

- `packs/olist/sql.py` assemble le SQL depuis `measures.json` : formule stricte
  (`SUM(table.colonne)`, `COUNT(DISTINCT table.colonne)`), alias de requête,
  filtre de statut et colonne temporelle lus dans la définition. Une formule non
  exploitable fait échouer le chargement du pack (`validate_formulas`).
- Défaut trouvé par le test de réconciliation : `order_count` (toutes les
  commandes) et la somme des commandes mensuelles (commandes avec ligne
  d'article) différaient de 4 commandes sur 2017. La définition a été précisée :
  une commande sans ligne d'article n'est pas comptée, car elle ne contribue à
  aucun montant. Les deux outils donnent maintenant le même total.
- Vérifié : le SQL mensuel contient `round(SUM(i.price), 2)`,
  `round(SUM(i.freight_value), 2)` et `COUNT(DISTINCT i.order_id)` issus du
  registre ; `SUM(commandes)` mensuel = `get_order_count` sur la même période.
- Suite complète : 233 tests passent contre PostgreSQL.

## Phase 8 : dimensions, US2 et évaluation (incréments 3, 4 et 5)

**But** : versionner les axes d'analyse, décomposer la variation sans perdre la réconciliation, et mesurer au lieu d'espérer.

- [x] T031 [P] Versionner les dimensions (catégorie, État client) dans `packs/olist/dimensions.json` et `core/semantic.py` : colonne, grain, seau inconnu, statut, version, alias
- [x] T032 [P] Outiller l'évaluation : jeu de référence (`tests/fixtures/evaluation_reference.json`), oracle SQL indépendant, tolérances à 0,01 BRL, seuils de latence et de requêtes bloquants en CI
- [x] T033 [US2] Rendre la décomposition sélectionnable : capacité `revenue_drivers` dans le catalogue fermé, champ `dimension` validé par le registre dans l'interprétation, routage `/api/ask` vers l'étape dédiée
- [x] T034 [P] Specs de visualisation déclaratifs (ADR-012) : histogramme de comparaison et de contributions, validés côté serveur, exposés dans `charts` sans exécuter de code
- [x] T035 [P] Mesurer la latence, les jetons et le coût de bout en bout avec le vrai modèle : `tests/test_llm_evaluation.py` (marqueur `llm`, activé à la demande, jamais en CI)
- [x] T036 Exposer les manques d'exposition de l'audit MGH : capacité `order_count`, clarification sur période manquante, `top` choisi par le modèle, tâche d’intégration continue de l’interface et protocole d’expérience bornée — le réessai de validation avec message d'erreur reste non livré (voir backlog)

### Note d’exécution — US2 et évaluation (2026-12-12)

- `POST /api/revenue/drivers` décompose la variation par `category` ou
  `customer_state` ; la décomposition porte sur les **mois complets** uniquement,
  comme le total comparable d'US1.
- Nous ignorons les mois partiels des deux côtés : une décomposition sur des mois
  tronqués ne réconcilierait pas le total.
- Vérifié sur données réelles (T1 2017 → T1 2018) : revenu 733 398,94 →
  2 764 402,78 BRL, décomposition par catégorie **réconciliée à 0,00 BRL**, seau
  « catégorie inconnue » visible (52 518,12 BRL au T1 2018), et par État également
  réconciliée (SP en tête).
- Le texte conclut : « Ce classement décrit où la variation s'est produite ; il
  n'établit aucune causalité. » Aucun écart n'est réparti en silence : un défaut
  de réconciliation est renvoyé avec les deux montants.
- Évaluation : 7 cas KPI/US2, 2 cas de comportement dangereux, un oracle SQL
  indépendant. Les seuils (0,01 BRL, 5 s, 6 requêtes) font échouer la CI.
- Suite complète au 2026-12-13 : **323 tests du serveur dorsal** avec
  `OLIST_TEST_DSN` (3 tests activés à la demande ignorés sans clé de modèle) ;
  **292 tests** sans base, 34 ignorés. **13 tests de l’interface frontale**
  (`npm test`), analyse statique et compilation
  verts.

### Note d'exécution — T042 et T043 (2026-12-14)

- **T042** : les scénarios N1–N3 ont été rejoués sur le vrai fournisseur
  (`nvidia/nemotron-3-ultra-550b-a55b`) et sur Olist complet. Base faible
  (44 518,20 BRL → +1 547,41 %) qualifiée « peu interprétable comme tendance en
  l'état » (`interpretation_reliable` faux) avec `low_base` et `missing_months` ;
  comparaison normale interprétable ; filtre `canceled` seul
  à 8 561,25 → 13 019,73 BRL, **identiques à l'oracle SQL**, définition
  canonique intacte ; dialogue général ancré (trois suggestions exécutables) ;
  question de mesure combinée refusée en `needs_input` sans chiffre inventé.
  Latences 9,1–39,1 s, 13 135 jetons rapportés pour les six appels, aucun réessai. Détail :
  [`docs/validation/e2e-2026-12-14.md`](../../docs/validation/e2e-2026-12-14.md).
- **T043** : deux tests `db` de `tests/test_evaluation.py` comparent désormais
  `canonical_definition`, `formula`, `effective_calculation` et
  `change.qualification` à l'oracle indépendant. Verts sur Olist complet
  (11 tests) et sur la fixture de six commandes (10 verts, 1 ignoré).
- **Captures navigateur réelles** : Chromium (Playwright 1.56) piloté contre
  l'interface servie en production locale et l'API réelle. Cinq écrans :
  dialogue général, réponse analytique, suivi relatif réécrit, graphique,
  supervision remplie. `web/scripts/browser-validation-real.mjs` échoue si une
  suggestion de mesure combinée apparaît ou si les montants du T4 2016 ne sont
  pas rendus.
- Les réponses brutes restent hors dépôt (`data/validation-2026-12-14/`,
  désormais ignoré par Git) : la note versionnée ne contient que les constats.
- Défaut de CI corrigé en chemin :
  `tests/test_api.py::test_ask_defaults_a_missing_period_to_the_full_coverage`
  était marqué `db` mais ne configurait jamais `DATABASE_URL`; il interrogeait
  le socket PostgreSQL par défaut et échouait en `503` sur la CI (d'où l'échec
  du run 49359225333). Il reçoit maintenant la fixture `olist_dsn` comme les
  autres tests de base et repasse, sur Olist complet comme sur la fixture.

### Note d'exécution — feature 004, repli et campagne 2026-12-16

- **Repli modèle** : `LLM_FALLBACK_MODEL` (défaut à cette date
  `nvidia/nemotron-3.5-lightning-30b-a3b`) bascule une seule fois sur 429/5xx,
  panne réseau ou délai ; pas de repli sur 401/403 ni sur réponse invalide. Les
  traces consignent le modèle réellement utilisé, le repli et les erreurs des
  tentatives. Défauts budgétaires rétablis et figés par test :
  `BUDGET_DAILY_CALLS=100`, `BUDGET_DAILY_TOKENS=250_000`,
  `BUDGET_WORST_CASE_TOKENS=8_192`.
- **Résolveur déterministe (D1)** : 37 tests sans réseau, dont le décalage
  honorant une dimension nouvellement nommée.
- **Campagne réelle (D1, repli LLM)** : 36 essais, 3 répétitions par couple,
  matrice trimestre/mois × décalages trimestre/mois/année plus un cas ambigu.
  Modèle principal `nvidia/nemotron-3-ultra-550b-a55b` en HTTP 503 à chaque
  appel ; **36/36 essais exécutés via le repli lightning**, résultat **24/36
  corrects** (7
  clarifications inattendues, 2 décalages faux, 3 ambiguïtés non clarifiées) ;
  73 appels, 5 timeouts à 120 s, 68 usages rapportés, 268 206 jetons rapportés,
  latence médiane 112 468 ms. Détail :
  [`docs/validation/temporal-followup-2026-12-16.md`](../../docs/validation/temporal-followup-2026-12-16.md).
- **Aucun prompt modifié** : les échecs sont documentés ; tout correctif exigera
  une campagne séparée. Les essais `llm` exigent désormais `-m llm` dans
  `tests/conftest.py`. La stabilité n'est pas acquise et D4 n'est pas clôturé.

### Note d'exécution — interface (J4, 2026-12-13)

- L'état vide de l'espace d'analyse lit `GET /api/capabilities` : catalogue
  `selectable` et matrice mesures × outils, avec « aucun outil » visible.
- Un résultat tronqué est signalé en haut de la réponse et de la décomposition ;
  le détail reste dans la preuve.
- La barre supérieure lit `GET /api/health` au lieu d'afficher « API connectée »
  en dur, et la supervision affiche un temps relatif (UTC SQLite normalisé).
- L'attente du modèle affiche les secondes réellement écoulées, sans progression
  inventée.
- Défaut corrigé en chemin : `POST /api/revenue/drivers` acceptait `top` mais ne
  le transmettait pas au parcours, qui restait à 12 segments. Le sélecteur de
  l'écran n'avait donc aucun effet. Un test DB vérifie `top=3` et `top=50`.
- Non livré et assumé au 2026-12-13 : reprise de la conversation après
  rechargement de page, types de graphiques autres que `bar`, export. Depuis :
  reprise livrée le 2026-12-27 (niveau 3), types `line`/`grouped_bar`/`stacked_bar`
  livrés aux incréments 4–5 ; export toujours non livré.

## Phase 9 : feature 003 — véracité analytique et contrat de réponse (2026-12-14)

**But** : rendre le contrat de réponse et le catalogue cohérents avec ce qui est
réellement calculable. Source de statut :
[`docs/architecture/implementation-status.md`](../../docs/architecture/implementation-status.md).

- [x] T031 [P] Qualifier les variations relatives (base faible, base nulle, signe, mois manquants, couverture partielle) dans `analysis/variation_qualification.py`, seuils par indicateur et configurables
- [x] T032 [P] Afficher base et valeurs absolues à côté de chaque pourcentage dans les parcours de comparaison et de décomposition
- [x] T033 Ancrer les suggestions de dialogue dans le registre et refuser explicitement une mesure combinée non définie (`converse.py`)
- [x] T034 [P] Séparer définition canonique et calcul effectif dans `evidence` (`canonical_definition`, `effective_calculation`), sans réécrire `measures.json`
- [x] T035 Uniformiser la métadonnée `capability` sur `/api/ask`, `/api/revenue/compare`, `/api/revenue/drivers` et l'inscrire dans le run
- [x] T036 [P] Défaut historique de `order_count` : toute la couverture, exposée avec définition et exclusions
- [x] T037 [P] Distinguer usage réel, usage estimé et tokens débités ; exposer le restant
- [x] T038 [P] Formaliser `kind=conversation` et la métadonnée de capacité dans ADR-018 ; corriger la docstring du registre
- [x] T039 [P] Amendrer ADR-008 (preuve, variation, capacité) et mettre à jour capacités, métriques, évaluation, sécurité, roadmap, statut
- [x] T040 [P] Tests de régression N1, N2, N3, N6, D3, D4 et contrat du catalogue
- [x] T041 Valider visuellement les états réponse, erreur et supervision remplie avec un navigateur piloté, puis archiver les captures (D5) — `docs/validation/screenshots/feature-003/`, reproductible via `web/scripts/browser-validation.mjs`
- [x] T042 Rejouer les scénarios N1–N3 avec le fournisseur réel et archiver les réponses brutes — `docs/validation/e2e-2026-12-14.md` ; réponses brutes locales dans `data/validation-2026-12-14/` (ignoré par Git)
- [x] T043 Reconcilier les nouveaux champs de preuve avec l'évaluation déterministe (`evidence.canonical_definition`, `effective_calculation`) — deux tests `db` dans `tests/test_evaluation.py`, verts sur Olist complet et sur la fixture de CI

## Backlog restant au 2026-12-16

Cette liste reprend **uniquement** ce que les documents de statut et la roadmap
déclarent non livré. Elle ne crée aucune phase et ne coche rien par analogie.

### Phase 0 — fiabilité

- [x] D5 : captures navigateur des états réponse, erreur et supervision remplie, archivées dans `docs/validation/` (fournisseur factice ; le rejeu des scénarios N1–N3 avec le vrai fournisseur est fait, T042)
- [x] Rejouer les captures avec le vrai fournisseur et vérifier que les états restent identiques — cinq écrans réels dans `docs/validation/screenshots/provider-real/`, reproductibles par `npm run validate:browser:real` ; les états de panne et de retry restent couverts par les fournisseurs factices
- [ ] Étendre le test de redémarrage PostgreSQL aux accès concurrents (N5 n'a été mesuré que séquentiellement)
- [ ] Fiabiliser le chemin LLM du suivi temporel (ambiguïté signalée, dates explicites, mois/trimestres nommés, décalages faux, délais) — 24/36 corrects le 2026-12-16 sous repli ; correctif d’ambiguïté livré le 2026-12-26 (prompt `resolve_followup` + garde déterministe `celle/celui d’avant`), campagne courte principal 12/12 puis matrice complète 36/36 (une exécution, formulations de la matrice seulement)
- [x] Re-mesurer les suivis après correctif avec les défauts LLM actuels (principal `nvidia/nemotron-3.5-super-vl-120b-a12b`, repli `nvidia/nemotron-3.5-lightning-30b-a3b`) — campagne réduite 12/12 puis **matrice complète à 3 répétitions : 36/36** (33 essais LLM, 66 tentatives OK, 3 clarifications déterministes, 2026-12-26, `docs/validation/temporal-followup-2026-12-26-full.md`) ; `lightning-30b-a3b` 0/12 à 30 s, 4/4 replis réussis à 120 s (`LLM_FALLBACK_TIMEOUT_S=120`)
- [x] D4 : comptabilité par tentative fournisseur (repli compris, `model_attempts`, `/api/usage`, `/api/stats`), concurrence locale SQLite, charge réelle mesurée (4 principaux concurrents, compteurs isolés) et test de charge soutenue multi-principaux `-m llm` ; décision du 2026-12-26 : l’endpoint gratuit NVIDIA ne facture pas par jeton, le coût USD réel est ignoré (tarifs `LLM_PRICE_*` non configurés, `cost_usd` reste `null` sans invention)
- [ ] Réessai de validation avec message d'erreur dans l'interpréteur (manque MGH non livré)

### Incrément 5 — preuves et modèle réel

- [x] Rejouer une campagne avec le vrai fournisseur et archiver les réponses brutes (SQL, traces, latences, jetons) hors dépôt — 5 scénarios N1–N3, `docs/validation/e2e-2026-12-14.md`
- [x] Mesurer la stabilité des suivis relatifs sur trois formulations répétées — 9/9 corrects (3 formulations × 3 essais) et contrôle déterministe 3/3, `docs/validation/e2e-2026-12-14.md` ; étendu le 2026-12-16 à 36 essais sous repli : 24/36 corrects, `docs/validation/temporal-followup-2026-12-16.md` ; n = 9 puis 36, modèle principal indisponible
- [x] Comparer les nouveaux champs de preuve (`canonical_definition`, `effective_calculation`, `change.qualification`) à l'oracle SQL dans le harnais d'évaluation — T043
- [x] Repli unique vers `LLM_FALLBACK_MODEL` sur indisponibilité fournisseur, avec traces du modèle effectif — feature 004
- [x] Verrouiller les essais fournisseur réels derrière `-m llm` (`tests/conftest.py`)

### Incrément 6 — interface

- [x] Niveau 3 de persistance : lister et reprendre une conversation après rechargement — livré le 2026-12-27 (`GET /api/conversations`, reprise via `?thread=`, réponse d'affichage assainie conservée, tests backend et frontend)
- [x] Niveau 4 de persistance : renommer, archiver/restaurer, supprimer avec confirmation — livré le 2026-12-27 (`PATCH`/`DELETE /api/conversations/{thread_id}`, isolation par principal, tests backend et frontend) ; les tours `needs_input`/erreurs restent éphémères
- [ ] Export des conversations (hors périmètre demandé le 2026-12-27)
- [x] Incrément 1 visualisation ADR-019 : contrat interne `chart/v1`, validateur backend récursif, adaptateur rétrocompatible, migration des producteurs existants, multi-séries rejetées explicitement par l'adaptateur public, `line` validé seulement — livré le 2026-12-16, `docs/validation/chart-v1-increment-1-2026-12-16.md`
- [x] Incrément 2 visualisation ADR-019 : politique déterministe de sélection backend (objectif, capacité, forme, type supporté, complétude, contraintes), refus avec raison et repli texte/tableau — livré le 2026-12-16, `docs/validation/chart-v1-increment-2-2026-12-16.md`
- [x] Incrément 3 visualisation ADR-019 : renderer Recharts de `bar` chargé en différé dans l'application réelle (`next/dynamic`, `ssr: false`, fallback accessible), parité du socle, multi-séries refusé explicitement, nom accessible, résumé contrôlé, tableau alternatif, clavier, infobulle, thèmes clair/sombre, `prefers-reduced-motion`, mesures de bundle baseline/eager/lazy, audit d'accessibilité et captures avant/après — livré le 2026-12-23, `docs/validation/chart-v1-increment-3-2026-12-23.md` ; correctif post-livraison du 2026-12-24 : zéro ponctuel sans barre minimale, étiquettes nulles/négatives à droite de zéro, test navigateur 432–480 px
- [x] Incrément 4 visualisation ADR-019 : type `line` de bout en bout — parcours `revenue_evolution` sur la série mensuelle existante de `get_monthly_revenue` (aucune nouvelle formule, mois absents non fabriqués), `POST /api/revenue/evolution` et `/api/ask`, preuve structurée générique de complétude (`complete`, `partial_periods`, `missing_periods`, `truncated`), recommandation LLM purement indicative tracée (`recommendation_status`), adaptateur public `line` mono-série sans `emphasis`, renderer Recharts `line` chargé en différé (`connectNulls=false`, segments linéaires sans aire ni interpolation) — livré le 2026-12-25, `docs/validation/chart-v1-increment-4-2026-12-25.md`
- [x] Incrément 5 visualisation ADR-019 : types `grouped_bar` et `stacked_bar` de bout en bout depuis le résultat déjà calculé de `revenue_drivers` (mêmes montants, seau inconnu et `others` conservés), validateur interne et adaptateur public multi-séries (2 à 8 séries alignées, sans `emphasis`, négatif refusé à l'empilement), objectifs `composition` et `segment_comparison` (défaut `decomposition` → `bar`), `objective` API, enveloppe accessible et renderer Recharts multi-séries chargé en différé, sélecteur de vue — livré le 2026-12-26, `docs/validation/chart-v1-increment-5-2026-12-26.md`
- [ ] Incréments 6 à 8 visualisation ADR-019 : histogramme (après définitions de mesure et d'intervalles et convention de bornes), nuage, boîte à moustaches, heatmap — plan dans `docs/architecture/visualization-plan.md`
- [ ] Export CSV/PNG et partage des cartes (différé, ADR-019)

### Vision produit (ADR-016) — non commencé

- [ ] Espaces de travail : objectif, état structuré, tâches, décisions, hypothèses, reprise
- [ ] Cycle de science des données : formulation, référence, entraînement, validation, artefacts
- [ ] Base documentaire avec ingestion, permissions et citations (RAG)
- [ ] Exécution Python isolée et bac à sable (ADR-017)
- [ ] Text-to-SQL contrôlé : les six conditions d'ADR-005 ne sont pas satisfaites
- [ ] Déploiement entreprise : OIDC, rôle PostgreSQL dédié, second pack, TLS et sauvegarde

## Dépendances et ordre d’exécution

- Phase 1 précède l’import et la validation analytiques.
- Phase 2 dépend de Phase 1 et bloque US1/US2.
- US1 (P1) dépend de Phase 2.
- US2 (P2) dépend du modèle et des règles établis pour US1; l’analyse peut commencer après Phase 2 mais doit réutiliser exactement la même mesure.
- Le MVP est US1. US2 ne démarre qu’après validation de la définition et de la réponse de comparaison.
- L’orchestration est maison (étapes typées, routage, reprise, budget de tentatives) et la télémétrie aussi : ADR-011. L’interface est fixée : Next.js + React + TypeScript, Tailwind + shadcn/ui, API FastAPI (docs/ui.md).

## Opportunités de travail en parallèle

- T001 et T003 touchent des fichiers différents et peuvent être examinées séparément.
- Après la fondation, les travaux de calcul US1 et de conception de réponse peuvent être parallélisés si leurs contrats de données sont fixés.

## Stratégie de livraison

1. Corriger le référentiel de catégories et consigner les anomalies Olist.
2. Faire approuver la définition du revenu.
3. Livrer US1 en lecture seule, puis valider manuellement selon quickstart.md.
4. Ajouter la décomposition US2 après validation du MVP.
5. Décider ensuite si l’orchestration et l’interface prévues apportent assez de valeur.
