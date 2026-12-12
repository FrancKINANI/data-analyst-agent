# Enterprise Data Intelligence Agent

**Statut** : v0.1 — état vérifié le 2026-12-12  
**Architecture** : `docs/architecture/system-architecture.md` (validée)

---

## Ce qui est livré (implémenté et testé)

| Domaine | Composants | Preuve |
|---|---|---|
| **Pipeline Olist** | Ingestion CSV → PostgreSQL (schémas `staging` + `olist`), profilage | `src/pipeline/`, `docs/data_quality_report.md` |
| **Cœur d'agent** | Orchestration modulaire (`Runner`, `Step`), mémoire conversationnelle, télémétrie (spans JSONL + SQLite) | `src/agent/core/orchestration/`, `src/agent/core/telemetry/` |
| **Sécurité SQL** | Linter lexical (`guard.py`), transaction `READ ONLY`, `statement_timeout`, plafond lignes | `src/agent/core/guard.py`, `src/agent/core/postgres.py` |
| **Semantic Layer** | Registre versionné mesures (`measures.json`), dimensions (`dimensions.json`), validation, prompt dérivé | `src/agent/core/semantic.py`, `packs/olist/` |
| **API FastAPI** | Découverte (`/api/sources`, `/api/metrics`), Analyse (`/api/ask`, `/api/revenue/compare`, `/api/revenue/drivers`), Conversation, Monitoring (`/api/runs`, `/api/spans`, `/api/stats`) | `src/api/main.py` |
| **US1 — Comparaison revenus** | Deux périodes, réconciliation 0,01 BRL, preuve complète (tables, colonnes, filtres, SQL, limites) | `packs/olist/workflows/revenue_change.py` |
| **US2 — Décomposition (drivers)** | Par catégorie / État, mois complets, seau inconnu conservé, réconciliation au centime | `packs/olist/workflows/revenue_drivers.py` |
| **Évaluation** | Harnais automatisé, oracle SQL indépendant, tolérance 0,01 BRL, seuils latence/requêtes en CI | `tests/test_evaluation.py`, `tests/fixtures/evaluation_reference.json` |
| **Tests & CI** | 292 tests unitaires (py3.12/3.13), 33 tests d'intégration (skippés sans DSN), 2 xfail (limites linter) | `.github/workflows/ci.yml` |

> **Tests** : `PYTHONPATH=src pytest -m "not db"` → 292 passed, 33 skipped, 2 xfailed

---

## Ce qui est partiel

| Composant | État | Reste à faire |
|---|---|---|
| **Introspection de schéma** | Déclarative + bornée livrée | Cache + estimation coût avant lecture |
| **Catalogue de données** | Introspection livrée | Relations, grain, provenance (→ Data Context & Relationships) |
| **Base documentaire / RAG** | Prévu | Ingestion, index, citations, permissions |
| **Visualisations déclaratives (ADR-012)** | Spécifications côté serveur livrées | Rendu côté client (Next.js) |
| **Rôle PostgreSQL dédié** | Script prêt | Appliquer en déploiement |

---

## Ce qui est prévu (non commencé)

- Application Next.js (interface utilisateur)
- Enterprise Knowledge (ingestion documentaire, RAG cité)
- Authentification OIDC / fédération d'identité
- Permissions documentaires (ACL)
- Multi-sources (autres bases, fichiers, APIs)
- Déploiement reproductible (containers, TLS, sauvegardes)

---

## Deux niveaux d'interrogation — distinction architecturale

| Niveau | Description | État |
|---|---|---|
| **Niveau 1 — Capabilities-based analytics** | Le modèle choisit parmi des capacités prédéfinies, validées, bornées (`revenue_comparison`, `revenue_drivers`, `order_count`, `describe_schema`, etc.) | **Actif** |
| **Niveau 2 — Controlled Text-to-SQL** | Le modèle propose du SQL, validé AST, autorisé par source, exécuté avec rôle dédié lecture seule, bornes exécution/coût | **Non activé** — 6 conditions ADR-005 |

> Le niveau 2 n'est **pas activé**. Son activation nécessite : validation AST, rôle PG dédié, bornes exécution/coût, tests adverses, évaluation justesse SQL, approbation documentée.

---

## Lancer l'API

```bash
# PostgreSQL démarré en Docker (container olist-postgres)
# Base de données olist créée et peuplée (via alembic + seed)

cd enterprise-data-agent
source .venv/bin/activate
pip install -r src/pipeline/requirements.txt -r src/api/requirements.txt

# Migrations (alembic)
DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/olist \
PYTHONPATH=src python -m alembic -c alembic.ini upgrade head

# Données de test (jeu minimal reproductible)
psql -h localhost -U postgres -d olist -v ON_ERROR_STOP=1 -f tests/fixtures/seed_olist.sql

# Lancer l'API
PYTHONPATH=src DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/olist \
.venv/bin/uvicorn api.main:app --reload --port 8000

# Documentation interactive : http://127.0.0.1:8000/api/docs
```

---

## Tests et CI

```bash
# Unitaires (sans base, sans clé modèle)
PYTHONPATH=src pytest -m "not db"

# Intégration (nécessite OLIST_TEST_DSN)
PYTHONPATH=src pytest -m db
```

**Résultats vérifiés** : 292 passed, 33 skipped (OLIST_TEST_DSN non défini), 2 xfailed (limites linter connues : alias CTE réutilisé, `EXTRACT(x FROM y)` lu comme table).

**Seuils CI bloquants** : tolérance 0,01 BRL, latence ≤ 5 s, ≤ 6 requêtes SQL par réponse.

---

## Architecture

Documents de référence (validés 2026-12-12) :

- `docs/architecture/system-architecture.md` — vue d'ensemble, couches, statuts, Niveau 1/2, Data Context & Relationships
- `docs/architecture/component-responsibilities.md` — responsabilités explicites par composant
- `docs/architecture/architecture-roadmap.md` — 8 incréments, jalons de décision
- `docs/security.md` — modèle de sécurité 4 barrières, hygiène secrets, identité ADR-015
- `docs/knowledge/semantic-layer.md` — format JSON versionné, statuts, cohérence

---

## Spécifications

- Constitution : `.specify/memory/constitution.md`
- Besoins fonctionnels : `specs/001-enterprise-data-agent/spec.md`
- Plan : `specs/001-enterprise-data-agent/plan.md`
- Tâches : `specs/001-enterprise-data-agent/tasks.md`
- Catalogue KPIs : `docs/KPI_definitions.md`
- Framework d'évaluation : `docs/evaluation_framework.md`

---

## Principes de conception

1. **Lecture seule** : PostgreSQL en transaction `READ ONLY`, privilèges minimaux
2. **Définitions explicites** : mesures, périodes, filtres, grain dans chaque réponse
3. **Agrégation avant jointure** : tables de faits agrégées avant jointures 1:N
4. **Honnêteté** : hypothèses et anomalies visibles ; pas de causalité sans preuve
5. **Séparation des connaissances** : KPIs catalogués, pas dans les prompts
6. **Preuve tracée** : tables, colonnes, grain, définition, filtres, SQL, limites
7. **Investigation conversationnelle** : contexte conservé sans confusion d'analyses

---

## Contact et contribution

Ce dépôt contient un système fonctionnel : pipeline Olist, cœur d'agent, API FastAPI, semantic layer, analyses US1/US2, évaluation, tests et CI. La vision complète et l'ordre de construction sont dans `docs/architecture/`. Toute contribution doit distinguer **livré** / **partiel** / **prévu** avec une preuve (code, test, décision documentée).