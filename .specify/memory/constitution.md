<!-- Premier brouillon établi à partir du périmètre convenu; ratification utilisateur en attente. -->
# Enterprise Data Intelligence Agent — Constitution

## Principes fondamentaux

### 1. Agent générique, cas d’usage progressifs
Le produit reste un agent d’intelligence des données réutilisable entre domaines. Olist et l’analyse des variations de revenus constituent le premier cas d’usage, pas une architecture spécifique au commerce. Ajouter une capacité seulement lorsqu’un cas d’usage la justifie.

### 2. Réponses traçables
Toute conclusion analytique indique la période, la définition des indicateurs, les filtres, le grain des données et les tables interrogées. Distinguer les faits calculés des interprétations; ne pas présenter une corrélation comme une cause.

### 3. Accès aux données en lecture seule
Les connexions analytiques utilisent un compte PostgreSQL à privilèges minimaux. L’agent ne peut exécuter que des requêtes de lecture autorisées et limitées en coût et en volume; aucune écriture, suppression ou modification de schéma.

### 4. Sémantique métier explicite
Définir les métriques et leurs règles d’inclusion avant de comparer des périodes. Si la demande ne précise pas une définition importante, l’agent expose son hypothèse ou demande une clarification. Les anomalies et limites des données restent visibles.

### 5. Simplicité et validation incrémentale
Commencer par un flux complet et vérifiable pour l’analyse de revenus Olist. Conserver les choix déjà utiles et introduire orchestration, interface ou recherche documentaire uniquement quand leur valeur est démontrée.

## Contraintes du projet

- Source initiale : les neuf CSV publics Olist déjà placés dans data/raw/olist; les fichiers bruts restent immuables.
- Base analytique : PostgreSQL, avec séparation staging / modèle typé Olist.
- Langage prévu : Python pour l’agent et l’API (FastAPI). Interface décidée le 2026-12-11 : Next.js + React + TypeScript, Tailwind CSS + shadcn/ui. PostgreSQL comme entrepôt. L’orchestration et l’observabilité sont maison, sans LangGraph ni LangSmith (ADR-011).
- Le montant produit et le fret sont des mesures distinctes. La définition de « chiffre d’affaires » est provisoire jusqu’à validation utilisateur.
- Aucun code applicatif ne doit être produit avant validation des spécifications et de la définition du revenu.

## Flux de développement

1. Spécifier le parcours, les métriques et les critères d’acceptation.
2. Vérifier le schéma et les données Olist, y compris les anomalies connues.
3. Concevoir une tranche minimale avec accès SQL en lecture seule.
4. Implémenter et vérifier chaque tranche avant d’élargir le périmètre.
5. Documenter les décisions et les limites observées.

## Gouvernance

Cette constitution encadre les plans, tâches et implémentations du projet. Toute modification de principe doit être proposée dans une mise à jour documentée; les changements de définition métier doivent être signalés dans les spécifications. Une revue de conformité vérifie la traçabilité des réponses, la lecture seule et la simplicité du périmètre.

**Version** : 0.1.0 | **Ratifiée** : en attente | **Dernière modification** : 2026-12-09
