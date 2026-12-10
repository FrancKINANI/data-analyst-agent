# Tâches : Enterprise Data Intelligence Agent

**Entrée** : documents de conception de specs/001-enterprise-data-agent/  
**Prérequis** : spec.md, plan.md, research.md, data-model.md  
**Tests** : aucune tâche de test automatisé n’est ajoutée; les critères de validation manuelle sont dans quickstart.md.

## Phase 1 : préparation commune

**But** : rendre les règles du modèle Olist assez solides pour l’analyse.

- [x] T001 [P] Mettre à jour le chargement de product_category pour conserver les catégories de produits sans traduction dans src/transform.sql
- [x] T002 Aligner les requêtes de référence de docs/schema.md sur l’indicateur approuvé (prix produit, fret séparé, annulations exclues) et documenter les catégories non traduites
- [x] T003 [P] Produire et examiner le rapport de qualité Olist via src/profile_olist.py et consigner les anomalies validées dans docs/data_quality_report.md

## Phase 2 : fondations analytiques

**But** : fournir une couche SQL bornée et traçable avant les parcours agent.

- [x] T004 Définir et documenter l’indicateur approuvé par l’utilisateur dans docs/metrics/revenue.md
- [ ] T005 Créer l’accès PostgreSQL analytique en lecture seule dans src/agent/tools/sql.py
- [ ] T006 Valider les requêtes et borner les tables, la durée et le volume de résultats dans src/agent/tools/sql.py
- [ ] T007 Créer le contexte du schéma et les règles de grain Olist dans src/agent/context/olist_schema.py

## Phase 3 : US1 — Comparer les revenus (P1)

**But** : répondre à une question comparative de bout en bout avec des valeurs reproductibles.

**Vérification indépendante** : comparer une réponse à la requête de référence décrite dans quickstart.md pour les mêmes périodes et filtres.

- [ ] T008 [US1] Interpréter l’indicateur, les périodes et les filtres dans src/agent/workflows/revenue_change.py
- [ ] T009 [US1] Générer, valider et exécuter la requête de comparaison mensuelle dans src/agent/workflows/revenue_change.py
- [ ] T010 [US1] Calculer les variations absolue et relative sans inclure les mois incomplets comme périodes complètes dans src/agent/analysis/period_comparison.py
- [ ] T011 [US1] Présenter les valeurs, la définition, les filtres et les limites dans src/agent/answers/revenue_change.py
- [ ] T012 [US1] Ajouter une interface de question/réponse minimale dans src/app.py après validation du choix Streamlit

## Phase 4 : US2 — Décomposer les facteurs (P2)

**But** : montrer où la variation descriptive s’est produite.

**Vérification indépendante** : les montants par catégorie/État réconcilient le total de période sous la même définition.

- [ ] T013 [US2] Calculer les contributions par catégorie, en préservant les catégories non traduites, dans src/agent/analysis/revenue_drivers.py
- [ ] T014 [US2] Calculer les contributions par État client sans multiplier les lignes d’articles dans src/agent/analysis/revenue_drivers.py
- [ ] T015 [US2] Rendre les segments triés et expliciter la différence entre décomposition et causalité dans src/agent/answers/revenue_drivers.py
- [ ] T016 [US2] Ajouter les visualisations de comparaison et de contributions dans src/app.py

## Dépendances et ordre d’exécution

- Phase 1 précède l’import et la validation analytiques.
- Phase 2 dépend de Phase 1 et bloque US1/US2.
- US1 (P1) dépend de Phase 2.
- US2 (P2) dépend du modèle et des règles établis pour US1; l’analyse peut commencer après Phase 2 mais doit réutiliser exactement la même mesure.
- Le MVP est US1. US2 ne démarre qu’après validation de la définition et de la réponse de comparaison.
- Le choix d’orchestration (LangGraph) et d’interface (Streamlit) est confirmé au moment où T008 et T012 sont planifiées.

## Opportunités de travail en parallèle

- T001 et T003 touchent des fichiers différents et peuvent être examinées séparément.
- Après la fondation, les travaux de calcul US1 et de conception de réponse peuvent être parallélisés si leurs contrats de données sont fixés.

## Stratégie de livraison

1. Corriger le référentiel de catégories et consigner les anomalies Olist.
2. Faire approuver la définition du revenu.
3. Livrer US1 en lecture seule, puis valider manuellement selon quickstart.md.
4. Ajouter la décomposition US2 après validation du MVP.
5. Décider ensuite si l’orchestration et l’interface prévues apportent assez de valeur.
