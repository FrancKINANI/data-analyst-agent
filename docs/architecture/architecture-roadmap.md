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
actuels ; constats de la validation de bout en bout.

**État au 2026-12-16 — distinguer résolu, mesuré, incomplet et reporté :**

- **Résolu ou corrigé**
  - **D2** : les pannes fournisseur sont déjà traduites par `failure.kind` en
    `503/504/502` (`tests/test_provider_errors.py`).
  - **N4 et N5** (2026-12-14) : la capacité choisie est exposée dans
    `GET /api/runs` et la supervision ; une base indisponible renvoie un `503`
    avec message sûr sans fuite du pilote. Le rétablissement du pool après
    redémarrage a été observé ; le délai de 30 s restant est un réglage
    d’exploitation (`PG_POOL_TIMEOUT`), pas un défaut de code.
  - **N1, N2, N3, N6 et D3** : traités par la feature 003 (qualification des
    variations, refus des mesures combinées, preuve de définition canonique,
    contrat de capacité, période par défaut du décompte exposée explicitement).
  - **D4 — plafonds de budget et comptabilité (clos sur le périmètre décidé le 2026-12-26)** : distinction usage
    réel / estimé / débité et plafonds `BUDGET_DAILY_CALLS=100`,
    `BUDGET_DAILY_TOKENS=250 000`, `BUDGET_WORST_CASE_TOKENS=8 192` rétablis le
    2026-12-16 après une hausse silencieuse le 2026-12-13. Un test garde-fou
    fige ces défauts ; toute augmentation exige une décision explicite et
    documentée. Le 2026-12-26, la comptabilité passe par tentative fournisseur
    réelle : un repli consomme un second appel, chaque tentative est débitée
    (usage rapporté ou pire cas estimé) et tracée dans `model_attempts` ; le
    coût estimé par tentative exige des tarifs configurés, dont ceux du repli.
    Le 2026-12-27, le plafond de tokens devient préventif : le pire cas est
    réservé atomiquement avant chaque tentative réseau puis régularisé avec
    l'usage réel, de sorte que des requêtes concurrentes du même principal ne
    peuvent plus toutes démarrer sur un budget de tokens qui semble disponible.
    Des tests déterministes couvrent la concurrence locale des réservations
    SQLite (même principal plafonné en appels et en tokens, régularisation,
    principaux et jetons isolés).
    La charge réelle a été mesurée le 2026-12-26 sur 4 principaux concurrents
    (4 appels réussis, compteurs et jetons isolés) et couverte par un test de
    charge soutenue `-m llm` (`tests/test_multi_principal_load.py`). Pour
    l’USD, la documentation officielle NVIDIA indique un endpoint hébergé
    gratuit pour le prototypage sans facturation par jeton et une licence AI
    Enterprise en production (à partir de 4 500 USD/GPU/an), sans tarif par
    jeton publié pour ces modèles. Décision du 2026-12-26 : le coût USD réel
    est ignoré sur l’endpoint gratuit ; D4 est clos sur ce périmètre décidé,
    `cost_usd` restant `null` sans tarifs configurés.
  - **Disponibilité du modèle (2026-12-16, vérifiée le 2026-12-26)** : le client
    compatible OpenAI bascule une seule fois vers `LLM_FALLBACK_MODEL` (défaut
    `nvidia/nemotron-3.5-lightning-30b-a3b`) si le modèle principal est
    indisponible (429/5xx, réseau, délai), sans repli sur 401/403 ni sur une
    réponse invalide. Les traces consignent le modèle réellement utilisé et le
    repli éventuel ; les tests unitaires couvrent ce contrat. La vérification
    réelle du 2026-12-26 montre que le principal
    `nvidia/nemotron-3.5-super-vl-120b-a12b` répond (11/12 sur la campagne
    réduite à 30 s, puis 12/12 après correctif d’ambiguïté ; matrice complète
    à 3 répétitions en cours de campagne) ; le candidat de repli précédent, en **HTTP 404**, a été
    retiré. `lightning-30b-a3b` est le repli par défaut avec son propre délai
    `LLM_FALLBACK_TIMEOUT_S=120` (le principal reste à 30 s) ; il échoue à 30 s
    (0/12, timeouts) mais 4/4 replis réels ont réussi à 120 s le 2026-12-26.
- **Mesuré ou vérifié, sans garantie générale**
  - **D1 — résolveur déterministe** : vérifié par 37 tests sans réseau
    (`tests/test_temporal.py`). Les expressions relatives reconnues
    (`trimestre/mois/année précédent(e)`, « d’avant », `last/previous ...`)
    décalent les deux périodes sans modèle ; bornes mensuelles/annuelles,
    années bissextiles, durée conservée, ambiguïtés, conservation des
    filtres/dimensions et isolation sont couvertes. Ce jeu ne dit rien des
    formulations qu’il ne reconnaît pas.
  - **D1 — repli LLM (résultat non satisfaisant)** : la campagne réelle du
    2026-12-16 (`tests/test_followup_stability.py`, marqueur `llm`) a exécuté
    36 essais sur une matrice contextes trimestre/mois × décalages
    trimestre/mois/année plus un cas ambigu, trois répétitions par couple.
    Tous les essais ont utilisé le repli `lightning-30b-a3b` (modèle principal
    en HTTP 503). Résultat : **24/36 corrects, 12 échecs** — 7 clarifications
    inattendues (3 dans l’interpréteur malgré des dates explicites ou des
    mois/trimestres nommés, 4 après délai de 120 s de la réécriture), 2
    décalages faux, 3 ambiguïtés résolues sans clarification. Détail et limites :
    [`validation/temporal-followup-2026-12-16.md`](../validation/temporal-followup-2026-12-16.md).
    La stabilité du repli LLM n’est donc pas acquise. La campagne réduite du
    2026-12-26 (12 essais par modèle, timeout 30 s, 1 répétition) mesure pour la
    première fois le modèle principal `super-vl-120b-a12b` : **11/12 corrects**
    (seule l’ambiguïté « et celle d’avant ? » échoue encore, résolue
    silencieusement), tandis que `lightning-30b-a3b` tombe à **0/12** (9
    clarifications inattendues, 3 timeouts, 34 tentatives expirées). Détail :
    [`validation/llm-reliability-2026-12-26.md`](../validation/llm-reliability-2026-12-26.md).
    Après correctif du 2026-12-26 (garde déterministe `celle/celui d’avant` et
    règle de prompt), la campagne courte principal seul donne **12/12** (11
    essais LLM + clarification déterministe), puis la **matrice complète à 3
    répétitions** donne **36/36** (33 essais LLM, 66 tentatives OK, 3
    clarifications déterministes ; une exécution). Détails :
    [`validation/llm-reliability-2026-12-26-fix.md`](../validation/llm-reliability-2026-12-26-fix.md),
    [`validation/temporal-followup-2026-12-26-full.md`](../validation/temporal-followup-2026-12-26-full.md).
    La qualité rédactionnelle et les changements de sujet restent non notés.
  - **D5** : captures navigateur avec fournisseur factice
    (`screenshots/feature-003/`) et avec le vrai modèle
    (`screenshots/provider-real/`) ; Chromium seul, les pannes et reprises
    ne sont vérifiées qu’avec le fournisseur factice.
- **Incomplet**
  - La politique budgétaire ne comporte aucune marge implicite : les défauts
    sont au socle documenté, mais le coût en USD reste `null` sans tarifs
    configurés (l’endpoint NVIDIA utilisé ne facture pas au jeton). La
    concurrence locale du budget SQLite est couverte par tests déterministes
    et une mesure réelle du 2026-12-26 couvre 4 principaux concurrents sur 4
    appels ; aucune campagne de charge large n’est mesurée. Une réservation
    orpheline (crash entre réservation et réponse) expire après 600 s et est
    convertie en débit estimé au pire cas, jamais libérée gratuitement.
  - La fiabilité conversationnelle générale reste partielle : le suivi
    temporel par repli LLM échouait sur 12 des 36 essais mesurés le 2026-12-16
    (dont l’ambiguïté 3/3) ; le modèle principal mesure 12/12 sur la campagne
    réduite puis **36/36** sur la matrice complète à 3 répétitions le
    2026-12-26, en une seule exécution et sur ces seules formulations. Le repli par défaut est `lightning-30b-a3b` ; la matrice ne
    couvre ni la qualité des réponses, ni les conversations qui changent de
    sujet. Aucun prompt n’a été modifié.
- **Reporté aux phases suivantes**
  - Espaces de travail persistants et état de projet structuré → phase 2.
  - Python isolé, apprentissage automatique, RAG et SQL généré contrôlé →
    phases 3 à 5, sous leurs verrous respectifs (ADR-005 pour le SQL généré,
    corpus et évaluation pour le RAG).

**Critères d’acceptation et de sortie (révisés) :** distinguer les preuves
déterministes des essais avec modèle réel ; les points D1 à D5 ont une décision
tracée (corrigé, mesuré ou reporté) ; les erreurs fournisseur renvoient un
statut adapté distinct d’une entrée invalide ; aucune requête sans période
requise n’exécute de SQL ; une revue visuelle représentative couvre les états
de réussite, d’erreur et de supervision avec données ; le rapport d’évaluation
consigne les mesures disponibles et indisponibles pour l’usage et le coût ; les
suivis relatifs sont testés séparément en déterministe et en repli LLM, sans
transformer un petit échantillon en garantie. Les valeurs de l’oracle, les
garanties de lecture seule et les refus existants ne régressent pas.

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

**Livré le 2026-12-27 :** liste des conversations du principal, reprise après
rechargement via `?thread=`, renommage, archivage/restauration et suppression
avec confirmation, isolés par principal et couverts par tests backend et
frontend. Limites encore ouvertes : seuls les tours terminés (`done`) sont
persistés (les demandes de précision et erreurs restent éphémères), les tours
legacy sans réponse affichent une mention explicite, l’export n’est pas livré.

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

La conception de la visualisation est formalisée par
[ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md) (amendement
d’ADR-012), le contrat
[`chart/v1`](chart-v1-spec.md), le
[spike Recharts mesuré](../validation/recharts-spike-2026-12-16.md) et le
[plan incrémental](visualization-plan.md) approuvés le 2026-12-16.
**L'incrément 1 est livré le 2026-12-16** (contrat interne `chart/v1`,
validateur récursif, adaptateur rétrocompatible, producteurs migrés ; preuve
dans [`chart-v1-increment-1-2026-12-16.md`](../validation/chart-v1-increment-1-2026-12-16.md)) ;
**l'incrément 2 est livré le 2026-12-16** (politique déterministe de sélection
branchée aux quatre points de production, catalogue explicite `bar` seul
sélectionnable et rendu, refus avec motif et repli texte/tableau ; preuve dans
[`chart-v1-increment-2-2026-12-16.md`](../validation/chart-v1-increment-2-2026-12-16.md)) ;
**l'incrément 3 est livré le 2026-12-23** (renderer Recharts du type `bar`,
chunk chargé en différé avec fallback accessible, parité du socle, résumé
contrôlé, tableau alternatif, clavier, thèmes, mouvement réduit ; preuve dans
[`chart-v1-increment-3-2026-12-23.md`](../validation/chart-v1-increment-3-2026-12-23.md)) ;
**l'incrément 4 est livré le 2026-12-25** (type `line` de bout en bout :
parcours `revenue_evolution` sur la série mensuelle existante de
`get_monthly_revenue` sans nouvelle formule, preuve structurée générique de
complétude, recommandation LLM purement indicative, renderer Recharts `line`
chargé en différé ; preuve dans
[`chart-v1-increment-4-2026-12-25.md`](../validation/chart-v1-increment-4-2026-12-25.md)) ;
**l'incrément 5 est livré le 2026-12-26** (types `grouped_bar` et `stacked_bar`
de bout en bout depuis `revenue_drivers`, objectifs `composition` et
`segment_comparison`, renderer Recharts multi-séries chargé en différé ; preuve
dans [`chart-v1-increment-5-2026-12-26.md`](../validation/chart-v1-increment-5-2026-12-26.md)) ;
les autres types (histogramme, nuage, boîte à moustaches, heatmap) ne sont pas
implémentés.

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
spécialisés uniquement si les performances mesurées le justifient. Une
affectation hypothétique modèle → rôle est notée dans
[`multi-agent-roles-note.md`](multi-agent-roles-note.md) ; ce n’est pas une
décision et elle n’autorise aucune implémentation.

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

La phase 0 est couverte point par point : **N4, N5, D2 et D3 sont corrigés et
vérifiés** ; **N1, N2, N3 et N6** sont traités par la feature 003 (2026-12-14),
et `kind=conversation` est formalisé par ADR-018. Les scénarios N1–N3 ont été
**rejoués sur le vrai fournisseur** (T042) et les champs de preuve sont
**réconciliés avec l'oracle SQL** dans le harnais déterministe (T043) : voir
[`validation/e2e-2026-12-14.md`](../validation/e2e-2026-12-14.md). Cela ne clôt
**aucune phase** : une exécution unique ne mesure pas la stabilité et ne
remplace pas une campagne conversationnelle étiquetée.

D5 est capturé deux fois le 2026-12-14 : avec un fournisseur factice
(`screenshots/feature-003/`, panne, retry, supervision) et avec le **vrai
modèle** (`screenshots/provider-real/`, dialogue, réponse, suivi réécrit,
graphique, supervision), reproductible par `npm run validate:browser:real`.

Le point encore ouvert est la stabilité des suivis relatifs (D1). Le résolveur
déterministe est vérifié séparément (37 tests sans réseau). Le 2026-12-14,
9 suivis sur 9 étaient corrects sur trois formulations répétées avec un seul
modèle (retiré depuis) : absence de défaut sur neuf essais, pas une garantie.
L’extension du 2026-12-16 a exécuté 36 essais (décalages trimestre/mois/année et
seconde formulation de contexte) ; tous sont passés par le repli
`lightning-30b-a3b` car le principal répondait HTTP 503, et **24 sur 36
seulement sont corrects** (7 clarifications inattendues, 2 décalages faux,
3 ambiguïtés résolues silencieusement). Le détail est dans
[`validation/temporal-followup-2026-12-16.md`](../validation/temporal-followup-2026-12-16.md).
La stabilité du repli n’est donc pas acquise et le modèle principal reste non
mesuré.

Prochain incrément, dans cet ordre :

1. **Fiabiliser le chemin LLM du suivi** (ambiguïté signalée plutôt que devinée,
   interprétation des dates explicites et des mois/trimestres, décalages faux,
   délais), puis **re-mesurer séparément** ; vérifier le modèle principal dès
   qu’il répond. Aucun prompt n’a été modifié tant que cette mesure n’est pas
   refaite.
2. **Phase 1 — fondations conversationnelles** : niveaux 3 et 4 livrés le
   2026-12-27 (hors export et persistance des statuts non terminés) ; reste à
   décider la persistance des états d’exécution/erreur et l’export.
3. **Phase 2 — espaces de travail persistants** : le contrat de persistance des
   espaces de travail ne se formalise qu’après la phase 1.
