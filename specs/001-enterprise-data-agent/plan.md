# Plan d’implémentation : agent d’intelligence des données d’entreprise

> **Document initial (2026-12-09), conservé pour l'historique.** Les décisions
> postérieures (ADR-010, ADR-011, ADR-013, ADR-014) et la vision cible sont dans
> `docs/architecture/`. Les mentions « aucun code applicatif » et « aucun
> framework de test » ci-dessous décrivent l'état d'origine, plus l'état actuel.

**Branche Spec Kit** : 001-enterprise-data-agent | **Date** : 2026-12-09 | **Spécification** : spec.md  
**Document source** : specs/001-enterprise-data-agent/spec.md

## Résumé

Construire progressivement un agent générique d’analyse de données, en validant d’abord sur Olist un parcours de comparaison de revenus dans PostgreSQL. L’agent devra produire des calculs reproductibles, expliciter leur définition et leurs limites, puis décomposer les variations par catégorie et État. Le périmètre s’appuie sur le pipeline de données existant et ne suppose pas de RAG ni de MCP au premier parcours. L’architecture est une **orchestration modulaire** (ADR-003 révisé le 2026-12-12) : les responsabilités sont séparées et testables, mais le multi-agent n’est pas une cible obligatoire. Il devient une option si une mesure (routage, latence, coût, besoin de vérification indépendante) le justifie.

## Contexte technique

**Langage/version** : Python; version cible à fixer lors du prototype.  
**Dépendances principales** : psycopg 3 existe déjà pour l’ingestion; L’orchestration et l’observabilité sont maison, sans LangGraph ni LangSmith (ADR-011). L’interface est décidée (2026-12-11) : **Next.js + React + TypeScript**, **Tailwind CSS + shadcn/ui**, servis par une API **FastAPI** ; PostgreSQL reste l’entrepôt. Streamlit est écarté (voir `docs/ui.md`).  
**Stockage** : PostgreSQL, avec schémas staging et olist présents dans src/pipeline/sql/schema.sql.  
**Vérification** : contrôles SQL reproductibles et scénarios de validation manuelle; aucun framework de test n’est imposé dans cette spécification.  
**Plateforme cible** : poste de développement local au départ.  
**Type de projet** : agent analytique avec interface légère, choix de forme à valider par le prototype.  
**Objectifs de performance** : non fixés; le jeu Olist comporte environ 100 000 commandes et 1 000 163 lignes de géolocalisation brutes.  
**Contraintes** : lecture seule à l’exécution; les fichiers source Olist restent inchangés; les requêtes doivent éviter les duplications dues aux relations un-à-plusieurs.  
**Échelle** : une base PostgreSQL locale issue des neuf CSV Olist; aucune exigence multi-utilisateur ou production n’est définie.

## Vérification de conformité à la constitution

- Agent générique avec un premier cas d’usage Olist : conforme.
- Calculs vérifiables, hypothèses et limites explicites : conforme.
- Compte PostgreSQL et exécution en lecture seule : exigence bloquante.
- Élargissement limité aux besoins observés : conforme.
- Risque à traiter avant ingestion/agent : la transformation actuelle charge les catégories uniquement depuis le fichier de traduction. Deux valeurs présentes dans les produits ne sont pas traduites, ce qui peut faire échouer la clé étrangère produit-catégorie.

## Architecture et séquencement

1. **Stabiliser le socle Olist** : conserver la zone staging, corriger le chargement du référentiel de catégories pour inclure les valeurs source non traduites, et documenter les contrôles qualité.
2. **Appliquer la sémantique de revenu approuvée** (2026-12-09, `docs/metrics/revenue.md`) : montant produit hors fret, fret et paiements comme mesures séparées.
3. **Créer une tranche analytique en lecture seule** : schéma explicite, validation des requêtes, limites de temps et de lignes, résultats typés.
4. **Ajouter le parcours US1** : produire la comparaison de périodes et une réponse justifiée à partir des résultats SQL.
5. **Ajouter US2** : décomposer par catégorie et État; vérifier la conservation du total et gérer les traductions absentes.
6. **Orchestration et interface** : garder Python/PostgreSQL; orchestration et télémétrie maison, sans LangGraph ni LangSmith (ADR-011). L’interface est fixée : Next.js + React + TypeScript, Tailwind + shadcn/ui, API FastAPI (`docs/ui.md`).

## Structure prévue

    data/raw/olist/                  CSV Olist immuables
    docs/schema.md                   schéma PostgreSQL existant
    src/pipeline/ingest_olist.py              ingestion Olist existante
    src/pipeline/sql/schema.sql                   tables staging et Olist existantes
    src/pipeline/sql/transform.sql                transformations existantes, à corriger avant ingestion
    src/agent/                       futurs outils, flux et réponse analytique
    specs/001-enterprise-data-agent/ spécification et documents de conception

**Décision de structure** : garder le pipeline de données existant; ajouter les composants d’agent sous src/agent seulement au moment de l’implémentation. Aucun code applicatif n’est créé par ce plan.

## Risques et arbitrages

| Risque | Traitement prévu |
|---|---|
| « Revenu » peut désigner prix produit, prix + fret ou paiements | Définition approuvée : prix produit hors fret, annulations exclues; fret et paiements affichés séparément |
| Deux catégories n’ont pas de traduction | Garder les noms source dans la dimension et éviter une perte ou erreur de FK |
| 1 076 commandes présentent un écart de plus de 0,01 entre prix + fret et paiements | Utiliser les lignes d’articles pour l’indicateur approuvé et afficher le rapprochement comme contrôle qualité |
| Jointures entre articles, paiements et avis peuvent multiplier les montants | Agréger chaque fait au grain commande avant de joindre |
| Catégories, États ou dates incomplets | Signaler les valeurs non classées et préserver les totaux contrôlables |

## Suivi de complexité

Le premier parcours ne dépend ni du RAG ni du MCP, mais il est conçu pour les accueillir (ADR-002 §6); l’orchestration multi-agent reste possible (ADR-003) et s’obtiendrait par l’ajout d’étapes, sans cadre logiciel externe, si des mesures le justifient. L’orchestration est écrite explicitement (étapes typées, routage, reprise, budget de tentatives) plutôt que fournie par un cadre logiciel (ADR-011). L’interface Web (Next.js/React/TypeScript + FastAPI) ajoute un service d’interface frontale et une API : c’est un choix de produit assumé, et non une nécessité du premier parcours SQL, qui se valide d’abord en ligne de commande.
