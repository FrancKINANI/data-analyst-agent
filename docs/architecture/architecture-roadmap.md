# Roadmap d'architecture — v0.1 (validée)

> **Statut : roadmap validée le 2026-12-12 par le porteur du projet.** Les
> incréments organisent des capacités, pas des versions logicielles. Aucun
> engagement de date. L'ordre peut évoluer si une dépendance ou une décision
> change, avec une révision documentée.

## 1. Règle de séquencement

Un incrément n'est « terminé » que si :

- ses critères de sortie sont vérifiés sur des données réelles quand il touche la
  base ;
- ses tests sont dans la CI ;
- sa documentation indique ce qui reste partiel ;
- aucune couche basse n'a été rendue dépendante de l'interface.

Les incréments peuvent avancer en parallèle **si leurs dépendances sont
satisfaites**. Ils ne se valent pas : la fiabilité des chiffres prime sur la
couverture fonctionnelle.

## 2. Les incréments

| # | Capacité | Résultat attendu | Statut |
|---|---|---|---|
| 0 | Fondation | pipeline Olist, PostgreSQL, cœur, API, orchestration, tests, CI | **livré** |
| 1 | PostgreSQL Query Agent | exploration contrôlée du schéma et interrogation fiable de la base | **livré** — introspection, catalogue fermé sélectionnable |
| 2 | Enterprise Knowledge | ingestion documentaire et recherche contextuelle citée | **prévu** |
| 3 | Semantic Layer | définitions métier exécutables et versionnées | **livré** — registre versionné, mesures, dimensions, prompt dérivé |
| 4 | Analytical Engine | analyses avancées, décomposition, visualisations déclaratives | **livré** — décomposition US2, réconciliation, ADR-012 |
| 5 | Verification & Evaluation | contrôle systématique des réponses et régression mesurée | **livré** — oracle SQL, seuils CI, jeu de référence |
| 6 | Interface complète | application Next.js, monitoring, états d'erreur | **prévu** |
| 7 | Enterprise Readiness | permissions, multi-sources, gouvernance, déploiement | **prévu** |

### Incrément 0 — Fondation (livré)

Pipeline Olist, modèle PostgreSQL, cœur générique, garde-fous, US1, API, mémoire
conversationnelle, spans, registre sémantique, introspection bornée, 186 tests,
CI 3.12/3.13 + intégration PostgreSQL.

Critères de sortie : atteints. Limites assumées : découverte déclarative,
linter lexical, pas de rôle PostgreSQL dédié.

### Incrément 1 — PostgreSQL Query Agent (**livré**)

**Objectif** : répondre de façon contrôlée à des questions qui dépassent les
outils actuels, sans ouvrir du SQL libre.

Périmètre :

1. **Introspection de schéma** : outil borné (tables, colonnes, types, clés,
   commentaires), limité aux sources autorisées par le registre (ADR-004).
2. **Sélection de capacité** : exposer au modèle la liste des mesures, outils et
   dimensions disponibles ; refuser proprement ce qui n'existe pas.
3. **Niveau 2 SQL** : uniquement après les six conditions d'ADR-005 (AST, rôle
   dédié, bornes, tests adverses, évaluation, approbation).
4. **Question hors couverture** : réponse honnête ou clarification, jamais un
   chiffre approximatif.

Critères de sortie : **atteints**

- une question sur une colonne non déclarée produit une réponse explicite ;
- l'introspection ne lit aucune ligne métier ;
- une tentative d'écriture est refusée par au moins deux barrières ;
- le jeu de questions de référence couvre les cas couverts et non couverts.

**Livré le 2026-12-12** : `core/introspection.py` et `GET /api/sources/{id}/schema`
(colonnes, types, clés, commentaires, tables autorisées seulement, plafond et
troncature visibles, aucune ligne métier), puis `core/capabilities.py` :
l'introspection est une **capacité sélectionnable par le modèle**, avec catalogue
fermé et arguments validés. **Restent à faire (hors incrément 1)** : le catalogue
enrichi avec cache et l'estimation de coût avant lecture.

Dépendances : aucune (peut démarrer maintenant). Risque principal : élargir
l'accès sans rôle PostgreSQL dédié.

### Incrément 2 — Enterprise Knowledge (prévu)

**Objectif** : retrouver une information documentaire et la citer, sans la
confondre avec un chiffre.

Périmètre : ingestion (PDF, DOCX, XLSX, Markdown), extraction, découpage,
métadonnées, index, recherche, citations, versions, permissions de lecture.
Voir `docs/knowledge/document-ingestion.md` et `retrieval-strategy.md`.

Critères de sortie :

- chaque affirmation documentaire porte `doc_id`, version et section ;
- un document contradictoire est signalé, pas arbitré en silence ;
- un contenu hostile dans un document ne déclenche aucun outil ;
- la recherche est évaluée (rappel@k, précision des citations) sur un corpus de
  référence.

Dépendances : semantic layer pour distinguer définition et document ; décision
sur l'index (lexical d'abord). Risque : un RAG sans évaluation donne une fausse
confiance.

### Incrément 3 — Semantic Layer (**livré**)

**Objectif** : une définition exécutable par indicateur, une seule source de
vérité, un statut honnête.

Périmètre : registre versionné des mesures (formule, grain, filtres, colonnes
requises, unité, statut, propriétaire), génération du contexte de prompt,
validation à l'exécution, exposition dans `/api/metrics`, tests de cohérence.

Critères de sortie : **atteints**

- un indicateur sans données est `unavailable` et l'agent le dit ;
- `average_ticket` est soit validé et outillé, soit clairement non disponible ;
- aucun indicateur n'est défini à deux endroits ;
- une réponse cite la version de la définition utilisée.

**Livré le 2026-12-12** : `packs/olist/measures.json` (source unique),
`core/semantic.py` (validation, version, statut, alias, cohérence),
`GET /api/metrics` complet, prompt dérivé du registre, refus explicite des
indicateurs non `implemented`, version citée dans la réponse, sélection de
capacité côté modèle (`core/capabilities.py`), et **SQL dérivé des définitions**
(`packs/olist/sql.py`) : formule, colonnes, filtres de statut et colonne
temporelle viennent du registre, et **dimensions versionnées**
(`dimensions.json` : catégorie, État). **Restent à faire (hors incrément 3)** :
le branchement du catalogue documentaire.

Dépendances : aucune sur les documents. **Recommandation de séquencement** :
traiter cet incrément **avant** l'incrément 2, car il conditionne la fiabilité de
toutes les réponses chiffrées et ne dépend pas du corpus documentaire.

### Incrément 4 — Analytical Engine (**livré**)

**Objectif** : décomposer une variation et produire des visualisations
déclaratives.

Périmètre : US2 (catégories, États), contribution à la variation, réconciliation
au centime avec le total de période, gestion des catégories non traduites,
spécifications de graphiques rendues par l'interface (ADR-012).

Critères de sortie : **atteints**

- la somme des contributions égale la variation totale à la tolérance définie ;
- les catégories inconnues sont visibles, pas supprimées ;
- un graphique ne repose sur aucun code exécuté.

**Livré le 2026-12-12** : décomposition par catégorie et par État
(`analysis/revenue_drivers.py`, `workflows/revenue_drivers.py`,
`POST /api/revenue/drivers`), sur les mois complets, contributions triées,
seau inconnu conservé, réconciliation au centime vérifiée sur données réelles.
**Restent à faire (hors incrément 4)** : ADR-012 (visualisations déclaratives)
et la sélection de cette capacité par le modèle.

Dépendances : semantic layer (définitions et dimensions), query agent (données fiables).

### Incrément 5 — Verification & Evaluation (**livré**)

**Objectif** : mesurer la qualité au lieu de l'espérer.

Périmètre : jeu de questions de référence, résultats attendus, évaluation des
7 dimensions (`docs/evaluation_framework.md`), groundedness, latence, coût,
tests de régression, tests adverses, seuils bloquants en CI.

Critères de sortie : **atteints**

- chaque réponse du jeu de référence est comparée à une vérité terrain ;
- une régression de justesse ou de latence fait échouer la CI ;
- les limites connues sont des tests `xfail(strict=True)`, pas des commentaires.

**Livré le 2026-12-12** : `tests/fixtures/evaluation_reference.json` (7 cas
KPI/US2, 2 cas de comportement), oracle SQL indépendant, tolérances à 0,01 BRL,
seuils de latence et de nombre de requêtes bloquants en CI. **Restent à faire (hors incrément 5)** : la
notation experte d'« insight quality » et le coût en tokens, non mesurés.

Dépendances : incréments 1, 3, 4. Peut démarrer dès l'incrément 1 sur un
sous-ensemble.

### Incrément 6 — Interface complète (prévu)

**Objectif** : rendre visible ce que l'agent fait, y compris ses doutes.

Périmètre : application Next.js, assistant, tableau de bord, monitoring (runs,
spans, coûts), états `idle` / `loading` / `empty` / `error` / `truncated`,
affichage de la progression (l'interprétation réelle prend ~13 s).

Critères de sortie :

- aucune valeur calculée côté client ;
- la trace et les limites sont accessibles pour chaque réponse ;
- un échec est lisible sans consulter les journaux serveur.

Dépendances : API stable (incréments 1–5). **Ne pas construire avant** que les
capacités affichées existent : une interface sur un agent mono-question fige une
UI jetable.

### Incrément 7 — Enterprise Readiness (prévu)

**Objectif** : passer d'un prototype local à un système exploitable.

Périmètre : rôle PostgreSQL dédié, OIDC et sessions de déploiement, permissions
documentaires, multi-sources, sauvegardes, TLS et audit complet. L'identité API
statique locale, l'isolation des conversations et les budgets de requêtes sont
livrés par ADR-015 ; ils ne remplacent pas une fédération d'identité.

Critères de sortie :

- aucun accès avec un rôle d'administration ;
- une permission refusée est traçable ;
- le déploiement est reproductible ;
- les secrets ne transitent par aucun artefact.

Dépendances : incréments 1–6.

## 3. Jalons de décision

| Jalon | Question | Preuve exigée avant de poursuivre |
|---|---|---|
| J1 — SQL niveau 2 | Peut-on ouvrir du SQL généré ? | 6 conditions d'ADR-005 + tests adverses verts |
| J2 — RAG | Faut-il un index documentaire ? | corpus réel + jeu de questions + mesure de rappel |
| J3 — Multi-agent | Faut-il découper en agents ? | seuils d'ADR-003 atteints (routage, latence, coût) |
| J4 — Frontend | L'interface a-t-elle assez de capacités à montrer ? | incréments 1, 3, 4 utilisables de bout en bout |
| J5 — Multi-domaine | Le cœur tient-il sans Olist ? | un second pack (PMO) sans modification de `core/` |

## 4. Ce qui n'est pas planifié ici

- Choix d'un fournisseur d'embeddings ou d'une base vectorielle.
- Multi-tenant, facturation, SLA.
- Connecteurs autres que PostgreSQL.
- Applications mobiles.

## 5. Risques de séquencement

| Risque | Effet | Mitigation |
|---|---|---|
| Construire l'interface trop tôt | UI figée sur un agent mono-question | jalon J4 |
| Ouvrir le SQL avant le rôle dédié | surface d'attaque inutile | jalon J1 |
| Ajouter le RAG sans corpus | récupération non évaluable | jalon J2 |
| Multiplier les agents | latence et coût sans gain prouvé | jalon J3 |
| Laisser le catalogue KPI dériver | réponses fausses présentées comme officielles | statut dans `KPI_definitions.md` |
