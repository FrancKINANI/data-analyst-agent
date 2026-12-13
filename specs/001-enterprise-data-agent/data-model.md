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

---

## Partie D — Domaine cible des conversations, espaces de travail et exécutions

Cette section ajoute le modèle conceptuel de l’espace conversationnel de
science des données. Elle ne signifie pas que ces entités existent toutes dans
le schéma applicatif actuel. Les conversations et les exécutions disposent de
magasins SQLite locaux; les espaces de travail, les tâches, les artefacts et
les expériences sont prévus. Distinguer les entités métier des tables
physiques.

### D.1 Relations conceptuelles

```mermaid
erDiagram
  USER ||--o{ CONVERSATION : possède
  USER ||--o{ WORKSPACE_MEMBERSHIP : adhère
  WORKSPACE ||--o{ WORKSPACE_MEMBERSHIP : autorise
  WORKSPACE ||--o{ CONVERSATION : contient
  CONVERSATION ||--o{ MESSAGE : contient
  CONVERSATION ||--o{ EXECUTION : déclenche
  WORKSPACE ||--o{ EXECUTION : délimite
  EXECUTION ||--o{ TOOL_INVOCATION : consigne
  EXECUTION ||--o{ DATA_TRANSFORMATION : produit
  WORKSPACE ||--o{ TASK : suit
  WORKSPACE ||--o{ DECISION : consigne
  WORKSPACE ||--o{ ASSUMPTION : consigne
  WORKSPACE ||--o{ DATASET_REFERENCE : utilise
  EXECUTION ||--o{ EXPERIMENT : évalue
  WORKSPACE ||--o{ ARTIFACT : contient
  EXECUTION ||--o{ ARTIFACT : produit
  ARTIFACT ||--o| MODEL_ARTIFACT : spécialise
  ARTIFACT ||--o| VISUALIZATION_ARTIFACT : spécialise
  ARTIFACT ||--o| REPORT_ARTIFACT : spécialise
  USER ||--o{ MEMORY_ENTRY : contrôle
  WORKSPACE ||--o{ MEMORY_ENTRY : délimite
  CONVERSATION ||--o{ MEMORY_ENTRY : étaye
```

Un `WORKSPACE` peut être absent dans le cas d’une conversation ou d’une
exécution générale. Le champ `workspace_id` est facultatif pour les
conversations, exécutions, tâches et artefacts issus d’une interaction
générale. Une conversation promue conserve son identifiant et ses messages
d’origine, auxquels s’ajoutent un lien explicite vers l’espace de travail et un
événement de promotion. Une conversation relève d’au plus un espace de travail
actif; la copie ou la fusion d’historiques exige une action explicite de
l’utilisateur et une provenance.

### D.2 Enregistrements métier et recommandations de persistance

| Concept | Champs et liens faisant autorité | Recommandations de persistance |
|---|---|---|
| Utilisateur / organisation | Identifiants stables de l’identité principale, référence au fournisseur d’identité, état du compte | Le fournisseur d’identité reste l’autorité pour l’identité; conserver les clés stables du propriétaire et de l’organisation ainsi que les métadonnées d’audit. |
| Conversation | Identifiant, propriétaire/organisation, espace de travail facultatif, titre, mode, cycle de vie, dates de création/mise à jour, état de conservation | Enregistrement relationnel structuré. Le magasin `conversations` actuel en est un précurseur local. |
| Message | Identifiant de conversation, séquence, rôle, contenu/référence, horodatages, statut, pièces jointes et références facultatives aux exécutions | Enregistrements structurés orientés ajout; une politique de conservation et de confidentialité du contenu est requise. Les pièces jointes volumineuses sont des objets d’artefact. |
| Espace de travail | Identifiant, propriétaire/organisation, titre, objectif, description, cycle de vie, version de l’état structuré et horodatages | Agrégat relationnel structuré. L’objectif et l’état sont révisables; un résumé ne fait pas autorité. |
| Adhésion à un espace de travail | Espace, identité principale, rôle, statut, personne ayant accordé l’accès et date | Enregistrement ACL structuré, unique par identité principale/espace; appliquer le contrôle à chaque requête et récupération d’artefact. Un premier produit à propriétaire unique peut reporter l’interface de collaboration, mais pas la frontière d’autorisation. |
| Objectif/état du projet | Résultat visé, périmètre, contraintes, statut, progression, hypothèses actuelles, prochaines étapes et révision | Conserver en JSON typé/versionné ou dans des champs normalisés avec version de schéma. Les changements d’état ont une provenance et un auteur. |
| Tâche | Titre, description, statut, priorité, dépendances, propriétaire, objectif source et horodatages | Enregistrement structuré si l’utilisateur ou l’agent doit pouvoir la suivre et la reprendre; les étapes temporaires d’un plan restent dans les enregistrements d’exécution. |
| Exécution | Identifiant, identité principale, espace de travail/conversation facultatif, objectif, statut, révision du plan, horodatages, consommation de ressources et références aux résultats | Enregistrement structuré durable; ajouter les événements d’exécution pour suivre le cycle de vie et les étapes. Le magasin des exécutions actuel en est un précurseur. |
| Appel d’outil | Identifiant d’exécution, capacité/version, empreinte de l’entrée validée, décision d’autorisation, statut, durée et références sûres vers les sorties/la provenance | Enregistrements structurés de trace/événement; masquer les secrets et éviter de dupliquer les données brutes sensibles. |
| Référence de jeu de données | Identifiant de source, objet/version ou identifiant d’artefact, schéma/grain, périmètre d’accès, instantané/empreinte, fraîcheur/provenance | Référence et métadonnées structurées. Par défaut, les données restent dans la source ou le magasin d’objets et ne sont pas dupliquées. |
| Transformation de données | Identifiants des jeux de données d’entrée/sortie, spécification/version de code, changements de schéma, paramètres et provenance | Conserver les métadonnées de reproductibilité et la provenance; les sorties volumineuses sont des artefacts de jeu de données. |
| Expérience | Objectif, références aux données/partitions, méthode, paramètres, métriques, références aux modèles/artefacts et statut | Métadonnées d’expérience structurées; les charges utiles immuables des modèles et points de contrôle sont des artefacts d’objet. |
| Artefact | Identifiant, type, propriétaire/espace, clé de stockage, version, type de média/schéma, somme de contrôle, taille, provenance, ACL et conservation | Métadonnées relationnelles et contenu dans le magasin d’objets. Versions immuables; autorisation de téléchargement limitée au périmètre. |
| Artefact de modèle | Version de l’environnement d’apprentissage/exécution, tâche, caractéristiques, référence aux données d’entraînement, métriques, évaluation, signature et somme de contrôle | Métadonnées du sous-type d’artefact et binaire dans le magasin d’objets. L’état de déploiement est séparé et hors du périmètre initial. |
| Artefact de visualisation | Spécification normalisée/version de schéma, résultat ou jeu de données source, version du moteur de rendu, références aux sorties rendues | Conserver la spécification en JSON structuré et l’image ou le contenu interactif rendu comme artefact. |
| Artefact de rapport | Modèle/version, sections, citations/preuves, exécutions d’entrée et format de sortie | Conserver les métadonnées sources et le fichier rendu comme artefact; le contenu généré demeure traçable. |
| Entrée de mémoire | Type, périmètre (conversation/projet/utilisateur), contenu ou référence structurée, source, confiance/statut, version, horodatages et conservation | Utiliser des champs structurés pour les décisions, objectifs et préférences; les représentations vectorielles, si elles sont justifiées, sont des index dérivés dont la suppression respecte les ACL. |
| Décision / hypothèse | Énoncé, type, statut, auteur, date, justification, message/exécution/artefact justificatif et élément remplacé | Enregistrements structurés, car ces éléments influencent les décisions futures; préserver l’historique lors des changements. |

### D.3 Éléments dérivés et sources faisant autorité

- Les résumés de conversation, représentations vectorielles, index de recherche,
  vignettes de graphiques, fenêtres de contexte mises en cache et récapitulatifs
  générés par le modèle sont dérivés et peuvent être reconstruits.
- L’objectif du projet, son état courant, le statut des tâches, les décisions
  et hypothèses approuvées, les adhésions/ACL, l’état des exécutions et la
  provenance des artefacts sont des enregistrements structurés faisant autorité.
- Selon leur taille et leur sensibilité, les sorties des outils peuvent être
  conservées dans des charges utiles de résultats normalisées ou sous forme
  d’artefacts immuables. Un résumé seul ne constitue pas un enregistrement de
  résultat.
- Les jeux de données bruts restent dans leur source, sauf si un instantané
  autorisé par l’utilisateur est requis pour la reproductibilité. Les
  instantanés exigent des règles explicites de conservation et d’ACL.

### D.4 Propriété, accès, cycle de vie et conservation

Chaque conversation, espace de travail, exécution et artefact est associé à une
organisation et son accès est autorisé à partir de l’identité principale
authentifiée. L’accès à
l’espace est vérifié lors de chaque lecture et écriture; posséder un
identifiant ne confère aucune autorisation. Les conversations générales restent
privées à leur propriétaire, sauf partage explicite. La promotion ajoute un
lien vers l’espace sans modifier la propriété historique. Les enregistrements
d’exécution héritent du périmètre de la conversation ou de l’espace à l’origine
de l’action; l’accès à un artefact ne peut dépasser la politique la plus
restrictive applicable à la source, aux entrées ou à l’espace de travail.

L’archivage est distinct de la suppression. Les règles de conservation, la
propagation de la suppression aux index dérivés et aux données du fournisseur,
l’export, l’expiration des sauvegardes, la conservation légale et les contrôles
de mémoire utilisateur sont des décisions de politique à prendre avant la
production. Une purge doit supprimer ou anonymiser de manière irréversible les
messages, index et artefacts dépendants, conformément à la politique, tout en
ne conservant que les métadonnées d’audit exigées par la loi. SQLite est le
mode de persistance local actuel, et non une stratégie de sauvegarde ou une
solution adaptée à l’échelle de production.
