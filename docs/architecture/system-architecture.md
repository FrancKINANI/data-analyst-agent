# Architecture système — v0.1 (validée)

> **Statut : cible validée le 2026-12-12 par le porteur du projet.** Ce document
> décrit le système cible et fait référence. Il n'autorise pas à lui seul une
> implémentation : chaque incrément garde ses critères de sortie
> (`architecture-roadmap.md`). Les statuts `livré`, `partiel`, `prévu` décrivent
> l'état réel, pas une intention.

## 1. Objectif

Un **Enterprise Data Intelligence System** : répondre à des questions
analytiques en langage naturel sur des données d'entreprise, avec des preuves
traçables, des définitions métier explicites et une capacité à s'étendre à
d'autres domaines que Olist.

Le système doit savoir faire trois choses distinctes, souvent confondues :

1. **interroger des données** (chiffres, agrégats, comparaisons) ;
2. **interpréter le métier** (définitions, grains, filtres, règles) ;
3. **retrouver de la connaissance** (documents, procédures, politiques).

## 2. Principes directeurs

- **Vision complète, livraison incrémentale** : la cible est documentée, chaque
  incrément est vérifiable seul.
- **Séparation des responsabilités** : le cœur ignore le domaine ; l'interface
  ne calcule rien ; une définition métier vit dans le semantic layer.
- **Preuve avant conclusion** : aucun chiffre sans trace, aucune définition sans
  statut, aucun document sans citation.
- **Sécurité en profondeur** : lecture seule, moindre privilège, bornes, secrets
  hors des artefacts.
- **Honnêteté de l'état** : ce qui n'est pas livré est marqué `prévu`.

## 3. Vue d'ensemble

![Architecture cible — couches, composants et flux](../diagrams/system-architecture.svg)

```
┌──────────────────────────────────────────────────────────────────────┐
│ EXPERIENCE LAYER                                                     │
│   API FastAPI · application Next.js · rapports · monitoring          │
├──────────────────────────────────────────────────────────────────────┤
│ AGENT ORCHESTRATION LAYER                                            │
│   intention · planification · routage · exécution d'outils · contrôle│
├──────────────────────────────────────────────────────────────────────┤
│ DATA INTELLIGENCE                 │ ENTERPRISE KNOWLEDGE              │
│   catalogue de sources            │   semantic layer (définitions)    │
│   introspection de schéma         │   base documentaire (RAG)         │
│   SQL validé · outils · analyse   │   glossaire · procédures          │
├───────────────────────────────────┴──────────────────────────────────┤
│ VERIFICATION & EVALUATION                                            │
│   preuves · réconciliation · cohérence · benchmarks                  │
├──────────────────────────────────────────────────────────────────────┤
│ SECURITY & GOVERNANCE                                                │
│   identité · permissions · politiques · audit · provenance           │
├──────────────────────────────────────────────────────────────────────┤
│ SOURCES                                                              │
│   PostgreSQL Olist · autres bases · fichiers · APIs · documents      │
└──────────────────────────────────────────────────────────────────────┘
   Transversal : observabilité, configuration, coûts, exploitation
```

Les flèches de dépendance vont **vers le bas** : l'expérience appelle
l'orchestration, qui appelle les capacités ; aucune couche basse ne connaît
l'interface. Le détail des flux est dans `data-flows.md`, les frontières de
confiance dans `trust-boundaries.md`.

## 4. Couches et composants

### 4.1 Experience Layer

| Composant | Responsabilité | Statut |
|---|---|---|
| API FastAPI (`src/api/`) | exposer découverte, analyse, conversation, monitoring | **livré** |
| Application Next.js | tableau de bord, assistant, écrans de monitoring | **prévu** |
| Rapports / exports | restituer une analyse hors session | **prévu** |

Règle : l'expérience ne calcule **aucun** chiffre. Elle affiche `result`,
`evidence`, `trace`, `limitations` tels que fournis.

### 4.2 Agent Orchestration Layer

| Composant | Responsabilité | Statut |
|---|---|---|
| Runner (`core/orchestration/`) | exécuter des étapes typées, router, reprendre, budgéter | **livré** |
| Interprétation (`interpret_question`) | question → paramètres validés | **livré** |
| Réécriture de suivi (`resolve_followup`) | question de suivi → question autoportante | **livré** |
| Sélection de capacité | choisir l'outil ou l'analyse adaptée | **partiel** — routage fixe |
| Planification générale | décomposer une question non couverte | **prévu** |
| Vérification | contrôler une conclusion avant restitution | **prévu** |

### 4.3 Data Intelligence Layer

| Composant | Responsabilité | Statut |
|---|---|---|
| Registre de sources (`core/registry.py`) | déclarer sources, tables autorisées, mesures, vocabulaires | **livré** |
| Introspection de schéma | lire tables, colonnes, types, clés d'une source autorisée | **prévu** |
| Linter SQL (`core/guard.py`) | refuser écritures, multi-instructions, tables hors périmètre | **livré** (lexical) |
| Exécution (`core/postgres.py`) | transaction `READ ONLY`, timeout, plafond, trace | **livré** |
| Outils analytiques (`packs/olist/tools.py`) | indicateurs et agrégats approuvés | **livré** (4 outils) |
| Analyse US1 | comparaison de revenus, réconciliation, réponse | **livré** |
| Analyse US2 | décomposition par catégorie et État | **partiel** — outils disponibles, parcours et réconciliation à faire |
| SQL généré contrôlé | répondre hors outils avec validation renforcée | **prévu** — conditions dans ADR-005 |

### 4.4 Enterprise Knowledge Layer

Trois sous-systèmes, à ne pas fusionner (voir §6) :

| Composant | Responsabilité | Statut |
|---|---|---|
| Catalogue de données | décrire les objets physiques : tables, colonnes, relations, grain | **partiel** — déclaratif + introspection bornée livrée |
| Semantic layer | définitions exécutables : indicateurs, dimensions, filtres, règles | **partiel** — registre livré (`measures.json`), dimensions non versionnées |
| Base documentaire | ingérer, indexer, citer et versionner les documents | **prévu** |

### 4.5 Verification & Evaluation Layer

| Composant | Responsabilité | Statut |
|---|---|---|
| Tests unitaires et d'intégration | verrouiller les contrats et la sécurité | **livré** |
| CI | exécuter tests et intégration à chaque push | **livré** |
| Réconciliation interne | vérifier la cohérence d'un résultat (somme, couverture) | **partiel** — US1 |
| Framework d'évaluation | mesurer justesse, groundedness, latence, coût | **prévu** — documenté, non outillé |
| Jeu de référence | questions et réponses attendues, régression | **prévu** |

### 4.6 Security & Governance

| Composant | Responsabilité | Statut |
|---|---|---|
| Lecture seule | transaction, timeout, plafond | **livré** |
| Hygiène des secrets | environnement uniquement, traces assainies | **livré** |
| Rôle PostgreSQL dédié | privilèges minimaux, distinct de l'ingestion | **prévu** — bloquant avant déploiement |
| Authentification / autorisation API | principal statique, isolation des conversations, rôle admin | **livré localement (ADR-015)** |
| Permissions documentaires | qui peut voir quel document | **prévu** |
| Audit et provenance | qui a demandé quoi, avec quelles preuves | **partiel** — runs et spans |

### 4.7 Sources

| Source | Statut |
|---|---|
| PostgreSQL Olist | **livré** |
| Autres bases SQL | **prévu** |
| Fichiers / APIs | **prévu** |
| Dépôts documentaires | **prévu** |

## 5. Ce que le système n'est pas

- Pas un générateur de SQL libre : le niveau 2 est conditionné (ADR-005).
- Pas un chatbot généraliste : il répond sur des données et des définitions
  autorisées.
- Pas une base de connaissances complète : la couche documentaire est un
  sous-système à construire, avec ses permissions et sa fraîcheur.
- Pas un système multi-agent par principe : l'orchestration est modulaire, le
  découpage en agents est une option mesurée (ADR-003, ratifié).

## 6. Trois connaissances, trois responsabilités

| Sous-système | Question | Exemple | Source de vérité |
|---|---|---|---|
| **Data Catalog** | « Quelles tables, colonnes et relations existent ? » | `olist.order_items.price` | schéma physique / introspection |
| **Semantic Layer** | « Que signifie `revenue`, à quel grain, avec quels filtres ? » | `revenue` = somme du prix produit, hors annulations | définition validée et versionnée |
| **Enterprise Knowledge Base** | « Où est la procédure de clôture mensuelle ? » | document interne, section 3 | document cité, avec version |

Les fusionner produirait un objet ambigu : un document ne définit pas un chiffre,
une définition ne raconte pas une procédure, un schéma ne dit pas quelle règle
métier s'applique. Voir `docs/knowledge/`.

## 7. Invariants d'architecture

1. `src/agent/core/` ne contient aucun nom de table, de mesure ou de vocabulaire
   métier.
2. L'interface n'effectue aucun calcul métier.
3. Tout chiffre affiché possède une trace d'exécution.
4. Le modèle ne produit ni chiffre final, ni SQL exécuté sans validation.
5. L'écriture est impossible au niveau PostgreSQL, pas seulement au niveau du
   linter.
6. Un document récupéré est une donnée non fiable, jamais une instruction.
7. La mémoire conversationnelle n'est pas une base de connaissances.
8. Un composant est décrit avec son statut réel : `livré`, `partiel` ou `prévu`.
9. Aucun code généré n'est exécuté tel quel.

## 8. Décisions ouvertes

| Sujet | État | Document |
|---|---|---|
| Multi-agent ou orchestrateur unique | **ratifié** : orchestration modulaire, agent optionnel | ADR-003 |
| Registre vs introspection de schéma | **ratifié** : deux mécanismes distincts | ADR-004 |
| Activation du SQL généré | conditions posées, non activé | ADR-005, `security.md` |
| Séparation mémoire / RAG / données | **ratifié** : trois mécanismes | ADR-013 |
| Format du semantic layer | **tranché** : JSON versionné, propriétaire et statut par définition | `measures.json`, `docs/knowledge/semantic-layer.md` |
| Stratégie de récupération documentaire | à décider | `docs/knowledge/retrieval-strategy.md` |
| Authentification et permissions | à décider | `trust-boundaries.md` |

## 9. Hors périmètre de cette version

- Choix technologique d'index vectoriel.
- Déploiement, orchestration de conteneurs, multi-tenant.
- Coûts et quotas par utilisateur.
- Connecteurs autres que PostgreSQL Olist.

Ces sujets sont nommés pour ne pas être oubliés, pas décidés ici.
