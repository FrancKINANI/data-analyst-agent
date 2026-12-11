# Modèle de données

**Révision** : 2026-12-11 — séparation d'un modèle générique et d'une instance de
domaine. Le document ne décrit plus Olist comme *le* modèle, mais comme le **premier
pack** d'un modèle commun (ADR-009).

Le modèle est en deux niveaux :

| Niveau | Portée | Fichier |
|---|---|---|
| **Générique** | tout domaine : source, entités, grain, mesures, vocabulaires, limites | `src/agent/core/registry.py` |
| **Instance** | un domaine précis : Olist aujourd'hui, un autre demain | `src/agent/packs/<nom>/schema.py` |

---

## Partie A — Modèle générique

### A.1 Source de données

Une source est déclarée, pas devinée. Une source n'est pas nécessairement une base
relationnelle : un fichier, une API ou un entrepôt peuvent se déclarer de la même
façon.

| Attribut | Rôle |
|---|---|
| `id` | identifiant stable utilisé par les outils et la trace |
| `kind` | nature technique (`postgresql`, `csv`, `api`, …) |
| `entities` | objets interrogeables (tables, fichiers, endpoints) |
| `allowed_tables` | sous-ensemble réellement autorisé par le linter — **par source** |
| `measures` | mesures calculables, avec leur définition textuelle |
| `vocabularies` | valeurs fermées connues (statuts, codes régionaux, devises) |
| `metadata` | faits vérifiables (couverture, devise, schéma) |
| `grain` | grain principal des données |
| `limitations` | limites connues, à afficher avec tout résultat |
| `probe` | fonction optionnelle vérifiant l'accès réel |
| `max_rows`, `statement_timeout_ms` | bornes appliquées par le cœur |

Règle : une source qui ne déclare pas une entité ne peut pas l'interroger, et une
source n'hérite jamais des droits d'une autre.

### A.2 Grain

Le grain est l'unité d'une ligne. Il conditionne tous les calculs : sommer une
mesure au mauvais grain multiplie ou divise silencieusement les montants.

Le modèle impose trois déclarations explicites :

1. **grain de calcul** — l'unité à laquelle la mesure est sommée ;
2. **grain temporel** — la date unique d'attribution dans le temps ;
3. **grain de restitution** — l'unité présentée à l'utilisateur (mois, État, catégorie).

Une mesure dont le grain n'est pas déclaré n'est pas exposée par un outil.

### A.3 Mesure

| Attribut | Rôle |
|---|---|
| nom | identifiant stable (`revenue`, `order_count`, …) |
| définition | phrase unique, non ambiguë, citée dans la réponse |
| grain de calcul | unité de sommation |
| attribution temporelle | date utilisée pour placer la mesure dans le temps |
| exclusions | ce qui est retiré, et pourquoi |
| unité | devise, nombre, pourcentage |
| mesures liées séparées | ex. le fret n'est jamais ajouté au revenu |

### A.4 Vocabulaire fermé

Toute valeur filtrante (statut, région, catégorie) est déclarée par la source. Une
valeur hors vocabulaire est une **erreur informative**, jamais une requête vide :
une réponse zéro sans explication se confond avec une absence réelle de données.

### A.5 Règles de jointure, valables pour tout domaine

- Agréger un fait au grain de calcul **avant** toute jointure vers une table
  potentiellement multiple (paiements, avis, pièces jointes).
- Joindre une dimension 1:1 ne dérange pas le grain ; joindre une table 1:N le
  détruit.
- Conserver une catégorie inconnue sous forme de seau explicite, pour que les
  sous-totaux couvrent le total.
- Compter les entités distinctes (`count(distinct …)`), jamais les lignes jointes.

### A.6 Limites

Toute source déclare ses limites connues (données manquantes, périodes partielles,
devise supposée). Elles sont restituées avec chaque réponse : une limite connue et
non affichée est un défaut, pas un détail.

---

## Partie B — Instance Olist (`pack: olist`)

Modèle relationnel défini dans `docs/schema.md` et `src/pipeline/sql/schema.sql`. Cette section
expose le grain utile au premier cas d'usage.

### B.1 Entités et grain

| Entité | Grain / clé | Champs utiles | Relation |
|---|---|---|---|
| `olist.orders` | une ligne par `order_id` | customer_id, status, purchase_ts | plusieurs lignes d'articles, paiements et avis |
| `olist.order_items` | une ligne par `order_id` + `order_item_id` | product_id, seller_id, price, freight_value | appartient à une commande ; pointe produit et vendeur |
| `olist.payments` | une ligne par `order_id` + `payment_sequential` | payment_value, payment_type | plusieurs paiements possibles par commande |
| `olist.products` | une ligne par `product_id` | category_name | catégorie source conservée, traduction facultative |
| `olist.customers` | une ligne par `customer_id` de commande | customer_unique_id, state | une personne peut avoir plusieurs `customer_id` |
| `olist.product_category` | une ligne par catégorie source | category_name, category_name_en | traduction nulle si absente |
| `olist.reviews` | une ligne par `review_id` + `order_id` | score | rattaché à la commande |
| `olist.sellers` | une ligne par `seller_id` | state | référencé par les lignes d'article |
| `olist.geolocation_zip` | une ligne par préfixe postal | latitude, longitude | agrégé depuis 1 000 163 lignes brutes |

### B.2 Règles de mesure (approuvées le 2026-12-09)

- **Montant produit** : somme de `order_items.price`.
- **Fret** : somme de `order_items.freight_value`, présenté séparément, jamais ajouté.
- **Paiements** : somme de `payments.payment_value` pour rapprochement ; ne pas
  joindre paiements et lignes avant agrégation.
- **Temps** : mois civil dérivé de `orders.purchase_ts`.
- **Statuts exclus** : `canceled` et `unavailable` ; les six autres sont inclus.
- **Devise** : BRL, hypothèse de source.
- **Décomposition catégorie / État** : agréger au grain ligne d'article, joindre la
  catégorie produit et le client de la commande avant l'agrégation finale.

### B.3 Vocabulaires

| Vocabulaire | Valeurs |
|---|---|
| `order_status` | approved, canceled, created, delivered, invoiced, processing, shipped, unavailable |
| `brazilian_state` | 27 unités fédératives, de AC à TO |

### B.4 Couverture

`2016-09-04` → `2018-10-17`, mesurée sur `min/max(purchase_ts)` et vérifiée en base.
Les premier et dernier mois sont partiels : ils ne sont pas comparables à des mois
complets et sont exclus du total comparable (voir `period_comparison.py`).

### B.5 Contrôles de qualité liés au cas d'usage

- Conserver un seau « catégorie inconnue » (610 produits sans catégorie) pour que
  les sous-totaux couvrent le total.
- Conserver les 2 catégories non traduites (13 produits) sous leur nom source.
- Signaler les 1 076 commandes dont le rapprochement paiements/lignes dépasse
  0,01 BRL, et les 775 commandes avec paiement sans ligne.
- Ne jamais remplacer `purchase_ts` par une date de livraison sans choix explicite.
- Indiquer qu'une période est incomplète ou hors couverture.

---

## Partie C — Ajouter un domaine

```
src/agent/packs/<nom>/
  schema.py    entités, grain, mesures, vocabulaires, limites
  source.py    DataSource(...) enregistrée
  tools.py     outils + register_tool
  analysis/    calculs purs, si nécessaire
  workflows/   parcours exécutables comme étapes
```

Puis une ligne dans `src/agent/packs/__init__.py`. Aucune modification de
`src/agent/core/` : le cœur ne connaît aucun nom de table (ADR-009).

Un domaine peut être **un autre schéma du même serveur** : rien n'oblige à créer
un pack par serveur. `staging` et `olist` cohabitent déjà dans la même base, avec
des autorisations distinctes.

---

## Limites du document

- Les attributs de la partie A sont ceux réellement implémentés ; tout attribut
  supplémentaire devra être ajouté au registre, pas seulement ici.
- La partie B est vérifiée contre la base au 2026-12-11 ; toute nouvelle ingestion
  doit refaire les comptages avant de s'appuyer sur ces chiffres.
