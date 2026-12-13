# Couche sémantique — v0.1 (validée)

> **Statut : cible validée le 2026-12-12.** Le registre unique est livré le
> 2026-12-12 (`packs/olist/measures.json` + `core/semantic.py`). Le catalogue
> documentaire en est désormais un reflet, plus une seconde source.

## 1. Rôle

La couche sémantique est la **définition exécutable** du métier :

- quels indicateurs existent ;
- comment chacun se calcule (formule, colonnes, jointures) ;
- à quel grain ;
- avec quels filtres par défaut ;
- dans quelles unités ;
- avec quel statut de disponibilité ;
- sous quelle version et sous la responsabilité de qui.

Il ne contient ni documents, ni données, ni code exécuté.

## 2. État actuel

| Élément | Emplacement | État |
|---|---|---|
| Définitions (source unique) | `packs/olist/measures.json` | **livré** : version, propriétaire, statut, formule, grain, filtres, unité |
| Dimensions (source unique) | `packs/olist/dimensions.json` | **livré** : catégorie, État client ; colonne, grain, seau inconnu, version |
| SQL dérivé | `packs/olist/sql.py` | **livré** : formule, alias, filtre de statut et colonne temporelle lus dans la définition |
| Modèle et validation | `core/semantic.py` | **livré** : statuts, alias, cohérence, refus explicite |
| Vue `implemented` | `packs/olist/schema.py` (`MEASURES`) | **dérivée** du registre, plus aucune définition écrite ici |
| Catalogue métier | `docs/KPI_definitions.md` | reflet documentaire, à corriger s'il diverge |
| Définition du revenu | `docs/metrics/revenue.md` | approuvée ; version 1 dans le registre |
| Vocabulaires | `packs/olist/schema.py` | statuts et États, non versionnés (limite assumée) |

Le risque de divergence entre trois endroits est levé pour les définitions :
`GET /api/metrics`, le prompt et la validation à l'exécution lisent le même
fichier.

## 3. Modèle livré (incrément 3)

Une définition par indicateur, dans un format lisible et validable (YAML ou
JSON), par exemple :

```yaml
id: revenue
domain: olist
label: Montant produit
status: implemented          # defined | validated | implemented | unavailable | deprecated
version: 3
owner: porteur-du-projet
valid_from: 2026-12-09
formula: SUM(order_items.price)
grain: order_item            # order_item | order | customer | period | project
required_columns:
  - order_items.price
  - orders.purchase_ts
  - orders.status
default_filters:
  exclude_status: [canceled, unavailable]
unit: BRL
source: olist_postgres
tests:
  - reconciliation: revenue_reference_2017
```

Le registre est la source unique ; le prompt, `/api/metrics` et la validation
d'exécution en dérivent. Aucune définition n'est recopiée ailleurs.

## 4. Cycle de vie

| Statut | Sens | Peut être utilisé dans une réponse ? |
|---|---|---|
| `defined` | formule rédigée, non validée | non |
| `validated` | définition approuvée, pas d'outil | non — l'agent le dit |
| `implemented` | outil + tests + données | oui |
| `unavailable` | donnée absente | non — l'agent l'explique |
| `deprecated` | remplacé | non |

Une transition de statut est un changement documenté, pas une modification
silencieuse. Une définition `implemented` sans données devient `unavailable` :
c'est un défaut à corriger, pas à masquer.

## 5. Gouvernance

- **Un propriétaire par indicateur** ; lui seul valide la formule.
- **Une version** par définition ; une réponse peut citer la version utilisée.
- **Un journal de changements** : qui, quand, pourquoi.
- **Compatibilité** : renommer un indicateur crée un alias `deprecated`, jamais
  une suppression sèche.
- **Tests obligatoires** : cohérence (`average_ticket × order_count ≈ revenue`),
  réconciliation avec une requête de référence, absence de double définition.

## 6. Rapports avec les autres sous-systèmes

| Avec | Rapport |
|---|---|
| Catalogue de données | le catalogue décrit les objets physiques ; la couche sémantique les référence par nom |
| Base de connaissances | les documents expliquent et contextualisent ; la couche sémantique définit le calcul |
| Outils | chaque outil implémente une définition `implemented` |
| Prompt | reçoit les définitions filtrées par statut et par domaine |
| API | `/api/metrics` expose les définitions `implemented` |

## 7. Ce que la couche sémantique ne fait pas

- Il ne stocke pas de documents ni de procédures.
- Il ne calcule pas les chiffres : il dit comment les calculer.
- Il n'accepte pas une définition générée par un modèle sans validation humaine.
- Il ne cache pas une indisponibilité derrière une formule approchante.

## 8. Critères de sortie de l'incrément

| # | Critère | État (2026-12-12) |
|---|---|---|
| 1 | Un registre unique remplace la duplication code / catalogue | **atteint** : `measures.json`, `schema.MEASURES` dérivé |
| 2 | `GET /api/metrics` et le contexte du prompt en dérivent | **atteint** |
| 3 | Un indicateur non disponible est refusé explicitement | **atteint** : refus déterministe avant l'appel au modèle |
| 4 | Les tests de cohérence sont dans la CI | **atteint** : `tests/test_semantic.py` |
| 5 | Une réponse cite la version de définition utilisée | **atteint** : `metric_version` et `evidence.indicator_version` |

Le cycle de vie est appliqué : `payments_total` est `validated` (aucun outil),
`average_ticket` est `defined` (deux questions métier ouvertes),
`gross_margin`/`return_rate`/`project_completion_rate` sont `unavailable`. Les
dimensions suivent le même cycle : `category` et `customer_state` sont
`implemented` en version 1.
