# Référence de statut d’implémentation

**Référence canonique des statuts au 2026-12-13, révisée le 2026-12-14** pour la
persistance des conversations, les constats de la deuxième passe E2E, puis la
feature 003 (N1, N2, N3, N6, D3, D4, `kind=conversation`), et enfin le rejeu des
scénarios N1–N3 avec le vrai fournisseur et la réconciliation des champs de
preuve dans l'évaluation (T042, T043). **Révisée le 2026-12-16** pour le repli
de modèle lorsque le fournisseur principal est indisponible et pour
l'extension des tests de suivi temporel, puis pour les incréments 1 et 2 de
visualisation (contrat interne `chart/v1`, validateur, adaptateur, producteurs
migrés et politique déterministe de sélection, sans renderer ni nouveau type
rendu), puis pour l'**incrément 3 livré le 2026-12-23** (renderer Recharts de
`bar` chargé en différé, enveloppe accessible, tableau alternatif, audit
d'accessibilité et mesures de bundle ; aucun nouveau type), enfin pour le
correctif frontend du **2026-12-24** (marqueur ponctuel pour une valeur nulle,
étiquettes nulles/négatives à droite de zéro, validation navigateur 432–480 px),
puis pour l'**incrément 4 livré le 2026-12-25** (type `line` de bout en bout,
parcours `revenue_evolution` sur la série existante de `get_monthly_revenue`,
preuve structurée générique de complétude, recommandation indicative tracée,
renderer Recharts `line` chargé en différé). Enfin, le **2026-12-26**, les
défauts LLM passent à `nvidia/nemotron-3.5-super-vl-120b-a12b` (principal) et
`nvidia/nemotron-3.5-lightning-30b-a3b` (repli ; le candidat de repli précédent,
qui a répondu HTTP 404, est retiré), et la preuve de complétude valide
strictement les booléens et les périodes ISO. Puis, le 2026-12-26, la
comptabilité D4 est passée par tentative fournisseur réelle (repli compris) :
appels, jetons et coût estimé par tentative, budget réservé avant chaque requête
réseau. La même journée, une campagne réduite de suivi temporel (12 essais par
modèle, timeout 30 s) a mesuré `super-vl-120b-a12b` à 11/12 corrects et
`lightning-30b-a3b` à 0/12 (34 timeouts). Enfin, le **2026-12-26**, l'incrément
5 de visualisation est livré : types `grouped_bar` et `stacked_bar` de bout en
bout depuis `revenue_drivers`, objectifs `composition` et
`segment_comparison`, renderer Recharts multi-séries chargé en différé. Enfin,
le **2026-12-27**, le plafond de tokens D4 devient préventif : le pire cas est
réservé atomiquement avant chaque tentative réseau puis régularisé avec l'usage
réel ; les tableaux de statut sont réconciliés avec les campagnes du 2026-12-26
(12/12 puis 36/36 pour le principal, repli 4/4 à 120 s) ; la validation
navigateur de l'incrément 5 est rejouée sur données Olist complètes, clair/sombre
et 432 px, avec deux correctifs (top Composition borné à 7, ticks mobiles
espacés). Le même jour, l'interpréteur déduit de la question l'objectif de
graphique (`decomposition`, `composition` ou `segment_comparison`) dans
`/api/ask`, et `RevenueDriversStep` borne `top` à 7 pour une composition.
Enfin, le **2026-12-27**, les niveaux 3–4 de persistance des conversations sont
livrés (liste, reprise après rechargement portée par `?thread=`, renommage,
archivage/restauration, suppression avec confirmation dans l'interface, isolation
par principal ; l'export reste hors périmètre) et une réservation orpheline
expire en débit estimé au pire cas après 600 s. Les documents d’architecture, le
README et la roadmap résument ce fichier.
`implemented` signifie que le parcours est réalisé et qu’un test correspondant
existe. `partial` indique une capacité utilisable dont une partie importante du
périmètre manque. `planned` désigne une capacité non livrée. La présence d’un
module seule ne suffit pas.

Les tests sont des preuves présentes dans le dépôt, pas une affirmation qu’ils
ont tous été relancés pendant cette revue documentaire. Le dépôt comportait déjà
des modifications non validées pendant l'audit du 2026-12-13; celles-ci sont
distinguées des preuves E2E et ne sont pas réputées validées en intégration.

| Capacité | Statut | Code pertinent | Preuves de test | Limites connues | Vérifié le |
|---|---|---|---|---|---|
| Pipeline et schéma Olist PostgreSQL | implemented | `src/pipeline/ingest_olist.py`, `src/pipeline/sql/`, `src/agent/packs/olist/schema.py` | `tests/test_integration.py`, `tests/test_tools.py` | Olist seul ; données complètes locales non versionnées ; rôle de lecture dédié non configuré par défaut | 2026-12-12 |
| API FastAPI et découverte | implemented | `src/api/main.py`, `src/agent/core/discovery.py` | `tests/test_api.py`, `tests/test_introspection.py` | une source PostgreSQL déclarée ; pas de connecteurs additionnels | 2026-12-12 |
| Lecture SQL bornée et outils analytiques | implemented | `src/agent/core/guard.py`, `postgres.py`, `src/agent/packs/olist/tools.py` | `tests/test_guard.py`, `tests/test_tools.py`, `tests/test_integration.py` | SQL statique par outil ; linter lexical en défense complémentaire ; plafond/timeout configurés | 2026-12-12 |
| Introspection de schéma autorisé | implemented | `src/agent/core/introspection.py`, route `/api/sources/{id}/schema` | `tests/test_introspection.py`, `tests/test_api.py` | métadonnées seulement ; tables de l’allowlist ; plafond et troncature ; aucune exploration des lignes | 2026-12-12 |
| Sélection de capacités par modèle | implemented | `src/agent/core/capabilities.py`, `src/api/main.py` (`/api/ask`) | `tests/test_capabilities.py`, `tests/test_api.py` | catalogue fermé et arguments validés ; limité aux capacités enregistrées | 2026-12-12 |
| Interprétation en langage naturel | implemented | `src/agent/packs/olist/workflows/interpret_question.py`, `src/agent/core/llm/` | `tests/test_interpret_question.py`, `tests/test_llm.py`, `tests/test_llm_tracing.py` | fournisseur compatible OpenAI configuré requis ; modèle retourne des paramètres, pas du SQL ; repli optionnel `LLM_FALLBACK_MODEL` sur indisponibilité (défaut `nvidia/nemotron-3.5-lightning-30b-a3b` ; un candidat précédent en HTTP 404 a été retiré) avec délai propre `LLM_FALLBACK_TIMEOUT_S=120` distinct de `LLM_TIMEOUT_S=30`, sans masquer l'échec d'authentification ni les réponses invalides ; campagne 2026-12-26 : principal `super-vl-120b-a12b` 11/12 à 30 s puis **12/12** après correctif d’ambiguïté, et **36/36** sur la matrice complète à 3 répétitions ; `lightning-30b-a3b` 0/12 à 30 s et 4/4 replis réussis à 120 s | 2026-12-26 |
| SQL généré contrôlé (Text-to-SQL) | planned | Aucun exécuteur de SQL généré | `tests/test_guard.py` prouve le refus de requêtes dangereuses, pas une génération contrôlée | Les six conditions d’ADR-005 restent un verrou ; aucune génération libre ou exécution de SQL de modèle n’est activée | 2026-12-12 |
| Comparaison des périodes de revenu (US1) | implemented | `src/agent/packs/olist/workflows/revenue_change.py`, `analysis/period_comparison.py`, `analysis/variation_qualification.py` | `tests/test_period_comparison.py`, `tests/test_evaluation.py`, `tests/test_variation_qualification.py`, `tests/test_integration.py` | définition Olist du revenu seulement ; mois incomplets et mois vides signalés ; une variation sur base faible est qualifiée (N1) mais le seuil reste un choix produit documenté | 2026-12-14 |
| Contrat de preuve et métadonnée de capacité (ADR-008, ADR-018) | implemented | `src/api/main.py` (`capability_metadata`, `canonical_definition`, `effective_calculation`), `src/agent/core/capabilities.py` | `tests/test_api.py`, `tests/test_capabilities.py` | définit la formule canonique, le filtre effectif et la portée ; la définition de `measures.json` n'est jamais réécrite ; `kind=conversation` documenté, sans espace de travail | 2026-12-14 |
| Décompte de commandes et défaut historique (D3) | implemented | `src/agent/packs/olist/workflows/order_count.py`, `interpret_question.py` | `tests/test_order_count.py`, `tests/test_interpret_question.py`, `tests/test_api.py` | sans période ni contexte, le décompte couvre toute la couverture et l'expose ; une période explicite reste prioritaire | 2026-12-14 |
| Décomposition par catégorie et État (US2) | implemented | `src/agent/packs/olist/workflows/revenue_drivers.py`, `analysis/revenue_drivers.py` | `tests/test_revenue_drivers.py`, `tests/test_evaluation.py`, `tests/test_integration.py` | décrit où la variation apparaît, pas sa cause ; catégories inconnues conservées | 2026-12-12 |
| Registre sémantique des mesures et dimensions | implemented | `src/agent/core/semantic.py`, `src/agent/packs/olist/measures.json`, `dimensions.json`, `sql.py` | `tests/test_semantic.py`, `tests/test_measure_sql.py`, `tests/test_dimensions.py`, `tests/test_api.py` | définitions Olist ; certaines mesures restent `defined`, `validated` ou `unavailable` et ne sont pas calculables | 2026-12-12 |
| Catalogue de données et relations métier | partial | `src/agent/packs/olist/schema.py`, `source.py`, `src/agent/core/introspection.py` | `tests/test_introspection.py`, `tests/test_dimensions.py`, `tests/test_tools.py` | métadonnées déclaratives et introspection physique disponibles ; pas de graphe de relations/join-paths générique exécutable ni de calcul général de cardinalité | 2026-12-12 |
| Mémoire et suivi conversationnel | implemented | `src/agent/core/conversation/`, `resolve_followup.py`, `workflows/temporal.py`, routes conversationnelles | `tests/test_conversation_store.py`, `tests/test_resolve_followup.py`, `tests/test_conversations_api.py`, `tests/test_summary.py`, `tests/test_followup_stability.py`, `docs/validation/e2e-2026-12-14.md`, `docs/validation/temporal-followup-2026-12-16.md`, `docs/validation/llm-reliability-2026-12-26.md`, `docs/validation/llm-reliability-2026-12-26-fix.md`, `docs/validation/temporal-followup-2026-12-26-full.md` | mémoire isolée par principal ; résumé/réécriture bornés ; décalage relatif reconnu sans modèle pour les formulations connues (37 tests déterministes) ; historique par repli LLM : 24/36 le 2026-12-16 sous `lightning` (principal alors en 503) ; campagne réduite du 2026-12-26 (1 répétition, timeout 30 s) : principal `super-vl-120b-a12b` 11/12 puis **12/12** après correctif d’ambiguïté (l’ambiguïté « et celle d’avant ? » clarifiée sans appel modèle), `lightning-30b-a3b` 0/12 (timeouts) mais 4/4 replis réussis à 120 s ; matrice complète à 3 répétitions du 2026-12-26 : principal **36/36** corrects ; ne constitue pas une base documentaire | 2026-12-27 |
| Base documentaire, RAG et citations de documents | planned | Aucun processus d’ingestion et de récupération livré | Aucun test de récupération documentaire | pas d’ingestion, de contrôle d’accès documentaire, d’index ni de propagation de citations réelles | 2026-12-12 |
| Preuves, traces et réconciliation | partial | parcours Olist, `src/agent/core/telemetry/`, charges utiles de `src/api/main.py` | `tests/test_evaluation.py`, `tests/test_llm_tracing.py`, `tests/test_span.py` | preuves analytiques structurées et réconciliation US2 existent ; vérificateur indépendant général et audit complet prévus | 2026-12-12 |
| Évaluation déterministe | implemented | `tests/fixtures/evaluation_reference.json`, `tests/test_evaluation.py` | le banc d’essai lui-même : oracle SQL indépendant, refus, ancrage dans les preuves, réconciliation, tolérances/seuils, réconciliation de `canonical_definition`, `effective_calculation` et `change.qualification` avec l'oracle (T043) | tests de base nécessitent PostgreSQL ; constantes détaillées valides pour Olist complet ; base CI réduite vérifie surtout les invariants et l’oracle ; la réconciliation des champs de preuve passe sur les deux régimes | 2026-12-14 |
| Évaluation avec modèle réel | partial | `tests/test_llm_evaluation.py`, `tests/test_followup_stability.py`, `tests/test_multi_principal_load.py`, `docs/validation/e2e-2026-12-14.md`, `docs/validation/temporal-followup-2026-12-16.md`, `docs/validation/llm-reliability-2026-12-26.md`, `docs/validation/llm-reliability-2026-12-26-fix.md`, `docs/validation/temporal-followup-2026-12-26-full.md` | tests `llm` activés à la demande ; rejeu réel des scénarios N1–N3 le 2026-12-14 ; campagne de suivi temporel du 2026-12-16 (36 essais) ; campagne réduite du 2026-12-26 (12 essais par modèle, timeout 30 s) ; revalidation principal 12/12 puis matrice complète 3 répétitions 36/36 ; charge multi-principaux 4 × 4 appels réels 16/16 | 3 cas automatisés ; clé fournisseur et DSN requis ; latence/jetons mesurés ; coût seulement si tarifs fournis ; non exécuté en CI ; le rejeu du 2026-12-14 reste une exécution unique ; la campagne du 2026-12-16 mesure 24/36 corrects via le repli (principal en 503), donc pas de fiabilité acquise ni de mesure du modèle principal ; le 2026-12-26, le principal `super-vl-120b-a12b` mesure 11/12 sur la campagne réduite, puis 12/12 après correctif d’ambiguïté et **36/36** sur la matrice complète à 3 répétitions (33 essais LLM, 66 tentatives OK, 140 994 jetons rapportés) ; `lightning-30b-a3b` reste à 0/12 à 30 s mais le repli réussit 4/4 à 120 s ; le repli par défaut est `lightning-30b-a3b` ; petits échantillons, pas une garantie de stabilité | 2026-12-27 |
| Interface Next.js et visualisations | partial | `web/src/app/`, `web/src/components/`, `src/agent/core/visualizations.py`, `src/agent/core/chart_selection.py`, `src/agent/core/completeness.py`, `src/agent/packs/olist/workflows/revenue_evolution.py`, `web/scripts/browser-validation.mjs`, `browser-validation-real.mjs` | `web/src/app/api/[...path]/route.test.ts`, `web/src/lib/chart.test.ts`, `web/src/components/bar-chart.test.tsx`, `web/src/components/line-chart.test.tsx`, `web/src/components/multi-series-bar-chart.test.tsx`, `web/src/lib/view.test.ts`, `web/src/lib/conversations.test.ts`, `web/src/app/page.test.tsx`, `web/src/components/chat-panel.test.tsx`, `tests/test_visualizations.py`, `tests/test_chart_selection.py`, `tests/test_completeness.py`, `tests/test_revenue_evolution.py`, `tests/test_api.py`, workflow CI lint/test/build ; captures `docs/validation/screenshots/feature-003/` (factice), `provider-real/` (modèle réel), `chart-v1-increment-3/` (avant/après), `chart-v1-increment-4/` (`line`) et `chart-v1-increment-5/` (`grouped_bar`/`stacked_bar` desktop/mobile, clair/sombre) ; `docs/validation/chart-v1-increment-1-2026-12-16.md`, `docs/validation/chart-v1-increment-2-2026-12-16.md`, `docs/validation/chart-v1-increment-3-2026-12-23.md`, `docs/validation/chart-v1-increment-4-2026-12-25.md`, `docs/validation/chart-v1-increment-5-2026-12-26.md`, `docs/validation/chat-objectives-2026-12-27.md`, `web/scripts/browser-validation-chat-charts.mjs` ; captures `docs/validation/screenshots/chat-charts/` (exemples du chat, composition empilée et comparaison groupée) | états d’inactivité, de chargement, vide, d’erreur et tronqué rendus ; réponse, graphique, clarification, panne fournisseur, retry et supervision remplie vérifiés au navigateur le 2026-12-14 avec fournisseur factice, puis dialogue, réponse, suivi réécrit, graphique et supervision avec le vrai modèle ; reprise de conversation après rechargement, liste, renommage, archivage et suppression livrés le 2026-12-27 (hors export) ; quatre types de graphiques rendus (`bar`/`line` mono-série, `grouped_bar`/`stacked_bar` multi-séries), aucun export ; calculs côté serveur ; Chromium seul ; incrément 1 `chart/v1` livré le 2026-12-16 ; incrément 2 livré le 2026-12-16 ; incrément 3 livré le 2026-12-23 (renderer Recharts de `bar` chargé en différé, accessibilité, bundle), correctif post-livraison du 2026-12-24 ; incrément 4 livré le 2026-12-25 (`line` de bout en bout, preuve générique de complétude, recommandation indicative) ; incrément 5 livré le 2026-12-26 (types `grouped_bar`/`stacked_bar` depuis `revenue_drivers`, objectifs explicites, renderer multi-séries différé, sélecteur de vue), validation navigateur rejouée le 2026-12-27 sur données Olist complètes (sélecteur, desktop/mobile 432 px, clair/sombre) avec deux correctifs (top Composition borné à 7 pour respecter la limite de 8 séries, ticks mobiles espacés) ; objectif de graphique déduit de la question dans le chat le 2026-12-27 (`composition` → `stacked_bar`, `segment_comparison` → `grouped_bar`, priorité au champ explicite, suivi réécrit conservant la vue), exemples « Voir la composition » et « Comparer par segment » ajoutés, validation navigateur du chat rejouée (fournisseur factice : 3 captures, 0 erreur console) et test réel des trois objectifs sur `super-vl-120b-a12b` (3/3 classés avec délai 60 s, dont un timeout à 30 s) ; les prompts ne produisent pas encore de recommandation ; audit lecteur d'écran réel et WCAG complet non réalisés | 2026-12-27 |
| Authentification API locale et isolation | implemented | `src/api/security.py`, `src/api/main.py`, `src/agent/core/conversation/store.py` | `tests/test_api_security.py`, `tests/test_conversations_api.py` | jeton statique/local, pas d’OIDC ni d’autorisation métier/documentaire complète | 2026-12-12 |
| Dialogue général ancré dans le registre | partial (tests unitaires et rejeu réel du 2026-12-14 ; pas de campagne multi-tours) | `src/agent/packs/olist/workflows/converse.py`, API et interpréteur modifiés | `tests/test_converse.py`, `docs/validation/e2e-2026-12-14.md` | contexte Olist borné; suggestions filtrées contre le registre et mesure combinée refusée (N2), vérifié sur le vrai fournisseur ; pas d'historique général complet confirmé, d'objectif d’espace de travail ou de continuité de projet | 2026-12-14 |
| Mémoire conversationnelle côté serveur et résumé | implemented (prototype local) | `src/agent/core/conversation/`, SQLite, `web/src/lib/conversations.ts` | `tests/test_conversation_store.py`, `tests/test_summary.py`, `tests/test_conversations_api.py`, `web/src/lib/conversations.test.ts`, `web/src/app/page.test.tsx`, `web/src/components/chat-panel.test.tsx` | couvre les niveaux 1 à 4 (hors export) de la section « Persistance des conversations » ; la réponse d'affichage assainie est conservée hors historique modèle ; seuls les tours `done` sont persistés ; résumé dérivé ; suivi relatif : 9/9 essais le 2026-12-14 (ultra, un seul modèle), 24/36 le 2026-12-16 sous repli lightning (D1, modèle principal en 503), puis principal **36/36** sur la matrice complète du 2026-12-26 | 2026-12-27 |
| Espaces de travail et état de projet structuré | planned | Aucun domaine d’espace de travail ni de gestion des membres | Aucun | objectifs, tâches, décisions, hypothèses, reprise, promotion et liens d'artefacts non implémentés | 2026-12-13 |
| Python et exécution isolée pour la science des données | planned | Aucun environnement d’exécution pour les tâches Python | Aucun | pas de bac à sable ni d'isolation de processus; ne pas exécuter du code arbitraire dans l'API | 2026-12-13 |
| Visualisations extensibles et artefacts persistés | partial | `src/agent/core/visualizations.py`, `src/agent/core/chart_selection.py`, `src/agent/core/completeness.py`, `web/src/components/bar-chart-recharts.tsx`, `web/src/components/bar-chart.tsx`, `web/src/components/line-chart-recharts.tsx`, `web/src/components/line-chart.tsx`, `web/src/components/multi-series-bar-chart-recharts.tsx`, `web/src/components/multi-series-bar-chart.tsx` | `tests/test_visualizations.py`, `tests/test_chart_selection.py`, `tests/test_completeness.py`, `tests/test_api.py`, `web/src/lib/chart.test.ts`, `web/src/components/bar-chart.test.tsx`, `web/src/components/line-chart.test.tsx`, `web/src/components/multi-series-bar-chart.test.tsx`, `docs/validation/chart-v1-increment-3-2026-12-23.md`, `docs/validation/chart-v1-increment-4-2026-12-25.md`, `docs/validation/chart-v1-increment-5-2026-12-26.md` | contrat interne `chart/v1`, validateur, adaptateur et politique déterministe de sélection livrés (incréments 1 et 2) ; catalogue explicite schéma/catalogue/rendu ; quatre types rendus par des renderers Recharts chargés en différé : `bar` et `line` mono-série (incréments 3–4), `grouped_bar` et `stacked_bar` multi-séries 2 à 8 (incrément 5, seau inconnu et `others` conservés, négatif refusé à l'empilement) ; preuve structurée générique de complétude lue par la politique ; recommandation LLM purement indicative tracée (`recommendation_status`) ; aucun autre type rendu, aucun export ; aucun artefact ou lignage durable des espaces de travail | 2026-12-26 |
| Cycle de vie de l’apprentissage automatique et des modèles | planned | Aucun | Aucun | formulation, référence de base, entraînement, validation, expériences et stockage non implémentés | 2026-12-13 |
| Base de connaissances avec récupération et contrôle d’accès | planned | documents de conception `docs/knowledge/`; aucun processus applicatif | Aucun test de récupération | ingestion, index, vérification préalable des permissions, citations et évaluation non implémentés | 2026-12-13 |
| Préparation à l’entreprise, sources multiples et déploiement | planned | — | aucun test de déploiement ou de second domaine | rôle PostgreSQL dédié, OIDC, contrôles d’accès documentaires, second pack, sauvegarde/TLS/audit opérationnel restent à construire | 2026-12-12 |

## Persistance des conversations : quatre niveaux distincts

« Les messages sont conservés » ne suffit pas à déclarer la conversation
persistante. Les quatre niveaux ci-dessous sont indépendants ; seul le premier
est une condition nécessaire, pas une preuve de l’expérience complète.

| Niveau | Ce que l’utilisateur obtient | Preuve | Statut |
|---|---|---|---|
| 1. Écriture serveur | Les tours sont enregistrés dans SQLite et relus pour la réécriture des suivis et le résumé | `tests/test_conversation_store.py`, `tests/test_conversations_api.py`, `tests/test_summary.py` | implemented (prototype local) |
| 2. Lecture par l’API | `GET /api/conversations/{thread_id}` renvoie les tours, le résumé et l’identifiant, isolés par principal | `tests/test_conversations_api.py` | implemented |
| 3. Liste et reprise dans l’interface | Retrouver ses conversations après rechargement et reprendre le fil | `tests/test_conversations_api.py`, `web/src/lib/conversations.test.ts`, `web/src/app/page.test.tsx` | implemented (2026-12-27) |
| 4. Cycle de vie | Renommer, archiver/restaurer, supprimer avec confirmation ; export non demandé | `tests/test_conversation_store.py`, `tests/test_conversations_api.py`, `web/src/app/page.test.tsx`, `web/src/components/chat-panel.test.tsx` | implemented sauf export |

Conséquences à ne pas masquer : la liste des conversations du principal et la
reprise du fil sélectionné passent par l’API (`?thread=<id>` puis
`GET /api/conversations/{thread_id}`) et survivent au rechargement ; le
renommage, l’archivage/restauration et la suppression avec confirmation sont
disponibles dans l’interface et isolés par principal. Limites restantes : seuls
les tours terminés (`done`) sont persistés, les demandes de précision
(`needs_input`) et erreurs restent éphémères ; les tours legacy sans réponse
enregistrée affichent une mention explicite ; l’export et les espaces de travail
ne sont pas livrés.

## Frontières importantes

- **Agent d’interrogation PostgreSQL** désigne ici l’introspection bornée, la découverte
  des capacités enregistrées et leur sélection. Ce n’est pas un agent pouvant
  composer et exécuter des requêtes ad hoc.
- **Text-to-SQL contrôlé** désigne une capacité future distincte. Aucun SQL
  produit par le modèle n’est actuellement exécuté. Le niveau 1 correspond aux
  outils statiques ; le niveau 2 reste soumis aux six exigences ADR-005.
- L’interface web est un prototype utilisable mais partiel. Le jalon « Interface
  complète » n’est pas clos par la seule présence de pages Next.js.
- Le cadre déterministe est distinct des essais activés à la demande du vrai modèle et de
  la revue humaine. Il ne mesure pas encore la qualité des insights par des
  experts.
- Les espaces de travail et l'exécution en science des données décrits par
  l'architecture cible ne sont pas opérationnels. Une capacité `converse`
  enregistrée ne prouve ni historique général complet, ni continuité de projet,
  ni exécution Python analytique.

## Défauts E2E reportés le 2026-12-13

Voir le [rapport complet](../validation/e2e-2026-12-13.md). D1: résolution
instable des décalages relatifs; D2: panne fournisseur présentée en 422; D3:
absence de période par défaut ou de choix guidé pour un décompte général; D4:
budget vite atteint et usage parfois estimé; D5: états de réponse, erreur et
supervision complète non vérifiés visuellement. Aucun de ces points n'est marqué
résolu par cette évolution documentaire du 2026-12-13. Les correctifs et
mesures ultérieurs sont consignés dans les sections datées ci-dessous, qui
seules font foi pour l'état courant.

## Constats de la deuxième passe — 2026-12-14

Même rapport, §11. Ces points sont documentés, non corrigés; chacun attend une
décision ou un incrément.

- **N1** : une variation sur base faible (`+5 305,04 %` sur `44 518,20 BRL`) est
  affichée sans être qualifiée comme telle.
- **N2** : l’agent peut proposer une mesure combinée (prix + frais de port)
  qu’aucune capacité ne calcule. Cohérence produit.
- **N3** : `evidence.formula` (définition de référence) contredit
  `filters_applied.status` quand un `status_filter` est fourni.
- **N4** : `GET /api/runs` n’expose pas la capacité sélectionnée ; la supervision
  ne peut pas l’afficher.
- **N5** : `PoolTimeout` (30 s) après un redémarrage de PostgreSQL, sans
  rétablissement observé du pool. Fiabilité, phase 0.
- **N6** : le champ `capability` existe dans les réponses de `/api/ask` mais pas
  dans celles de `/api/revenue/compare` et `/api/revenue/drivers`, et ADR-008 ne
  le définit pas.

## Correctifs du 2026-12-14

Deux points sont corrigés (N4, N5), un défaut n'a pas été reproduit (D1) et un
autre était déjà couvert par le code (D2). À cette date, les constats N1, N2, N3, N6 et D3, D4, D5 restaient ouverts ;
la feature 003 puis le correctif de budget du 2026-12-16 ont depuis modifié
cet état (voir ci-dessous).

| Point | Correctif | Preuve |
|---|---|---|
| D1 — suivis relatifs | **non reproduit** : l’étape déterministe `resolve_temporal_followup`, antérieure à ce correctif, résout déjà trimestre, mois et année en français et en anglais. Le prompt de `resolve_followup` porte désormais la même règle pour les formulations hors de ce jeu — ajout défensif, non prouvé comme cause du défaut | `tests/test_temporal.py` ; trois conversations identiques → mêmes périodes, 0,2 s, aucun appel modèle ; `tests/test_resolve_followup.py` pour la règle du prompt |
| D2 — statut des pannes fournisseur | déjà couvert par la traduction `failure.kind` → `503/504/502` | `tests/test_provider_errors.py` (le rapport E2E décrivait un état antérieur) |
| N4 — capacité dans la supervision | `list_runs` expose `capability` ; les étapes qui choisissent une capacité l’inscrivent dans l’état (interprétation, décalage déterministe, décompte, dialogue) ; la liste et le détail de supervision l’exposent | `tests/test_runner_store.py`, `tests/test_interpret_question.py`, `tests/test_temporal.py` ; `GET /api/runs` renvoie `revenue_comparison` pour une comparaison **et** pour son suivi déterministe |
| N5 — base indisponible | tentative de connexion bornée (`PG_CONNECT_TIMEOUT`, 5 s), erreur typée `SourceUnavailable`, `503` avec message sûr au lieu d’un `422` et du texte du pilote | `tests/test_postgres_pool.py`, `tests/test_runner_store.py` ; base arrêtée → `503` en 30,2 s, base relancée → `200` avec les valeurs attendues, sans redémarrage |

Le rétablissement du pool après redémarrage de PostgreSQL a été observé, ce qui
infirme la formulation de N5 : le défaut mesuré était le **statut HTTP et la
fuite du texte du pilote**, pas l’absence de reprise. Le délai de 30 s restant
correspond au `PG_POOL_TIMEOUT` de checkout ; l’abaisser est un réglage
d’exploitation, pas un correctif de code.

## Correctif du 2026-12-16 — plafonds de budget par défaut

Le commit `594cd54` (2026-12-13) avait multiplié trois valeurs par défaut dans
`src/api/budget.py` sans décision produite : appels/jour `100 → 600`, jetons/jour
`250 000 → 3 000 000`, pire cas sans usage fournisseur `8 192 → 16 384`. La
documentation de sécurité (`docs/security.md`) avait ensuite été alignée sur ces
valeurs dans `6de4054` (2026-12-14) en affirmant qu’elles n’étaient pas
augmentées, ce qui masquait l’écart avec les valeurs d’origine documentées.

Révision du 2026-12-16 : les trois défauts sont revenus à `100`, `250 000` et
`8 192` ; les fonctions réelles/estimées/débitées de D4 sont conservées.
Garde-fou : `test_default_budget_limits_stay_at_the_low_baseline`
(`tests/test_api_security.py`). Configuration locale vérifiée : `.env` ne porte
que `DATABASE_URL`, `NVIDIA_NIM_API_KEY` et `PYTHONPATH` ; aucune variable
`BUDGET_*` n’est définie dans le shell, les scripts de lancement ou la CI, donc
les défauts du code sont bien ceux qui s’appliquent. Toute augmentation reste
possible par `BUDGET_DAILY_CALLS`, `BUDGET_DAILY_TOKENS` ou
`BUDGET_WORST_CASE_TOKENS`, mais elle doit être explicite et documentée.

## Repli de modèle — 2026-12-16

Lors de la campagne réelle du 2026-12-16, le modèle principal d’alors
(`nvidia/nemotron-3-ultra-550b-a55b`, retiré depuis) a répondu HTTP 503 à
chaque appel. **Défauts au 2026-12-26** : modèle principal
`nvidia/nemotron-3.5-super-vl-120b-a12b`, repli
`nvidia/nemotron-3.5-lightning-30b-a3b` (chaîne vide pour désactiver). Le
principal garde `LLM_TIMEOUT_S=30` ; le repli a son propre délai
`LLM_FALLBACK_TIMEOUT_S=120` (le délai global n’a pas été relevé). Le
candidat de repli précédent a répondu HTTP 404 le 2026-12-26 et a été retiré.
Le principal est mesuré à 11/12 sur la campagne réduite ; aucune stabilité LLM
n’est déclarée. `OpenAICompatibleLLM` bascule
**une seule fois** vers `LLM_FALLBACK_MODEL` si le modèle principal est
indisponible : HTTP 429/5xx,
erreur réseau ou délai dépassé. Les erreurs 401/403 et les réponses invalides
ne déclenchent pas de repli. Les traces consignent le modèle réellement utilisé,
`fallback_used` et `model_attempt_errors` ; la clé n’est jamais journalisée.
Tests : `tests/test_llm.py`, `tests/test_llm_tracing.py` (config, 503, timeout,
401, réponse invalide, repli désactivé, même modèle, traçage). Depuis le
correctif D4 du 2026-12-26 ci-dessous, le budget réserve chaque tentative
fournisseur avant son envoi : un repli produit bien une seconde réservation.

**Mode dégradé explicite (2026-12-27).** Le repli `lightning-30b-a3b` reste
activé par défaut comme filet, sans être présenté comme équivalent au
principal. Avec les délais par défaut, un appel logique peut attendre jusqu’à
**150 s** (30 s principal + 120 s repli) ; sur un suivi conversationnel,
l’enchaînement réécriture + trois tentatives d’interprétation peut atteindre
**600 s (10 min)** si tout expire. Pour borner ce délai, désactiver le repli
avec `LLM_FALLBACK_MODEL=""`. Qualité mesurée à ce jour :

| Date | Scénario | Timeout | Résultat |
|---|---|---|---|
| 2026-12-16 | Matrice de suivi complète (36 essais, via repli après 503 du principal) | 120 s | **24/36** (7 clarifications inattendues, 2 décalages faux, 3 ambiguïtés non clarifiées) |
| 2026-12-26 | Même matrice réduite, `lightning` isolé (12 essais) | 30 s | **0/12** (9 clarifications inattendues, 3 timeouts) |
| 2026-12-26 | Chemin de repli réel depuis le principal (4 appels) | 120 s | **4/4** réussis, latences 20,5–74,6 s |

Le repli n’est donc **pas** considéré comme équivalent au principal (36/36
pour `super-vl-120b-a12b` sur la matrice complète post-correctif) : la matrice
complète post-correctif sur `lightning` à 120 s, `converse`, les questions
libres et les conversations multi-tours restent à mesurer avant toute
équivalence.

## Correctif D4 du 2026-12-26 — comptabilité par tentative fournisseur

`OpenAICompatibleLLM` journalise chaque tentative réelle (`last_attempts`) et
expose un garde appelé avant chaque requête réseau. `TracedLLM` réserve un
appel par tentative, puis débite chaque tentative séparément : usage rapporté
par le fournisseur s'il existe (y compris quand le contenu JSON est invalide),
sinon pire cas `BUDGET_WORST_CASE_TOKENS` marqué estimé. Une tentative
principale échouée avant repli est donc comptée et débitée, comme la tentative
de repli. Les spans exposent `model_attempts` (modèle, statut, usage, coût,
erreur) et additionnent usage et coût des tentatives. `/api/usage` et
`/api/stats` reflètent les tentatives réelles : un repli réussi donne
`calls: 2`, un usage rapporté du repli et un pire cas estimé pour l'échec
principal. La réservation avant la seconde tentative empêche l'envoi du repli
quand le plafond d'appels est atteint.

**Durcissement du 2026-12-27 — plafond de tokens préventif.** `reserve_call()`
réserve désormais atomiquement, dans la même transaction `BEGIN IMMEDIATE`,
l'appel et le pire cas `worst_case_tokens` dans une colonne `reserved_tokens`.
Une requête concurrente du même principal est refusée avant le réseau si son
pire cas ne tient pas dans le budget restant, qui inclut déjà les réservations
en cours. `record_tokens()` libère ensuite une réservation de pire cas et ne
débite que l'usage réel ou estimé ; le restant exposé et `tokens_reserved`
reflètent cette régularisation. La date UTC est capturée une seule fois par
opération (`reserve_call`, `record_tokens`, `snapshot`) et réutilisée pour
toutes ses lectures et écritures, y compris si l'opération traverse minuit.
`reserve_call` retourne cette date et `TracedLLM` la repasse à `record_tokens` :
une tentative réservée le 26 et dont la réponse arrive le 27 est régularisée
sur le compteur du 26 (chaque tentative d'un repli garde sa propre date), sans
réservation orpheline ni débit sur le mauvais jour.
Seul un usage rapporté supérieur au pire cas réservé peut encore dépasser le
plafond : il est débité puis signalé par un `429`. Preuves ajoutées :
`tests/test_provider_errors.py` (30 réservations concurrentes du même principal
plafonnées à deux, régularisation libérant le pire cas, date unique par
opération à cheval sur minuit, régularisation explicite sur la date de
réservation),
`tests/test_api_security.py` (blocage avant réseau et avant toute span quand le
pire cas dépasse le restant) et `tests/test_llm_tracing.py` (dépassement d'un
usage rapporté au-delà de la réservation, toutes les tentatives débitées,
chaque tentative d'un repli régularisée sur la date de sa propre réservation
même si minuit est franchi entre les deux).

Les tarifs documentés `LLM_PRICE_INPUT_PER_1M` / `LLM_PRICE_OUTPUT_PER_1M`
sont lus (alias `*_PER_M` conservé) et le repli accepte ses propres tarifs
`LLM_FALLBACK_PRICE_*_PER_1M` ; sans tarif connu pour une tentative, le coût
total de l'appel reste `null`.

Preuves : `tests/test_llm.py` (journal des tentatives, garde avant réseau,
usage conservé sur contenu invalide, variables de tarif),
`tests/test_llm_tracing.py` (repli réussi et échoué, repli bloqué par le
budget d'appels, dépassement de jetons débitant toutes les tentatives, coût par
tentative et tarif de repli absent), `tests/test_api_security.py` (/api/usage,
/api/stats et span avec un repli réel simulé), `tests/test_provider_errors.py`
(réservations concurrentes plafonnées et quotas/ jetons isolés entre
principaux sur SQLite local). Mesure réelle du 2026-12-26 : 4 principaux
concurrents, 1 appel `super-vl` chacun, compteurs isolés et 4/4 réussites (792
jetons rapportés), et un test de charge soutenue multi-principaux
(`tests/test_multi_principal_load.py`, marqueur `llm`, 4 principaux × 4 appels
réels, compteurs et jetons isolés). La documentation officielle NVIDIA indique
un endpoint hébergé gratuit pour le prototypage sans facturation par jeton
(limite indicative 40 rpm) et une licence AI Enterprise en production à partir
de 4 500 USD/GPU/an ; aucun tarif par jeton n’est publié pour ces deux modèles
sur l’endpoint utilisé. **Décision du 2026-12-26** : le coût USD réel est
ignoré sur cet endpoint gratuit ; `cost_usd` reste `null` sans tarif configuré,
sans invention, et D4 est considéré clos sur le périmètre décidé.

## Campagne de fiabilité du 2026-12-26 — nouveaux modèles

Campagne réduite sur les scénarios de suivi temporel : 6 scénarios, 12
formulations, 1 répétition par formulation et par modèle, modèles isolés
(`LLM_FALLBACK_MODEL=""`), timeout par défaut de 30 s, dans deux exécutions
séquentielles. Le harnais `tests/test_followup_stability.py` consigne désormais
les tentatives réelles par appel (`attempts`) et accepte
`FOLLOWUP_REPETITIONS`.

- **Pré-vol** : `nvidia/nemotron-3.5-super-vl-120b-a12b` OK (~1,5 s) ;
  un candidat de repli (pourtant listé par `GET /models`) **HTTP 404** ;
  `nvidia/nemotron-3.5-lightning-30b-a3b` OK (~3,3 s), retenu comme repli.
- **Principal `super-vl-120b-a12b`** : **11/12 corrects**, 0 clarification
  inattendue, 0 timeout ; échec unique sur l’ambiguïté « et celle d’avant ? »
  résolue silencieusement (T4 2016 / T4 2017). 24 tentatives toutes réussies,
  0 réessai, 49 120 jetons rapportés (28 551 entrée / 20 569 sortie), aucun
  usage manquant. Latence par essai : 17,1 s min, 20,4 s médiane, 26,1 s max.
- **`lightning-30b-a3b` à 30 s** : **0/12 corrects**, 9 clarifications
  inattendues, 3 échecs `provider_timeout` ; 43 tentatives dont 34 timeouts et
  9 réussies, 22 réessais, 35 223 jetons rapportés. À 30 s, ce modèle est
  inadapté à la réécriture de suivi ; à 120 s, la campagne du 2026-12-16
  mesurait 24/36 (conditions différentes, pas de comparaison directe).
- **Budget** : le harnais ne passe pas par le budget API ; les 34 timeouts
  auraient été débités au pire cas (278 528 jetons estimés) pour un total de
  313 751 jetons, au-delà du plafond quotidien de 250 000. Aucun tarif USD
  configuré, donc aucun coût USD calculé.
- **Limites** : une seule répétition, aucune mesure de qualité rédactionnelle,
  de `converse`, des questions libres ou des conversations multi-tours ; aucun
  prompt modifié. Détail : [`validation/llm-reliability-2026-12-26.md`](../validation/llm-reliability-2026-12-26.md).

## Correctif et revalidation du 2026-12-26 (avant incrément 5)

- **Délai du repli** : `LLM_FALLBACK_TIMEOUT_S=120` pour le repli,
  `LLM_TIMEOUT_S=30` conservé pour le principal ; les deux tentatives restent
  comptées par D4 (`tests/test_llm.py`).
- **Ambiguïté** : règle explicite dans le prompt `resolve_followup.py` (sans
  unité explicite → `standalone_question: null`) et garde déterministe dans
  `temporal.py` (`celle/celui d’avant` → `ambiguous`) ; tests dans
  `tests/test_temporal.py` et `tests/test_resolve_followup.py`.
- **Campagne courte principal seul** : **12/12 corrects** — 11 essais LLM
  (22 appels, 22 tentatives OK, 0 timeout, 0 réessai, 46 439 jetons rapportés,
  latence médiane 19,1 s par essai) et l’ambiguïté clarifiée sans appel modèle.
- **Repli `lightning` à 120 s** : 4 appels réels via le chemin de repli, 4/4
  réussis, délai 120 s observé sur le repli (30 s sur le principal), 16 278
  jetons rapportés.
- **Charge D4** : 4 principaux concurrents, 4 appels réels réussis, un appel et
  l’usage rapporté par principal, aucun jeton croisé, `tokens_estimated=0`.
- **USD** : source officielle NVIDIA consultée ; endpoint gratuit sans
  facturation par jeton, licence AI Enterprise en production (4 500 USD/GPU/an),
  aucun tarif par jeton publié pour ces modèles ; décision du 2026-12-26 :
  coût USD réel ignoré sur l’endpoint gratuit, D4 clos sur ce périmètre.
  Détail : [`validation/llm-reliability-2026-12-26-fix.md`](../validation/llm-reliability-2026-12-26-fix.md).
- **Matrice complète à 3 répétitions** : principal isolé, **36/36 corrects**
  (33 essais LLM, 66 tentatives OK, 0 timeout, 0 réessai, 140 994 jetons
  rapportés ; 3 clarifications ambiguës déterministes sans appel modèle).
  **Charge soutenue multi-principaux** : `tests/test_multi_principal_load.py`
  (4 principaux × 4 appels réels) : 16/16 réussis, compteurs et jetons isolés.
  Détail : [`validation/temporal-followup-2026-12-26-full.md`](../validation/temporal-followup-2026-12-26-full.md).

## Incrément 5 de visualisation — 2026-12-26

- **Types livrés** : `grouped_bar` et `stacked_bar` validés, produits depuis le
  résultat déjà calculé de `revenue_drivers` (mêmes montants, seau inconnu et
  `others` conservés), adaptés en public multi-séries (2 à 8 séries alignées,
  sans `emphasis`, négatif refusé à l'empilement) et rendus par un renderer
  Recharts dédié chargé en différé.
- **Sélection** : objectifs `composition` → `stacked_bar` et
  `segment_comparison` → `grouped_bar` pour `revenue_drivers` ; `decomposition`
  → `bar` reste le défaut ; complétude obligatoire.
- **API** : `objective` sur `/api/revenue/drivers` et transmission par
  `/api/ask` ; `bar` et `line` inchangés.
- **Frontend** : `MultiSeriesBarChart` (légende, résumé, tableau multi-séries,
  fallback accessible), dispatch `/` et `/drivers`, sélecteur « Vue du
  graphique ».
- **Vérifications du 2026-12-26** : backend **530 passed, 42 skipped, 2 xfailed** ; frontend
  **51 tests passés**, lint et build OK.
- **Validation navigateur du 2026-12-27** : rejouée sur données Olist complètes
  (desktop 1440 px et mobile 432 px, thèmes clair/sombre, sélecteur) ;
  deux correctifs issus de la validation — top Composition borné à 7 (8 séries
  maximum, seau « autres » compris) et ticks de l'axe des abscisses espacés sur
  fenêtre étroite. Captures : `docs/validation/screenshots/chart-v1-increment-5/`.
  Contrôles : backend **532 passed, 42 skipped, 2 xfailed**, frontend
  **51 tests**, lint et build OK.
- Détail, limites et mesures :
  [`validation/chart-v1-increment-5-2026-12-26.md`](../validation/chart-v1-increment-5-2026-12-26.md).

## Suivi temporel — campagne du 2026-12-16

`tests/test_temporal.py` couvre le résolveur déterministe sans réseau (37 tests
passés) : bornes mois/année, franchissement d’année, années bissextiles, durée
conservée, ambiguïtés, conservation des filtres et dimensions, isolation.

La couche repli LLM est mesurée séparément par
`tests/test_followup_stability.py` (`-m llm`) sur 36 essais (matrice contextes
trimestre/mois × décalages trimestre/mois/année + cas ambigu, trois
répétitions). Le 2026-12-16, le modèle principal a répondu HTTP 503 à chaque
appel : tous les essais ont utilisé le repli d’alors
`nvidia/nemotron-3.5-lightning-30b-a3b` via `LLM_FALLBACK_MODEL`. Résultat : **24/36 corrects**, 7 clarifications
inattendues, 2 décalages faux, 3 ambiguïtés résolues sans clarification ;
68 appels sur 73 avec usage rapporté, 268 206 jetons rapportés, latence médiane
112,5 s par essai. Aucun prompt n’a été modifié. Détail, classification des
échecs et limites : [`validation/temporal-followup-2026-12-16.md`](../validation/temporal-followup-2026-12-16.md).
Le suivi par LLM n’est donc pas déclaré stable, et la persistance reste aux
niveaux 1–2.

## Incohérences relevées

Le code et les tests ne permettent pas d’affirmer que le projet possède un
catalogue générique des chemins de jointure, des cardinalités calculées, un
RAG, une évaluation humaine, une authentification d’entreprise ou du SQL généré
contrôlé. Ces éléments sont donc partiels ou planifiés. Les comptes de doublons
et certains constats de qualité Olist cités ailleurs dépendent du jeu complet ;
ils ne sont pas reproduits par la fixture réduite de CI.

L’ancienne roadmap déclarait atteint le critère « une question sur une colonne
non déclarée produit une réponse explicite ». Les tests prouvent l’introspection
métadonnées bornée et le refus de capacités/arguments inconnus, mais aucun test
de référence dédié à cette formulation précise n’a été trouvé. Ce critère reste
à clarifier; le socle d’introspection ne vaut pas preuve d’un Text-to-SQL ou
d’une réponse générale sur toute colonne non exposée.
