# Modèle relationnel Olist

Modèle cible PostgreSQL, dérivé des 9 CSV de `data/raw/olist/`. DDL : `src/pipeline/sql/schema.sql`,
transformation : `src/pipeline/sql/transform.sql`, chargement : `src/pipeline/ingest_olist.py`.

## Diagrammes

![Modèle relationnel Olist — schéma olist](diagrams/olist-erd.svg)

![Pipeline d'ingestion CSV → staging → olist](diagrams/olist-ingestion.svg)

Les SVG sont générés avec [Archify](https://github.com/tt-a1i/archify) depuis
`src/pipeline/sql/schema.sql` et `src/pipeline/sql/transform.sql` ; les données brutes restent hors du dépôt.

## Schémas

- `staging` : une table par CSV, toutes les colonnes en `text`, aucune contrainte.
  Sert de zone d'atterrissage pour conserver les valeurs brutes et rendre les
  anomalies visibles (une valeur non convertible fait échouer la promotion).
- `olist` : modèle typé, PK/FK, index.

## Tables

### Dimensions

| Table | Clé primaire | Colonnes | Source |
|---|---|---|---|
| `olist.product_category` | `category_name` | `category_name_en` | `product_category_name_translation.csv` |
| `olist.customers` | `customer_id` | `customer_unique_id`, `zip_code_prefix`, `city`, `state` | `olist_customers_dataset.csv` |
| `olist.sellers` | `seller_id` | `zip_code_prefix`, `city`, `state` | `olist_sellers_dataset.csv` |
| `olist.products` | `product_id` | `category_name` → `product_category`, `name_length`, `description_length`, `photos_qty`, `weight_g`, `length_cm`, `height_cm`, `width_cm` | `olist_products_dataset.csv` |
| `olist.geolocation_zip` | `zip_code_prefix` | `latitude`, `longitude`, `city`, `state` | `olist_geolocation_dataset.csv` (agrégé) |

### Faits et satellites

| Table | Clé primaire | Clés étrangères | Source |
|---|---|---|---|
| `olist.orders` | `order_id` | `customer_id` → `customers` | `olist_orders_dataset.csv` |
| `olist.order_items` | (`order_id`, `order_item_id`) | `order_id` → `orders`, `product_id` → `products`, `seller_id` → `sellers` | `olist_order_items_dataset.csv` |
| `olist.payments` | (`order_id`, `payment_sequential`) | `order_id` → `orders` | `olist_order_payments_dataset.csv` |
| `olist.reviews` | (`review_id`, `order_id`) | `order_id` → `orders` | `olist_order_reviews_dataset.csv` |

Grain : `order_items` = une ligne de commande ; `payments` = un versement ;
`reviews` = un avis. Le revenu se calcule sur `order_items.price`, le fret est
suivi séparément et `payments` ne sert qu'au rapprochement. Définition approuvée :
`docs/metrics/revenue.md`.

## Correspondance des types

| Source | Cible | Remarque |
|---|---|---|
| identifiants 32 caractères hex | `text` | ce ne sont pas des UUID (pas de tirets) |
| préfixes postaux (`01037`) | `text` | zéros initiaux significatifs |
| horodatages `YYYY-MM-DD HH:MM:SS` | `timestamp` | pas de fuseau dans la source, heure de São Paulo |
| prix, fret, paiement | `numeric(12,2)` | jamais `float` pour les montants |
| dimensions, poids, quantités | `smallint` / `integer` | via `numeric` pour tolérer `40.0` |
| score d'avis | `smallint` | 1 à 5 attendu |
| `product_name_lenght` / `description_lenght` | `name_length` / `description_length` | faute d'origine corrigée |

Contraintes volontairement limitées aux PK/FK : les `NOT NULL` et `CHECK` métier
seront ajoutés une fois le rapport de profilage validé (certaines colonnes
légitimement nulles, notamment les dates de livraison et la catégorie produit).

## Décisions de modélisation

1. **Géolocalisation agrégée.** Les 1 000 163 lignes brutes contiennent plusieurs
   points par préfixe postal, avec des doublons et du bruit. `olist.geolocation_zip`
   conserve un point par préfixe : latitude et longitude **médianes**, ville et État
   **majoritaires**. Les données brutes restent dans `staging.geolocation`.
2. **Pas de FK sur les préfixes postaux.** La couverture géo n'est pas garantie
   (préfixes absents) et le préfixe n'est pas un identifiant administratif stable ici.
   ZIP et géo sont joints explicitement dans les analyses.
3. **`customers.customer_id` ≠ client.** Il identifie une commande ; l'identité
   récurrente est `customer_unique_id`, volontairement non unique (index dédié).
4. **Avis en PK composite.** `review_id` seul n'est pas garanti unique dans la source ;
   la PK `(review_id, order_id)` est sûre. En cas de doublon strict sur ce couple, la
   transformation garde l'avis le plus récent et le script affiche le nombre de lignes
   fusionnées.
5. **Dimension catégorie = union produits ∪ traductions.** Les produits sans
   catégorie restent chargés avec `category_name NULL` (610 lignes). Deux
   catégories présentes dans les produits (`pc_gamer`,
   `portateis_cozinha_e_preparadores_de_alimentos`, 13 produits) sont absentes du
   fichier de traduction : elles sont conservées avec `category_name_en NULL`, et
   `src/pipeline/sql/transform.sql` émet un `NOTICE` avec leur nombre (tâche T001). Les libellés
   anglais restent donc facultatifs ; le nom source est la clé.

## Chargement

```bash
createdb olist
python3 -m venv .venv && source .venv/bin/activate
pip install -r src/pipeline/requirements.txt

python3 src/pipeline/profile_olist.py                  # rapport docs/data_quality_report.md
python3 src/pipeline/ingest_olist.py --dsn postgresql:///olist
```

`src/pipeline/ingest_olist.py` exécute le DDL, vide puis recharge `staging`, puis promeut
vers `olist` dans une transaction : une erreur de typage ou de FK annule la
promotion sans perdre les données brutes.

## Contrôles après import

```sql
-- Volumétries
SELECT 'orders' AS t, count(*) FROM olist.orders
UNION ALL SELECT 'order_items', count(*) FROM olist.order_items
UNION ALL SELECT 'payments', count(*) FROM olist.payments
UNION ALL SELECT 'reviews', count(*) FROM olist.reviews;

-- Aucune FK orpheline (doit renvoyer 0)
SELECT count(*) FROM olist.orders o
LEFT JOIN olist.customers c USING (customer_id) WHERE c.customer_id IS NULL;
SELECT count(*) FROM olist.order_items i
LEFT JOIN olist.orders o USING (order_id) WHERE o.order_id IS NULL;

-- Intégrité des montants : écart entre paiements et lignes de commande
WITH items AS (
    SELECT order_id, sum(price + freight_value) AS total
    FROM olist.order_items GROUP BY order_id
), paid AS (
    SELECT order_id, sum(payment_value) AS total
    FROM olist.payments GROUP BY order_id
)
SELECT count(*)
FROM items FULL JOIN paid USING (order_id)
WHERE abs(coalesce(items.total, 0) - coalesce(paid.total, 0)) > 0.01;
```

## Requêtes métier de référence

```sql
-- Revenu mensuel = prix produit hors annulations, fret présenté à part
-- Définition approuvée : docs/metrics/revenue.md
SELECT date_trunc('month', o.purchase_ts) AS mois,
       round(sum(i.price), 2)          AS revenu_produits,
       round(sum(i.freight_value), 2)  AS fret
FROM olist.orders o
JOIN olist.order_items i USING (order_id)
WHERE o.status NOT IN ('canceled', 'unavailable')
GROUP BY 1 ORDER BY 1;

-- Comparaison de deux périodes (même définition : prix produit, annulations exclues)
SELECT CASE WHEN o.purchase_ts >= '2018-01-01' THEN '2018' ELSE '2017' END AS periode,
       round(sum(i.price), 2) AS revenu_produits,
       count(DISTINCT o.order_id) AS commandes
FROM olist.orders o
JOIN olist.order_items i USING (order_id)
WHERE o.purchase_ts >= '2017-01-01' AND o.purchase_ts < '2019-01-01'
  AND o.status NOT IN ('canceled', 'unavailable')
GROUP BY 1 ORDER BY 1;

-- Revenu par État du client (même définition, fret séparé)
SELECT c.state, count(DISTINCT o.order_id) AS commandes,
       round(sum(i.price), 2)          AS revenu_produits,
       round(sum(i.freight_value), 2)  AS fret
FROM olist.orders o
JOIN olist.customers c USING (customer_id)
JOIN olist.order_items i USING (order_id)
WHERE o.status NOT IN ('canceled', 'unavailable')
GROUP BY c.state ORDER BY revenu_produits DESC;
```

## Anomalies à statuer après profilage

Le script `src/pipeline/profile_olist.py` produit `docs/data_quality_report.md` avec les
chiffres réels. Points à arbitrer : avis en doublon, commandes `delivered` sans date,
incohérences chronologiques, paiements dont la somme diffère des lignes de commande,
catégories absentes de la traduction, coordonnées hors emprise brésilienne, préfixes
postaux sans géolocalisation.
