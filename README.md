# Enterprise Data Intelligence Agent

Projet d’apprentissage et de démonstration : construire un agent générique capable de répondre à des questions analytiques en explorant PostgreSQL, en exécutant des requêtes contrôlées et en justifiant ses conclusions.

Le projet commence par une tranche métier limitée : analyser une variation de revenus dans le jeu public Olist Brazilian E-Commerce. L’agent applicatif n’est pas encore implémenté. Le dépôt contient déjà le jeu de données et un premier socle de profilage, de modélisation et d’ingestion Olist.

## Objectif produit

À terme, un utilisateur pose une question en langage naturel. L’agent doit comprendre la demande, explorer un schéma de données, interroger la base en lecture seule, vérifier ses calculs et répondre avec les preuves, les hypothèses et les limites pertinentes.

Le projet reste générique. Olist est le premier environnement de validation, pas le domaine définitif de l’agent.

## Premier cas d’usage

Répondre à une question telle que : « Pourquoi le chiffre d’affaires a-t-il changé entre ces deux périodes ? »

La définition du revenu est approuvée (voir `docs/metrics/revenue.md`) :

- montant des produits = somme de order_items.price;
- attribution temporelle à la date d’achat de la commande;
- commandes canceled et unavailable exclues;
- fret séparé et non inclus dans le montant produit;
- paiements utilisés pour le rapprochement, pas comme mesure de revenu.

Cette définition a été approuvée le 2026-12-09 et les requêtes de référence de `docs/schema.md` y sont alignées. Les CSV ne fournissent pas les coûts, les remboursements ni les marges; l’agent ne pourra donc pas mesurer la rentabilité ou établir une cause certaine. La devise BRL reste une hypothèse à confirmer.

## Données Olist présentes

Les neuf CSV se trouvent dans data/raw/olist/. Ils totalisent environ 120,4 MiB et 1 550 922 enregistrements hors en-têtes.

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

**Déjà présent** : ingestion PostgreSQL par staging, schéma relationnel typé, transformation géographique, script de profilage et documentation du modèle.

**À faire avant l’agent** : exécuter et examiner le profilage complet (`docs/data_quality_report.md` n’existe pas encore) et faire tourner l’ingestion une première fois. La dimension catégorie est corrigée : elle réunit désormais les catégories des produits et celles du fichier de traduction, si bien que les deux catégories non traduites ne bloquent plus la clé étrangère.

**À faire ensuite** : sécuriser un accès SQL en lecture seule, puis construire et valider le parcours de comparaison. La spécification et les tâches sont dans specs/001-enterprise-data-agent/.

Une inspection en lecture seule des CSV a également relevé 1 076 commandes pour lesquelles le total des lignes (prix + fret) diffère du total de paiements de plus de 0,01. Le paiement est donc un contrôle de rapprochement, pas un substitut silencieux au montant produit.

## Structure du projet

    data/raw/olist/                   CSV Olist d’origine
    data/processed/                   espace réservé pour les données préparées
    docs/schema.md                    modèle relationnel et requêtes de référence
    docs/metrics/revenue.md           définition approuvée du revenu
    src/profile_olist.py              profilage des CSV
    src/schema.sql                    tables staging et modèle Olist dans PostgreSQL
    src/transform.sql                 transformation staging vers Olist
    src/ingest_olist.py               chargement et transformation PostgreSQL
    specs/001-enterprise-data-agent/  spécification, plan, modèle et tâches

Les choix prévus — Python, PostgreSQL, LangGraph et Streamlit — sont détaillés dans les spécifications. LangGraph et Streamlit restent à confirmer au prototype; RAG et MCP ne sont pas nécessaires au premier parcours.

## Préparer la base Olist

Prérequis : PostgreSQL, Python et les dépendances listées dans src/requirements.txt.

Après correction de la dimension catégorie et validation du profilage :

    createdb olist
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r src/requirements.txt
    python3 src/profile_olist.py
    python3 src/ingest_olist.py --dsn postgresql:///olist

Le profilage lit les CSV et produit docs/data_quality_report.md. L’ingestion charge les CSV dans staging puis les transforme vers le schéma olist. Les CSV sources ne doivent pas être réécrits.

## Principes de conception

- Connexion de l’agent à PostgreSQL en lecture seule avec privilèges minimaux.
- Mesures, périodes, filtres et grain explicités dans les réponses.
- Agrégation des tables de faits avant les jointures qui pourraient multiplier les montants.
- Hypothèses et anomalies visibles; pas d’affirmation causale sans preuve.
- Démarrer par un cas d’usage vérifiable et ajouter de la complexité seulement si elle apporte une valeur mesurable.

## Spécifications

- Constitution : .specify/memory/constitution.md
- Besoins fonctionnels : specs/001-enterprise-data-agent/spec.md
- Plan : specs/001-enterprise-data-agent/plan.md
- Recherche : specs/001-enterprise-data-agent/research.md
- Modèle de données : specs/001-enterprise-data-agent/data-model.md
- Guide de validation : specs/001-enterprise-data-agent/quickstart.md
- Tâches : specs/001-enterprise-data-agent/tasks.md

Aucun code applicatif d’agent n’a été créé dans cette étape.
