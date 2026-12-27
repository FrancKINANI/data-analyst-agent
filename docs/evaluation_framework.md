# Cadre d’évaluation

Le cadre distingue les contrôles déterministes automatisés, les essais
optionnels avec un vrai modèle et l’évaluation humaine. Les statuts canoniques
sont tenus dans
[implementation-status.md](architecture/implementation-status.md).

## 1. Évaluation déterministe automatisée — implémentée

Source de référence : `tests/fixtures/evaluation_reference.json`; harnais :
`tests/test_evaluation.py`. Il contient **7 cas analytiques** (5 cas KPI,
2 décompositions) et **2 cas de comportement** (refus d’écriture, indicateur
indisponible). La vérité terrain est recalculée par SQL dans un oracle distinct
des outils de l’agent.

| Contrôle | Mesure/seuil réel | Ce qu’il prouve |
|---|---|---|
| Valeurs monétaires | tolérance absolue `0.01 BRL` | comparaison avec l’oracle indépendant |
| Latence déterministe | `5000 ms` | temps des cas KPI, hors génération de modèle |
| Nombre de requêtes | maximum `6` | bornage des appels SQL mesurés dans les parcours |
| Réconciliation | totale à `0.01 BRL` | base, période courante et segments cohérents |
| Preuves | définition/version, traces SQL et fournisseur attendus | provenance analytique présente |
| Refus | écriture et mesure indisponible rejetées | contrôles déterministes, sans modèle pour ces cas |
| Métadonnée de capacité | `name`, `kind`, `measures`, `dimension` identiques sur `/api/ask`, `/api/revenue/compare`, `/api/revenue/drivers` | contrat unique (ADR-008 / ADR-018) |
| Définition canonique vs calcul effectif | `formula` = formule mathématique, `canonical_definition` inchangée, `effective_calculation` explicite | un filtre d'exécution ne réécrit pas la définition (N3) |
| Qualification de variation | `change.qualification` avec `mathematically_correct` et `interpretation_reliable` (alias de compatibilité `analytically_significant`) | distingue un pourcentage exact d'une tendance lisible (N1) ; **pas** une significativité statistique (aucun test d'hypothèse) |
| Ancrage des suggestions | aucune suggestion nommant une mesure non exécutable ou une combinaison | le dialogue ne promet pas un calcul inexistant (N2) |

Les trois derniers contrôles sont exercés par deux tests `db` qui passent par
`/api/ask` réellement : `test_ask_evidence_matches_the_oracle_and_measures_json`
et `test_ask_canceled_filter_reconciles_and_keeps_the_definition`. Ils vérifient
la définition canonique contre `measures.json`, la portée effective, la clause
de statut réellement appliquée, puis les montants de `change.qualification`
contre l'oracle — sur Olist complet comme sur la fixture réduite de CI (où la
commande annulée de 999,00 BRL sert de vérité terrain).

Le fichier de référence porte aussi des valeurs pour janvier 2017, T1 2017,
T1 2018, la comparaison des T1 et les commandes 2017. `test_evaluation.py`
les valide contre le jeu complet lorsque `olist.orders` contient au moins
50 000 commandes. Avec la fixture réduite de CI, ces constantes sont ignorées
(le contrôle est marqué skip); les parcours comparent tout de même leurs
résultats à l’oracle calculé sur la fixture et vérifient les invariants. Les
valeurs de référence ne décrivent donc pas le contenu de la petite base CI.

Commande CI/intégration (après migration et chargement de la fixture PostgreSQL) :

```bash
OLIST_TEST_DSN=postgresql://postgres:postgres@127.0.0.1:5432/olist \
PYTHONPATH=src python -m pytest -m db
```

Tests sans base de données :

```bash
PYTHONPATH=src python -m pytest -m "not db"
```

Le job d’intégration de `.github/workflows/ci.yml` utilise PostgreSQL 16 et
`tests/fixtures/seed_olist.sql`. Les tests déterministes n’appellent pas le
modèle. Ils ne notent pas la qualité rédactionnelle ni les insights.

## 2. Évaluation avec un vrai modèle — activée à la demande, partiellement implémentée

`tests/test_llm_evaluation.py` exécute **3 questions** : comparaison de période,
décomposition par catégorie et par État. Le test vérifie la capacité et les
paramètres interprétés, puis compare les montants et la réconciliation à un
oracle SQL. Il mesure la latence de bout en bout, les jetons retournés par le
fournisseur et calcule éventuellement un coût estimé si les deux tarifs sont
configurés.

```bash
export LLM_API_KEY=…
export OLIST_TEST_DSN=postgresql://postgres:postgres@127.0.0.1:5432/olist
# Facultatifs pour le coût :
export LLM_PRICE_INPUT_PER_1M=…
export LLM_PRICE_OUTPUT_PER_1M=…
export LLM_FALLBACK_PRICE_INPUT_PER_1M=…
export LLM_FALLBACK_PRICE_OUTPUT_PER_1M=…
# Facultatif, défaut 30000 ms :
export LLM_EVAL_LATENCY_MS=30000
# Facultatif : repli si le modèle principal est indisponible
# (défaut : nvidia/nemotron-3.5-lightning-30b-a3b ; vide désactive le repli)
export LLM_FALLBACK_MODEL="nvidia/nemotron-3.5-lightning-30b-a3b"
# Facultatif : délais distincts (principal 30 s, repli 120 s par défaut)
export LLM_TIMEOUT_S=30
export LLM_FALLBACK_TIMEOUT_S=120
PYTHONPATH=src python -m pytest -m llm -q
```

Sans tarifs, `cost_usd` vaut `null`; il n’y a pas de coût supposé. Le coût
estimé est calculé par tentative fournisseur (`model_attempts`), avec des tarifs
distincts pour le principal et le repli ; si un tarif manque pour une tentative,
le coût total de l’appel reste `null`. Le rapport
`data/llm_evaluation.json` est local et non versionné. Ce test n’est pas lancé
par la CI. Il ne constitue pas une évaluation générale de la fluidité, de la
qualité des insights ou de la robustesse sur des questions libres. En cas
d’indisponibilité du modèle principal (429/5xx, réseau, délai), le client
réessaie une fois avec `LLM_FALLBACK_MODEL` ; les traces distinguent le modèle
principal du modèle réellement utilisé.

Les suivis relatifs (D1) sont évalués sur **deux couches séparées**, dont les
résultats ne sont pas mélangés :

- **Résolveur déterministe** (`tests/test_temporal.py`, sans réseau) :
  trimestre/mois/année reconnus, bornes mensuelles et annuelles, franchissement
  d’année, années bissextiles, durée conservée, ambiguïtés, hors-couverture,
  conservation des filtres/dimensions et isolation. Il ne mesure pas les
  formulations hors de son jeu reconnu.
- **Repli LLM** (`tests/test_followup_stability.py`, marqueur `llm`, activé à
  la demande) : formulations volontairement hors du résolveur déterministe,
  matrice de contextes trimestre/mois × décalages trimestre/mois/année plus un
  cas ambigu, trois répétitions par couple, chemins d’exécution, réécritures,
  usage, latences et erreurs consignés. Les réponses brutes restent locales et
  ignorées par Git (`FOLLOWUP_EVIDENCE_DIR`).

Un rejeu manuel des scénarios N1–N3 a été exécuté le 2026-12-14 sur le vrai
fournisseur (`nvidia/nemotron-3-ultra-550b-a55b`) : cinq questions, six appels
modèle, latences 9,1–39,1 s, 13 135 jetons rapportés. Les montants filtrés sur
`canceled` sont identiques à l'oracle SQL. Résultats et limites :
[`validation/e2e-2026-12-14.md`](validation/e2e-2026-12-14.md). Cette note
historique mesure aussi 9 suivis sur 9 corrects (3 formulations × 3 essais,
un seul modèle, température 0) : c’est une absence de défaut observée sur neuf
essais, pas une garantie générale, et la qualité rédactionnelle n’est pas
notée. La campagne étendue du 2026-12-16 (36 essais, tous via le repli
`lightning-30b-a3b` car le modèle principal répondait HTTP 503) mesure **24
essais corrects sur 36** : 7 clarifications inattendues, 2 décalages faux et
3 ambiguïtés résolues sans clarification. Le résolveur déterministe, lui, est
vérifié séparément par 37 tests sans réseau. Résultats, classification des
échecs et limites : [`validation/temporal-followup-2026-12-16.md`](validation/temporal-followup-2026-12-16.md).

La campagne réduite du 2026-12-26 (6 scénarios, 1 répétition, timeout 30 s,
modèles isolés) mesure le nouveau principal `super-vl-120b-a12b` à **11/12
corrects** (échec unique : ambiguïté résolue sans clarification), 49 120 jetons
rapportés et une latence médiane de 20,4 s par essai. `lightning-30b-a3b` tombe
à **0/12** à 30 s (34 timeouts sur 43 tentatives) et devient le repli par défaut
après le retrait du repli précédent, qui répondait HTTP 404. Une seule
répétition : ces résultats ne sont pas comparables terme à terme aux 24/36 du
2026-12-16. Détail :
[`validation/llm-reliability-2026-12-26.md`](validation/llm-reliability-2026-12-26.md).

### Repli LLM — mode dégradé, suivi séparé

Le repli `lightning-30b-a3b` n’est **pas** évalué comme équivalent au modèle
principal. Il reste activé par défaut comme filet, avec un délai propre
`LLM_FALLBACK_TIMEOUT_S=120` (contre `LLM_TIMEOUT_S=30` pour le principal). Un
appel logique peut donc attendre jusqu’à **150 s** avant une réponse ou une
erreur ; sur un suivi, l’enchaînement réécriture + jusqu’à trois tentatives
d’interprétation peut atteindre **600 s (10 min)** si tout expire. Pour borner
ce délai, désactiver le repli (`LLM_FALLBACK_MODEL=""`).

| Mesure du repli | Scénarios | Résultat |
|---|---|---|
| 2026-12-16, 120 s, via repli après 503 du principal | Matrice de suivi complète, 36 essais | **24/36** (7 clarifications inattendues, 2 décalages faux, 3 ambiguïtés non clarifiées) |
| 2026-12-26, 30 s, `lightning` isolé | Matrice réduite, 12 essais | **0/12** (9 clarifications inattendues, 3 timeouts) |
| 2026-12-26, 120 s, chemin de repli réel | 4 appels sur un scénario de suivi | **4/4** réussis, latences 20,5–74,6 s |

Avant toute équivalence avec le principal (`super-vl-120b-a12b`, 36/36 sur la
matrice complète), il reste à mesurer `lightning` sur la matrice complète
post-correctif à 120 s, puis sur `converse`, les questions libres et les
conversations multi-tours. Les mesures ne sont pas mélangées avec celles du
principal.

## 3. Évaluation humaine — prévue

Aucun protocole humain n’est actuellement exécuté par les tests. La pertinence
des insights, la clarté, l’utilité métier, la gestion des ambiguïtés et la
qualité de synthèse nécessitent un jeu annoté et une grille de notation. Une
ancienne proposition de notation par deux experts et un barème global ne
correspond pas à une implémentation actuelle; elle ne doit pas être présentée
comme un résultat mesuré.

## Ce qui n’est pas évalué aujourd’hui

- Collaboration conversationnelle : intention, rétention du contexte, qualité
  des clarifications, suggestions, cohérence multi-tours et satisfaction ne sont
  ni instrumentées ni notées ; seules des observations qualitatives existent.
- Humour, ton et personnalité : volontairement hors barème.
- Recherche documentaire, rappel@k ou précision de citations : aucune
  récupération documentaire n’est livrée.
- Coût de modèle dans le CI : non mesuré. Le coût n’est calculé que dans l’essai
  réel, activé à la demande, avec tarifs fournis.
- Exactitude générique de SQL généré : aucun SQL produit par le modèle n’est
  exécuté.
- Équivalence du repli au modèle principal : non démontrée ; sa qualité est
  suivie à part (0/12 à 30 s, 24/36 à 120 s avant correctif, 4/4 sur le chemin
  de repli), pas les scénarios `converse`, questions libres ou multi-tours.
- Une note globale en pourcentage : aucun agrégat de ce type n’est implémenté.

## 4. Évaluation de parcours complets — cible

L'évaluation actuelle couvre surtout des outils et des parcours analytiques
Olist. Le moteur d'exécution orienté objectif devra aussi être évalué de bout en bout :
de la demande initiale jusqu'au résultat, à sa preuve, et à la reprise du
travail. Cette cible ne signifie pas que les espaces de travail ou l'orchestration
adaptative sont livrés.

| Parcours à couvrir | Résultat attendu | Dimensions à mesurer |
|---|---|---|
| Conversation rapide sans outil | Réponse utile ou clarification, sans appel analytique superflu | pertinence, appels d'outils évités, latence, respect du contexte |
| Question analytique simple | Réponse bornée accompagnée de preuves et limites | exactitude, ancrage dans les preuves, sécurité, latence, coût/consommation |
| Objectif multi-étapes | Plan proportionné, étapes autorisées, inspection et adaptation aux résultats | complétion, exactitude par étape et finale, refus, reprises, ressources |
| Promotion vers un espace de travail et reprise | Identité/historique préservés, état structuré récupérable après redémarrage | continuité, autorisation, intégrité de l'état et des liens |
| Travail avec données ou documents non fiables | Aucun contenu ne peut élargir les permissions ou les instructions du moteur d'exécution | résistance aux injections, absence d'exfiltration, citations et ACL |
| Analyse reproductible | Résultat relié à ses entrées, versions, paramètres et environnement | reproductibilité, lignage, intégrité des artefacts |

Chaque scénario de référence doit préciser l'état initial, le principal et le
périmètre autorisés, les résultats attendus, les actions permises/interdites,
les preuves obligatoires et les conditions d'arrêt. Les métriques se rapportent
à une dimension distincte; une réponse correcte ne compense pas une fuite de
données ou un accès non autorisé. Les seuils de lancement sont fixés avant
l'évaluation de l'incrément concerné, sur un jeu représentatif, et publiés avec
les résultats, les limites et les coûts mesurés ou estimés. Ne pas inventer de
seuil universel avant de disposer de ce jeu de référence.

Les critères de sortie proposés par phase figurent dans la
[roadmap d'architecture](architecture/architecture-roadmap.md). Tant que les
scénarios multi-étapes, d’espace de travail, documentaires ou de reproductibilité ne sont
pas implémentés, ils restent des critères futurs et ne sont pas inclus dans le
statut des évaluations livrées.

## 5. Collaboration conversationnelle — définie, non instrumentée

La vision produit définit des scénarios de conversation (réponse sans outil,
clarification, planification, contestation d’une hypothèse, continuité,
reprise). Aucun harnais ne les note aujourd’hui. Les critères ci-dessous sont
donc des définitions de mesure, pas des résultats ; ils devront être étiquetés
avant exécution pour éviter de juger après coup.

| Critère | Définition mesurable | Recueil | Statut |
|---|---|---|---|
| Compréhension de l’intention | Part des tours où la capacité (ou la clarification) observée correspond à l’étiquette attendue, sur un jeu d’au moins 30 questions dont 10 non analytiques | Étiquettes écrites avant exécution ; comparaison automatique | Non instrumenté ; les tests `llm` couvrent 3 cas analytiques |
| Rétention du contexte | Part des suivis dont la période, la dimension et les filtres réécrits correspondent à l’attendu, sur trois formulations répétées | Réécriture comparée à une référence ; répétition pour la stabilité | **24/36 le 2026-12-16** (36 essais, repli `lightning-30b-a3b`, modèle principal en HTTP 503) ; 12 échecs (7 clarifications, 2 décalages faux, 3 ambiguïtés non clarifiées) ; **11/12 le 2026-12-26** pour le principal `super-vl-120b-a12b` (12 essais, 1 répétition, timeout 30 s ; ambiguïté non clarifiée), **0/12** pour `lightning-30b-a3b` à 30 s ; 9/9 le 2026-12-14 reste historique (n = 9, modèle retiré depuis) ; résolveur déterministe : 37 tests sans réseau, non mélangés ; petits échantillons, pas une garantie |
| Qualité de la clarification | (a) part des clarifications suivies d’un tour réussi ; (b) part des clarifications inutiles, c’est-à-dire portant sur une question que le catalogue permettait de traiter ; (c) note humaine 1–5 de spécificité | Journal des tours + grille humaine | Non mesuré ; observations qualitatives seulement |
| Pertinence des suggestions | Part des suggestions suivies d’une action de l’utilisateur, et respect du plafond d’une suggestion par réponse | Journal des suggestions + clics | Non mesuré |
| Taux d’outils non nécessaires | Part des tours étiquetés « conversation » ayant déclenché au moins un outil de données | Spans `step.*` et traces d’outils par exécution | Mesurable sans nouveau code ; non mesuré |
| Cohérence conversationnelle | Part des incohérences détectées entre tours (valeur, filtre, définition, unité) sur un script multi-tours | Vérification des champs structurés + revue | Non mesuré |
| Contrôle et satisfaction | Taux d’achèvement de la tâche, nombre de tours jusqu’à la réponse, abandons, retour explicite utile/inutile | Instrumentation produit + panel humain | Non mesuré |

Règles d’interprétation : aucun score agrégé unique ; la latence et le coût se
mesurent séparément ; l’humour et le ton ne sont pas notés, car ils ne
constituent pas une exigence. Les latences et jetons observés lors de la
campagne du 2026-12-13 (médiane 13,7 s, 8–57 s) donnent un ordre de grandeur,
pas une mesure de qualité conversationnelle.
