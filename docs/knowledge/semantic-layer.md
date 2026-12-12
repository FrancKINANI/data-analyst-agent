# Semantic Layer — v0.1 (validée)

> **Statut : cible validée le 2026-12-12 par le porteur du projet.** Le semantic
> layer est aujourd'hui partiel : définitions dans le code et dans un catalogue
> documentaire, sans registre versionné unique.

## 1. Rôle

Le semantic layer est la **définition exécutable** du métier :

- quels indicateurs existent ;
- comment chacun se calcule (formule, colonnes, jointures) ;
- à quel grain ;
- avec quels filtres par défaut ;
- dans quelles unités ;
- avec quel statut de disponibilité ;
- sous quelle version et sous la responsabilité de qui.

Il ne contient ni documents, ni données, ni code exécuté.

## 2. État actuel

| Élément | Emplacement | Limite |
|---|---|---|
| Mesures implémentées | `packs/olist/schema.py` (`MEASURES`) | pas de version ni de propriétaire |
| Catalogue métier | `docs/KPI_definitions.md` | document, non consommé par le code |
| Définition du revenu | `docs/metrics/revenue.md` | approuvée, mais non liée à une version |
| Vocabulaires | `packs/olist/schema.py` | statuts et États, non versionnés |

Risque actuel : trois endroits peuvent diverger. Le catalogue documentaire a
déjà contenu des indicateurs non calculables ; c'est le défaut que ce layer doit
empêcher.

## 3. Modèle cible (à valider à l'incrément 3)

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
| Data Catalog | le catalogue décrit les objets physiques ; le semantic layer les référence par nom |
| Knowledge Base | les documents expliquent et contextualisent ; le semantic layer définit le calcul |
| Outils | chaque outil implémente une définition `implemented` |
| Prompt | reçoit les définitions filtrées par statut et par domaine |
| API | `/api/metrics` expose les définitions `implemented` |

## 7. Ce que le semantic layer ne fait pas

- Il ne stocke pas de documents ni de procédures.
- Il ne calcule pas les chiffres : il dit comment les calculer.
- Il n'accepte pas une définition générée par un modèle sans validation humaine.
- Il ne cache pas une indisponibilité derrière une formule approchante.

## 8. Critères de sortie de l'incrément

1. Un registre unique remplace la duplication code / catalogue.
2. `GET /api/metrics` et le contexte du prompt en dérivent.
3. Un indicateur `unavailable` est refusé explicitement par l'agent.
4. Les tests de cohérence sont dans la CI.
5. Une réponse cite la version de définition utilisée.
