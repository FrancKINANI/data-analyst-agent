# Indicateur : revenu (montant produit)

**Statut** : approuvé le 2026-12-09 par le porteur du projet.
**Remplace** : l'hypothèse provisoire de `specs/001-enterprise-data-agent/spec.md`.

## Définition

> Revenu = somme de `olist.order_items.price`, attribuée au mois de
> `olist.orders.purchase_ts`, hors commandes `canceled` et `unavailable`.

- **Grain de calcul** : la ligne d'article (`order_id`, `order_item_id`).
- **Grain temporel** : mois civil de la date d'achat (pas de livraison, pas de paiement).
- **Fret** : `order_items.freight_value` agrégé séparément, jamais ajouté au revenu.
- **Commandes comptées** : `count(DISTINCT order_id)` sur la jointure
  `orders → order_items`, donc les commandes ayant au moins une ligne d'article.
  Une commande sans ligne ne contribue à aucun montant et n'est pas comptée.
- **Paiements** : `payments.payment_value` sert uniquement au contrôle de
  rapprochement; ce n'est pas une mesure de revenu.
- **Devise** : BRL (hypothèse issue de la source Olist).
- **Exclusions** : statuts `canceled` et `unavailable` uniquement. Les autres statuts
  (`created`, `approved`, `invoiced`, `processing`, `shipped`, `delivered`) sont inclus.

## Requête de référence

```sql
SELECT date_trunc('month', o.purchase_ts) AS mois,
       round(sum(i.price), 2)          AS revenu_produits,
       round(sum(i.freight_value), 2)  AS fret,
       count(DISTINCT o.order_id)      AS commandes
FROM olist.orders o
JOIN olist.order_items i USING (order_id)
WHERE o.status NOT IN ('canceled', 'unavailable')
GROUP BY 1
ORDER BY 1;
```

Toute réponse analytique doit retrouver ce total à 0,01 BRL près pour les mêmes
périodes et filtres (SC-001).

## Ce que cet indicateur n'est pas

- Ce n'est pas un chiffre d'affaires comptable : pas de remboursements, de taxes,
  de coûts, de marge, ni de reconnaissance à la livraison.
- Ce n'est pas le montant encaissé : les paiements divergent des lignes pour
  1 076 commandes (écart > 0,01), et 775 commandes ont des paiements sans ligne
  d'article. Ces écarts se signalent, ils ne se corrigent pas en silence.
- Ce n'est pas une causalité : une variation se décompose (catégorie, État), elle
  ne s'explique pas par les seules données de vente.

## Limites connues à afficher avec tout résultat

| Limite | Effet |
|---|---|
| 610 produits sans catégorie | seau « catégorie inconnue » dans les décompositions |
| 2 catégories non traduites (13 produits) | nom source conservé, montants conservés |
| 1 076 commandes non rapprochées paiements/lignes | mention explicite dans la réponse |
| Mois partiels en début et fin de couverture | signalés comme non comparables |
| Devise BRL supposée | indiquée dans la réponse |

## Décomposition (US2)

Une décomposition par catégorie ou par État doit conserver le total de la période
sous cette même définition. Les montants se calculent au grain ligne d'article
avant toute jointure un-à-plusieurs (`payments`, `reviews`).
