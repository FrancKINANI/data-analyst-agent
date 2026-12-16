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

## Qualification de la variation (N1)

Une variation relative est toujours affichée à côté des deux montants absolus.
Une variation juste peut ne pas être lisible : c'est le cas quand la base est
faible, nulle, négative, ou quand un mois de la période ne contient aucune
commande.

**Seuil initial Olist** : une base comparable inférieure à **100 000,00 BRL** est
signalée « base faible ». Justification : fin 2016, la base trimestrielle tombait
à **44 518,20 BRL** (aucune commande en novembre 2016), contre **733 398,94 BRL**
au plus petit trimestre complet de 2017. 100 000 BRL marque une base inférieure à
~14 % de ce trimestre de référence ; un pourcentage à quatre chiffres y décrit un
trou de couverture, pas une croissance.

- Ce seuil est **propre au revenu** : aucun seuil universel n'est appliqué aux
autres indicateurs.
- Il est surchargeable sans code : `VARIATION_MIN_BASE_REVENUE_BRL`.
- La formule reste `SUM(order_items.price)` ; la qualification ne modifie ni le
  calcul ni `measures.json`.
- Drapeaux produits : `low_base`, `zero_base`, `negative_base`, `sign_change`,
  `missing_months`, `partial_coverage`.
- **Sémantique du drapeau** : le champ canonique `interpretation_reliable`
  (alias de compatibilité `analytically_significant`) répond à « la variation
  est-elle fiable à lire comme une tendance ? ». Ce n'est **pas** une
  significativité statistique : aucun test d'hypothèse, aucune p-value, aucun
  intervalle de confiance n'est calculé. Valeur `true` = pourcentage exact,
  base au-dessus du seuil, couverture complète, pas de changement de signe ;
  `false` = au moins un de ces drapeaux. Le texte de réponse dit « peu
  interprétable comme tendance en l'état » plutôt que « non significative ».

## Décomposition (US2)

Une décomposition par catégorie ou par État doit conserver le total de la période
sous cette même définition. Les montants se calculent au grain ligne d'article
avant toute jointure un-à-plusieurs (`payments`, `reviews`).
