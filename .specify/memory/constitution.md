<!-- Proposition de révision soumise au porteur du projet. Le statut de ratification n'est pas modifié par l'agent. -->
# Enterprise Data Intelligence System — Constitution

**Version** : 0.2.0-proposition | **Statut** : en attente de ratification | **Date** : 2026-12-11

> Ce document remplace le brouillon 0.1.0. Il est proposé, pas ratifié. Les
> principes ci-dessous engagent le projet seulement après accord explicite du
> porteur du projet.

## Principes fondamentaux

### 1. Vision système complète, livraison incrémentale
Le système cible complet est conçu avant d'être construit : couches,
responsabilités, frontières de confiance et dépendances. La construction procède
ensuite par incréments petits et vérifiables indépendamment. Concevoir n'est pas
figer : les décisions restent révisables par ADR, mais aucune capacité n'est
ajoutée sans être située dans la cible.

### 2. Séparation des responsabilités
Le cœur reste indépendant des domaines métier, des sources de données et de la
présentation. Une connaissance métier vit dans un pack ; une règle de sécurité
vit dans le cœur ; une décision d'affichage vit dans l'interface.

### 3. Intelligence adossée à des preuves
Toute conclusion analytique est traçable jusqu'aux données, aux définitions
d'indicateurs, aux transformations et aux sources. Une réponse sans preuve n'est
pas une réponse.

### 4. Sémantique métier explicite
Indicateurs, règles métier, unités, grains et filtres sont définis et versionnés.
Un indicateur n'est opérationnel que si sa définition est validée **et** que les
données nécessaires existent.

### 5. Sécurité dès la conception
L'accès suit le moindre privilège. L'accès aux données, la récupération
documentaire et l'exécution d'outils appliquent des autorisations explicites.
Plusieurs barrières indépendantes protègent chaque frontière.

### 6. Responsabilité humaine
Les agents de codage peuvent implémenter et proposer des décisions. Les décisions
d'architecture restent révisables et approuvées par le porteur du projet. Une
proposition n'est jamais présentée comme une décision approuvée.

### 7. Évaluation avant extension
Une nouvelle capacité arrive avec des critères d'acceptation, des tests et des
exigences de qualité mesurables. Ce qui n'est pas évalué n'est pas considéré
comme livré.

### 8. Simplicité plutôt que complexité artificielle
Le multi-agent, le RAG et les frameworks externes n'entrent que lorsqu'un besoin
mesurable les justifie. Le nombre d'agents n'est pas un indicateur de maturité.

## Principes de développement

- Développement guidé par la spécification.
- Implémentation assistée par IA.
- Revue d'architecture humaine.
- Vérification incrémentale, tests avant fonctionnalité.
- Documentation qui évolue avec l'implémentation, y compris sur ce qui n'est
  pas fait.

## Contraintes du projet

- Source initiale : les neuf CSV Olist de `data/raw/olist` ; les fichiers bruts
  restent immuables.
- Base analytique : PostgreSQL, séparation `staging` / modèle typé Olist.
- Python pour l'agent et l'API (FastAPI) ; interface Next.js + React +
  TypeScript, Tailwind CSS + shadcn/ui (ADR-010).
- L'orchestration et l'observabilité sont maison, sans LangGraph ni LangSmith
  (ADR-011).
- Le montant produit et le fret restent des mesures distinctes, selon
  `docs/metrics/revenue.md`.
- Le cœur ne contient aucun nom de table, de mesure ou de vocabulaire métier.

## Flux de développement

1. Spécifier le parcours, les métriques et les critères d'acceptation.
2. Vérifier le schéma et les données, anomalies connues comprises.
3. Concevoir la tranche minimale avec accès SQL en lecture seule.
4. Écrire les tests, puis implémenter.
5. Vérifier sur les données réelles quand la tranche touche la base.
6. Documenter les décisions, les limites et l'écart entre prévu et livré.

## Gouvernance

Toute modification de principe est proposée dans une mise à jour documentée. Les
changements de définition métier sont signalés dans les spécifications. Une revue
de conformité vérifie la traçabilité des réponses, la lecture seule, l'honnêteté
de l'état et la simplicité du périmètre. Le porteur du projet ratifie la
constitution et les décisions structurantes ; l'agent les propose et les met en
œuvre.

## Journal des versions

| Version | Date | Changement |
|---|---|---|
| 0.1.0 | 2026-12-09 | Premier brouillon, ratification en attente |
| 0.2.0-proposition | 2026-12-11 | Vision système complète, responsabilité humaine, honnêteté de l'état, évaluation avant extension ; multi-agent requalifié en option ; clause « aucun code avant validation » remplacée par les tests avant fonctionnalité. **En attente de ratification.** |
