# Flux de données — v0.1 (validée)

> **Statut : référence validée le 2026-12-12 par le porteur du projet.** Les flux
> A et B sont livrés. Les flux C à E décrivent la cible et ne sont pas implémentés.

## Flux A — Question simple (livré)

```
POST /api/ask
  │
  ├─▶ 1. Interprétation LLM : question → paramètres (dates, statut)
  │      sortie validée contre le domaine (couverture, vocabulaires)
  │      invalide → 422 ; ambiguë → clarification
  │
  ├─▶ 2. Sélection de l'outil : comparaison de revenus (US1)
  │
  ├─▶ 3. Exécution : SQL paramétré → linter → transaction READ ONLY
  │      → timeout → plafond de lignes → 2 traces
  │
  ├─▶ 4. Réconciliation : mois incomplets, base à zéro, couverture
  │
  └─▶ 5. Réponse : constat + preuves + limites + run_id
```

Persistance : un run (`data/runs.sqlite3`) et des spans (`data/spans.jsonl`).
Aucun prompt, aucune clé, aucune ligne de données brute dans les spans.

## Flux B — Question de suivi (livré)

```
POST /api/ask  { question, thread_id }
  │
  ├─▶ 1. Chargement du thread : N derniers tours + résumé éventuel
  │
  ├─▶ 2. Réécriture LLM : question de suivi → question autoportante
  │      échec / sortie vide → déclin, on garde la question d'origine
  │
  ├─▶ 3. Interprétation sur la question réécrite (flux A, étapes 1–4)
  │
  └─▶ 4. Enregistrement du tour : question, réécriture, périodes, résultat, run
```

La question originale reste dans le run : l'utilisateur peut contester la
réécriture. Le tour n'est enregistré que si l'analyse aboutit.

## Flux C — Question documentaire (prévu)

```
POST /api/ask
  │
  ├─▶ 1. Routage : la question porte-t-elle sur une donnée ou une connaissance ?
  │      (heuristique explicite, pas de RAG systématique)
  │
  ├─▶ 2. Récupération : filtre permissions → recherche lexicale → top-k
  │
  ├─▶ 3. Assemblage : passages + métadonnées (doc_id, version, section)
  │      délimités comme DONNÉES NON FIABLES
  │
  ├─▶ 4. Réponse : synthèse avec citations ; aucun chiffre extrait d'un document
  │
  └─▶ 5. Si aucun passage : « je ne trouve pas », jamais une invention
```

Un document contradictoire est signalé (`source A dit X, source B dit Y`), pas
arbitré en silence. Un contenu hostile ne déclenche aucun outil.

## Flux D — SQL généré contrôlé (prévu, conditionné)

```
question hors outils
  │
  ├─▶ 1. Proposition de SQL par le modèle (schéma autorisé fourni)
  │
  ├─▶ 2. Validation syntaxique (AST) : une instruction, SELECT/WITH,
  │      fonctions autorisées, tables/colonnes de l'allowlist
  │
  ├─▶ 3. Estimation de coût (EXPLAIN) puis exécution READ ONLY
  │
  ├─▶ 4. Trace identique aux outils : SQL, paramètres, durée, lignes, troncature
  │
  └─▶ 5. En cas de doute : refus explicite, pas d'essai approximatif
```

Ce flux ne s'active qu'après les six conditions d'ADR-005. Aujourd'hui, une
question hors outils reçoit une réponse honnête ou une clarification.

## Flux E — Évaluation (prévu)

```
jeu de référence (questions + vérité terrain)
  │
  ├─▶ exécution de l'agent (faux modèle pour la reproductibilité)
  ├─▶ comparaison aux résultats attendus (chiffres, périodes, définitions)
  ├─▶ mesure : justesse, groundedness, latence, coût
  └─▶ seuils bloquants en CI
```

## Flux des définitions métier

```
propriétaire métier ──valide──▶ définition versionnée (semantic layer)
                                      │
                    ┌─────────────────┼──────────────────┐
                    ▼                 ▼                  ▼
              contexte du prompt  validation      GET /api/metrics
                                  d'exécution     (documentation)
```

Une définition ne vit qu'à un endroit : `packs/olist/measures.json`. Le code
(`schema.MEASURES`, dérivé), le prompt et l'API en sont des vues ; le catalogue
(`docs/KPI_definitions.md`) les reflète et doit être corrigé s'il diverge.

## Données conservées

| Artefact | Contenu | Sensible ? | Rétention |
|---|---|---|---|
| `runs.sqlite3` | état sérialisé du run, événements | question métier | locale, non versionnée |
| `spans.jsonl` | nom, statut, durée, attributs assainis | non (secrets filtrés) | locale, non versionnée |
| `conversations.sqlite3` | tours, paramètres, résultat agrégé | question métier | locale, non versionnée |
| Documents ingérés (futur) | texte, métadonnées, permissions | **oui** | à définir par politique |
| Journaux du fournisseur LLM | hors contrôle | **oui** | politique du fournisseur |

Règle : aucun secret, aucune chaîne de connexion, aucun prompt complet dans les
artefacts locaux.

## Points d'échec et comportement attendu

| Panne | Comportement |
|---|---|
| Pas de clé LLM | `503` explicite ; découverte et outils restent disponibles |
| LLM indisponible | 3 tentatives maximum, puis échec lisible |
| Paramètres hors domaine | `422`, aucune requête SQL |
| Base indisponible | erreur tracée, pas de réponse partielle silencieuse |
| Résultat tronqué | `truncated: true` + avertissement visible |
| Document absent (futur) | « je ne trouve pas », pas d'invention |
