# Catalogue des Indicateurs Métier (Enterprise Knowledge Layer)

**Rôle** : Définitions officielles des KPIs, indépendantes des prompts de l'agent.  
**But** : Éviter que le LLM n'invente ou n'aligne mal les indicateurs. Toute requête analytique doit se référer à ce catalogue.

## Définitions officielles

| Indicateur | Formule | Grain | Filtres par défaut | Unités |
|---|---|---|---|---|
| **revenue** (montant produit) | `sum(order_items.price)` | ligne d'article (`order_id`, `order_item_id`) | `status NOT IN ('canceled','unavailable')`, `purchase_ts` | BRL |
| **freight** | `sum(order_items.freight_value)` | ligne d'article | aucun filtre spécial | BRL |
| **gross_margin** | `(revenue - returns) / revenue` | commande | `return_status IS NOT NULL` | pourcentage |
| **return_rate** | `count(returned_items) / count(orders)` | commande | `return_status = 'returned'` | pourcentage |
| **project_completion_rate** | `count(completed_projects) / count(all_projects)` | projet | `status IN ('completed','closed')` | pourcentage |
| **average_ticket** | `revenue / count(distinct orders)` | commande | aucun | BRL |
| **total_orders** | `count(distinct order_id)` | période | par défaut sur toute la couverture temporelle | nombre |

## Conventions de nommage

- Les noms de indicateurs sont en **anglais** (référence universelle).
- La formule est exprimée en **SQL** ou en **notation mathématique**.
- Le grain est toujours précisé (ligne d'article, commande, client, période).
- Les filtres par défaut sont suggérés mais peuvent être overridés par l'utilisateur.
- Les unités sont toujours indiquées (BRL, %, nombre, etc.).

## Utilisation par l'agent

Avant de construire une requête, l'agent doit :
1. Identifier l'indicateur demandé par l'utilisateur.
2. Se référer à cette fiche pour obtenir la formule exacte, le grain et les filtres.
3. Adapter les filtres selon la question (période, région, catégorie, etc.).
4. Inclure la définition de l'indicateur dans la réponse fournie à l'utilisateur.

**Exemple** :
> Utilisateur : « Compare le chiffre d'affaires de ce trimestre au trimestre précédent. »
> 
> Agent :
> - Identifie l'indicateur `revenue`.
> - Se réfère à la définition : `sum(order_items.price)`, grain ligne d'article, hors annulations.
> - Construit la requête avec `date_trunc('month', purchase_ts)` et le filtre de statuts.
> - Inclut la définition dans la réponse : « Définition : revenu = somme de order_items.price hors commandes canceled/unavailable. »