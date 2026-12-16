# Contexte et relations des données

**Statut** : proposition d'architecture — à valider  
**Objectif** : formaliser la compréhension des relations, grains, jointures,
provenance et fraîcheur des données comme responsabilité explicite du catalogue
de données et de la couche sémantique.

---

## 1. Pourquoi ce concept ?

Le catalogue de données décrit *ce qui existe* (tables, colonnes, types).
La couche sémantique définit *ce que signifient* les mesures et dimensions.

Mais ni l'un ni l'autre ne répondent à :

- Comment `customer_id` relie-t-il le CRM, la facturation et le commercial ?
- Quelle jointure est naturelle, laquelle multiplie artificiellement les montants ?
- À quel grain une mesure est-elle agrégée quand elle est croisée avec une dimension ?
- D'où vient physiquement la donnée, quelles transformations a-t-elle subies ?
- Quelle est la fraîcheur effective (`max(purchase_ts)`, décalage d'ingestion) ?

Ces questions relèvent du **contexte et des relations des données**.

---

## 2. Responsabilités

| Domaine | Responsabilité | Intégré où |
|---|---|---|
| **Relations entre entités** | Clés étrangères logiques, cardinalités, chemins de jointure naturels | Catalogue de données |
| **Clés et chemins de jointure** | Jointures 1:1, 1:N, N:M ; détection des multiplications artificielles | Catalogue de données + couche sémantique |
| **Grain des tables** | Transactionnel ou agrégé ; cohérence dans les agrégations croisées | Catalogue de données |
| **Dépendances mesure ↔ dimension** | `revenue` par `category` (grain produit) ou `customer_state` (nécessite une jointure client) | Couche sémantique |
| **Provenance des données** | Source physique, ETL, transformations appliquées, responsables | Catalogue de données |
| **Fraîcheur** | `max(purchase_ts)`, décalage max d'ingestion, fenêtres comparables valides | Catalogue de données + couche sémantique |

---

## 3. Modèle de données proposé (JSON)

### 3.1 Relations entre entités (`entity-relationships.json`)

```json
{
  "version": 1,
  "entities": [
    {
      "name": "customer",
      "primary_key": "customer_id",
      "tables": ["olist.customers", "olist.orders"],
      "relationships": [
        {
          "target": "order",
          "type": "one-to-many",
          "foreign_key": "customer_id",
          "natural_join": true,
          "notes": "Un client a plusieurs commandes"
        }
      ]
    },
    {
      "name": "order",
      "primary_key": "order_id",
      "tables": ["olist.orders", "olist.order_items", "olist.payments", "olist.reviews"],
      "relationships": [
        {
          "target": "order_item",
          "type": "one-to-many",
          "foreign_key": "order_id",
          "natural_join": true,
          "risk": "multiplication",
          "notes": "Une commande a plusieurs lignes ; agréger AVANT jointure"
        },
        {
          "target": "payment",
          "type": "one-to-many",
          "foreign_key": "order_id",
          "natural_join": false,
          "risk": "multiplication",
          "notes": "Plusieurs paiements possibles ; réconciliation séparée"
        },
        {
          "target": "review",
          "type": "zero-or-one-to-one",
          "foreign_key": "order_id",
          "natural_join": true
        }
      ]
    },
    {
      "name": "product",
      "primary_key": "product_id",
      "tables": ["olist.products", "olist.order_items", "olist.product_category"],
      "relationships": [
        {
          "target": "order_item",
          "type": "one-to-many",
          "foreign_key": "product_id",
          "natural_join": true
        },
        {
          "target": "category",
          "type": "many-to-one",
          "foreign_key": "product_category_name",
          "natural_join": true,
          "notes": "Certaines catégories non traduites → seau inconnu"
        }
      ]
    },
    {
      "name": "seller",
      "primary_key": "seller_id",
      "tables": ["olist.sellers", "olist.order_items"],
      "relationships": [
        {
          "target": "order_item",
          "type": "one-to-many",
          "foreign_key": "seller_id",
          "natural_join": true
        }
      ]
    },
    {
      "name": "geolocation",
      "primary_key": "geolocation_zip_code_prefix",
      "tables": ["olist.geolocation_zip"],
      "relationships": [
        {
          "target": "customer",
          "type": "many-to-one",
          "foreign_key": "customer_zip_code_prefix",
          "natural_join": false,
          "notes": "Préfixe seulement, pas code postal complet"
        },
        {
          "target": "seller",
          "type": "many-to-one",
          "foreign_key": "seller_zip_code_prefix",
          "natural_join": false
        }
      ]
    }
  ]
}
```

### 3.2 Dépendances mesure ↔ dimension (`measure-dimension-dependencies.json`)

```json
{
  "version": 1,
  "dependencies": [
    {
      "measure": "revenue",
      "native_grain": "order_item",
      "compatible_dimensions": [
        { "dimension": "category", "join_path": "order_item → product → category", "risk": "none" },
        { "dimension": "customer_state", "join_path": "order_item → order → customer → state", "risk": "none" },
        { "dimension": "seller_state", "join_path": "order_item → seller → state", "risk": "none" },
        { "dimension": "month", "join_path": "order_item → order → purchase_ts", "risk": "none" }
      ],
      "incompatible_dimensions": [],
      "notes": "Agréger revenue au grain order_item AVANT toute jointure 1:N"
    },
    {
      "measure": "order_count",
      "native_grain": "order",
      "compatible_dimensions": [
        { "dimension": "customer_state", "join_path": "order → customer → state", "risk": "none" },
        { "dimension": "month", "join_path": "order → purchase_ts", "risk": "none" }
      ],
      "incompatible_dimensions": ["category"],
      "notes": "category nécessite jointure via order_item → multiplication"
    },
    {
      "measure": "freight",
      "native_grain": "order_item",
      "compatible_dimensions": [
        { "dimension": "category", "join_path": "order_item → product → category", "risk": "none" }
      ],
      "incompatible_dimensions": [],
      "notes": "Présenté séparément du revenue (définition approuvée)"
    }
  ]
}
```

### 3.3 Provenance et fraîcheur (`data-provenance.json`)

```json
{
  "version": 1,
  "sources": [
    {
      "table": "olist.orders",
      "source_system": "Olist CSV",
      "ingestion_script": "src/pipeline/ingest_olist.py",
      "transformations": [
        "Cast timestamps",
        "Trim et NULLIF sur les colonnes texte",
        "Aucune déduplication : order_id est la clé primaire"
      ],
      "freshness": {
        "max_event_timestamp": "2018-10-17",
        "ingestion_lag_max_hours": null,
        "last_ingested": null,
        "comparable_window_end": "2018-09-30"
      },
      "owner": "data-engineering",
      "last_validated": "2026-12-12"
    },
    {
      "table": "olist.order_items",
      "source_system": "Olist CSV",
      "ingestion_script": "src/pipeline/ingest_olist.py",
      "transformations": [
        "Cast price, freight_value to numeric(12,2)",
        "Validate order_id exists in olist.orders"
      ],
      "freshness": {
        "max_event_timestamp": "2018-10-17",
        "ingestion_lag_max_hours": null,
        "last_ingested": null,
        "comparable_window_end": "2018-09-30"
      },
      "owner": "data-engineering",
      "last_validated": "2026-12-12"
    }
  ]
}
```

> **Valeurs de fraîcheur.** `max_event_timestamp` et la couverture sont mesurés
> sur `olist.orders.purchase_ts` (`2016-09-04` → `2018-10-17`) ;
> `comparable_window_end` retient le dernier mois complet (`2018-09-30`), les
> premier et dernier mois de la couverture étant partiels. `last_ingested` et le
> décalage d'ingestion ne sont pas mesurés dans le dépôt et restent `null`.

---

## 4. Règles d'utilisation par l'agent

| Règle | Description |
|---|---|
| **Agrégation avant jointure** | Toujours agréger la mesure à son grain natif AVANT de joindre une dimension 1:N |
| **Jointures naturelles seulement** | N'utiliser que les chemins marqués `natural_join: true` pour les analyses standard |
| **Risque multiplication** | Si `risk: "multiplication"`, l'agent doit signaler la limitation ou refuser |
| **Fenêtres comparables** | Vérifier `comparable_window_end` avant d'accepter une période |
| **Fraîcheur** | Signaler si `last_ingested` > 48h ou si période demandée > `comparable_window_end` |

---

## 5. Intégration au système

Cette section décrit une **cible**. Aujourd'hui, la validation des dimensions
contre le registre et l'agrégation avant jointure dans les parcours existants
sont livrées ; `measure_dimension_dependencies` et l'endpoint de relations ne
sont pas implémentés.

| Composant | Utilise (cible) |
|---|---|
| `QuestionInterpreterStep` | Vérifierait la compatibilité mesure↔dimension avant de proposer `revenue_drivers` |
| `RevenueDriversStep` | Applique déjà la règle « agrégation avant jointure » pour la décomposition |
| Couche sémantique | Exposerait `measure_dimension_dependencies` dans l'invite du modèle |
| Catalogue de données | Exposerait `entity_relationships` via `/api/sources/{id}/relationships` (à créer) |
| Cadre d’évaluation | Vérifie que les décompositions respectent les règles de grain |

---

## 6. Évolutions futures

- **Multi-sources** : Étendre les relations pour mapper `customer_id` entre Olist, CRM, Facturation
- **Lignée de données** : Ajouter `column_lineage` pour tracer `price` depuis CSV jusqu'à `revenue`
- **Qualité** : Scores de complétude, unicité, fraîcheur par table/colonne
- **Catalogue unifié** : Fusionner `entity-relationships`, `measure-dimension-dependencies`, `data-provenance` dans un `data-context.json` versionné unique