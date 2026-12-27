# Architecture système — cible et périmètre actuel

Il s’agit de l’architecture logique cible de l’espace conversationnel de
science des données. Elle fait évoluer le monolithe modulaire actuel sans
imposer de microservices. Les statuts des composants et leurs preuves figurent
dans le [registre d’implémentation](implementation-status.md). Le comportement
produit est défini dans la [vision produit](../product-vision.md) et les
frontières de sécurité dans les [frontières de confiance](trust-boundaries.md).

## Architecture logique cible

```mermaid
flowchart TB
  subgraph UX[Interface conversationnelle — Next.js / React / TypeScript]
    UI[Historique, conversation générale, espaces de travail, résultats, statuts, artefacts]
  end
  subgraph APP[Frontière applicative — monolithe modulaire actuel]
    API[API / identité / autorisation]
    CE[Moteur conversationnel\nmessages, contexte, résumés, transitions]
    WE[Moteur des espaces de travail\nobjectif, état, tâches, décisions, liens d'artefacts]
    AR[Moteur d'agent\nraisonner, planifier, agir, observer, évaluer, s'adapter]
    POL[Application des politiques\npermissions, approbations, budgets, limites]
    REG[Registre et contrats des capacités]
    MEM[Récupération et mise à jour de la mémoire\nconversation, projet, utilisateur facultatif]
    KNOW[Assemblage du contexte de connaissances\ncatalogue, couche sémantique, documents]
    PROV[Provenance des exécutions et observabilité]
  end
  subgraph CAP[Modules de capacités — même processus au départ]
    SQL[Outils SQL gouvernés]
    PY[Tâches Python / science des données isolées\nfrontière de processus séparée à terme]
    STAT[Statistiques et traitement des données]
    VIZ[Validation et rendu des spécifications de visualisation]
    ML[Expériences et évaluation en apprentissage automatique]
    DOC[Récupération documentaire avec ACL]
    REP[Rapports et exports]
  end
  subgraph PERSIST[Persistance durable]
    DB[(Magasin applicatif relationnel)]
    OBJ[(Magasin d'artefacts et d'objets)]
    SRC[(Systèmes sources gouvernés)]
    DSI[(Documents et index versionnés)]
  end
  LLM[Fournisseur externe de LLM]
  UI <--> API
  API --> CE
  API --> WE
  CE <--> MEM
  WE <--> MEM
  CE --> AR
  WE --> AR
  AR <--> KNOW
  AR <--> REG
  AR --> POL
  POL --> CAP
  CAP --> PROV
  AR <--> LLM
  CE <--> DB
  WE <--> DB
  MEM <--> DB
  PROV --> DB
  CAP <--> SRC
  CAP <--> OBJ
  KNOW <--> DSI
```

## Responsabilités des composants

| Composant | Responsabilité | Frontière / invariant | Statut |
|---|---|---|---|
| Interface conversationnelle | Liste des conversations, vues générales et de projet, messages, preuves, état des exécutions et artefacts | Affiche les résultats du serveur; ne calcule pas les résultats métier et ne décide pas des accès | Application Next.js partielle; interface de projet prévue |
| Moteur conversationnel | Cycle de vie des conversations, messages, propriété, fenêtre de contexte, résumés, reprise, liens et promotion vers un espace de travail | L’historique des messages est durable; le résumé est dérivé; la promotion préserve l’identité de la conversation source | Messages, liste, reprise après rechargement et cycle de vie (renommer, archiver/restaurer, supprimer) implémentés localement ; export non livré, tours non terminés éphémères, promotion et liens prévus — voir la section « Persistance des conversations » du registre |
| Moteur des espaces de travail | Objectif, état structuré, tâches, expériences, décisions/hypothèses, références aux sources, liens vers les exécutions et artefacts | L’état structuré du projet fait autorité et est versionné; l’accès utilisateur/organisation est contrôlé | Prévu |
| Moteur d’agent | Interprétation de l’objectif et du contexte, planification itérative, sélection de capacités, observation, évaluation des résultats et interaction utilisateur | Le LLM propose; le serveur valide et autorise chaque opération; aucune autorité implicite | Moteur d’exécution explicite et sélection dans un catalogue fermé actuellement; boucle flexible axée sur l’objectif prévue |
| Système d’outils et de capacités | Opérations découvrables et versionnées, contrats typés | Chaque appel est autorisé, borné, validé, tracé et attribuable | Catalogue fermé et outils bornés implémentés; composition générale prévue |
| Système de mémoire | Récupération et mise à jour de la mémoire conversationnelle, de projet et utilisateur facultative | Isolation par principal/espace de travail; les résumés ne remplacent jamais l’état structuré critique | Mémoire conversationnelle partielle; mémoire de projet et mémoire utilisateur générale prévues |
| Système de connaissances | Catalogue de données, contexte et relations des données, couche sémantique, récupération documentaire | Séparation des faits de structure, des définitions métier et des passages documentaires; vérification des ACL avant récupération | Métadonnées de catalogue et sémantiques Olist partiellement ou entièrement implémentées; système documentaire prévu |
| Environnement d’exécution de science des données | Python par tâche, chargement, transformations, statistiques, graphiques, apprentissage automatique et sorties | Processus isolé, ressources bornées, politiques explicites pour les fichiers, le réseau et les dépendances | Prévu; l’application actuelle n’exécute pas de Python arbitraire |
| Persistance et magasin d’artefacts | Entités durables, enregistrements d’exécution, artefacts immuables et versionnés | Propriété, provenance, conservation, chiffrement, sauvegarde et politiques de suppression | Magasins SQLite locaux présents; persistance des espaces de travail et artefacts prévue |
| Observabilité et évaluation | Traces, appels d’outils, usage du modèle, latence, coût, erreurs, exactitude et achèvement des objectifs | Minimiser les données sensibles; relier l’objectif utilisateur aux outils et artefacts | Exécutions, traces et évaluation déterministe présentes; évaluation au niveau des objectifs partielle |

## Moteur d’agent et politique d’exécution

Le moteur actuel exécute des étapes typées explicites et sélectionne les
capacités dans un catalogue fermé. La cible conserve les transitions d’état
inspectables et les limites de nouvelles tentatives du moteur, tout en
permettant des plans assistés par le modèle et la composition d’étapes lorsque
l’objectif l’exige. Un plan reste une proposition non fiable. Avant chaque
action, la politique vérifie le principal, l’espace de travail, la source, la
capacité, les arguments, le budget de ressources et les exigences
d’approbation. Les résultats reviennent sous forme d’observations typées avec
leur provenance. L’agent évalue si l’objectif est atteint et peut réviser le
plan ou interroger l’utilisateur. Plusieurs agents ne sont pas requis; ne
séparer les rôles entre agents que si l’évaluation démontre un avantage par
rapport à un moteur unique et à des capacités modulaires.

## Contrat des capacités

Chaque capacité déclare :

- un `name` stable, une `description` compréhensible, une version et un module
  responsable;
- les schémas JSON d’entrée et de sortie, les règles de validation et les
  étiquettes de sensibilité;
- les permissions requises, le périmètre admissible des données, de la source
  et de l’espace de travail, ainsi que l’éventuelle nécessité d’une
  confirmation par l’utilisateur;
- le délai maximal, les limites de lignes et de sortie, les limites de
  processeur/mémoire/processus/disque si elles sont pertinentes, la classe de
  nouvelle tentative et le comportement d’idempotence;
- les types d’erreurs et leur traduction sûre à destination de l’utilisateur;
- les champs de trace, les identifiants d’exécution et de parent, la provenance
  des résultats, les liens d’artefacts et les métadonnées de reproductibilité.

Le registre ne peut exposer des capacités au moteur qu’après les vérifications
des politiques et de la configuration. Les descriptions de capacités aident au
raisonnement, mais n’autorisent pas l’exécution. Les erreurs sont typées :
entrée utilisateur, refus de politique, dépendance temporairement indisponible,
limite d’exécution ou défaillance interne. Les nouvelles tentatives ne
s’appliquent qu’aux erreurs temporaires classifiées et restent dans les budgets.

## Modules de science des données

Le cycle de vie de la science des données est composé de modules versionnés
indépendamment : découverte des données; qualité et traitement; analyses
descriptives et statistiques; visualisation; apprentissage automatique;
production de rapports. Les modules échangent des références de jeux de
données, des métadonnées typées, des identifiants d’exécution et des artefacts
plutôt que des objets en mémoire sans limite à travers l’API. L’apprentissage
automatique comprend la formulation du problème, une référence de base, une
stratégie de partitionnement et de validation, la comparaison d’expériences,
l’interprétation et la provenance des artefacts de modèle. Privilégier les
approches descriptives ou statistiques lorsqu’elles suffisent.

La visualisation est déclarative et extensible. Une spécification de
visualisation contient un type de graphique enregistré, une version de schéma,
une référence de données ou un résultat intégré et borné, les encodages de
champs, des transformations issues d’un vocabulaire autorisé, les libellés et
unités, la disposition et la provenance. Le serveur valide la spécification et
le contrat de données; un moteur de rendu de confiance produit une image ou un
contenu interactif. Conserver à la fois la spécification normalisée et
l’artefact rendu, avec l’exécution source, la version du jeu de données d’entrée
et la version du moteur de rendu. L’interface présente l’artefact et peut
prendre en charge le rendu natif à partir de la spécification validée. Un type
inconnu entraîne une erreur de capacité explicite. Ne jamais exécuter du code de
rendu produit par le modèle.

## Persistance et forme du déploiement

Garder l’API, les moteurs conversationnel et des espaces de travail, la
coordination du moteur et le registre des capacités modulaires au sein de
l’application existante, jusqu’à ce que des éléments opérationnels justifient
des frontières distinctes de mise à l’échelle ou de sécurité. Avant d’exécuter
du code fourni par l’utilisateur ou dirigé par le modèle, le processus de
travail Python doit être isolé dans un processus ou un conteneur distinct. La
persistance relationnelle fait autorité pour la propriété et l’état structuré;
le stockage d’objets contient les artefacts immuables volumineux. SQLite local
reste utile en développement, mais ne constitue pas à lui seul un plan de
durabilité de production multi-utilisateur. Le magasin de production, les
migrations, sauvegardes, chiffrement et règles de conservation restent à
décider; ne pas laisser entendre qu’ils sont déployés.

## Niveaux actuels de sécurité analytique

1. **Implémenté :** outils SQL écrits par le projet et limités par une liste
   d’autorisation, avec validation des entrées, transaction en lecture seule,
   délai maximal, plafond de lignes et trace.
2. **Conditionnel/prévu :** SQL proposé par le modèle et contrôlé uniquement
   après validation par arbre syntaxique abstrait (AST), rôle de base de
   données dédié au moindre privilège, limites de coût et de ressources, suite
   de tests adverses, évaluation au niveau des objectifs et approbation
   explicite (ADR-005).
3. **Prévu :** travaux Python isolés avec entrées/sorties délimitées et
   contrôles du système d’exploitation ou du conteneur. Cela n’autorise pas
   l’exécution de code arbitraire sur l’hôte de l’API.

## Évaluation et observabilité

Tracer un objectif utilisateur à travers la conversation, les révisions du
plan, les décisions d’autorisation, les appels d’outils, la provenance des
données, les artefacts et la réponse. Mesurer la latence, les nouvelles
tentatives, l’usage des jetons et du fournisseur (en signalant les estimations),
la consommation de ressources, les erreurs, l’exactitude, l’ancrage dans les
preuves, la sécurité et le degré d’achèvement. Évaluer les outils individuels
et les objectifs de bout en bout à l’aide d’oracles déterministes lorsque c’est
possible, de cas élaborés avec un modèle, de tests adverses, de contrôles de
reproductibilité et d’une revue humaine portant sur l’utilité et les
affirmations causales. Ne pas réduire ces dimensions à un score unique non
étayé.
