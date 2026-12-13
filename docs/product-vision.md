# Vision produit — Espace conversationnel de science des données

**Statut : vision cible approuvée par le mandat produit du 2026-12-13.** Ce
document décrit la cible, et non l’état de l’implémentation. Les preuves de
livraison actuelles figurent dans le
[registre d’implémentation](architecture/implementation-status.md).

## Définition du produit

Onda est un environnement conversationnel persistant pour réfléchir aux données
et travailler avec elles. Sabi en est le collaborateur d’intelligence
artificielle. Les utilisateurs décrivent leurs objectifs en langage naturel;
l’agent demande des précisions, propose une approche, utilise des capacités
autorisées, examine les preuves, s’adapte et explique les résultats. Le produit
prend en charge aussi bien les questions ponctuelles et les conversations
courantes que les travaux analytiques qui s’étendent sur plusieurs sessions.

Onda réunit une interface conversationnelle, des conversations durables, des
espaces de travail de projet, un système modulaire de capacités, un
environnement contrôlé d’exécution des travaux de science des données, un accès
autorisé aux données et aux connaissances de l’entreprise, ainsi que des
résultats reproductibles. C’est un environnement collaboratif de travail avec
les données, et non une simple interface de traduction du langage naturel en
SQL.

## Deux modes de travail

### Conversation générale

Une conversation peut commencer sans espace de travail. Elle permet de poser
rapidement des questions sur les données, de demander des explications
statistiques ou sur SQL/Python, d’explorer un jeu de données, de demander une
visualisation, de discuter d’idées analytiques ou d’échanger sur des sujets
courants. L’historique est conservé, isolé par utilisateur, consultable et
reprenable. L’agent ne crée pas de projet simplement parce qu’un utilisateur
pose une question ponctuelle.

### Espace de travail de projet

Un espace de travail est un lieu durable consacré à un objectif substantiel,
par exemple étudier une baisse de revenus, prévoir des retards de livraison ou
segmenter la clientèle. Il conserve l’objectif et l’état structuré d’un projet
entre les conversations et les sessions : références aux données, constats
d’exploration et de qualité, transformations, analyses, expériences, modèles,
rapports, décisions, hypothèses, tâches, enregistrements d’exécution et
prochaines étapes, selon les besoins. Un projet peut s’étendre sur plusieurs
conversations; chacune conserve son propre contexte et peut être liée à un
espace de travail.

### Promotion et questions ponctuelles dans un projet

Lorsqu’une conversation générale devient substantielle, l’agent peut proposer
de la transformer en projet; l’utilisateur confirme l’espace de destination et
les éléments de l’historique ou des résultats à reprendre. La promotion crée
l’espace de travail et son objectif, lie la conversation d’origine et conserve
son identité et ses messages. Elle ne copie pas silencieusement l’historique
sans rapport avec le projet. L’utilisateur peut créer une nouvelle conversation
dans l’espace de travail ou poursuivre la conversation existante dans ce
contexte. Une conversation n’est jamais réécrite rétroactivement comme si elle
avait toujours appartenu au projet.

Dans un espace de travail, l’utilisateur peut poser une question ponctuelle
dans une conversation liée. Le contexte du projet est disponible, mais aucune
tâche, expérience ou aucun artefact n’est créé si l’échange ne produit pas de
travail durable pour le projet. L’utilisateur peut aussi choisir de lier une
conversation générale existante à un espace de travail.

## Comportement de l’agent

L’agent collabore naturellement, demande les informations manquantes lorsqu’elles
influent sur l’exactitude, explicite ses hypothèses, remet en question les
affirmations causales non étayées et expose clairement ses incertitudes. Il
choisit entre une réponse conversationnelle et une action. Pour répondre à un
objectif, il en précise progressivement le résultat attendu, vérifie les
données et les permissions, propose ou met à jour un plan, exécute les étapes
autorisées, observe et évalue les résultats, s’adapte et communique ses
constats. La démarche reste proportionnée : une question simple ne nécessite
pas de plan de projet, tandis qu’un projet complexe ne se réduit pas à un seul
appel d’outil.

Le moteur de raisonnement est flexible, mais son autorité d’exécution ne l’est
pas. Une couche de politiques détermine indépendamment quels outils peuvent
être exécutés, pour le compte de qui, avec quelles données et quelles limites
de ressources, et si une approbation est requise. Le modèle ne peut pas
s’accorder de permissions, contourner la validation ni exécuter sans
restriction du SQL, du Python ou des opérations sur le système de fichiers ou
le réseau. La personnalité de l’agent favorise la collaboration sans jamais
primer sur l’exactitude, les preuves, la confidentialité ou la sécurité.

## Cycle de vie de la science des données

La cible couvre progressivement la découverte des données; l’évaluation de
leur qualité et leur traitement; l’analyse exploratoire et statistique; la
visualisation flexible et adaptée au problème; l’apprentissage automatique
justifié, avec référence de base, expériences et évaluation; puis la production
de rapports présentant les constats, les preuves, la provenance et les
artefacts reproductibles. L’apprentissage automatique n’est recommandé que si
l’objectif et les données disponibles le justifient. Chaque résultat doit
indiquer ses entrées, définitions, transformations, exécution et limites.

La visualisation est une capacité déclarative extensible : la spécification
choisie par l’agent est validée selon un schéma de graphique et un contrat de
données, rendue par du code applicatif de confiance, puis conservée avec les
données sources et leur provenance. Les familles de graphiques sont
enregistrées avec leur schéma et leur moteur de rendu plutôt qu’inscrites en dur
dans la logique d’orchestration.

## Principes produit

1. La conversation est l’interface principale; les utilisateurs expriment des
   objectifs, et non des noms d’outils.
2. L’agent raisonne et s’adapte; les outils élargissent ses possibilités sans
   définir les limites de son comportement.
3. Les conversations générales et les espaces de travail durables sont tous
   deux des expériences de premier rang.
4. L’état structuré du projet survit aux sessions et fait autorité par rapport
   aux résumés.
5. Les affirmations analytiques sont étayées par des preuves, traçables et
   reproductibles.
6. L’exécution sur les données est isolée, bornée et soumise à des permissions.
7. L’apprentissage automatique est justifié par le problème et commence par
   une référence de base.
8. La confidentialité, l’autorisation et le contrôle de l’utilisateur sont des
   exigences architecturales.
9. L’application modulaire existante évolue progressivement; toute complexité
   distribuée doit être justifiée par des preuves.
10. Les capacités sont évaluées en tant qu’outils individuels et dans le cadre
    d’objectifs complets.

## Limites du périmètre

Cette vision ne prétend pas que les espaces de travail, l’exécution Python, la
visualisation étendue, les processus d’apprentissage automatique, le RAG ou
l’identité de production existent déjà. Elle n’exige ni réécriture en
microservices, ni autonomie sans restriction de l'agent, ni orchestration
faisant intervenir plusieurs agents, ni base de données vectorielle. Les analyses Olist, les
définitions sémantiques, le SQL borné et les contrôles de sécurité existants
demeurent des fondations utiles.

## Principaux parcours utilisateur

1. **Question ponctuelle :** ouvrir une conversation, poser une question,
   recevoir une réponse ou une analyse bornée et étayée par des preuves, puis
   retrouver l’historique ultérieurement.
2. **Explorer et décider :** examiner les données disponibles, discuter des
   analyses possibles, préciser la décision à prendre et choisir un objectif.
3. **Démarrer un projet :** créer un espace de travail, définir l’objectif et
   les contraintes, évaluer les données, élaborer et réviser un plan, exécuter
   des analyses, consigner les décisions et reprendre le travail dans une
   autre session.
4. **Promouvoir une conversation :** repérer l’émergence d’un travail durable,
   confirmer sa promotion, créer un espace de travail et y lier l’historique et
   les résultats sélectionnés.
5. **Poser une question ponctuelle dans un projet :** poser une question ciblée
   avec le contexte du projet, sans créer de dossiers de projet superflus.
6. **Examiner un résultat :** ouvrir une visualisation, une expérience, un
   modèle ou un rapport, examiner la provenance des entrées et les preuves
   d’exécution, puis poursuivre le travail.
