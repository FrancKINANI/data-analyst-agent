# Catalogue des indicateurs métier

## 1. Objectif

Registre central des définitions d'indicateurs. Chaque indicateur déclare son
domaine, sa formule, son grain, ses filtres, son unité, les données nécessaires
et son **statut de disponibilité**.

Une définition métier n'est pas une preuve de calculabilité : une formule peut
être juste et la donnée absente. Ce catalogue ne présente jamais un indicateur
comme opérationnel sur la seule base d'une formule écrite.

## 2. Cycle de vie d'un indicateur

| Statut | Signification |
|---|---|
| `defined` | formule rédigée, pas encore validée par le porteur du projet |
| `requires validation` | formule dérivable, mais une question métier reste ouverte ; aucun outil |
| `validated` | définition approuvée, outil pas encore livré |
| `implemented` | calculé par un outil, couvert par des tests, citable dans une réponse |
| `unavailable` | la donnée nécessaire n'existe pas ; l'indicateur ne doit pas être calculé |
| `deprecated` | remplacé par un autre indicateur ; ne plus l'utiliser |

Un indicateur `implemented` est nécessairement `validated`. Un indicateur
`unavailable` ne doit jamais être approximé par une formule voisine.

## 3. Indicateurs Olist

| Indicateur | Domaine | Statut | Formule | Grain | Filtres par défaut | Unité |
|---|---|---|---|---|---|---|
| `revenue` | Olist | `implemented` | `SUM(order_items.price)` | ligne d'article | statuts `canceled` et `unavailable` exclus ; `purchase_ts` | BRL |
| `freight` | Olist | `implemented` | `SUM(order_items.freight_value)` | ligne d'article | mêmes exclusions que `revenue` | BRL |
| `order_count` | Olist | `implemented` | `COUNT(DISTINCT order_items.order_id)` | commande avec ligne d'article | mêmes exclusions que `revenue` | nombre |
| `payments_total` | Olist | `validated` | `SUM(payments.payment_value)` | paiement | aucun | BRL |
| `average_ticket` | Olist | `requires validation` | `revenue / COUNT(DISTINCT eligible order_id)` | commande | mêmes exclusions que `revenue` | BRL |

### Notes Olist

- **`revenue`** : montant produit hors fret, défini dans
  `docs/metrics/revenue.md`. Seule mesure utilisée par l'US1.
- **`freight`** : agrégé séparément, jamais additionné au revenu.
- **`order_count`** : nom canonique. `total_orders` est un ancien alias
  (voir `deprecated`) ; garder deux noms pour la même mesure crée une ambiguïté.
  Une commande sans ligne d'article n'est **pas** comptée : elle ne contribue à
  aucun montant, et le décompte doit rester réconciliable avec les totaux
  mensuels (`SUM(commandes)` des lignes mensuelles = total de la période).
- **`payments_total`** : sert au **rapprochement** prix + fret vs paiements. Ce
  n'est pas un revenu ; des écarts sont connus sur 1 076 commandes. Statut
  `validated` et non `implemented` : aucun outil ne l'expose.
- **`average_ticket`** : la formule est dérivable des mesures implémentées, mais
  deux points restent à valider par le porteur du projet : (a) le panier moyen
  inclut-il les commandes sans ligne d'article ? (b) quelles commandes sont
  « éligibles » quand le statut varie dans la période ? Tant que ces réponses
  manquent, l'indicateur reste `requires validation` et aucun outil ne l'expose.

## 4. Indicateurs indisponibles

Ces indicateurs ne sont pas calculables sur les données actuelles. Ils ne doivent
pas être présentés comme opérationnels, ni remplacés par une formule approchante.

| Indicateur | Statut | Donnée manquante | Pourquoi la formule proposée serait fausse |
|---|---|---|---|
| `gross_margin` | `unavailable` | coût d'achat (COGS) par produit | `(revenue - returns) / revenue` ne soustrait aucun coût : c'est un ratio de revenu net, pas une marge brute |
| `return_rate` | `unavailable` | table des retours | Olist ne contient pas de retours ; `canceled` et `unavailable` sont des annulations, pas des retours |
| `project_completion_rate` | `unavailable` (domaine PMO) | source projet | aucune donnée projet n'est intégrée ; relève d'un futur pack PMO |

## 5. Domaine futur : PMO

Les indicateurs de projet (`project_completion_rate`, respect des délais, charge
par équipe) appartiennent à un **pack PMO** distinct. Ils seront définis et
implémentés dans ce pack, avec leur propre source et leurs propres tests. Ils
n'ont pas leur place dans le catalogue Olist.

## 6. Règles d'usage par l'agent

1. Identifier l'indicateur demandé.
2. Vérifier son **statut** dans ce catalogue.
3. Si le statut n'est pas `implemented`, le dire explicitement : « cet indicateur
   n'est pas disponible dans les données actuelles » — sans improviser.
4. Avec un résultat, citer la définition, le grain, les filtres et les limites.

**Exemple correct**

> Utilisateur : « Compare la marge brute de ce trimestre au précédent. »
>
> Agent : « La marge brute n'est pas calculable : Olist ne contient pas de coût
> d'achat. Je peux comparer le montant produit (`revenue`), le fret ou le nombre
> de commandes. »

## 7. Alias dépréciés

| Ancien nom | Remplacé par | Motif |
|---|---|---|
| `total_orders` | `order_count` | deux noms pour la même mesure ; le nom canonique est celui du code |
| `CA`, `chiffre d'affaires` | `revenue` | « chiffre d'affaires » est ambigu (fret, paiements) ; `revenue` = montant produit |

## 8. Dimensions versionnées

Une dimension n'est pas un indicateur : c'est un axe de regroupement, défini et
versionné dans `src/agent/packs/olist/dimensions.json`.

| Dimension | Colonne | Grain | Seau inconnu | Version |
|---|---|---|---|---|
| `category` | `products.category_name` | ligne d'article | « catégorie inconnue » | 1 |
| `customer_state` | `customers.state` | commande | « État inconnu » | 1 |

Une décomposition conserve le seau inconnu : le supprimer ferait perdre la
réconciliation avec le total de période.

## 9. Source de vérité

La source unique des mesures est **`src/agent/packs/olist/measures.json`**, et
celle des dimensions **`src/agent/packs/olist/dimensions.json`**, chargées par
`agent/core/semantic.py`. `schema.MEASURES`, `GET /api/metrics`, le prompt et la
validation à l'exécution en dérivent. Ce document les reflète ; toute divergence
est un défaut de documentation à corriger avant d'ajouter un indicateur.

Le statut de ce catalogue suit le cycle de vie du registre : un indicateur n'est
`implemented` que s'il a un outil, des tests et des données. C'est pourquoi
`payments_total` est ici `validated`.
