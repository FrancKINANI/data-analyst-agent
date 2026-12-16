# Contexte du système — espace conversationnel de science des données Onda

**Architecture de contexte cible.** Seuls les composants marqués comme
implémentés dans le [registre de statut](implementation-status.md) sont
opérationnels. Le périmètre produit est décrit dans la
[vision produit](../product-vision.md).

## Acteurs et systèmes externes

| Acteur ou système | Interaction et frontière |
|---|---|
| Analyste ou praticien des données | Ouvre des conversations générales ou travaille dans un espace de travail; définit les questions, objectifs et approbations. |
| Collaborateurs de l’espace de travail | Accèdent au contexte et aux artefacts du projet uniquement en vertu d’une adhésion explicite et des règles de l’espace. Le partage est visé, mais la collaboration en production n’est pas implémentée. |
| Réviseur ou décideur | Consulte les constats, preuves, rapports et limites selon les autorisations de l’espace de travail. |
| Opérateur ou administrateur | Configure l’identité, les identifiants des sources, l’accès au fournisseur, les politiques d’exécution, la conservation et l’observabilité. |
| Fournisseur de LLM | Reçoit des invites et un contexte réduits au minimum; renvoie du texte proposé, des plans ou des sorties structurées. C’est un sous-traitant externe non fiable, et non une autorité sur les données ou les politiques. |
| Sources de données de l’entreprise | PostgreSQL est la source actuelle d’Olist. Les futures bases de données, fichiers et API constituent des sources distinctes avec des permissions et une provenance déclarées. |
| Référentiels documentaires de l’entreprise | Politiques, procédures, rapports et documents techniques versionnés prévus; leur contenu est une donnée non fiable filtrée selon les listes de contrôle d’accès (ACL). |
| Environnement contrôlé de science des données | Futur processus de travail isolé pour les tâches Python approuvées; séparé du processus API, des secrets et du système de fichiers de l’hôte. |
| Stockage d’artefacts et d’objets | Futur stockage des jeux de données, graphiques, rapports, binaires de modèles et résultats d’exécution, protégé par des règles de propriété et de conservation. |
| Navigateur | Client non fiable utilisant l’interface Next.js de même origine et l’API. |

## Diagramme de contexte du système

```mermaid
flowchart LR
  U[Analyste / praticien] -->|messages, objectifs, approbations| W[Espace conversationnel Onda]
  R[Réviseur] -->|consultation autorisée| W
  OP[Opérateur] -->|identité, secrets, politiques| W
  W -->|contexte et requêtes minimisés| LLM[Fournisseur externe de LLM]
  LLM -->|raisonnement proposé et sorties structurées| W
  W -->|requêtes autorisées| DATA[Sources de données d'entreprise\nActuelle : PostgreSQL Olist]
  DATA -->|schémas, données gouvernées, résultats| W
  W -->|récupération filtrée par ACL| DOCS[Référentiels documentaires d'entreprise\nCible]
  DOCS -->|passages versionnés et provenance| W
  W -->|tâches bornées| DS[Environnement isolé de science des données\nCible]
  DS -->|journaux, résultats, artefacts| STORE[(Stockage applicatif et stockage des artefacts persistants)]
  W <--> STORE
  B[Navigateur] <-->|interface/API de même origine| W
```

## Frontière du système

Onda gère l’orchestration des conversations et des espaces de travail,
l’autorisation tient compte de l’identité, les politiques des capacités, la
provenance analytique, les métadonnées de cycle de vie et l’expérience
utilisateur. Les systèmes sources demeurent les autorités pour les données
sources et les documents métier. Le fournisseur de LLM ne fait pas autorité
sur le contenu du projet. L’état structuré du projet, les données sources et
les sorties d’exécution font autorité; les résumés générés sont dérivés et
révisables. Le processus de travail de science des données ne peut accéder
qu’aux entrées et sorties autorisées par son octroi d’exécution.

## État actuel et cible

Le dépôt contient actuellement un pack Olist PostgreSQL, un serveur dorsal
FastAPI, une interface Next.js, une persistance SQLite locale pour les
conversations, les exécutions et les budgets, ainsi qu’une télémétrie locale
JSONL. Un parcours conversationnel (`converse`) est désormais commité : il est
couvert par des tests unitaires et a été rejoué sur le vrai fournisseur le
2026-12-14 (scénario N2 : suggestions ancrées dans le registre, mesure combinée
refusée), sans campagne multi-tours. La campagne de bout en bout du 2026-12-13
portait sur le parcours analytique borné.
Il n’existe pas encore de domaine d’espaces de travail, d’adhésion à un projet,
de bac à sable Python général, de cycle de vie des artefacts de modèles, de
récupération documentaire ni de fédération d’identité de production. Les boîtes
du diagramme marquées « cible » décrivent des responsabilités architecturales
et non des composants déployés. Conserver l’application sous forme de monolithe
modulaire jusqu’à ce que des exigences mesurées de charge ou d’isolation
justifient une frontière de service.
