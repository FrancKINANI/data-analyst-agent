# Rapport d'exploration des données Olist

Rapport généré par `src/pipeline/profile_olist.py` à partir de `data/raw/olist/`. Les comptages sont exacts ; les valeurs distinctes sont plafonnées à 200 000 par colonne et les modalités à 2 000.

## Vue d'ensemble

| Fichier | Lignes | Colonnes | Doublons exacts |
|---|---:|---:|---:|
| olist_customers_dataset.csv | 99 441 | 5 | 0 |
| olist_orders_dataset.csv | 99 441 | 8 | 0 |
| olist_order_items_dataset.csv | 112 650 | 7 | 0 |
| olist_order_payments_dataset.csv | 103 886 | 5 | 0 |
| olist_order_reviews_dataset.csv | 99 224 | 7 | 0 |
| olist_products_dataset.csv | 32 951 | 9 | 0 |
| olist_sellers_dataset.csv | 3 095 | 4 | 0 |
| product_category_name_translation.csv | 71 | 2 | 0 |
| olist_geolocation_dataset.csv | 1 000 163 | 5 | >= 99 543 |

## Clés candidates

| Table | Colonne(s) | Lignes | Valeurs distinctes | Doublons |
|---|---|---:|---:|---:|
| customers | `customer_id` | 99 441 | 99 441 | 0 |
| orders | `order_id` | 99 441 | 99 441 | 0 |
| orders | `customer_id` | 99 441 | 99 441 | 0 |
| products | `product_id` | 32 951 | 32 951 | 0 |
| sellers | `seller_id` | 3 095 | 3 095 | 0 |
| translation | `product_category_name` | 71 | 71 | 0 |
| translation | `product_category_name_english` | 71 | 71 | 0 |
| order_items | `order_id`, `order_item_id` | 112 650 | 112 650 | unique |
| payments | `order_id`, `payment_sequential` | 103 886 | 103 886 | unique |
| reviews | `review_id`, `order_id` | 99 224 | 99 224 | unique |
| geolocation | `geolocation_zip_code_prefix`, `geolocation_lat`, `geolocation_lng` | 1 000 163 | 720 154 | 280 009 doublons |

## Profil détaillé

### `olist_customers_dataset.csv` — 99 441 lignes, 5 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `customer_id` | text | 0 (0.0 %) | 99 441 |  |  | `06b8999e2fba1a1fbc88172c00ba8bc7`, `18955e83d337fd6b2def6b18a428ac77` |  |
| `customer_unique_id` | text | 0 (0.0 %) | 96 096 |  |  | `861eff4711a542e4b93843c6dd7febb0`, `290c77bc529b7ac935b93aa66c333dc3` |  |
| `customer_zip_code_prefix` | bigint | 0 (0.0 %) | 14 994 | 1003 | 99990 | `14409`, `09790` |  |
| `customer_city` | text | 0 (0.0 %) | 4 119 |  |  | `franca`, `sao bernardo do campo` |  |
| `customer_state` | text | 0 (0.0 %) | 27 |  |  | `SP`, `SP` |  |

### `olist_orders_dataset.csv` — 99 441 lignes, 8 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `order_id` | text | 0 (0.0 %) | 99 441 |  |  | `e481f51cbdc54678b7cc49136f2d6af7`, `53cdb2fc8bc7dce0b6741e2150273451` |  |
| `customer_id` | text | 0 (0.0 %) | 99 441 |  |  | `9ef432eb6251297304e76186b10a928d`, `b0830fb4747a6c6d20dea0b8c802d7ef` |  |
| `order_status` | text | 0 (0.0 %) | 8 |  |  | `delivered`, `delivered` |  |
| `order_purchase_timestamp` | timestamp | 0 (0.0 %) | 98 875 | 2016-09-04 21:15:19 | 2018-10-17 17:30:18 | `2017-10-02 10:56:33`, `2018-07-24 20:41:37` |  |
| `order_approved_at` | timestamp | 160 (0.2 %) | 90 733 | 2016-09-15 12:16:38 | 2018-09-03 17:40:06 | `2017-10-02 11:07:15`, `2018-07-26 03:24:27` |  |
| `order_delivered_carrier_date` | timestamp | 1 783 (1.8 %) | 81 018 | 2016-10-08 10:34:01 | 2018-09-11 19:48:28 | `2017-10-04 19:55:00`, `2018-07-26 14:31:00` |  |
| `order_delivered_customer_date` | timestamp | 2 965 (3.0 %) | 95 664 | 2016-10-11 13:46:32 | 2018-10-17 13:22:46 | `2017-10-10 21:25:13`, `2018-08-07 15:27:45` |  |
| `order_estimated_delivery_date` | timestamp | 0 (0.0 %) | 459 | 2016-09-30 00:00:00 | 2018-11-12 00:00:00 | `2017-10-18 00:00:00`, `2018-08-13 00:00:00` |  |

Modalités (colonnes à faible cardinalité) :
- `order_status` : `delivered` (96 478), `shipped` (1 107), `canceled` (625), `unavailable` (609), `invoiced` (314), `processing` (301), `created` (5), `approved` (2)

### `olist_order_items_dataset.csv` — 112 650 lignes, 7 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `order_id` | text | 0 (0.0 %) | 98 666 |  |  | `00010242fe8c5a6d1ba2dd792cb16214`, `00018f77f2f0320c557190d7a144bdd3` |  |
| `order_item_id` | bigint | 0 (0.0 %) | 21 | 1 | 21 | `1`, `1` |  |
| `product_id` | text | 0 (0.0 %) | 32 951 |  |  | `4244733e06e7ecb4970a6e2683c13e61`, `e5f2d52b802189ee658865ca93d83a8f` |  |
| `seller_id` | text | 0 (0.0 %) | 3 095 |  |  | `48436dade18ac8b2bce089ec2a041202`, `dd7ddc04e1b6c2c614352b383efe2d36` |  |
| `shipping_limit_date` | timestamp | 0 (0.0 %) | 93 318 | 2016-09-19 00:15:34 | 2020-04-09 22:35:08 | `2017-09-19 09:45:35`, `2017-05-03 11:05:13` |  |
| `price` | numeric | 0 (0.0 %) | 5 968 | 0.85 | 6735 | `58.90`, `239.90` |  |
| `freight_value` | numeric | 0 (0.0 %) | 6 999 | 0 | 409.68 | `13.29`, `19.93` |  |

### `olist_order_payments_dataset.csv` — 103 886 lignes, 5 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `order_id` | text | 0 (0.0 %) | 99 440 |  |  | `b81ef226f3fe1789b1e8b2acac839d17`, `a9810da82917af2d9aefd1278f1dcfa0` |  |
| `payment_sequential` | bigint | 0 (0.0 %) | 29 | 1 | 29 | `1`, `1` |  |
| `payment_type` | text | 0 (0.0 %) | 5 |  |  | `credit_card`, `credit_card` |  |
| `payment_installments` | bigint | 0 (0.0 %) | 24 | 0 | 24 | `8`, `1` |  |
| `payment_value` | numeric | 0 (0.0 %) | 29 077 | 0 | 13664.1 | `99.33`, `24.39` |  |

Modalités (colonnes à faible cardinalité) :
- `payment_type` : `credit_card` (76 795), `boleto` (19 784), `voucher` (5 775), `debit_card` (1 529), `not_defined` (3)

### `olist_order_reviews_dataset.csv` — 99 224 lignes, 7 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `review_id` | text | 0 (0.0 %) | 98 410 |  |  | `7bc2406110b926393aa56f80a40eba40`, `80e641a11e56f04c1ad469d5645fdfde` |  |
| `order_id` | text | 0 (0.0 %) | 98 673 |  |  | `73fc7af87114b39712e6da79b0a377eb`, `a548910a1c6147796b98fdf73dbeba33` |  |
| `review_score` | bigint | 0 (0.0 %) | 5 | 1 | 5 | `4`, `5` |  |
| `review_comment_title` | text | 87 658 (88.3 %) | 4 178 | 0 | 1e+13 | `recomendo`, `Super recomendo` | mixte : texte 11 251, entier 315 |
| `review_comment_message` | text | 58 274 (58.7 %) | 35 616 | 0 | 10 | `Recebi bem antes do prazo estipulado.`, `Parabéns lojas lannister adorei comprar ` | mixte : texte 40 921, entier 29 |
| `review_creation_date` | timestamp | 0 (0.0 %) | 636 | 2016-10-02 00:00:00 | 2018-08-31 00:00:00 | `2018-01-18 00:00:00`, `2018-03-10 00:00:00` |  |
| `review_answer_timestamp` | timestamp | 0 (0.0 %) | 98 248 | 2016-10-07 18:32:28 | 2018-10-29 12:27:35 | `2018-01-18 21:46:59`, `2018-03-11 03:05:13` |  |

Modalités (colonnes à faible cardinalité) :
- `review_score` : `5` (57 328), `4` (19 142), `1` (11 424), `3` (8 179), `2` (3 151)

### `olist_products_dataset.csv` — 32 951 lignes, 9 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `product_id` | text | 0 (0.0 %) | 32 951 |  |  | `1e9e8ef04dbcff4541ed26657ea517e5`, `3aa071139cb16b67ca9e5dea641aaa2f` |  |
| `product_category_name` | text | 610 (1.9 %) | 73 |  |  | `perfumaria`, `artes` |  |
| `product_name_lenght` | bigint | 610 (1.9 %) | 66 | 5 | 76 | `40`, `44` |  |
| `product_description_lenght` | bigint | 610 (1.9 %) | 2 960 | 4 | 3992 | `287`, `276` |  |
| `product_photos_qty` | bigint | 610 (1.9 %) | 19 | 1 | 20 | `1`, `1` |  |
| `product_weight_g` | bigint | 2 (0.0 %) | 2 204 | 0 | 40425 | `225`, `1000` |  |
| `product_length_cm` | bigint | 2 (0.0 %) | 99 | 7 | 105 | `16`, `30` |  |
| `product_height_cm` | bigint | 2 (0.0 %) | 102 | 2 | 105 | `10`, `18` |  |
| `product_width_cm` | bigint | 2 (0.0 %) | 95 | 6 | 118 | `14`, `20` |  |

Modalités (colonnes à faible cardinalité) :
- `product_photos_qty` : `1` (16 489), `2` (6 263), `3` (3 860), `4` (2 428), `5` (1 484), `6` (968), `7` (343), `8` (192), `9` (105), `10` (95), `11` (46), `12` (35), `13` (9), `15` (8), `17` (7), `14` (5), `18` (2), `20` (1), `19` (1)

### `olist_sellers_dataset.csv` — 3 095 lignes, 4 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `seller_id` | text | 0 (0.0 %) | 3 095 |  |  | `3442f8959a84dea7ee197c632cb2df15`, `d1b65fc7debc3361ea86b5f14c68d2e2` |  |
| `seller_zip_code_prefix` | bigint | 0 (0.0 %) | 2 246 | 1001 | 99730 | `13023`, `13844` |  |
| `seller_city` | text | 0 (0.0 %) | 611 | 4.48226e+06 | 4.48226e+06 | `campinas`, `mogi guacu` | mixte : texte 3 094, entier 1 |
| `seller_state` | text | 0 (0.0 %) | 23 |  |  | `SP`, `SP` |  |

### `product_category_name_translation.csv` — 71 lignes, 2 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `product_category_name` | text | 0 (0.0 %) | 71 |  |  | `beleza_saude`, `informatica_acessorios` |  |
| `product_category_name_english` | text | 0 (0.0 %) | 71 |  |  | `health_beauty`, `computers_accessories` |  |

### `olist_geolocation_dataset.csv` — 1 000 163 lignes, 5 colonnes

| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |
|---|---|---:|---:|---|---|---|---|
| `geolocation_zip_code_prefix` | bigint | 0 (0.0 %) | 19 015 | 1001 | 99990 | `01037`, `01046` |  |
| `geolocation_lat` | numeric | 0 (0.0 %) | > 200 000 | -36.6054 | 45.0659 | `-23.54562128115268`, `-23.546081127035535` |  |
| `geolocation_lng` | numeric | 0 (0.0 %) | > 200 000 | -101.467 | 121.105 | `-46.63929204800168`, `-46.64482029837157` |  |
| `geolocation_city` | text | 0 (0.0 %) | 8 010 |  |  | `sao paulo`, `sao paulo` |  |
| `geolocation_state` | text | 0 (0.0 %) | 27 |  |  | `SP`, `SP` |  |

## Anomalies et points de vigilance

### customers
- `customer_id` distincts : 99 441 pour 99 441 lignes ; `customer_unique_id` distincts : 96 096 (max 17 commandes pour un même client)
- Codes postaux non conformes (5 chiffres) : 0
- États : SP 41 746, RJ 12 852, MG 11 635, RS 5 466, PR 5 045, SC 3 637, BA 3 380, DF 2 140, ES 2 033, GO 2 020, PE 1 652, CE 1 336, PA 975, MT 907, MA 747, MS 715, PB 536, PI 495, RN 485, AL 413, SE 350, TO 280, RO 253, AM 148, AC 81, AP 68, RR 46

### orders
- Statuts : `delivered` 96 478, `shipped` 1 107, `canceled` 625, `unavailable` 609, `invoiced` 314, `processing` 301, `created` 5, `approved` 2
- Commandes par année d'achat : 2016 : 329, 2017 : 45 101, 2018 : 54 011
- `customer_id` absents de `customers` : 0
- Statut `delivered` sans date de livraison : 8
- Valeurs manquantes : `order_delivered_customer_date` 2 965, `order_delivered_carrier_date` 1 783, `order_approved_at` 160
- Incohérences de dates : expédition avant approbation 1 359, livraison avant expédition 23
- Livraisons après la date estimée (retard) : 7 827

### order_items
- `order_id` absents de `orders` : 0
- `product_id` absents de `products` : 0
- `seller_id` absents de `sellers` : 0
- Doublons sur (`order_id`, `order_item_id`) : 0
- Commandes dont la numérotation des articles n'est pas continue : 0
- Prix <= 0 : 0
- Fret < 0 : 0 (fret nul : 383)
- `shipping_limit_date` antérieure à l'achat : 0

### payments
- Types de paiement : `credit_card` 76 795, `boleto` 19 784, `voucher` 5 775, `debit_card` 1 529, `not_defined` 3
- `order_id` absents de `orders` : 0
- Doublons sur (`order_id`, `payment_sequential`) : 0
- `payment_installments` <= 0 : 2
- `payment_value` <= 0 : 9
- Somme des paiements != somme(prix + fret) : 380 sur 98 665 commandes comparées
- Commandes avec articles mais sans paiement : 1

### reviews
- Scores : 1 : 11 424, 2 : 3 151, 3 : 8 179, 4 : 19 142, 5 : 57 328
- Scores hors 1–5 : 0
- `order_id` absents de `orders` : 0
- `review_id` en doublon : 789 identifiants, 814 lignes excédentaires
- Commandes avec plusieurs avis : 547
- Avis créés avant la livraison : 8 320
- Réponse antérieure à la création : 0

### products
- `product_category_name` vide : 610
- Catégories absentes de la table de traduction : 13
- Poids <= 0 : 6
- Au moins une dimension <= 0 : 2
- Longueurs / nombre de photos manquants : 1 830 champs

### sellers
- Codes postaux non conformes (5 chiffres) : 0
- États : SP 1 849, PR 349, MG 244, SC 190, RJ 171, RS 129, GO 40, DF 30, ES 23, BA 19, CE 13, PE 9, PB 6, RN 5, MS 5, MT 4, RO 2, SE 2, AC 1, PI 1, MA 1, AM 1, PA 1

### geolocation
- Lignes lues : 1 000 163 ; doublons exacts : 261 831
- Préfixes postaux distincts : 19 015
- Préfixes rattachés à plusieurs États : 8
- Latitude hors Brésil [-34, 6] : 31 ; longitude hors [-74, -34] : 37
- Emprise observée : lat [-36.6054, 45.0659], lng [-101.4668, 121.1054]
- Préfixes `customers` absents de `geolocation` : 157 sur 14 994
- Préfixes `sellers` absents de `geolocation` : 7 sur 2 246

## Recommandations de modélisation

- Charger les CSV tels quels dans un schéma `staging` (tout en `text`), puis convertir vers `olist` : les rejets éventuels restent visibles et traçables.
- Les identifiants Olist sont des chaînes hexadecimales de 32 caractères ; les conserver en `text` plutôt qu'en `uuid` (aucun tiret, format non UUID).
- Les codes postaux sont des chaînes à 5 chiffres (zéros initiaux) ; ne jamais les caster en entier.
- `customers.customer_id` est propre à une commande : utiliser `customer_unique_id` pour les analyses de récurrence ou de rétention.
- `geolocation` est agrégée par préfixe postal dans la table finale `olist.geolocation_zip` (latitude/longitude médianes, ville et État majoritaires).
- Les ventes se calculent sur `order_items.price + freight_value`, pas sur `payments` (paiements fractionnés, vouchers).

