# Spécification : Enterprise Data Intelligence Agent

**Branche Spec Kit** : 001-enterprise-data-agent  
**Créée** : 2026-12-09  
**Statut** : Brouillon — définition du revenu approuvée le 2026-12-09 (`docs/metrics/revenue.md`)  
**Entrée** : Agent générique d’intelligence des données, première source Olist dans PostgreSQL, premier cas d’usage : expliquer une variation de revenus.

## Parcours utilisateur

### US1 — Comprendre une variation de revenus (Priorité P1)

Un analyste demande en langage naturel pourquoi le chiffre d’affaires a augmenté ou diminué entre deux périodes. L’agent clarifie les périodes ou l’indicateur si nécessaire, interroge PostgreSQL et rend une comparaison mensuelle ou entre périodes, avec les calculs et filtres qui la justifient.

**Pourquoi cette priorité** : c’est le premier cas métier convenu et il permet de valider le parcours complet, de la question à une réponse fondée sur les données.

**Vérification indépendante** : sur une base Olist importée, poser une question portant sur deux périodes complètes et obtenir des montants reproductibles par une requête SQL directe, accompagnés des périodes, filtres, sources et limites.

**Scénarios d’acceptation** :

1. Étant donné deux périodes non ambiguës, quand l’analyste demande leur comparaison, alors l’agent renvoie les montants et variations absolue et relative, les périodes et la définition de revenu appliquée.
2. Étant donné une période incomplète ou une définition ambiguë de « revenu », quand l’agent ne peut pas comparer sans hypothèse, alors il demande une précision ou étiquette clairement la valeur provisoire utilisée.
3. Étant donné des paiements qui ne correspondent pas exactement aux sommes des lignes de commande, alors l’agent signale cette limite sans substituer silencieusement les paiements au revenu calculé.
4. Étant donné une requête qui tenterait de modifier les données, alors elle est bloquée avant exécution.

### US2 — Examiner les facteurs de la variation (Priorité P2)

Après la comparaison, l’analyste demande où la variation s’est produite. L’agent détaille les contributions par catégorie de produit et par État du client, puis indique les segments dominants sans prétendre en déduire une cause.

**Vérification indépendante** : les sous-totaux par segment se réconcilient avec le total de la période sous la même définition, ou les écarts dus aux valeurs manquantes sont explicitement signalés.

**Scénarios d’acceptation** :

1. Étant donné une variation calculée, quand l’analyste demande les principaux segments, alors l’agent présente les contributions triées avec leur période de référence.
2. Étant donné une catégorie sans traduction anglaise, alors l’agent conserve son nom source et ne perd pas ses montants.
3. Étant donné des informations insuffisantes pour attribuer une cause, alors l’agent décrit les segments associés à la variation et précise qu’il s’agit d’une décomposition, pas d’une explication causale.

## Cas limites

- Un mois partiel est comparé à un mois complet.
- Une période contient peu ou pas de commandes admissibles.
- Les statuts de commande sont canceled ou unavailable.
- Les montants de fret, de lignes d’articles et de paiements divergent.
- Une catégorie produit n’a pas de traduction.
- Des champs de catégorie, d’État ou de dates sont absents.
- Une période est hors de la couverture temporelle des données Olist.
- La question ne précise pas si « revenu » inclut fret, annulations ou paiements.

## Exigences fonctionnelles

- **FR-001** : L’utilisateur peut formuler une question analytique en langage naturel.
- **FR-002** : L’agent doit identifier l’indicateur, les périodes, le grain temporel et les filtres; il demande les précisions nécessaires ou rend l’hypothèse explicite.
- **FR-003** : L’agent doit interroger les tables Olist de PostgreSQL en lecture seule et refuser toute instruction SQL mutante.
- **FR-004** : L’hypothèse de calcul proposée est le montant des produits : somme de order_items.price, attribuée au mois de orders.purchase_ts, hors commandes canceled et unavailable. Le fret (freight_value) est présenté séparément. Les montants de payments.payment_value servent au contrôle de rapprochement, pas au calcul du revenu.
- **FR-005** : L’agent doit exposer les variations absolue et relative et signaler les périodes partielles ou non comparables.
- **FR-006** : L’agent doit fournir une preuve compréhensible : période, tables, grain, définition, filtres, agrégations, valeurs et éventuelles limites de qualité.
- **FR-007** : Pour US2, l’agent doit décomposer les montants par catégorie et par État du client sans dupliquer les lignes de commande.
- **FR-008** : L’agent doit préserver les catégories source même si leur traduction est absente.
- **FR-009** : L’agent doit indiquer quand une conclusion est descriptive et ne pas affirmer une causalité non démontrée.
- **FR-010** : L’interface et l’orchestration restent des décisions d’implémentation; le premier périmètre ne doit pas exiger RAG, MCP ou multi-agent. Le multi-agent n’est pas une obligation : ADR-003 (révision proposée) le conditionne à des mesures de fiabilité, de latence et de coût.

## Entités métier

- **Commande** : identifiant, client, statut, horodatage d’achat et horodatages de livraison.
- **Ligne de commande** : commande, numéro de ligne, produit, vendeur, prix produit et fret.
- **Produit** : identifiant, catégorie source et traduction éventuellement disponible.
- **Client** : identifiant de commande, identifiant client récurrent et État.
- **Paiement** : commande, séquence, type et montant versé; source de rapprochement seulement.

## Critères de réussite

- **SC-001** : Pour une même période et les mêmes filtres, le total de l’agent correspond au total SQL de référence à 0,01 BRL près.
- **SC-002** : Chaque réponse de comparaison indique les deux fenêtres temporelles, l’indicateur et les filtres appliqués.
- **SC-003** : Toute tentative de DDL ou DML est refusée avant d’atteindre la base.
- **SC-004** : Une décomposition par catégorie ou État se réconcilie avec son total, ou l’écart est expliqué.
- **SC-005** : Les limites connues — notamment les écarts de rapprochement et les catégories non traduites — sont présentées au lieu d’être masquées.

## Hypothèses et décisions en attente

- Olist représente des commandes e-commerce brésiliennes; les montants sont supposés en BRL.
- Les neuf CSV Olist présents dans data/raw/olist sont les sources initiales.
- La définition du revenu est **approuvée** : montant produit hors fret (`sum(order_items.price)`), par date d’achat, hors statuts canceled et unavailable; fret séparé; paiements pour le rapprochement; devise supposée BRL. Référence : `docs/metrics/revenue.md`.
- L’interface est décidée (2026-12-11) : Next.js + React + TypeScript, Tailwind CSS + shadcn/ui, API FastAPI, PostgreSQL (`docs/ui.md`). Streamlit est écarté.
- L’orchestration et l’observabilité sont maison : étapes typées, routage explicite, reprise, budget de tentatives, traces locales au format OpenTelemetry — sans LangGraph ni LangSmith (`ADR-011`).
- Le corpus ne contient pas les coûts, marges, remboursements ou objectifs; l’agent ne peut pas conclure à une rentabilité ni attribuer causalement une variation.
