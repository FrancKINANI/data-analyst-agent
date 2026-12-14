# Feuille de route de l’architecture et de l’implémentation

Cette feuille de route séquence la cible décrite dans la
[vision produit](../product-vision.md). Elle ne signifie pas que les phases
ultérieures sont implémentées. Les preuves de statut figurent dans le
[registre d’implémentation](implementation-status.md) et l’[audit du dépôt](repository-audit-2026-12-13.md).

## Phase 0 — Socle existant et fiabilité

**Objectif :** préserver le socle analytique Olist borné et corriger les
problèmes de fiabilité et de preuves observés avant d’accroître la liberté
d’action de l’agent.

**Dépendances :** API, moteur d’exécution, magasins de données et contrôles SQL
actuels; constats de la validation de bout en bout.

**Livrables :** résoudre ou reporter explicitement les points D1 à D5 du rapport
de validation : instabilité des suivis de périodes relatives (D1), code HTTP
des erreurs du fournisseur (D2), absence de période par défaut ou de choix
guidé pour les demandes de décompte de commandes sans période bornée (D3),
estimation de l’usage et comportement du budget (D4), lacunes de vérification
visuelle (D5); améliorer les erreurs typées et la corrélation des traces;
établir une référence reproductible pour la latence, les jetons, le coût
lorsque le fournisseur permet de le mesurer, l’exactitude et les refus.

**Critères d’acceptation et de sortie :** chacun des points D1 à D5 possède une
décision de résolution; les tests de suivi de périodes relatives sont
déterministes pour trois formulations; les erreurs du fournisseur renvoient un
statut adapté à la dépendance et distinct d’une entrée invalide; aucune requête
sans période requise n’exécute de SQL; une revue visuelle représentative couvre
les états de réussite, d’erreur et de supervision avec données; le rapport
d’évaluation consigne les mesures disponibles et indisponibles pour l’usage et
le coût. Les valeurs de l’oracle, les garanties de lecture seule et les refus
existants ne régressent pas.

## Phase 1 — Fondations conversationnelles

**Objectif :** faire de la conversation naturelle et de l’historique général
reprenable un parcours cohérent et de premier rang, sans créer de projet pour
les demandes ponctuelles.

**Dépendances :** référence établie en phase 0; magasin de conversations et API
actuels; règles d’identité et de propriété d’ADR-015.

**Livrables :** cycle de vie des conversations (création, liste, lecture,
renommage, archivage et suppression); persistance des messages utilisateur et
assistant avec leur statut; reprise de session; récupération de contexte bornée;
distinction explicite entre historique conservé, résumé dérivé et contexte
récupéré; prise en charge des conversations générales, des réponses sans outil
et des analyses ponctuelles avec outils; historique et états d’exécution/erreur
dans l’interface.

**Critères d’acceptation et de sortie :** après le redémarrage des processus API
et interface, l’utilisateur peut retrouver et reprendre une conversation dont
les messages sont intacts; tout accès depuis un autre principal est refusé; les
tests de contexte vérifient l’usage correct des suivis et excluent l’historique
sans rapport; les demandes non analytiques ne déclenchent pas d’outils de
données; les questions ambiguës entraînent une demande de précision plutôt
qu’une exécution non sûre; les états de réponse et d’échec de l’interface sont
examinés visuellement.

## Phase 2 — Espaces de travail persistants

**Objectif :** conserver les objectifs substantiels et l’état des projets entre
les conversations et les sessions.

**Dépendances :** cycle de vie durable des conversations, modèle d’identité,
migrations de persistance et décisions sur la conservation des données.

**Livrables :** modèle d’espace de travail et de propriétaire, contrôle
d’autorisation des membres, objectif de projet et état versionné, tâches,
décisions, hypothèses, références aux jeux de données, liens vers les
exécutions et les artefacts, interface de reprise du projet, et parcours de
promotion ou de liaison d’une conversation à un espace de travail.

**Critères d’acceptation et de sortie :** l’état de l’espace de travail survit
aux sessions distinctes et aux redémarrages des services; un espace de travail
peut contenir plusieurs conversations liées; la promotion préserve les
identifiants et les messages de la conversation d’origine et consigne le
contexte sélectionné; les questions ponctuelles ne créent pas de tâche par
défaut; toute lecture ou écriture de projet et tout accès à un artefact
appliquent les autorisations de l’espace de travail; les décisions structurées
et les tâches ouvertes sont reprises sans dépendre d’un résumé produit par un
LLM.

## Phase 3 — Analyses de données étendues

**Objectif :** ajouter le traitement contrôlé des données et la visualisation
flexible au-delà des parcours Olist actuels.

**Dépendances :** provenance des artefacts de l’espace de travail, politique
d’exécution, conception d’un processus de travail isolé, jeux de données
représentatifs et corpus d’évaluation.

**Livrables :** modules de découverte et de qualité des données; exécution
Python par un processus de travail distinct et isolé; transformations et
analyses statistiques; schémas de spécification et moteurs de rendu de
visualisation enregistrés; conservation des jeux de données, rapports et
visualisations avec leur provenance.

**Critères d’acceptation et de sortie :** des tests adverses confirment
l’isolation du système de fichiers, du réseau, des secrets et des espaces de
travail; les tâches appliquent des limites de processeur, mémoire, processus,
disque, sortie et durée; des entrées et environnements épinglés équivalents
reproduisent les résultats documentés dans des tolérances définies; les
spécifications de visualisation sont validées selon leur schéma et les types
inconnus échouent de manière sûre; les artefacts générés conservent le lien avec
l’exécution source et les entrées.

## Phase 4 — Capacités d’apprentissage automatique

**Objectif :** prendre en charge des expériences d’apprentissage automatique
mesurées et reproductibles lorsque l’objectif utilisateur les justifie.

**Dépendances :** environnement d’exécution de la phase 3, jeux de données
versionnés, politique de partitionnement et de validation, stockage des
artefacts et évaluation au niveau des objectifs.

**Livrables :** formulation du problème et référence de base; parcours de
classification, régression, regroupement ou détection d’anomalies selon les
besoins; ingénierie des caractéristiques; comparaison d’expériences; rapports
d’évaluation et d’interprétation; conservation des artefacts de modèle.

**Critères d’acceptation et de sortie :** chaque tâche de modélisation consigne
sa justification, sa référence de base, la provenance des données et des
partitions, ses métriques et ses limites; les risques de fuite de données et
les partitions sont vérifiés; les artefacts peuvent être rechargés dans un
environnement compatible et épinglé; les comparaisons d’expériences utilisent
une métrique et un protocole de validation définis; l’apprentissage automatique
n’est pas recommandé lorsqu’une analyse plus simple suffit.

## Phase 5 — Connaissances avancées et capacités de l’agent

**Objectif :** améliorer la récupération autorisée des connaissances de
l’entreprise et la planification en fonction de besoins utilisateurs mesurés.

**Dépendances :** cas d’usage documentaire défini, corpus représentatif muni
d’étiquettes de contrôle d’accès, intégration de l’identité, jeu d’évaluation
de la récupération et continuité des phases 0 à 2.

**Livrables :** ingestion, versionnage et provenance; vérification des
permissions avant récupération; récupération et citations; recherche lexicale
de référence, puis RAG seulement si les résultats le justifient; composition de
plans bornés et évaluation du moteur au niveau des objectifs; examen d’agents
spécialisés uniquement si les performances mesurées le justifient.

**Critères d’acceptation et de sortie :** aucun passage non autorisé n’est
ajouté aux invites; la source, la version et la section citées sont exactes;
la précision, le rappel et la fidélité de la récupération atteignent les seuils
fixés avant le déploiement; les tentatives d’injection d’invite et
d’exfiltration de données sont refusées; l’achèvement, l’exactitude, la
sécurité, la latence et le coût des plans dépassent la référence des phases
0/1 sans régression; plusieurs agents ne sont adoptés qu’après qu’une
comparaison contrôlée a démontré un avantage substantiel.

## Règles de progression

- Les phases sont des propositions; elles peuvent se chevaucher uniquement si
  les dépendances et la possibilité de retour arrière sont claires. Ce ne sont
  pas des engagements de calendrier.
- Aucune phase n’exige d’activer prématurément la génération de SQL, le RAG,
  l’exécution Python, l’apprentissage automatique ou plusieurs agents.
- Chaque incrément met à jour le registre de statut avec les preuves et les
  lacunes connues.
- La sortie d’une phase dépend de critères d’acceptation mesurables, et non du
  nombre de modules ou de points d’accès.
- Conserver la pile applicative actuelle, sauf si un ADR documente une raison
  concrète et mesurée de la changer.

## Prochain incrément recommandé

Commencer par les travaux de fiabilité de la phase 0 issus du rapport de
validation de bout en bout. **N4 et N5 sont corrigés et vérifiés le 2026-12-14**
(capacité exposée dans la supervision ; panne de base en `503` avec message sûr,
sans fuite du pilote). **D2 était déjà couvert** par la traduction
`failure.kind` → `503/504/502`, et **D1 n'a pas été reproduit** : l'étape
déterministe `resolve_temporal_followup` répond correctement en 0,2 s.

**Feature 003 (2026-12-14)** : N1, N2, N3, N6, D3 et D4 sont traités et
couverts par des tests déterministes ; `kind=conversation` est formalisé par
ADR-018. Les scénarios N1–N3 ont ensuite été **rejoués sur le vrai
fournisseur** (T042) et les champs de preuve sont **réconciliés avec l'oracle
SQL** dans le harnais déterministe (T043) : voir
[`validation/e2e-2026-12-14.md`](../validation/e2e-2026-12-14.md). Cela ne clôt
**aucune phase** : une exécution unique ne mesure pas la stabilité et ne
remplace pas une campagne conversationnelle étiquetée.

D5 est capturé deux fois le 2026-12-14 : avec un fournisseur factice
(`screenshots/feature-003/`, panne, retry, supervision) et avec le **vrai
modèle** (`screenshots/provider-real/`, dialogue, réponse, suivi réécrit,
graphique, supervision), reproductible par `npm run validate:browser:real`.

La stabilité des suivis relatifs (D1) est mesurée séparément : 9 suivis sur 9
corrects sur trois formulations répétées, avec un contrôle déterministe 3/3.
C'est une absence de défaut sur neuf essais et un seul modèle, pas une
garantie.

Prochain incrément : élargir cette mesure aux décalages mois/année et à une
seconde formulation de contexte, puis formaliser le contrat de persistance des
espaces de travail.
