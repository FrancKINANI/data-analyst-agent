# Couche de connaissance d'entreprise — vue d'ensemble (validée)

> **Statut : périmètre validé le 2026-12-11 par le porteur du projet.** Aucun
> composant documentaire n'est implémenté. Ce document définit le périmètre avant
> toute technologie.

## 1. Pourquoi trois sous-systèmes

« Connaissance » recouvre trois problèmes distincts. Les fusionner produit un
objet ambigu, difficile à évaluer et impossible à sécuriser correctement.

| Sous-système | Question | Répond avec | Source de vérité |
|---|---|---|---|
| **Data Catalog** | Quelles données existent, où, à quel grain ? | tables, colonnes, types, clés, volumes | schéma physique / introspection |
| **Semantic Layer** | Que signifie un indicateur, comment le calculer ? | définitions, formules, filtres, versions | définition validée |
| **Knowledge Base** | Où est la procédure, la politique, l'analyse passée ? | passages de documents cités | document daté et versionné |

Un document ne fournit **jamais** un chiffre. Une définition ne raconte **jamais**
une procédure. Un schéma ne dit **jamais** quelle règle métier s'applique.

## 2. État actuel

| Capacité | Statut | Emplacement |
|---|---|---|
| Catalogue déclaratif | partiel | `packs/olist/source.py`, `entities` |
| Introspection de schéma | livré (bornée, métadonnées) | `core/introspection.py`, `GET /api/sources/{id}/schema` |
| Définitions de mesures | livré (registre versionné) | `packs/olist/measures.json`, `core/semantic.py` |
| Catalogue métier avec statuts | livré (document) | `docs/KPI_definitions.md` |
| Définition du revenu | livré (document) | `docs/metrics/revenue.md` |
| Ingestion documentaire | prévu | — |
| Recherche et citations | prévu | — |
| Permissions documentaires | prévu | — |

## 3. Trois contextes de récupération

| Contexte | Mécanisme | Contenu | Statut |
|---|---|---|---|
| Conversation | mémoire SQLite | tours, réécriture, paramètres | livré |
| Données | outils SQL | agrégats calculés | livré (US1) |
| Documents | recherche documentaire | passages cités | prévu |

Une réponse doit déclarer lequel elle a utilisé. Un chiffre ne peut venir que du
contexte « données ».

## 4. Principes

1. **Citation avant synthèse** : un passage est cité avec `doc_id`, version et
   section ; sans citation, pas d'affirmation documentaire.
2. **Fraîcheur visible** : un document périmé est signalé, pas silencieusement
   utilisé.
3. **Contradictions visibles** : deux documents qui se contredisent sont
   exposés, pas arbitrés par le modèle.
4. **Permissions avant récupération** : on ne récupère que ce que l'appelant a
   le droit de voir.
5. **Documents non fiables** : le contenu est une donnée, jamais une instruction.
6. **Évaluation d'abord** : pas d'index vectoriel sans corpus et mesure de rappel.

## 5. Ce que la couche n'est pas

- Un wiki : elle ne remplace pas la source documentaire, elle l'indexe.
- Une base de vérité métier : les définitions exécutables vivent dans le
  semantic layer.
- Un accès direct aux données : les documents ne produisent pas de chiffres.
- Un chatbot généraliste : hors corpus, elle dit qu'elle ne trouve pas.

## 6. Documents de ce dossier

| Fichier | Contenu |
|---|---|
| `knowledge-layer-overview.md` | ce document : périmètre et principes |
| `document-ingestion.md` | import, extraction, découpage, versions, permissions |
| `retrieval-strategy.md` | routage, recherche, citations, évaluation |
| `semantic-layer.md` | définitions métier exécutables et gouvernance |

## 7. Dépendances

- La **Knowledge Base** dépend du semantic layer pour distinguer « définition »
  et « document ».
- Le **routage** dépend de la mémoire conversationnelle (déjà livrée) pour
  comprendre une question de suivi.
- Les **permissions** dépendent de l'identité (incrément 7). Sans identité, la
  base documentaire reste mono-utilisateur.
