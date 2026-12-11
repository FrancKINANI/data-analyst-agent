-- Jeu de données minimal pour la CI : six commandes livrées, janvier → juin 2017.
-- Il ne remplace pas Olist (121 Mo, non versionné) : il permet de vérifier le
-- SQL, le grain et le plafond de lignes sur une base reproductible.
-- Idempotent : rejouable sans erreur.

INSERT INTO olist.product_category (category_name, category_name_en)
VALUES ('beleza_saude', 'health_beauty')
ON CONFLICT DO NOTHING;

INSERT INTO olist.sellers (seller_id, zip_code_prefix, city, state)
VALUES ('s1', '01001', 'sao paulo', 'SP')
ON CONFLICT DO NOTHING;

INSERT INTO olist.products (product_id, category_name, name_length, description_length, photos_qty, weight_g, length_cm, height_cm, width_cm)
VALUES ('p1', 'beleza_saude', 10, 100, 1, 500, 20, 10, 15)
ON CONFLICT DO NOTHING;

INSERT INTO olist.customers (customer_id, customer_unique_id, zip_code_prefix, city, state)
VALUES
    ('c1', 'u1', '01001', 'sao paulo', 'SP'),
    ('c2', 'u2', '20000', 'rio de janeiro', 'RJ')
ON CONFLICT DO NOTHING;

INSERT INTO olist.orders (order_id, customer_id, status, purchase_ts, approved_ts)
VALUES
    ('o201701', 'c1', 'delivered', '2017-01-15 10:00:00', '2017-01-15 10:30:00'),
    ('o201702', 'c2', 'delivered', '2017-02-15 10:00:00', '2017-02-15 10:30:00'),
    ('o201703', 'c1', 'delivered', '2017-03-15 10:00:00', '2017-03-15 10:30:00'),
    ('o201704', 'c2', 'delivered', '2017-04-15 10:00:00', '2017-04-15 10:30:00'),
    ('o201705', 'c1', 'delivered', '2017-05-15 10:00:00', '2017-05-15 10:30:00'),
    ('o201706', 'c2', 'delivered', '2017-06-15 10:00:00', '2017-06-15 10:30:00'),
    -- Commande annulée : elle ne doit jamais entrer dans l'indicateur revenu.
    ('o201701c', 'c1', 'canceled', '2017-01-20 10:00:00', '2017-01-20 10:30:00')
ON CONFLICT DO NOTHING;

INSERT INTO olist.order_items (order_id, order_item_id, product_id, seller_id, shipping_limit_ts, price, freight_value)
VALUES
    ('o201701', 1, 'p1', 's1', '2017-01-20 10:00:00', 100.00, 10.00),
    ('o201702', 1, 'p1', 's1', '2017-02-20 10:00:00', 100.00, 10.00),
    ('o201703', 1, 'p1', 's1', '2017-03-20 10:00:00', 100.00, 10.00),
    ('o201704', 1, 'p1', 's1', '2017-04-20 10:00:00', 100.00, 10.00),
    ('o201705', 1, 'p1', 's1', '2017-05-20 10:00:00', 100.00, 10.00),
    ('o201706', 1, 'p1', 's1', '2017-06-20 10:00:00', 100.00, 10.00),
    ('o201701c', 1, 'p1', 's1', '2017-01-25 10:00:00', 999.00, 0.00)
ON CONFLICT DO NOTHING;
