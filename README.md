# Enterprise Data Intelligence Agent

Projet d'apprentissage et de démonstration : construire un agent générique capable de répondre à des questions analytiques en explorant PostgreSQL, en exécutant des requêtes contrôlées et en justifiant ses conclusions.

Le projet commence par une tranche métier limitée : analyser une variation de revenus dans le jeu public Olist Brazilian E-commerce. L'agent applicatif n'est pas encore implémenté. Le dépôt contient déjà le jeu de données et un premier socle de profilage, de modélisation et d'ingestion Olist.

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

## Architecturproduit proposé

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
- `src/profile_olist.py` — profilage des CSV
- `src/schema.sql` — tables staging et modèle Olist dans PostgreSQL
- `src/transform.sql` — transformation staging vers Olist (corrigé : union catégories)
- `src/ingest_olist.py` — chargement et transformation PostgreSQL
- `docs/KPI_definitions.md` — NOUVEAU : catalogue des indicateurs métier
- `docs/evaluation_framework.md` — NOUVEAU : framework d'évaluation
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
- Décisions et sécurité : `ADR-009` (cœur/packs, découverte) et `docs/security.md`

**Architecture des sources** : le cœur ne connaît aucun domaine. Ajouter une base,
un schéma ou un format = ajouter un pack dans `src/agent/packs/`, sans toucher à
`core/`. L'agent commence par découvrir ce qui existe (`list_data_sources`,
`describe_data_source`, `list_capabilities`) avant toute analyse.

**À faire ensuite** :
- Sécuriser un accès SQL en lecture seule avec privilèges minimaux (rôle dédié)
- Construire et valider le parcours de comparaison US1 (comparaison de périodes)
- Ajouter la décomposition US2 (catégories, État)
- Implémenter les Automated Insights (observations automatiques)
- Mettre en place le Conversational Investigation (contexte entre questions)
- Valider le framework d'évaluation (7 dimensions)
- Tester le changement de domaine (passer d'Olist à un scenario PMO)

## Structure du projet

```
data/raw/olist/                   CSV Olist d'origine
data/processed/                   espace réservé pour les données préparées
docs/
│   ├── schema.md                 modèle relationnel et requêtes de référence
│   ├── metrics/revenue.md        définition approuvée du revenu
│   ├── KPI_definitions.md        NOUVEAU : catalogue des indicateurs métier
│   └── evaluation_framework.md   NOUVEAU : framework d'évaluation
src/
│   ├── profile_olist.py          profilage des CSV
│   ├── schema.sql                tables staging et modèle Olist dans PostgreSQL
│   ├── transform.sql             transformation staging vers Olist
│   └── ingest_olist.py           chargement et transformation PostgreSQL
specs/001-enterprise-data-agent/  spécification, plan, modèle et tâches
tests/                          tests unitaires et d'intégration

La stack est décidée (2026-12-11) : **Next.js + React + TypeScript** et **Tailwind CSS + shadcn/ui** pour l'interface, **FastAPI** pour l'API et l'agent, **PostgreSQL** pour l'entrepôt. Streamlit est écarté. Le détail de l'écran cible et du contrat d'API est dans `docs/ui.md`.
L'orchestration et la télémétrie sont écrites maison, sans LangGraph ni LangSmith : étapes typées, routage explicite, reprise après clarification, budget de tentatives, traces locales au format OpenTelemetry (`ADR-011`). RAG et MCP ne sont pas nécessaires au premier parcours.

**Ce que ça change concrètement** : ajouter une base, un schéma PostgreSQL différent ou un autre format = créer `src/agent/packs/<nom>/` et une ligne dans `src/agent/packs/__init__.py`. Zéro modification de `src/agent/core/`. Et l'agent commence par demander ce qui existe (`list_data_sources`, `describe_data_source`, `list_capabilities`) au lieu de tout charger.
```

## Préparer la base Olist

Prérequis : PostgreSQL, Python et les dépendances listées dans `src/requirements.txt`.

Après correction de la dimension catégorie et validation du profilage :

```bash
createdb olist
python3 -m venv .venv
source .venv/bin/activate
pip install -r src/requirements.txt
python3 src/profile_olist.py                  # rapport docs/data_quality_report.md
python3 src/ingest_olist.py --dsn postgresql:///olist
```

Le profilage lit les CSV et produit `docs/data_quality_report.md`. L'ingestion charge les CSV dans staging puis les transforme vers le schéma olist. Les CSV sources ne doivent pas être réécrits.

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

Aucun code applicatif d'agent n'a été créé dans cette étape. Le dépôt contient le socle de données et les documents de conception pour que l'agent puisse être implémenté par la suite.

## Installation rapide (déjà fait)

```bash
# PostgreSQL démarré en Docker (container olist-postgres)
# Base de données olist créée et peuplée

# Dans le dossier du projet :
cd enterprise-data-agent
source .venv/bin/activate
pip install -r src/requirements.txt

# Vérifier les contrôles de base
psql -h localhost -U postgres -d olist -c "SELECT count(*) FROM olist.orders;"
# → 99441

# Lancer le profilage (produit docs/data_quality_report.md)
python3 src/profile_olist.py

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

Ce projet est en phase de prototype architecturale. Les spécifications, décisions et modèles sont documentés dans le dépôt pour permettre une implémentation ultérieure par des développeurs ou des chercheurs en intelligence artificielle décisionnelle.