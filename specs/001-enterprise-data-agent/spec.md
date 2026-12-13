# Spécification historique du socle analytique — Onda

**Branche Spec Kit** : 001-enterprise-data-agent  
**Créée** : 2026-12-09  
**Statut** : Spécification du premier incrément; la vision produit est étendue par ADR-016 et `docs/product-vision.md`.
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
- **FR-010** : L’interface et l’orchestration restent des décisions
  d’implémentation; le premier périmètre ne doit pas exiger RAG, MCP ou
  orchestration à plusieurs agents. Le recours à plusieurs agents n’est pas
  obligatoire : ADR-003 (ratifié) le conditionne à des mesures de fiabilité,
  de latence et de coût.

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

- Olist représente des commandes de commerce électronique brésilien; les
  montants sont supposés en BRL.
- Les neuf CSV Olist présents dans data/raw/olist sont les sources initiales.
- La définition du revenu est **approuvée** : montant produit hors fret (`sum(order_items.price)`), par date d’achat, hors statuts canceled et unavailable; fret séparé; paiements pour le rapprochement; devise supposée BRL. Référence : `docs/metrics/revenue.md`.
- L’interface est décidée (2026-12-11) : Next.js + React + TypeScript, Tailwind CSS + shadcn/ui, API FastAPI, PostgreSQL (`docs/ui.md`). Streamlit est écarté.
- L’orchestration et l’observabilité sont maison : étapes typées, routage explicite, reprise, budget de tentatives, traces locales au format OpenTelemetry — sans LangGraph ni LangSmith (`ADR-011`).
- Le corpus ne contient pas les coûts, marges, remboursements ou objectifs; l’agent ne peut pas conclure à une rentabilité ni attribuer causalement une variation.

## Exigences produit ajoutées — cible, non livrée

Les exigences suivantes étendent le produit au-delà du parcours Olist original.
Elles sont des critères futurs; elles ne changent pas les affirmations d'état
présentes dans `docs/architecture/implementation-status.md`.

- **FR-011 — Conversation générale** : l'utilisateur peut échanger sans créer
  d’espace de travail; les messages et leur statut sont persistés, isolés par
  propriétaire et reprenables après redémarrage/session.
- **FR-012 — Espace de travail durable** : l'utilisateur peut créer un espace
  de travail lié à un objectif et retrouver son état structuré, ses tâches,
  ses décisions et hypothèses, ses exécutions et ses artefacts après plusieurs
  sessions.
- **FR-013 — Promotion** : l'utilisateur peut promouvoir une conversation avec
  confirmation; l'identité et l'historique originaux sont conservés et liés à
  l’espace de travail avec un objectif et un contexte de départ explicites.
- **FR-014 — Questions ponctuelles dans un espace de travail** : son contexte
  est disponible sans créer une tâche ou expérience si la réponse ne produit
  aucun travail durable.
- **FR-015 — Agent orienté objectif** : le moteur d'exécution peut clarifier, proposer,
  composer et réviser plusieurs capacités selon les observations; chaque appel
  est validé indépendamment par la politique d'autorisation et les limites.
- **FR-016 — Cycle de science des données** : les modules futurs couvrent la
  qualité, le traitement, les statistiques, la visualisation extensible,
  l’apprentissage automatique justifié et les rapports,
  avec lignage et résultats reproductibles.
- **FR-017 — Mémoire distincte** : historique, contexte courant, mémoire du projet
  et mémoire générale optionnelle sont séparés, gouvernés et traçables; les
  résumés ne remplacent jamais l'état projet structuré.

Les critères d'acceptation et dépendances incrémentales sont dans
[`architecture-roadmap.md`](../../docs/architecture/architecture-roadmap.md).

## Exigences non fonctionnelles — cible, non livrée

Ces exigences s'appliquent progressivement aux capacités concernées. Elles ne
constituent pas une preuve de conformité actuelle; les statuts et preuves
restent dans `docs/architecture/implementation-status.md`.

- **NFR-001 — Durabilité** : les conversations, états des espaces de travail et exécutions
  et références d'artefacts nécessaires à la reprise survivent aux
  redémarrages et sont accessibles dans les sessions ultérieures.
- **NFR-002 — Isolation et autorisation** : chaque lecture, écriture,
  récupération mémoire, exécution et accès à un artefact vérifie côté serveur
  l’identité principale, l’organisation et, le cas échéant, l’appartenance à
  l’espace de travail.
  Connaître un identifiant ne confère aucun accès.
- **NFR-003 — Exécution contrôlée** : SQL, outils et futurs travaux Python
  appliquent des permissions, délais, budgets et limites de ressources adaptés.
  L'environnement d'exécution Python est isolé du processus API, de ses secrets
  et du système de fichiers hôte.
- **NFR-004 — Traçabilité et reproductibilité** : tout résultat analytique
  important conserve des références vers ses définitions, entrées, filtres,
  transformations, exécutions et limites. Les résultats reproductibles
  enregistrent aussi l'environnement et les paramètres pertinents.
- **NFR-005 — Fiabilité et erreurs** : les erreurs de validation, d'autorisation,
  de dépendance et de limite sont distinguées, visibles et traçables; une
  défaillance ne doit pas être présentée comme un résultat réussi.
- **NFR-006 — Évaluation** : chaque incrément définit des cas de référence et
  des critères mesurables portant sur la justesse, la sécurité, la complétude
  du parcours et les régressions avant activation.
- **NFR-007 — Évolutivité sans complexité prématurée** : les responsabilités
  restent modulaires dans l'application existante; tout nouveau service,
  stockage ou moteur est justifié par une exigence mesurée et une décision
  documentée.

Les critères de sortie par phase précisent comment vérifier ces exigences dans
la [roadmap](../../docs/architecture/architecture-roadmap.md) et le
[cadre d'évaluation](../../docs/evaluation_framework.md).
