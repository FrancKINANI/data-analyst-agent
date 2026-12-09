# Modèle de données pour l’analyse de revenus

Le modèle existant est défini dans docs/schema.md et src/schema.sql. Cette note expose le grain utile au premier cas d’usage.

## Entités et grain

| Entité | Grain / clé | Champs utiles | Relation |
|---|---|---|---|
| orders | Une ligne par order_id | customer_id, status, purchase_ts | Plusieurs lignes d’articles, paiements et avis |
| order_items | Une ligne par order_id + order_item_id | product_id, seller_id, price, freight_value | Appartient à une commande; correspond au produit et vendeur |
| payments | Une ligne par order_id + payment_sequential | payment_value, payment_type | Plusieurs paiements possibles par commande |
| products | Une ligne par product_id | category_name | Catégorie source conservée, traduction facultative |
| customers | Une ligne par customer_id de commande | customer_unique_id, state | Une personne peut avoir plusieurs customer_id |
| product_category | Une ligne par catégorie source | category_name, category_name_en | Traduction nulle si absente |

## Règles de mesure (approuvées le 2026-12-09)

- **Montant produit** : somme de order_items.price.
- **Fret** : somme de order_items.freight_value, présenté séparément.
- **Paiements** : somme de payments.payment_value pour rapprochement; ne pas joindre directement paiements et lignes avant agrégation.
- **Temps** : mois civil dérivé de orders.purchase_ts.
- **Statuts exclus** : canceled et unavailable pour l’indicateur.
- **Devise** : BRL, hypothèse de source.
- **Décomposition catégorie / État** : agréger au grain ligne d’article; joindre la catégorie produit et le client/commande avant l’agrégation finale. Éviter d’introduire une jointure un-à-plusieurs aux lignes.

## Contrôles de qualité liés au cas d’usage

- Conserver un seau « catégorie inconnue ou non traduite » afin que les sous-totaux couvrent le total.
- Afficher les commandes avec rapprochement paiements différent sans changer la définition du montant produit.
- Ne pas remplacer purchase_ts par une date de livraison ou de paiement sans choix explicite de l’utilisateur.
- Indiquer quand une période est incomplète ou en dehors de la couverture des données.
