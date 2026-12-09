-- Transformation staging -> olist.
-- Exécuté par src/ingest_olist.py après le COPY des CSV dans staging.
-- À lancer dans une transaction unique : en cas d'erreur, rien n'est promu.

TRUNCATE olist.product_category,
         olist.customers,
         olist.sellers,
         olist.products,
         olist.orders,
         olist.order_items,
         olist.payments,
         olist.reviews,
         olist.geolocation_zip
CASCADE;

-- Dimension catégorie = union des catégories du fichier de traduction et de
-- celles réellement utilisées par les produits. Deux catégories des produits
-- (pc_gamer, portateis_cozinha_e_preparadores_de_alimentos) sont absentes du
-- fichier de traduction : sans cette union, la FK products.category_name
-- échouerait. Elles sont conservées avec un libellé anglais NULL (tâche T001).
-- Le CSV de traduction a un BOM en tête de fichier.
INSERT INTO olist.product_category (category_name, category_name_en)
WITH src AS (
    SELECT btrim(product_category_name)          AS category_name,
           NULLIF(btrim(product_category_name_english), '') AS category_name_en
    FROM staging.product_category_name_translation
    WHERE NULLIF(btrim(product_category_name), '') IS NOT NULL
    UNION ALL
    SELECT DISTINCT NULLIF(btrim(product_category_name), ''), NULL
    FROM staging.products
    WHERE NULLIF(btrim(product_category_name), '') IS NOT NULL
)
SELECT DISTINCT ON (category_name)
       category_name,
       category_name_en
FROM src
ORDER BY category_name, category_name_en NULLS LAST;

-- Contrôle : signale les catégories conservées sans traduction.
DO $$
DECLARE
    missing integer;
BEGIN
    SELECT count(*) INTO missing
    FROM olist.product_category
    WHERE category_name_en IS NULL;
    IF missing > 0 THEN
        RAISE NOTICE '% catégorie(s) de produits sans traduction, conservée(s) avec category_name_en NULL', missing;
    END IF;
END $$;

-- Clients : customer_id identifie une commande, customer_unique_id la personne.
INSERT INTO olist.customers
    (customer_id, customer_unique_id, zip_code_prefix, city, state)
SELECT btrim(customer_id),
       NULLIF(btrim(customer_unique_id), ''),
       NULLIF(lpad(btrim(customer_zip_code_prefix), 5, '0'), '00000'),
       lower(btrim(customer_city)),
       upper(btrim(customer_state))
FROM staging.customers;

-- Vendeurs.
INSERT INTO olist.sellers (seller_id, zip_code_prefix, city, state)
SELECT btrim(seller_id),
       NULLIF(lpad(btrim(seller_zip_code_prefix), 5, '0'), '00000'),
       lower(btrim(seller_city)),
       upper(btrim(seller_state))
FROM staging.sellers;

-- Produits (les en-têtes source contiennent la faute "lenght").
INSERT INTO olist.products
    (product_id, category_name, name_length, description_length,
     photos_qty, weight_g, length_cm, height_cm, width_cm)
SELECT btrim(product_id),
       NULLIF(btrim(product_category_name), ''),
       NULLIF(btrim(product_name_lenght), '')::numeric::smallint,
       NULLIF(btrim(product_description_lenght), '')::numeric::integer,
       NULLIF(btrim(product_photos_qty), '')::numeric::smallint,
       NULLIF(btrim(product_weight_g), '')::numeric::integer,
       NULLIF(btrim(product_length_cm), '')::numeric::smallint,
       NULLIF(btrim(product_height_cm), '')::numeric::smallint,
       NULLIF(btrim(product_width_cm), '')::numeric::smallint
FROM staging.products;

-- Commandes.
INSERT INTO olist.orders
    (order_id, customer_id, status, purchase_ts, approved_ts,
     delivered_carrier_ts, delivered_customer_ts, estimated_delivery_ts)
SELECT btrim(order_id),
       btrim(customer_id),
       NULLIF(btrim(order_status), ''),
       NULLIF(btrim(order_purchase_timestamp), '')::timestamp,
       NULLIF(btrim(order_approved_at), '')::timestamp,
       NULLIF(btrim(order_delivered_carrier_date), '')::timestamp,
       NULLIF(btrim(order_delivered_customer_date), '')::timestamp,
       NULLIF(btrim(order_estimated_delivery_date), '')::timestamp
FROM staging.orders;

-- Lignes de commande.
INSERT INTO olist.order_items
    (order_id, order_item_id, product_id, seller_id,
     shipping_limit_ts, price, freight_value)
SELECT btrim(order_id),
       btrim(order_item_id)::numeric::smallint,
       btrim(product_id),
       btrim(seller_id),
       NULLIF(btrim(shipping_limit_date), '')::timestamp,
       NULLIF(btrim(price), '')::numeric(12, 2),
       NULLIF(btrim(freight_value), '')::numeric(12, 2)
FROM staging.order_items;

-- Paiements.
INSERT INTO olist.payments
    (order_id, payment_sequential, payment_type, payment_installments, payment_value)
SELECT btrim(order_id),
       btrim(payment_sequential)::numeric::smallint,
       NULLIF(btrim(payment_type), ''),
       NULLIF(btrim(payment_installments), '')::numeric::smallint,
       NULLIF(btrim(payment_value), '')::numeric(12, 2)
FROM staging.payments;

-- Avis : la PK est (review_id, order_id). Si un même couple apparaît plusieurs
-- fois, on garde la version la plus récente (review_creation_date).
INSERT INTO olist.reviews
    (review_id, order_id, score, comment_title, comment_message,
     creation_ts, answer_ts)
SELECT DISTINCT ON (btrim(review_id), btrim(order_id))
       btrim(review_id),
       btrim(order_id),
       NULLIF(btrim(review_score), '')::numeric::smallint,
       NULLIF(comment_title, ''),
       NULLIF(comment_message, ''),
       NULLIF(btrim(review_creation_date), '')::timestamp,
       NULLIF(btrim(review_answer_timestamp), '')::timestamp
FROM staging.reviews
ORDER BY btrim(review_id), btrim(order_id),
         NULLIF(btrim(review_creation_date), '')::timestamp DESC NULLS LAST;

-- Géolocalisation agrégée : médiane des coordonnées et ville/État majoritaires
-- par préfixe postal.
WITH base AS (
    SELECT NULLIF(lpad(btrim(geolocation_zip_code_prefix), 5, '0'), '00000') AS zip,
           NULLIF(btrim(geolocation_lat), '')::numeric AS lat,
           NULLIF(btrim(geolocation_lng), '')::numeric AS lng,
           lower(btrim(geolocation_city)) AS city,
           upper(btrim(geolocation_state)) AS state
    FROM staging.geolocation
    WHERE NULLIF(btrim(geolocation_zip_code_prefix), '') IS NOT NULL
),
coords AS (
    SELECT zip,
           round(percentile_cont(0.5) WITHIN GROUP (ORDER BY lat), 6) AS latitude,
           round(percentile_cont(0.5) WITHIN GROUP (ORDER BY lng), 6) AS longitude
    FROM base
    WHERE lat IS NOT NULL AND lng IS NOT NULL
    GROUP BY zip
),
places AS (
    SELECT DISTINCT ON (zip) zip, city, state
    FROM (
        SELECT zip, city, state, count(*) AS n
        FROM base
        GROUP BY zip, city, state
    ) counts
    ORDER BY zip, n DESC, city NULLS LAST, state NULLS LAST
)
INSERT INTO olist.geolocation_zip
    (zip_code_prefix, latitude, longitude, city, state)
SELECT coords.zip, coords.latitude, coords.longitude, places.city, places.state
FROM coords
LEFT JOIN places USING (zip);
