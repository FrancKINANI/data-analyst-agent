# Responsabilités et statut des composants

Ce document décrit les composants logiques cibles sans laisser entendre qu’ils
sont tous déployés. Les statuts `implemented`, `partial` et `planned` reposent
sur les preuves du dépôt consignées dans le
[registre d’implémentation](implementation-status.md). Les diagrammes détaillés
des parcours figurent dans les [flux de données](data-flows.md).

| Composant | Responsabilité | Ne doit pas | Statut actuel |
|---|---|---|---|
| Interface Next.js / React / TypeScript | Historique des conversations, messages, navigation des projets, état des exécutions, tableaux, graphiques, preuves et présentation des artefacts | Calculer les indicateurs métier, déduire les autorisations ou masquer silencieusement les erreurs | Partielle; cycle de vie des espaces de travail absent |
| Frontière applicative FastAPI | Contrat HTTP authentifié, validation des requêtes, autorisation, coordination du moteur et erreurs sûres | Exposer les secrets du serveur ou considérer les identifiants fournis par le client comme des autorisations | Prototype local implémenté |
| Moteur conversationnel | Création, reprise et historique des conversations; persistance des messages, récupération du contexte, résumés, liens de projet et promotion | Traiter un résumé comme l’état de référence du projet ou créer un projet pour chaque message | Messages, liste, reprise via `?thread=` et cycle de vie (renommer, archiver/restaurer, supprimer) livrés localement ; export non livré, tours non terminés éphémères, liens de projet et promotion prévus (voir le registre, §Persistance des conversations) |
| Moteur des espaces de travail | Objectif, état structuré du projet, membres, tâches, décisions, hypothèses, progression et liens vers les artefacts | Reconstruire l’état uniquement à partir de la transcription | Prévu |
| Moteur d’agent | Comprendre l’objectif et le contexte, choisir entre répondre et agir, composer des étapes autorisées, examiner les résultats, réviser ou demander des précisions | Traiter le plan du modèle comme une autorisation ou router chaque demande dans un parcours analytique fixe | Moteur d’exécution et catalogue explicites aujourd’hui; boucle adaptative axée sur l’objectif prévue |
| Application des politiques | Permissions du principal, de l’espace de travail, de la source et de l’outil; validation, budgets, approbations et limites de durée/ressources | Déléguer l’autorisation au modèle ou à l’interface | Contrôles SQL et API locale partiels; politique générale prévue |
| Registre des capacités | Publier au moteur des descriptions et contrats typés ainsi que les permissions admissibles | Considérer l’enregistrement d’une capacité comme une preuve d’exécution sûre | Registre fermé implémenté; extension du contrat prévue |
| Capacité SQL | Découverte du schéma et lectures analytiques approuvées, accompagnées de preuves | Exécuter du SQL généré sans restriction | Outils bornés et inspection des métadonnées implémentés |
| Traitement et statistiques des données | Contrôles de qualité, transformations, jointures, agrégations, caractéristiques et analyses statistiques | Masquer les transformations ou rompre le grain et la provenance | Outils propres à Olist partiels; module générique prévu |
| Visualisation | Valider des spécifications de graphiques versionnées, les rendre par du code de confiance et conserver spécification, résultat et provenance | Exécuter du code de rendu généré ou limiter définitivement l’architecture à quelques types de graphiques | Visualisations déclaratives limitées, partiellement implémentées |
| Apprentissage automatique | Formuler le problème, établir une référence de base, entraîner, valider, comparer, interpréter et conserver la provenance du modèle | Recommander l’apprentissage automatique sans justification liée à l’objectif et aux données | Prévu |
| Environnement Python contrôlé | Exécution isolée de travaux de science des données dans le périmètre d’une tâche | Exécuter du code arbitraire avec les identifiants, fichiers ou accès réseau de l’hôte API | Prévu |
| Système de connaissances | Catalogue de données, relations, définitions sémantiques et récupération documentaire respectant les permissions | Traiter des documents comme des instructions ou leur contenu comme une vérité analytique | Catalogue et couche sémantique partiellement ou entièrement implémentés; récupération documentaire prévue |
| Système de mémoire | Historique, contexte courant, état du projet et préférences utilisateur facultatives, distincts et assortis de provenance et de contrôles | Fusionner les périmètres ou faire d’un résumé de LLM l’unique source de vérité | Couche conversationnelle implémentée localement; couches projet/utilisateur prévues |
| Persistance et artefacts | Enregistrements structurés durables, provenance des exécutions, métadonnées immuables des artefacts et stockage d’objets délimité | Considérer SQLite local comme une stratégie de durabilité et de sauvegarde de production | Magasins SQLite locaux implémentés; espaces de travail et magasins d’artefacts prévus |
| Observabilité et évaluation | Relier objectif, plan, appels d’outils, usage du LLM, résultats, latence, coût, ressources et erreurs | Consigner des secrets ou s’appuyer uniquement sur des tests d’outils isolés | Exécutions, traces et évaluation déterministe implémentées; mesures au niveau des objectifs partielles |

## Contrat commun des capacités

Toute capacité exécutable par le moteur doit exposer un nom et une version
stables, une description, des schémas d’entrée et de sortie, les permissions et
le périmètre, la sensibilité, les limites de ressources, le délai maximal, les
exigences d’approbation, la classe de nouvelle tentative/idempotence, les
erreurs typées, les champs de trace et la provenance. L’exécution est autorisée
par le serveur et attribuable à un principal authentifié et, facultativement,
à un espace de travail. Une référence à un artefact ou à un résultat comprend
le type de stockage, le propriétaire et le périmètre, une somme de contrôle ou
une version, la provenance et la classe de conservation. Les descriptions
destinées au modèle en expliquent la sémantique; seul le code de politique de
confiance autorise leur exécution.
