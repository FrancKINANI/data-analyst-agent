# Enterprise Data Intelligence Agent

Projet d'apprentissage et de démonstration : construire un agent générique capable de répondre à des questions analytiques en explorant PostgreSQL, en exécutant des requêtes contrôlées et en justifiant ses conclusions.

Le projet commence par une tranche métier limitée : analyser une variation de revenus dans le jeu public Olist Brazilian E-commerce. Le socle de données (profilage, modélisation, ingestion), le cœur d'agent, les outils Olist et le parcours US1 exposé par l'API existent ; l'interface Next.js reste à construire.

## Vision produit

À terme, un utilisateur pose une question en langage naturel. L'agent doit comprendre la demande, explorer un schéma de données, interroger la base en lecture seule, vérifier ses calculs et répondre avec les preuves, les hypothèses et les limites pertinentes.

Le projet reste **généraliste**. Olist est le premier environnement de validation, pas le domaine définitif de l'agent. L'objectif est de concevoir le système de manière à pouvoir changer de domaine sans reconstruire tout l'agent — c'est le passage de "Autonomous Data Intelligence Agent — Retail" à "Enterprise Data Intelligence Agent".

## Objectif produit

Un utilisateur pose des questions telles que :
- « Compare le chiffre d'affaires de ce trimestre au trimestre précédent. »
- « Pourquoi les revenus ont-ils diminué ? »
- « Analyse la catégorie Electronics et dis-moi les produits concernés. »

L'agent doit :
1. Comprendre l'indicateur demandé et se référer à la définition officielle.
2. Identifier les périodes, les filtres et le grain temporel.
3. Interroger PostgreSQL en lecture seule et valider la requête avant exécution.
4. Interpréter les résultats et les présenter avec la preuve tracée.
5. Soutenir une investigation conversationnelle : l'utilisateur peut creuser des sous-ensembles sans perdre le contexte.
6. Signaler les limites connues et les hypothèses utilisées.

Cette définition a été approuvée et les indicateurs sont catalogués dans `docs/KPI_definitions.md`.

## Architecture produit proposée

```
Conversational Analytics Interface
  Questions · Insights · Visualisations · Reports

Agent Intelligence Layer
  · Planner      : planifie l'investigation
  · Data Explorer: découvre les tables, colonnes, relations
  · Analyst      : SQL et Python
  · Reviewer     : vérifie les conclusions

Enterprise Knowledge Layer
  · Business glossary : définitions officielles des KPIs
  · KPI definitions   : revenue, gross_margin, return_rate,
                       project_completion_rate, average_ticket, etc.
  · RAG documentation : documentation métier indexée
  · Evaluation framework : critères de qualité (Groundedness, etc.)

Retail Warehouse
  · Premier domaine validé (Olist PostgreSQL)
  · Données : 9 CSV, 1,55M lignes, schéma olist validé

PMO Warehouse
  · Domaine d'extension (prochains cas d'usage)
  · Indicateurs : budgets, délais, risques, ressources
```

## Premier cas d'usage

Répondre à une question telle que : « Pourquoi le chiffre d'affaires a-t-il changé entre ces deux périodes ? »

La définition du revenu est approuvée (voir `docs/metrics/revenue.md`) et alignée sur le catalogue officiel :
- montant des produits = somme de `order_items.price` ;
- attribution temporelle à la date d'achat de la commande ;
- commandes `canceled` et `unavailable` exclues ;
- fret séparé et non inclus dans le montant produit ;
- paiements utilisés pour le rapprochement, pas comme mesure de revenu.
- devise supposée BRL, indiquée dans la réponse.

Cette définition a été approuvée le 2026-12-09 et les requêtes de référence de `docs/schema.md` y sont alignées.

## Données Olist présentes

Les neuf CSV se trouvent dans `data/raw/olist/`. Ils totalisent environ 121,4 MiB et 1 550 922 enregistrements hors en-têtes.

| Fichier | Taille | Enregistrements |
|---|---:|---:|
| olist_customers_dataset.csv | 9,0 MB | 99 441 |
| olist_geolocation_dataset.csv | 61,3 MB | 1 000 163 |
| olist_order_items_dataset.csv | 15,4 MB | 112 650 |
| olist_order_payments_dataset.csv | 5,8 MB | 103 886 |
| olist_order_reviews_dataset.csv | 14,5 MB | 99 224 |
| olist_orders_dataset.csv | 17,7 MB | 99 441 |
| olist_products_dataset.csv | 2,4 MB | 32 951 |
| olist_sellers_dataset.csv | 0,2 MB | 3 095 |
| product_category_name_translation.csv | 2,6 KB | 71 |

Les CSV bruts sont des sources de référence et ne doivent pas être modifiés par le pipeline.

## État actuel

**Déjà présent** :
- Ingestion PostgreSQL par staging, schéma relationnel typé, transformation géographique
- Script de profilage et documentation du modèle
- `docs/metrics/revenue.md` — définition approuvée du revenu
- `docs/data_quality_report.md` — rapport complet de profilage
- `src/pipeline/profile_olist.py` — profilage des CSV
- `src/pipeline/sql/schema.sql` — tables staging et modèle Olist dans PostgreSQL
- `src/pipeline/sql/transform.sql` — transformation staging vers Olist (corrigé : union catégories)
- `src/pipeline/ingest_olist.py` — chargement et transformation PostgreSQL
- `docs/KPI_definitions.md` — catalogue des indicateurs, avec statut de disponibilité
- `docs/evaluation_framework.md` — framework d'évaluation (documenté, non outillé)
- `docs/capabilities.md` — catalogue des capacités et marche à suivre pour en ajouter une
- `docs/architecture/` — architecture cible et roadmap (validées le 2026-12-12)
- `docs/knowledge/` — connaissance d'entreprise et semantic layer (périmètre validé)
- Dépôt Git initialisé avec historique des modifications
- PostgreSQL en conteneur Docker, base `olist` peuplée

**Phase 2 livrée (2026-12-11)** :
- `src/agent/core/` — cœur générique : registre déclaratif des sources, linter SQL
  dont l'allowlist vient de la source, exécution `READ ONLY` (`statement_timeout`
  10 s, plafond 500 lignes côté serveur), découverte des sources
- `src/agent/packs/olist/` — pack de domaine : schéma et grain, source déclarée,
  4 outils du contrat ADR-006 (`get_monthly_revenue`, `get_revenue_by_category`,
  `get_state_distribution`, `get_order_count`)
- Vérifié : revenu mensuel identique à la requête de référence sur 24/24 mois
  (écart 0,00 BRL), décomposition par État réconciliée au total, 8 cas de refus
  refusés, ajout d'une seconde source sans modifier le cœur
- Décisions et sécurité : `ADR-009` (cœur/packs, découverte), `ADR-015`
  (identité API) et `docs/security.md`

**Architecture des sources** : le cœur ne connaît aucun domaine. Ajouter une base,
un schéma ou un format = ajouter un pack dans `src/agent/packs/`, sans toucher à
`core/`. L'agent commence par découvrir ce qui existe (`list_data_sources`,
`describe_data_source`, `list_capabilities`) avant toute analyse.

**Phase 3 livrée (2026-12-11)** :
- `src/agent/core/llm/` — contrat `LLM` et client compatible OpenAI/NVIDIA NIM sans
  SDK ; la clé vient de l'environnement et n'apparaît jamais dans une erreur ni une trace
- `src/agent/packs/olist/workflows/interpret_question.py` — question → périodes
  validées ; le modèle ne produit que des paramètres, une sortie hors domaine est
  refusée et une ambiguïté déclenche une clarification
- `src/api/main.py` — API FastAPI : découverte, `/api/revenue/compare`, `/api/ask`,
  et monitoring (`/api/runs`, `/api/spans`, `/api/stats`)
- Décisions : `ADR-013` (mémoire de conversation ; le RAG documentaire est un
  sous-système distinct, non livré) et `ADR-014` (monitoring maison),
  `docs/ui.md` (interface cible Next.js + FastAPI)

**Phase 4 livrée (2026-12-11)** :
- `src/agent/core/conversation/` — mémoire du dialogue en SQLite : tours
  structurés (question, réécriture, périodes validées, résultat agrégé, run),
  bornés et isolés par `thread_id` ; aucun secret, aucune réponse complète
- `src/agent/packs/olist/workflows/resolve_followup.py` — une question de suivi
  (« et le trimestre précédent ? ») est réécrite en question autoportante avant
  l'interprétation ; une réécriture vide ou en échec décline, elle n'invente rien
- `src/agent/core/llm/tracing.py` — span dédiée `llm.complete_json` : durée,
  modèle, statut ; le prompt n'est jamais tracé
- `POST /api/ask` accepte un `thread_id`, le retourne, et expose la question
  réécrite ; `GET /api/conversations/{thread_id}` rend les tours conservés

**Incréments 1 et 3 livrés partiellement (2026-12-12)** :
- `src/agent/core/semantic.py` + `src/agent/packs/olist/measures.json` — **registre
  unique** des définitions : formule, grain, colonnes requises, filtres par défaut,
  unité, statut, propriétaire, version, alias dépréciés. `schema.MEASURES`,
  `GET /api/metrics`, le prompt et la validation à l'exécution en dérivent ;
  aucune définition n'est recopiée
- `GET /api/metrics` expose la définition complète et les outils qui la produisent ;
  un indicateur non `implemented` (`gross_margin`, `return_rate`, `average_ticket`)
  est refusé explicitement, avant tout appel au modèle
- `src/agent/core/introspection.py` + `GET /api/sources/{id}/schema` —
  **introspection bornée** : `pg_catalog` seulement, tables autorisées par le
  registre, transaction `READ ONLY`, plafond et troncature signalée. Aucune ligne
  métier n'est lue
- `src/agent/core/capabilities.py` — **sélection de capacité** : le modèle choisit
  dans un catalogue fermé (`revenue_comparison`, `revenue_drivers`,
  `order_count`, `describe_schema`, `list_data_sources`,
  `describe_data_source`, `list_capabilities`), dans le même
  JSON que l'interprétation — aucun appel supplémentaire. Un nom inconnu, un
  argument non déclaré ou une table hors allowlist sont refusés avant exécution
- `src/agent/core/conversation/summary.py` + `POST /api/conversations/{id}/summary`
  — **résumé de session** généré à la demande : prompt borné, champs structurés
  seulement, échec sans écraser l'ancien résumé. Il est relu par la réécriture
  des questions de suivi
- **US2** — `POST /api/revenue/drivers` **et capacité `revenue_drivers`** :
  décomposition par catégorie ou par État, sur les mois complets, contributions
  triées, catégories inconnues visibles, réconciliation au centime du total. Le
  modèle choisit la capacité et le champ `dimension` (identifiant du registre),
  validé avant toute requête. La réponse dit explicitement qu'une décomposition
  n'établit pas de causalité
- **Dimensions versionnées** — `packs/olist/dimensions.json` : catégorie et État
  client avec colonne, grain, seau inconnu, statut et version, exposés par
  `/api/metrics`
- **Visualisations ADR-012** — `src/agent/core/visualizations.py` : specs
  déclaratifs validés (histogramme comparatif, contributions avec le seau inconnu
  signalé), exposés dans `charts` et `visualization` ; aucun code n'est exécuté
- **Évaluation** — `tests/fixtures/evaluation_reference.json` + `tests/test_evaluation.py` :
  jeu de référence, oracle SQL indépendant, tolérances à 0,01 BRL et seuils de
  latence/requêtes bloquants en CI. `tests/test_llm_evaluation.py` mesure en plus,
  sur demande (`pytest -m llm`), la latence de bout en bout, les tokens et le coût
  estimé avec le vrai modèle

**Tests et CI livrés (2026-12-11)** :
- `tests/` — 302 tests (dont 3 opt-in avec le vrai modèle) : linter SQL, validation des périodes et des vocabulaires,
  interprétation avec un faux modèle, réécriture des questions de suivi, mémoire
  conversationnelle, comparaison, orchestration/reprise, spans, API ; intégration
  PostgreSQL (transaction READ ONLY, plafond, couverture)
- `.github/workflows/ci.yml` — unitaires sur Python 3.12 et 3.13, puis intégration
  sur un PostgreSQL 16 chargé avec le schéma et un jeu minimal reproductible
- Un défaut trouvé par les tests a été corrigé : un run terminé ou échoué
  conservait la question de clarification en attente (`Runner`).

**Vérifié avec le vrai modèle NVIDIA NIM (2026-12-11)** : JSON mode accepté,
périodes exactes, `+276,93 %` identique à la requête de référence ; un suivi réel
« et le trimestre précédent ? » a été réécrit et exécuté sans re-préciser
l'indicateur. Coût mesuré : ~13 s pour l'interprétation, ~6 s de plus pour la
réécriture — l'interface devra montrer une progression, pas un écran figé.

**Revue d'architecture validée le 2026-12-12** :
- Constitution 0.2.0 ratifiée ; ADR-003, 004, 005 et 013 révisés et ratifiés
- `POST /api/ask` aligné sur le format d'ADR-008 : `evidence` objet (indicateur,
  formule, grain, tables, colonnes, filtres, SQL), `result.valeur_principale`,
  `trace` outil, `limitations_globales` objet
- Ne pas construire le frontend Next.js avant que les capacités à afficher
  existent (jalon J4 de la roadmap)

**Ensuite, par ordre de dépendance** :
- Tester le changement de domaine (passer d'Olist à un scénario PMO)
- Afficher l'usage token et calculer le coût USD hors ligne à partir des spans
- Protocole humain d'`insight quality` (la seule dimension non outillée)

## Structure du projet

```
data/raw/olist/                   CSV Olist d'origine
data/processed/                   espace réservé pour les données préparées
docs/
│   ├── schema.md                 modèle relationnel et requêtes de référence
│   ├── metrics/revenue.md        définition approuvée du revenu
│   ├── KPI_definitions.md        catalogue des indicateurs et leur disponibilité
│   ├── evaluation_framework.md   framework d'évaluation outillé (oracle, seuils, LLM opt-in)
│   ├── architecture/             cible logique, flux, confiance, roadmap, revue ADR
│   ├── knowledge/                connaissance documentaire et semantic layer
│   └── diagrams/                 diagrammes Archify (HTML + SVG)
src/
│   ├── pipeline/                 pipeline de données Olist : profilage, ingestion, DDL
│   │   ├── profile_olist.py      profilage des CSV (rapport docs/data_quality_report.md)
│   │   ├── ingest_olist.py       chargement staging puis transformation vers olist
│   │   ├── requirements.txt      dépendance du pipeline (psycopg)
│   │   └── sql/                  schema.sql (DDL) et transform.sql (staging → olist)
│   ├── agent/core/               coeur générique : registre, linter, exécution, découverte,
│   │                             orchestration, télémétrie, client LLM et mémoire du
│   │                             dialogue (aucun domaine)
│   ├── agent/packs/olist/        pack Olist : schéma, source, outils, analyses, parcours
│   └── api/main.py               API FastAPI (découverte, US1, US2, monitoring)
web/                              interface Next.js + React + TypeScript + Tailwind
.github/workflows/                CI : tests et vérifications à chaque push
specs/001-enterprise-data-agent/  spécification, plan, modèle et tâches
tests/                            tests automatisés (pytest)

La stack est décidée (2026-12-11) : **Next.js + React + TypeScript** et **Tailwind CSS** (primitives locales au style shadcn/ui) pour l'interface, **FastAPI** pour l'API et l'agent, **PostgreSQL** pour l'entrepôt. Streamlit est écarté. Le détail de l'écran cible et du contrat d'API est dans `docs/ui.md`.
L'orchestration et la télémétrie sont écrites maison, sans LangGraph ni LangSmith : étapes typées, routage explicite, reprise après clarification, budget de tentatives, traces locales au format OpenTelemetry (`ADR-011`). L'architecture cible est décrite dans `docs/architecture/system-architecture.md`. Elle distingue trois connaissances — catalogue de données, semantic layer, base documentaire — dont les deux premières sont partielles (le registre sémantique et l'introspection bornée existent), la troisième n'étant pas livrée. Le RAG documentaire n'est pas livré, et le multi-agent n'est pas une cible : ADR-003 (ratifié) le conditionne à des mesures de fiabilité, de latence et de coût.

**Ce que ça change concrètement** : ajouter une base, un schéma PostgreSQL différent ou un autre format = créer `src/agent/packs/<nom>/` et une ligne dans `src/agent/packs/__init__.py`. Zéro modification de `src/agent/core/`. Et l'agent commence par demander ce qui existe (`list_data_sources`, `describe_data_source`, `list_capabilities`) au lieu de tout charger.
```

## Préparer la base Olist

Prérequis : PostgreSQL, Python et les dépendances listées dans `src/pipeline/requirements.txt`.

Après correction de la dimension catégorie et validation du profilage :

```bash
createdb olist
python3 -m venv .venv
source .venv/bin/activate
pip install -r src/pipeline/requirements.txt
python3 src/pipeline/profile_olist.py                  # rapport docs/data_quality_report.md
python3 src/pipeline/ingest_olist.py --dsn postgresql:///olist
```

Le profilage lit les CSV et produit `docs/data_quality_report.md`. L'ingestion charge les CSV dans staging puis les transforme vers le schéma olist. Les CSV sources ne doivent pas être réécrits.

## Lancer l'API

```bash
pip install -r src/api/requirements.txt
PYTHONPATH=src DATABASE_URL=postgresql:///olist \
    .venv/bin/uvicorn api.main:app --reload --port 8000
```

Documentation interactive : `http://127.0.0.1:8000/api/docs`.

## Lancer l'interface

```bash
cd web
cp .env.example .env.local     # API_URL si l'API n'est pas sur :8000
npm install
npm run dev                    # http://localhost:3000
```

Trois écrans : **Espace d'analyse** (`/`, conversation à droite et sortie de
l'agent au centre), **Décomposition** (`/drivers`) et **Monitoring**
(`/monitoring`). L'interface ne calcule rien : elle affiche les réponses de
l'API, preuves, graphiques déclaratifs et limites. Aucune donnée n'est
préchargée : le canvas reste vide jusqu'à la première question. `npm test`,
`npm run lint` et `npm run build` vérifient le frontend.

Pour `/api/ask`, la clé doit être dans l'environnement du processus — le code de
l'agent ne lit jamais `.env` (`docs/security.md`) :

```bash
# Option 1 : exporter dans le shell
export LLM_API_KEY=…            # ou NVIDIA_NIM_API_KEY
export LLM_BASE_URL=https://integrate.api.nvidia.com/v1   # défaut
export LLM_MODEL=nvidia/nemotron-3-ultra-550b-a55b       # défaut

# Option 2 : laisser uvicorn charger le fichier (l'agent lit toujours os.environ)
.venv/bin/uvicorn api.main:app --env-file .env --reload --port 8000
```

Les appels HTTP FastAPI requièrent un bearer token lorsqu'`API_ACCESS_TOKEN` est
configuré. En développement local sans token, l'identité `local-dev` est
acceptée uniquement depuis une adresse loopback. Le frontend relaie ses appels
par le route handler Next.js ; configurez `API_URL` et, si un token est activé,
le même `API_ACCESS_TOKEN` dans l'environnement serveur de Next.js. Ces valeurs
ne doivent jamais utiliser le préfixe `NEXT_PUBLIC_`.

Les questions sont limitées à 4 000 caractères. Les appels LLM sont limités par
principal et par jour (`BUDGET_DAILY_CALLS=100`,
`BUDGET_DAILY_TOKENS=250000` par défaut). Si le fournisseur ne renvoie pas
l'usage, `BUDGET_WORST_CASE_TOKENS=8192` est facturé au budget et la trace est
marquée `usage_estimated`. Le monitoring (`/api/runs`, `/api/spans`, `/api/stats`)
est réservé au rôle `admin`.

| Endpoint | Rôle |
|---|---|
| `GET /api/health` | état du service, sources et outils enregistrés |
| `GET /api/sources` | sources déclarées, avec vérification d'accès |
| `GET /api/sources/{id}` | contenu, grain, mesures, vocabulaires, outils |
| `GET /api/sources/{id}/schema` | métadonnées réelles (colonnes, types, clés, commentaires), tables autorisées seulement |
| `GET /api/capabilities` | matrice mesure × source × outil, et catalogue sélectionnable (`selectable`) |
| `GET /api/metrics` | registre sémantique : mesures et dimensions complètes, versionnées, avec statut |
| `POST /api/revenue/compare` | comparaison de deux périodes (US1), avec traces et limites |
| `POST /api/revenue/drivers` | décomposition par catégorie ou État (US2), réconciliée au centime |
| `POST /api/ask` | question → capacité choisie par le modèle (comparaison US1 ou introspection) ; `thread_id` optionnel pour un suivi ; **503** si aucune clé n'est exportée |
| `GET /api/conversations/{thread_id}` | tours conservés : question, réécriture, périodes, run, résumé |
| `POST /api/conversations/{thread_id}/summary` | génère et conserve le résumé de session (**503** sans clé, **422** sans tour) |
| `GET /api/runs` | derniers runs (entrée du monitoring) |
| `GET /api/runs/{id}` | détail d'un run : étapes, événements, tentatives, erreur |
| `GET /api/runs/{id}/result` | résultat produit par le run |
| `GET /api/spans` | spans récentes (durées d'étapes et d'appels SQL) |
| `GET /api/stats` | volumes, statuts, durées médiane et maximale |

Exemple :

```bash
curl -X POST http://127.0.0.1:8000/api/revenue/compare \
  -H 'Content-Type: application/json' \
  -d '{"base_start":"2017-01-01","base_end":"2017-03-31",
       "current_start":"2018-01-01","current_end":"2018-03-31"}'
```

Question de suivi : le premier appel ouvre le thread, le second s'appuie dessus.

```bash
curl -X POST http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"question":"compare le revenu du T1 2017 avec le T1 2018","thread_id":"demo"}'

curl -X POST http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"question":"et le trimestre précédent ?","thread_id":"demo"}'
```

## Tests et CI

La majorité des tests ne demandent ni base, ni clé de modèle : le client LLM est
remplacé par un faux client déterministe.

```bash
pip install -r requirements-dev.txt
python -m pytest            # 243 passent, 31 tests db ignorés, 2 xfail attendus

OLIST_TEST_DSN=postgresql://postgres:postgres@127.0.0.1:5432/olist \
    python -m pytest -m db  # intégration : vraie base, vraie transaction READ ONLY
```

Les **31 tests ignorés** portent le marqueur `db` et exigent `OLIST_TEST_DSN` :
probe de la source, couverture réelle, refus d'écriture par le serveur, un mois
par ligne, plafond de lignes, comparaison de périodes, API de bout en bout,
suivi conversationnel, trois tests d'introspection (métadonnées seules, filtre
de table, troncature visible) et la sélection de `describe_schema` de bout en
bout. Sans base, ils sont ignorés pour garder la
suite locale hermétique — pas parce qu'ils sont cassés.

Les **2 `xfail(strict=True)`** sont des limites connues du linter, pas des
fonctionnalités attendues : alias de CTE réutilisé, et `EXTRACT(x FROM y)` lu
comme une table. `strict=True` fait échouer la suite si quelqu'un les corrige
sans retirer le marqueur : la limite ne peut pas disparaître en silence.

Ce qui est couvert :

- **Linter SQL** : écritures refusées, multi-instructions, tables hors périmètre,
  CTE, faux positifs documentés ;
- **Domaine** : dates et couvertures, statuts et États, mois incomplets exclus du
  total comparable, base à zéro sans pourcentage inventé ;
- **Modèle** : sortie validée contre le domaine, clarification plutôt que
  devinette, aucune clé dans les erreurs, JSON encadré de texte accepté ;
- **Orchestration** : budget de tentatives, reprise après clarification,
  persistance SQLite, spans JSONL assainies ;
- **Mémoire** : index et ordre des tours, bornes de l'historique, isolation des
  `thread_id`, réécriture d'un suivi, déclin (pas de devinette) quand la
  réécriture échoue, mémoire sans secret ;
- **API** : codes d'erreur, 503 sans clé, monitoring vide au départ, thread
  inconnu = objet vide, suivi de bout en bout réécrit puis exécuté ;
- **Intégration** : le serveur refuse lui-même les écritures, plafond de lignes
  appliqué côté SQL, couverture déclarée vérifiée sur les données réelles.

`.github/workflows/ci.yml` exécute tout à chaque push et pull request :
unitaires sur Python 3.12 et 3.13, puis intégration sur PostgreSQL 16 chargé avec
`src/pipeline/sql/schema.sql` et `tests/fixtures/seed_olist.sql` (jeu minimal reproductible,
puisque les CSV Olist ne sont pas versionnés).

**Limites connues, encodées en `xfail(strict=True)`** : un alias de CTE réutilisé
et `EXTRACT(x FROM y)` sont lus comme des tables. Sans effet sur le SQL actuel,
bloquant pour du SQL généré par un modèle. Le test échouera bruyamment le jour où
la limite sera levée, pour forcer la mise à jour du contrat.

**CD** : pas encore branché, faute de cible. Le frontend Next.js n'existe pas et
aucun environnement de déploiement n'est décidé ; plutôt que de simuler un
déploiement, le workflow s'arrête à l'intégration continue.

## Principes de conception

- Connexion de l'agent à PostgreSQL en lecture seule avec privilèges minimaux.
- Mesures, périodes, filtres et grain explicités dans les réponses.
- Agrégation des tables de faits avant les jointures qui pourraient multiplier les montants.
- Hypothèses et anomalies visibles ; pas d'affirmation causale sans preuve.
- Démarrer par un cas d'usage vérifiable et ajouter de la complexité seulement si elle apporte une valeur mesurable.
- **Séparation des connaissances** : les définitions de KPIs ne doivent pas être dispersées dans les prompts, mais cataloguées dans `docs/KPI_definitions.md`.
- **Preuve tracée** : chaque réponse doit inclure les tables, colonnes, grain, définition et filtres utilisés.
- **Investigation conversationnelle** : l'agent conserve le contexte pertinent entre les questions sans confondre les anciennes analyses avec les nouvelles.

## Spécifications

- Constitution : .specify/memory/constitution.md
- Besoins fonctionnels : specs/001-enterprise-data-agent/spec.md
- Plan : specs/001-enterprise-data-agent/plan.md
- Recherche : specs/001-enterprise-data-agent/research.md
- Modèle de données : specs/001-enterprise-data-agent/data-model.md
- Guide de validation : specs/001-enterprise-data-agent/quickstart.md
- Tâches : specs/001-enterprise-data-agent/tasks.md
- Catalogue KPIs : docs/KPI_definitions.md
- Framework d'évaluation : docs/evaluation_framework.md

Le socle de données, le cœur d'agent, les outils Olist, l'API, les tests et la CI
existent ; l'interface Next.js est le prochain chantier.

## Installation rapide (déjà fait)

```bash
# PostgreSQL démarré en Docker (container olist-postgres)
# Base de données olist créée et peuplée

# Dans le dossier du projet :
cd enterprise-data-agent
source .venv/bin/activate
pip install -r src/pipeline/requirements.txt

# Vérifier les contrôles de base
psql -h localhost -U postgres -d olist -c "SELECT count(*) FROM olist.orders;"
# → 99441

# Lancer le profilage (produit docs/data_quality_report.md)
python3 src/pipeline/profile_olist.py

# Vérifier la définition du revenu
psql -h localhost -U postgres -d olist -c "
SELECT date_trunc('month', purchase_ts) AS mois,
       round(sum(price), 2) AS revenu_produits
FROM olist.orders o
JOIN olist.order_items i USING (order_id)
WHERE status NOT IN ('canceled', 'unavailable')
GROUP BY 1 ORDER BY 1 LIMIT 3;"
```

## Contact et contribution

Ce dépôt contient un prototype fonctionnel : pipeline Olist, cœur d'agent, API
FastAPI, tests et CI. La vision complète et l'ordre de construction sont décrits
dans `docs/architecture/`, validés le 2026-12-12 par le porteur du projet. Toute
contribution doit distinguer ce qui est livré, partiel ou prévu.