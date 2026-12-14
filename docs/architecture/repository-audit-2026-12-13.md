# Audit du dépôt — 2026-12-13

## Périmètre et méthode

Examen du README du dépôt, de la constitution, du contexte et de l’architecture
système, des responsabilités des composants, des flux de données, de la
feuille de route et du registre de statut, des documents sur les connaissances,
de la sécurité et de l’évaluation, de la spécification fonctionnelle, du plan
d’implémentation, de la liste de tâches, du modèle conceptuel de données, des
ADR-001 à ADR-017 et du rapport de validation de bout en bout du 2026-12-13.
Comparaison de ces affirmations avec l’arborescence source et les modifications
présentes dans l’arbre de travail. Il s’agit d’un audit documentaire; il ne
signifie pas que la suite complète de tests a été relancée.

**Traçabilité.** Commit audité : `2a4fa7e` (`main`), le 2026-12-13. Les
modifications non validées décrites ci-dessous ont depuis été commitées
(`594cd54`, `6d79ace`, `2a4fa7e`); l’audit n’a pas été rejoué après ces commits.
La révision documentaire du 2026-12-14 a exécuté, sur ce même commit,
`PYTHONPATH=src pytest -m "not db"` : 334 réussis, 36 désélectionnés, 2 `xfail`
(`guard.py`, limites connues). Aucun test `db`, `llm` ou d’interface n’a été
relancé ce jour-là; aucun test de charge ni de concurrence. Cet audit est
reproductible en relisant les mêmes fichiers au même commit; il ne se rejoue pas
comme une campagne E2E.

L’arbre de travail contient déjà des modifications utilisateur au code
applicatif, aux tests, au README et à la documentation de l’interface. Il
contient notamment un parcours `converse` en langage naturel et des
modifications de routage de l’API. Ces changements sont considérés comme l’état
actuel de l’arbre de travail et non comme des changements apportés par cette
mission d’architecture.

## Constats

| Catégorie | Constats |
|---|---|
| Présent et fonctionnel selon les preuves du dépôt et le rapport de validation | API FastAPI, interface Next.js/React/TypeScript, ingestion PostgreSQL d’Olist, registre sémantique des mesures et dimensions, quatre outils analytiques bornés, découverte du schéma, moteur d’orchestration explicite, magasins SQLite des exécutions et conversations, traces JSONL, isolation locale des principaux et tenants, exécution SQL en lecture seule et évaluation déterministe avec oracle. La validation de bout en bout a vérifié les comparaisons de périodes, la décomposition du revenu, les décomptes de commandes sur une période explicite, l’inspection bornée du schéma et plusieurs refus de sécurité. |
| Présent, mais à modifier ou à étendre | Sélection fermée des capacités et interprétation des questions; résumés de conversation et réécriture des suivis; spécification et rendu des visualisations du tableau de bord; métadonnées du catalogue et assemblage du contexte; persistance de l’API et historique de l’interface. Ces éléments servent le prototype Olist borné, mais ne fournissent pas encore la planification générale axée sur l’objectif, l’état d’un espace de travail, le cycle de vie des artefacts, des parcours analytiques arbitraires ni la reprise d’un projet entre sessions. |
| Prévu, non implémenté | Espaces de travail/projets; objectifs, tâches, décisions et hypothèses de projet; adhésions aux espaces de travail; liens durables entre exécutions et artefacts; mémoire générale de l’utilisateur et contrôles associés; exécution contrôlée de Python et de travaux de science des données; registre flexible de graphiques; cycle de vie de l’apprentissage automatique; ingestion de documents, récupération respectant les ACL et RAG; prise en charge étendue de plusieurs sources; OIDC de production et déploiement opérationnel. |
| Hypothèses historiques ou remplacées | `plan.md` est un plan initial qui conserve des contraintes datées ne décrivant plus l’implémentation. Certaines formulations d’ADR-001/003/012 décrivent un assistant de requêtes borné ou interdisent l’exécution de code généré sans traiter d’un environnement analytique contrôlé distinct. La cible actuelle maintient ces restrictions pour l’exécution directe de SQL ou de code produit par le modèle, tout en définissant un environnement Python futur, isolé et soumis à des politiques. |
| Contradictions avec la nouvelle vision | Le README définit principalement le produit comme un agent analytique doté d’un catalogue de capacités fermé. `spec.md` limite les parcours utilisateur à la comparaison et à la décomposition du revenu; il ne décrit ni la conversation générale ni les espaces de travail persistants. L’architecture existante qualifie le système de « non-chatbot généraliste », ne prévoit ni espace de travail ni état de projet, et traite les outils futurs comme la limite du comportement. ADR-013 modélise l’historique sous forme de tours analytiques structurés uniquement. L’approche fixe des graphiques et du code d’ADR-012 contredit la cible de visualisation extensible et de science des données en bac à sable si elle est interprétée comme une contrainte permanente du produit. |
| Choix architecturaux non résolus | Règles de conservation et de suppression des espaces de travail et conversations; technologie de persistance de production et stratégie de migration; stockage des artefacts et quotas; modèle d’autorisation du partage des espaces de travail; contrôles d’activation, de modification et de suppression de la mémoire générale; technologie de bac à sable et frontière de déploiement; connecteurs de données et formats de fichiers pris en charge; corpus documentaire et évaluation de la récupération; compatibilité du moteur de rendu et de la sérialisation des graphiques; politique de modèles/fournisseurs et seuils d’évaluation des objectifs. |

## Constats du rapport de validation à suivre

Le rapport du 2026-12-13 a vérifié le parcours Olist borné actuel et consigné
les suivis suivants : la réécriture des suivis de périodes relatives est
instable (D1); l’épuisement des tentatives auprès du fournisseur est représenté
par le code HTTP 422 plutôt que par une erreur de service (D2); une demande de
décompte des commandes sans période ne bénéficie ni d’une période par défaut ni
d’une plage suggérée (D3); le budget quotidien du LLM a été atteint et l’usage
du fournisseur peut être estimé plutôt que mesuré (D4); les états de réponse,
d’erreur et de supervision avec données n’ont pas été vérifiés visuellement (D5).
Le rapport n’a trouvé aucune preuve justifiant une architecture multi-agent et
recommande de corriger D1 et D2 avant d’étendre l’orchestration. Ces constats
demeurent ouverts jusqu’à ce qu’une implémentation ultérieure et son rapport de
validation les clôturent.

La deuxième passe du 2026-12-14 (même rapport, §11) ajoute six constats N1 à N6
— variation sur base faible non qualifiée, mesure combinée proposée sans outil,
formule de référence contredisant le filtre appliqué, capacité absente de la
supervision, pool non rétabli après redémarrage de PostgreSQL, champ
`capability` inégalement présent — sans clore D1 à D5. Aucune correction n’y a
été appliquée.

## Orientations architecturales

- Préserver le monolithe modulaire actuel, le pack Olist, le registre
  sémantique, le parcours SQL borné, les magasins locaux et les fondations de
  l’évaluation.
- Considérer la sélection fixe des capacités comme la politique d’exécution
  actuellement contrainte et non comme la limite de l’intelligence du produit.
  Le moteur cible peut planifier et composer les capacités de manière itérative,
  tandis que l’application des politiques reste extérieure au raisonnement du
  modèle.
- Traiter les conversations générales et les espaces de travail de projet
  comme deux modes de conversation de premier rang, avec un parcours de
  promotion entre eux.
- Faire de l’état structuré du projet et de la provenance des artefacts les
  sources faisant autorité; les résumés du modèle ne servent qu’à la
  récupération du contexte.
- Maintenir les espaces de travail, l’exécution Python, les visualisations
  flexibles, l’apprentissage automatique et la récupération documentaire dans
  l’architecture cible et la feuille de route par étapes, et non dans
  l’inventaire des fonctions livrées.

## Réconciliation de la documentation

La définition du produit cible figure dans la
[vision produit](../product-vision.md). L’architecture des composants, leur
cycle de vie et les diagrammes se trouvent dans
[l’architecture système](system-architecture.md), [les flux de données](data-flows.md),
[les responsabilités des composants](component-responsibilities.md) et le
[modèle conceptuel](../../specs/001-enterprise-data-agent/data-model.md).
Les preuves de l’implémentation actuelle sont conservées dans le
[registre d’implémentation](implementation-status.md); les livraisons futures
sont décrites dans la [feuille de route](architecture-roadmap.md). Les décisions
sont consignées dans ADR-016 et ADR-017; les ADR antérieurs sont conservés comme
justification historique et indiquent explicitement les décisions qui les
remplacent.
