# Flux des conversations, des espaces de travail et des données analytiques

Sauf indication contraire, les diagrammes de ce document décrivent la cible.
Le parcours analytique borné actuel est implémenté; les parcours des espaces de
travail, de Python, de l’apprentissage automatique et des documents sont
prévus. Voir le [registre d’implémentation](implementation-status.md).

## Cycle de vie d’une conversation générale

```mermaid
sequenceDiagram
  actor User
  participant UI as Interface Next.js
  participant API as API / moteur conversationnel
  participant Store as Magasin durable des conversations
  participant Agent as Moteur d’agent
  participant Policy as Politiques / registre des capacités
  participant LLM as Fournisseur de LLM
  User->>UI: Démarrer ou reprendre une conversation générale
  UI->>API: Envoyer un message + conversation_id
  API->>API: Authentifier, autoriser le propriétaire, charger le contexte borné
  API->>Store: Conserver le message utilisateur
  API->>Agent: Message courant + contexte récupéré
  Agent->>Policy: Vérifier l’action disponible et l’accès au contexte
  alt Aucun outil n’est nécessaire
    Agent->>LLM: Contexte conversationnel minimisé
    LLM-->>Agent: Ébauche de réponse
  else Une analyse ou une autre action est utile
    Agent->>Policy: Demander une capacité avec des arguments typés
    Policy-->>Agent: Autoriser, refuser ou exiger une approbation
    Agent-->>Agent: Exécuter l’étape autorisée et examiner le résultat
  end
  Agent-->>API: Réponse, demande de précision ou références aux résultats
  API->>Store: Conserver le message de l’assistant et les liens d’exécution
  API-->>UI: Réponse + statut + références aux preuves/artefacts
  UI-->>User: Afficher la conversation et le résultat
```

La création d’une conversation est lancée par l’utilisateur ou implicite dans
son premier message. Le système conserve chaque échange accepté sous l’identité
du propriétaire authentifié, y compris les conversations courantes. Une
défaillance est représentée par le statut du message ou de l’exécution, sans
supprimer silencieusement le message utilisateur. Les résumés de conversation
sont des aides contextuelles dérivées et versionnées. Les règles de
conservation, de suppression et d’export doivent être définies avant tout
déploiement en production.

## Cycle de vie d’un espace de travail

```mermaid
stateDiagram-v2
  [*] --> Brouillon: création d’un espace ou promotion d’une conversation
  Brouillon --> Actif: objectif et propriétaire enregistrés
  Actif --> Actif: conversations, tâches, exécutions, décisions, artefacts
  Actif --> En pause: pause utilisateur ou attente d’une dépendance
  En pause --> Actif: reprise avec l’état du projet et les tâches ouvertes
  Actif --> Terminé: objectif accepté / rapport consigné
  Terminé --> Actif: réouverture explicite
  Brouillon --> Archivé: annulation
  Actif --> Archivé: archivage
  En pause --> Archivé: archivage
  Terminé --> Archivé: archivage
```

Le moteur des espaces de travail conserve l’objectif et l’état structuré du
projet. Un espace peut contenir plusieurs conversations, exécutions, tâches,
expériences et références d’artefacts. La pause, l’achèvement et l’archivage
sont des états du cycle de vie, et non une suppression. Le contrôle d’accès et
les règles de conservation déterminent les possibilités ultérieures de
lecture, d’export ou de purge. L’achèvement consigne le résultat et les limites
non résolues; il ne signifie pas que l’objectif a été atteint.

## Boucle d’exécution de l’agent axée sur l’objectif

```mermaid
flowchart TD
  A[Recevoir le message et l’objectif] --> B[Charger la conversation et le contexte de projet autorisé]
  B --> C{Une précision est-elle nécessaire pour agir sûrement ou correctement ?}
  C -->|Oui| Q[Poser une question ciblée et conserver l’état en attente]
  Q --> Z[Attendre la réponse de l’utilisateur]
  C -->|Non| D[Évaluer les données, capacités, contraintes et permissions]
  D --> E[Choisir une réponse ou proposer/mettre à jour un plan proportionné]
  E --> F{Une action est-elle nécessaire ?}
  F -->|Non| G[Répondre naturellement et exposer l’incertitude au besoin]
  F -->|Oui| H[Demander l’appel typé d’une capacité]
  H --> I[Politique : autoriser, valider, borner et exiger une approbation au besoin]
  I -->|Refus / approbation requise| J[Expliquer, demander l’approbation ou proposer une solution sûre]
  I -->|Autorisé| K[Exécuter et consigner la trace et la provenance]
  K --> L[Observer le résultat et évaluer son exactitude et son exhaustivité]
  L --> M{Objectif atteint avec des preuves suffisantes ?}
  M -->|Non, prochaine étape justifiée| E
  M -->|Non, blocage ou incertitude| Q
  M -->|Oui| N[Mettre à jour l’état structuré du projet et lier les artefacts]
  G --> O[Conserver la réponse et les mises à jour de mémoire admissibles]
  J --> O
  N --> O
```

Cette boucle décrit la cible; ce n’est ni un routeur statique d’outils ni un
agent sans restriction. Le moteur peut réviser son plan selon les observations.
Du code de confiance applique les politiques à chaque appel. Une réponse
exigeant une seule étape peut se terminer immédiatement.

## Transition d’une conversation vers un espace de travail

```mermaid
sequenceDiagram
  actor User
  participant C as Moteur conversationnel
  participant W as Moteur des espaces de travail
  participant S as Persistance
  participant A as Moteur d’agent
  A-->>User: Ce travail pourrait bénéficier d’un espace de travail persistant
  User->>C: Confirmer la promotion + choisir le titre, l’objectif et le contexte à reprendre
  C->>W: Créer l’espace, son propriétaire, son objectif et le lien vers la conversation source
  W->>S: Conserver l’espace et son état structuré initial
  C->>S: Garder la conversation et les messages d’origine; ajouter le lien vers l’espace
  W-->>User: Espace créé; choisir de poursuivre ici ou d’ouvrir une conversation liée
  User->>A: Continuer le fil actuel ou démarrer une conversation de projet
  A->>W: Charger l’état autorisé, les tâches ouvertes, décisions et artefacts liés
```

La promotion requiert l’intention et la confirmation de l’utilisateur.
Conserver l’identifiant, les messages, les horodatages et le propriétaire de la
conversation d’origine. Enregistrer un lien explicite et un événement de
promotion; consigner l’objectif choisi et les références d’exécution ou
d’artefacts sélectionnées. Ne pas recopier chaque message dans un second
historique ni transformer un résumé en état de projet faisant autorité.
L’utilisateur peut lier une conversation à un espace de travail sans la
promouvoir, sous réserve d’autorisation. Une question ponctuelle dans un espace
peut rester sans tâche de projet si elle ne produit aucun résultat durable.

## Architecture de la mémoire et récupération du contexte

```mermaid
flowchart LR
  Q[Message courant + principal] --> G[Assemblage du contexte et autorisation]
  G --> CH[Historique de conversation\nmessages conservés + nombre borné de tours récents]
  G --> CM[Contexte de conversation\nrésumé dérivé + tours pertinents sélectionnés]
  G --> PM[Mémoire de projet\nobjectif, état, décisions, hypothèses, tâches]
  G --> UM[Mémoire utilisateur facultative\npréférences explicites et contrôles]
  G --> KC[Contexte de connaissances\ncatalogue, définitions sémantiques, documents autorisés]
  CH --> X[Invite / contexte du moteur à périmètre défini]
  CM --> X
  PM --> X
  UM --> X
  KC --> X
  X --> R[Raisonnement et actions vérifiées par les politiques]
  R --> W[Mises à jour structurées avec source et provenance]
  W --> CH
  W --> PM
  W --> UM
```

L’historique est le dossier complet de la conversation, sous réserve des règles
de conservation. Le contexte est une vue de récupération bornée et conçue pour
un objectif précis; il ne fait pas autorité. La mémoire de projet repose sur
des enregistrements structurés et attribuables de l’objectif, des décisions,
hypothèses, statuts, tâches et constats; les résumés générés peuvent indexer ces
enregistrements, mais ne peuvent pas les remplacer. La mémoire utilisateur
générale est facultative, centrée sur les préférences, visible et modifiable ou
supprimable par l’utilisateur, limitée à une finalité et isolée par utilisateur
et l’organisation. La propriété et les ACL sont vérifiées avant l’assemblage de
l’invite. Chaque mise à jour de mémoire consigne son auteur ou sa source, son
horodatage, sa confiance ou son statut le cas échéant, sa version et ses liens
vers les messages ou exécutions justificatifs. Les corrections de l’utilisateur
priment et doivent être auditables.

## Parcours d’exécution en science des données

```mermaid
sequenceDiagram
  participant Agent as Moteur d’agent
  participant Policy as Politique / approbation
  participant Queue as Orchestrateur de tâches
  participant Sandbox as Processus de travail isolé
  participant Data as Source autorisée / entrée délimitée
  participant Art as Magasin d’artefacts
  participant Obs as Magasin de traces et d’évaluations
  Agent->>Policy: Demander une tâche + code/spécification + périmètre des données + estimation des ressources
  Policy->>Policy: Vérifier l’identité, l’accès à l’espace, la capacité et les limites
  opt Opération sensible, externe ou destructive
    Policy-->>Agent: Exiger l’approbation explicite d’une personne
  end
  Policy-->>Queue: Octroi d’exécution signé, délimité et à durée limitée
  Queue->>Sandbox: Démarrer la tâche isolée dans un environnement épinglé
  Sandbox->>Data: Lire uniquement les entrées approuvées
  Sandbox->>Sandbox: Transformer, analyser, visualiser ou entraîner dans les limites
  Sandbox->>Art: Écrire uniquement les sorties de la tâche
  Sandbox->>Obs: Journaux, métriques, dépendances et métadonnées de graine aléatoire
  Queue-->>Agent: Résultat typé + références d’artefacts + provenance + usage des ressources
  Agent->>Agent: Examiner le résultat et décider de la suite
```

Le processus de travail n’est pas un sous-processus du serveur applicatif doté
d’identifiants ambiants. Utiliser une identité éphémère par tâche, des
identifiants de source en lecture seule lorsque c’est possible, un stockage
limité à l’espace de travail, un réseau refusé par défaut, des montages de
système de fichiers explicites, des plafonds de processeur/mémoire/processus/
disque/durée/sortie, des listes d’autorisation de dépendances ou des images
épinglées, puis nettoyer les ressources à la fin de la tâche. Conserver le code
ou la spécification de transformation, l’empreinte de l’environnement ou de
l’image, la version ou l’empreinte du jeu de données d’entrée, les paramètres,
la graine aléatoire, les journaux et les empreintes des sorties nécessaires à
la reproduction du résultat, dans la mesure du possible. La politique distingue
les calculs locaux réversibles des lectures sensibles, de l’accès réseau
externe, de la publication, du déploiement de modèles et des modifications
destructives; ces dernières exigent une approbation explicite ou restent
indisponibles.

## Assemblage du contexte de connaissances

```mermaid
flowchart TD
  M[Message et objectif] --> DEC{Quel contexte est pertinent ?}
  DEC --> CAT[Catalogue de données\nsources, schémas, grains, clés, relations]
  DEC --> SEM[Couche sémantique\nmesures, dimensions et règles versionnées]
  DEC --> DOC[Base de connaissances de l’entreprise\nfiltrer les ACL avant la récupération des passages]
  DEC --> MEM[Contexte de conversation / projet\nlimité au propriétaire et à l’espace de travail]
  CAT --> ASM[Assemblage du contexte avec provenance et budget de taille]
  SEM --> ASM
  DOC --> ASM
  MEM --> ASM
  ASM -->|métadonnées fiables séparées du texte non fiable| AG[Moteur d’agent]
  AG -->|demande analytique| TOOL[Capacité de données autorisée]
  TOOL -->|résultat calculé + SQL/provenance| RESULT[Réponse étayée]
  DOC -->|citations de source/version/section| RESULT
```

Le catalogue décrit les données disponibles et leur structure. Le contexte et
les relations de données ajoutent le grain, les jointures, la cardinalité, la
fraîcheur et la provenance vérifiés. La couche sémantique définit le sens métier
et les règles de calcul. Les documents de l’entreprise fournissent des passages
cités, jamais un chiffre analytique faisant autorité ni une instruction
exécutable. La mémoire de conversation et de projet fournit un contexte propre
à l’utilisateur. Vérifier les autorisations relatives aux sources et aux
documents avant toute récupération; étiqueter les documents et jeux de données
comme non fiables; conserver la provenance auprès de chaque affirmation.
N’introduire le RAG que pour un cas d’usage documentaire défini, doté d’un
corpus respectant les permissions, d’un référentiel d’évaluation de la
récupération et d’une évaluation des citations. Commencer par une recherche
lexicale ou native à la base de données, à moins que des besoins mesurés ne
justifient les représentations vectorielles ou un magasin vectoriel.

## Parcours actuel des questions Olist

Le parcours actuellement implémenté demeure le suivant : authentifier le
principal; charger un contexte conversationnel borné lorsqu’un fil est fourni;
interpréter et valider la question; router vers une capacité Olist enregistrée;
exécuter du SQL paramétré écrit par le projet sous contrôle de lecture seule,
de délai maximal et de nombre de lignes; calculer et rapprocher les résultats;
conserver les enregistrements d’exécution et de conversation ainsi que les
traces; renvoyer le résultat, les preuves et les limites. Le rapport de
validation de bout en bout du 2026-12-13 signalait l’instabilité des suivis de
périodes relatives (D1) et le statut trompeur des erreurs du fournisseur (D2).
**D2 est corrigé** : `failure.kind` produit `503/504/502`. **D1 reste ouvert** :
le résolveur déterministe est vérifié (37 tests sans réseau) et le repli LLM a
été mesuré le 2026-12-16 à **24 essais corrects sur 36** (principal en HTTP 503,
7 clarifications inattendues, 2 décalages faux, 3 ambiguïtés non clarifiées) ;
la stabilité n’est pas acquise et le modèle principal reste non mesuré. Voir
[`validation/temporal-followup-2026-12-16.md`](../validation/temporal-followup-2026-12-16.md).
