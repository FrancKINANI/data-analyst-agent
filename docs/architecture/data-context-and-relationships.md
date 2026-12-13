# Contexte et relations des données

Ce document définit le contexte nécessaire pour raisonner sur les données. Il
complète le registre sémantique : le schéma physique décrit ce qui existe, les
relations expliquent comment les objets se rejoignent, et le registre sémantique
définit ce que signifie un indicateur. L’état livré est résumé dans
[implementation-status.md](implementation-status.md).

## Modèle de contexte

| Élément | Définition | Exemple Olist |
|---|---|---|
| Métadonnées physiques | Base, schéma, table, colonne, type, nullabilité, défaut, commentaire, clé primaire/étrangère et contrainte réellement observés | `olist.orders.purchase_ts`, `timestamp`; `order_items.order_id` référence `orders.order_id` |
| Entité et relation | Entités métier/physiques et relation dirigée, avec clés de jointure et cardinalité attendue | `orders` 1:N `order_items`; `orders` 1:1 `customers` par `customer_id` |
| Chemin de jointure | Séquence explicite de relations pour accéder à une dimension depuis le grain de mesure | Revenu par catégorie : `order_items → products → product_category`; par État client : `order_items → orders → customers` |
| Grain | Ce qu’une ligne représente dans une table ou un résultat | `order_items`: ligne `(order_id, order_item_id)`; revenu mensuel: mois après agrégation des lignes admissibles |
| Cardinalité | Nombre de correspondances possibles entre lignes des deux côtés | Plusieurs articles par commande; plusieurs paiements et avis peuvent aussi exister par commande |
| Provenance | Source, version de définition, filtres, colonnes, jointures, requête et période qui ont produit une valeur | revenu v1, `olist_postgres`, `purchase_ts`, statuts exclus, SQL de trace |
| Fraîcheur et couverture | Quand les données ont été chargées/observées, plage de dates et limites de complétude | couverture actuellement déclarée 2016-09-04 à 2018-10-17; extrémités partielles |

## Schéma physique et relations Olist

Le registre de source déclare les tables autorisées et leurs grains dans
`src/agent/packs/olist/schema.py`. `src/agent/core/introspection.py` peut lire
les colonnes, types, contraintes et commentaires physiques de ces seules tables.
L’introspection n’inspecte pas les lignes métier. Elle ne constitue pas encore
un catalogue générique de relations ou un planificateur de jointures.

Relations utiles (les cardinalités doivent être confirmées par les contraintes
et la qualité effective des données lorsqu’elles sont disponibles) :

```text
orders (order_id, customer_id)
  ├── 1:N order_items (order_id, order_item_id, product_id, seller_id)
  │      ├── N:1 products (product_id, category_name)
  │      │      └── N:1 product_category (category_name)
  │      └── N:1 sellers (seller_id)
  ├── 1:1 customers (customer_id)       [dimension État du client]
  ├── 1:N payments (order_id, payment_sequential)
  └── 1:N reviews (order_id, review_id)
```

Le chemin au-dessus est une description métier tirée du pack et du schéma Olist,
pas un contrat automatique de génération de jointures. La table
`geolocation_zip` est agrégée à un préfixe postal; elle ne doit pas être jointe
aux faits sans clé et objectif explicitement définis.

## Grain, cardinalité et fan-out

Le montant produit est `SUM(order_items.price)` au grain `order_item`, filtré
selon la définition de revenu et attribué à `orders.purchase_ts`. Le fret est
une mesure séparée. Une commande peut avoir plusieurs lignes d’article.

Un chemin N:1 depuis les lignes d’article vers `products` conserve normalement
le nombre de lignes si `product_id` est unique. Le chemin
`order_items → orders → customers` associe un client à une commande; le pack
déclare ce lien 1:1 et l’utilise pour segmenter par État.

Joindre directement les lignes d’article à plusieurs lignes `payments` ou
`reviews` par commande peut multiplier chaque prix. Par exemple, une commande
avec deux articles et deux paiements peut produire quatre lignes après jointure;
une somme naïve compterait chaque prix deux fois. Agréger chaque fait à son
grain commun avant la jointure, ou utiliser une requête conçue et testée pour
son cardinalité. Ne pas supposer qu’une clé étrangère seule garantit la qualité
des données.

Les commandes sans ligne d’article ne contribuent ni au revenu ni au nombre de
commandes défini par le registre. Pour compter les commandes, utiliser
`COUNT(DISTINCT order_id)` et expliciter l’éligibilité.

## Contexte sémantique et provenance

Le catalogue de données répond « quelles tables et colonnes sont disponibles et
comment sont-elles reliées ? ». Il porte les grains, clés, cardinalités attendues,
chemins de jointure autorisés, fraîcheur, couverture et limites de qualité. Il
ne décide pas qu’une somme correspond au revenu.

La couche sémantique répond « que mesure-t-on et selon quelles règles ? ». Elle porte
les mesures, formules, unités, grains, dates d’attribution, filtres par défaut,
dimensions versionnées, statuts et propriétaire. Le SQL des outils dérive des
définitions prises en charge; la couche sémantique ne remplace pas les métadonnées
physiques.

Pour chaque réponse numérique, conserver autant que le contrat de réponse le
permet : source, identifiant/version de mesure, plage temporelle, filtres,
tables/colonnes, SQL exécuté, horodatage ou couverture connue, avertissements,
et résultat de réconciliation. Une définition sémantique est provenance de la
règle; une trace d’exécution est provenance du calcul.

## Fraîcheur, couverture et qualité

La déclaration Olist donne une plage de couverture et la sonde de source peut
retourner les bornes observées dans `orders`. Ces bornes ne prouvent pas que
chaque jour ou table est complet. La fraîcheur de chargement, la date de
snapshot et une couverture détaillée par table ne sont pas encore suivies comme
métadonnées de premier rang.

Les limites connues comprennent les mois initiaux/finals partiels, les produits
sans catégorie conservés dans un seau inconnu, les écarts entre paiements et
lignes d’article, et la devise BRL supposée. Elles doivent suivre le calcul
concerné plutôt que disparaître lors d’une agrégation.

## Responsabilités et état livré

- **Catalogue de données** : registre de source et description Olist déclaratifs,
  complétés par l’introspection physique bornée. Partiel : pas de catalogue
  relationnel générique avec statistiques de cardinalité ou planification
  automatique de chemins.
- **Couche sémantique** : mesures et dimensions Olist versionnées; formule SQL,
  grain, filtres, unité et disponibilité. Livré pour les définitions existantes;
  les définitions non validées ou sans outil demeurent non calculables.
- **Planification des jointures** : les outils utilisent des jointures écrites et testées.
  Un planificateur général n’est pas livré.

Aucun stockage en graphe n’est requis par ce modèle. Une technologie nouvelle
ne se justifierait que par un besoin concret mesuré que les métadonnées
relationnelles versionnées et les règles explicites ne peuvent pas satisfaire.
