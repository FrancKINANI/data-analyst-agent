# Plan d’implémentation : agent d’intelligence des données d’entreprise

> **Document initial (2026-12-09), conservé pour l'historique.** Les décisions
> postérieures (ADR-010, ADR-011, ADR-013, ADR-014) et la vision cible sont dans
> `docs/architecture/`. Les mentions « aucun code applicatif » et « aucun
> cadre de test » ci-dessous décrivent l'état d'origine et ne décrivent plus
> l'état actuel : voir la section « État réel au 2026-12-14 ».

## État réel au 2026-12-14

Ce plan décrit le **séquencement d'origine**. Il ne porte pas les statuts : la
référence canonique reste
[`docs/architecture/implementation-status.md`](../../docs/architecture/implementation-status.md).
La section ci-dessous dit seulement, pour éviter une lecture périmée, ce que
les six étapes du plan sont devenues.

| Étape prévue (2026-12-09) | État au 2026-12-14 | Preuve principale |
|---|---|---|
| 1. Stabiliser le socle Olist | livré : ingestion, schéma, contrôle qualité, anomalies documentées | `src/pipeline/`, `docs/data_quality_report.md`, `tests/test_integration.py` |
| 2. Appliquer la sémantique du revenu | livré : `measures.json` exécutable, formule stricte validée au chargement | `src/agent/core/semantic.py`, `src/agent/packs/olist/sql.py`, `docs/metrics/revenue.md` |
| 3. Tranche analytique en lecture seule | livré : outils statiques, linter et transaction en lecture seule, plafonds | `src/agent/packs/olist/tools.py`, `src/agent/core/guard.py`, `docs/security.md` |
| 4. Parcours US1 | livré : comparaison qualifiée (base faible, base nulle, mois manquants, couverture partielle), preuve canonique et calcul effectif | `src/agent/packs/olist/workflows/revenue_change.py`, `analysis/variation_qualification.py`, `tests/test_evaluation.py` |
| 5. Parcours US2 | livré : décomposition par catégorie et État, réconciliée au centime, sans causalité | `src/agent/packs/olist/workflows/revenue_drivers.py`, `docs/metrics/revenue.md` |
| 6. Orchestration et interface | livré en prototype : orchestration et télémétrie maison, interface Next.js, supervision, conversation ancrée dans le registre | `src/api/main.py`, `src/agent/core/orchestration/`, `web/`, `docs/ui.md` |

Le plan ne prévoyait ni le contrat de réponse (`evidence`, `capability`), ni la
qualification des variations, ni l'évaluation déterministe : ces travaux ont été
ajoutés par les phases 8 et 9 de `tasks.md` et par ADR-008, ADR-014 et ADR-018.
Restent non livrés, sans être réécrits ici : persistance des niveaux 3 et 4,
types de graphiques autres que `bar`, export, RAG, exécution Python isolée,
Text-to-SQL contrôlé (ADR-005), espaces de travail (ADR-016) et déploiement
entreprise. La liste opposable est le « Backlog restant au 2026-12-14 » de
`tasks.md`.

### Tenue à jour

Tout changement de code met à jour, dans le même travail :

- `specs/001-enterprise-data-agent/tasks.md` (état des tâches) ;
- `docs/architecture/implementation-status.md` (statut canonique, preuve, date) ;
- le document de domaine concerné (`docs/metrics/`, `docs/capabilities.md`,
  `docs/security.md`, `docs/evaluation_framework.md`, `docs/ui.md`) ;
- ce plan, si le périmètre ou le séquencement change réellement — pas pour
  recopier un statut ;
- un ADR, si une décision structurante est prise ou amendée.

Une date de vérification ne s'écrit qu'après une exécution réelle : sans cela,
le statut reste `planned` ou `partial`.

**Branche Spec Kit** : 001-enterprise-data-agent | **Date** : 2026-12-09 | **Spécification** : spec.md  
**Document source** : specs/001-enterprise-data-agent/spec.md

## Résumé

Construire progressivement un agent générique d’analyse de données, en validant d’abord sur Olist un parcours de comparaison de revenus dans PostgreSQL. L’agent devra produire des calculs reproductibles, expliciter leur définition et leurs limites, puis décomposer les variations par catégorie et État. Le périmètre s’appuie sur le pipeline de données existant et ne suppose pas de RAG ni de MCP au premier parcours. L’architecture est une **orchestration modulaire** (ADR-003 révisé le 2026-12-12) : les responsabilités sont séparées et testables, mais le multi-agent n’est pas une cible obligatoire. Il devient une option si une mesure (routage, latence, coût, besoin de vérification indépendante) le justifie.

## Contexte technique

**Langage/version** : Python (cible fixée depuis : 3.12 et 3.13 en CI, 3.14 en local).  
**Dépendances principales** : psycopg 3 existe déjà pour l’ingestion; L’orchestration et l’observabilité sont maison, sans LangGraph ni LangSmith (ADR-011). L’interface est décidée (2026-12-11) : **Next.js + React + TypeScript**, **Tailwind CSS + shadcn/ui**, servis par une API **FastAPI** ; PostgreSQL reste l’entrepôt. Streamlit est écarté (voir `docs/ui.md`).  
**Stockage** : PostgreSQL, avec schémas staging et olist présents dans src/pipeline/sql/schema.sql.  
**Vérification** : contrôles SQL reproductibles et scénarios de validation
manuelle; aucun cadre de test n’était imposé dans cette spécification. Depuis,
le cadre est défini et implémenté : voir `docs/evaluation_framework.md`.
**Plateforme cible** : poste de développement local au départ.  
**Type de projet** : agent analytique avec interface web (choix arrêté le 2026-12-11, `docs/ui.md`).  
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
    src/agent/                       outils, flux et réponse analytique livrés
    src/api/                         API FastAPI (asks, preuves, supervision)
    web/                             interface Next.js (docs/ui.md)
    specs/001-enterprise-data-agent/ spécification et documents de conception

**Décision de structure** : garder le pipeline de données existant; ajouter les composants d’agent sous src/agent seulement au moment de l’implémentation. Aucun code applicatif n’était créé par ce plan initial ; les composants d’agent, l’API et l’interface existent désormais sous `src/agent/`, `src/api/` et `web/`.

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
