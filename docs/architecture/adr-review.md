# Revue des ADR — v0.2 (historique) et décisions ultérieures

> **Statut : revue validée le 2026-12-12 par le porteur du projet.** Les
> révisions d'ADR-003, 004, 005 et 013 sont ratifiées. L'écart ADR-008 est
> corrigé : l'API a été alignée sur le contrat. Cette revue ne crée ni
> n'approuve aucune décision nouvelle ; elle constate l'état et liste ce qui
> reste à construire. Les statuts canoniques sont dans
> [`implementation-status.md`](implementation-status.md).

## 1. Méthode

Chaque ADR a été confronté à trois sources : le code réel, les tests, et les
autres documents. Une décision est jugée :

- **solide** : cohérente avec le code et les autres décisions ;
- **écart** : la décision est bonne mais le document ou le code ne la respecte
  pas ;
- **révision ratifiée** : la décision a changé, avec l'accord du porteur du
  projet.

## 2. Synthèse

| ADR | Sujet | Évaluation | Action |
|---|---|---|---|
| 001 | Vision et périmètre | solide | préciser « SQL validé » = outils ou niveau 2 |
| 002 | Problème et contraintes | solide | ajouter la connaissance documentaire aux contraintes |
| 003 | Orchestration | **révision ratifiée** | orchestration modulaire, agent optionnel |
| 004 | Découverte du schéma | **révision ratifiée** | registre et introspection séparés |
| 005 | SQL : génération, validation | **révision ratifiée** | trois niveaux, conditions d'activation |
| 006 | Contrat agent ↔ outils | solide | — |
| 007 | Erreurs et tentatives | solide | — |
| 008 | Format des réponses | **écart corrigé** | API alignée sur le contrat |
| 009 | Cœur générique et packs | solide | décision la plus structurante du dépôt |
| 010 | Interface Next.js / FastAPI | solide | interface frontale partielle, routes API livrées |
| 011 | Orchestration et observabilité maison | solide | — |
| 012 | Rendu déclaratif | solide | spécifications graphiques simples livrées; couverture partielle |
| 013 | Conversation augmentée | **révision ratifiée** | mémoire, données, documents séparés |
| 014 | Supervision maison | solide | `parent_id` non propagé (limite connue) |
| 015 | Identité API, isolation des locataires et relais navigateur | solide | principal unique par requête, jeton local ; OIDC et rôles métier restent à construire |
| 016 | Espace conversationnel de science des données | accepté comme direction cible 2026-12-13 | étend le périmètre produit; aucun espace de travail n’est présenté comme livré |
| 017 | Exécution contrôlée de travaux de science des données | accepté comme frontière cible 2026-12-13 | bac à sable, artefacts et apprentissage automatique restent planifiés |
| 018 | Registre des capacités et `kind=conversation` | accepté 2026-12-14 | formalise un type déjà présent ; typage et métadonnée testés sur les trois endpoints |
| 019 | Visualisation déclarative versionnée et séparation agent / analytique / rendu | accepté 2026-12-16 | amende ADR-012 ; contrat `chart/v1`, sélection backend, Recharts conditionnel au spike et à la parité ; incréments 1 et 2 livrés le 2026-12-16 (contrat, validateur, adaptateur, producteurs migrés, politique déterministe de sélection `bar` seulement) ; incrément 3 livré le 2026-12-23 (renderer Recharts de `bar` chargé en différé, parité, accessibilité) ; incrément 4 livré le 2026-12-25 (type `line` de bout en bout, preuve générique de complétude, recommandation indicative, renderer Recharts `line` chargé en différé) ; incrément 5 livré le 2026-12-26 (types `grouped_bar`/`stacked_bar` depuis `revenue_drivers`, objectifs explicites, renderer multi-séries chargé en différé) ; autres types non implémentés |

## 3. Révisions ratifiées

### ADR-003 — le recours à plusieurs agents n'est plus une cible

La décision initiale faisait du recours à plusieurs agents un objectif produit tout en admettant
que les seuils qui le justifieraient n'étaient pas mesurés. C'était une
contradiction interne.

La révision ratifiée conserve l'orchestration modulaire et les étapes
indépendantes, mais conditionne le découpage en agents à des seuils mesurés :
erreur de routage, complexité de planification, besoin de vérification
indépendante, latence, coût.

### ADR-004 — deux mécanismes, pas un

Le registre dit ce que le système a le droit de connaître. L'introspection dit ce
qui existe réellement dans une source autorisée. Tous deux sont livrés :
l'introspection est un outil distinct, borné (métadonnées seulement, tables
autorisées, plafond et troncature visibles).

### ADR-005 — trois niveaux, six conditions

Les outils prédéfinis restent la base. Le SQL généré n'est ni interdit ni ouvert :
il est conditionné. Six exigences sont posées (validation syntaxique, rôle dédié,
bornes, tests adverses, évaluation, approbation). Tant qu'elles ne sont pas
réunies, une question hors outils reçoit une réponse honnête.

### ADR-013 — mémoire, données, documents

Trois récupérations distinctes, trois sources différentes : la mémoire fournit le
contexte du dialogue, les outils fournissent les chiffres, les documents
fournissent des passages cités. Un document est une donnée non fiable, jamais une
instruction, et jamais une source de chiffre.

## 4. Écarts corrigés

| Écart | Correction |
|---|---|
| Constitution marquée « ratification en attente » | 0.2.0 **ratifiée le 2026-12-12** |
| Constitution : « aucun code avant validation » | clause remplacée par « tests avant fonctionnalité » |
| `plan.md` : « aucun code applicatif », « aucun cadre de test » | en-tête historique ; l'état réel est dans le README |
| `spec.md` FR-010 : recours à plusieurs agents « cible d'architecture » | requalifié en option conditionnée |
| `README.md` : « implémentation ultérieure », prochaine étape de l’interface frontale | état réel et revue d'architecture d'abord |
| `KPI_definitions.md` : marge brute et retours « officiels » | statuts `unavailable`, formules fautives documentées |
| `security.md` : « aucun LLM branché » | corrigé : LLM branché, injection partiellement traitée |
| `tasks.md` : « 128 tests » | corrigé à 157 |

## 5. ADR-008 — décision et alignement

Le porteur du projet a tranché : **le format d'ADR-008 est nécessaire** à la
traçabilité (FR-006), au badge de preuve de l'interface et au critère
« ancrage dans les preuves » du cadre d'évaluation. L'option retenue est donc d'aligner
l'API, pas de réduire le contrat.

Changements appliqués à `POST /api/ask` :

| Champ | Avant | Après |
|---|---|---|
| `evidence` | liste de traces SQL | objet : `indicator`, `formula`, `grain`, `tables_used`, `columns_used`, `filters_applied`, `sql_query`, `limitations` |
| `result` | `{base, current, change}` | `{valeur_principale, unite, valeurs_annexes}` ; les anciennes valeurs sont dans `valeurs_annexes` |
| `trace` | `{steps}` | `{tool, input, execution_time_ms, row_count, tools, steps}` |
| `limitations_globales` | liste d'avertissements | objet : `hors_couverture`, `donnees_manquantes`, `hypotheses` |
| `charts`, `visualization` | absents | présents; une spécification de graphique est renvoyée quand le parcours en produit une |

Le rendu déclaratif simple existe dans `core/visualizations.py` et les
composants web. Il reste partiel : un champ `visualization` peut légitimement
rester `null` lorsqu'un parcours ne fournit pas de graphique. Voir le statut
canonique pour les limites et preuves.

## 6. Décisions encore ouvertes — état au 2026-12-13

La revue v0.2 ci-dessus est un relevé historique, pas la liste actuelle des
jalons. Les décisions ci-dessous restent des choix d'implémentation; aucune ne
doit être transformée en engagement ou capacité livrée sans ADR ou validation
appropriée.

| Sujet | Décision attendue | Quand la trancher |
|---|---|---|
| Persistance de production et migrations | moteur, stratégie de migration, sauvegarde, chiffrement et reprise | avant l’espace de travail en production |
| Rétention, export et suppression | durées, propagation aux index/artefacts, contrôles utilisateur, obligations légales | avant stockage durable multi-utilisateur |
| Identité et partage | fournisseur OIDC, rôles des espaces de travail, modèle multi-organisation et délégations | avant toute collaboration ou exposition externe |
| Exécution Python | technologie du processus de travail et du bac à sable, dépendances, quotas, isolation réseau et fichiers | avant la phase de science des données |
| Stockage d'artefacts | serveur dorsal, quotas, versions, ACL et effacement | avant la persistance de gros résultats |
| Corpus documentaire et récupération | sources, ACL, critères de fraîcheur, banc d’essai lexical et seuils | lorsqu'un cas d'usage documentaire est identifié |
| Contrat de visualisation | registre de schémas, compatibilité du moteur de rendu et de l’API, types d'artefacts | avant l'extension au-delà des graphes actuels |
| Seuils d'évaluation de parcours | jeu représentatif et critères de lancement par risque | avant activation de chaque nouvelle capacité |
| SQL généré / orchestration apprise | exigences d'ADR-005 et expérience mesurée; aucun relâchement implicite | seulement si un besoin et des preuves le justifient |

Le [rapport d'audit](repository-audit-2026-12-13.md) consigne les questions et
risques associés. La [roadmap](architecture-roadmap.md) ordonne les décisions
par dépendance.

## 7. Décisions ultérieures — 2026-12-13

La revue v0.2 ci-dessus conserve son historique de ratification au 2026-12-12.
ADR-016 fait évoluer la vision produit: conversation générale et espace de travail sont
deux expériences de premier rang, la conversation peut être promue explicitement,
et l'agent est un moteur de raisonnement contrôlé, pas uniquement un routeur fermé.
ADR-017 distingue l'exécution Python analytique isolée du rendu déclaratif
ADR-012. Ces décisions ne marquent aucune capacité comme implémentée.

Le 2026-12-16, ADR-019 amende ADR-012 sans la remplacer : le rendu reste
déclaratif et sans code généré, avec un contrat `chart/v1` validé côté serveur,
une sélection finale déterministe et un renderer Recharts conditionné au spike
et aux tests de parité. Le spike est consigné dans
[`validation/recharts-spike-2026-12-16.md`](../validation/recharts-spike-2026-12-16.md) ;
le plan est dans [`visualization-plan.md`](visualization-plan.md). L'incrément
1 (contrat interne `chart/v1`, validateur, adaptateur, producteurs migrés) et
l'incrément 2 (sélection déterministe) sont livrés le 2026-12-16 ; l'incrément
3 (renderer Recharts de `bar` chargé en différé, enveloppe accessible, tableau
alternatif, audit d'accessibilité et mesures de bundle) est livré le
2026-12-23, preuve dans
[`validation/chart-v1-increment-3-2026-12-23.md`](../validation/chart-v1-increment-3-2026-12-23.md) ;
l'incrément 4 (type `line` de bout en bout : parcours `revenue_evolution` sur la
série existante de `get_monthly_revenue`, preuve structurée générique de
complétude, recommandation indicative, renderer Recharts `line` chargé en
différé) est livré le 2026-12-25, preuve dans
[`validation/chart-v1-increment-4-2026-12-25.md`](../validation/chart-v1-increment-4-2026-12-25.md) ;
l'incrément 5 (types `grouped_bar` et `stacked_bar` de bout en bout depuis
`revenue_drivers`, objectifs `composition`/`segment_comparison`, renderer
Recharts multi-séries chargé en différé) est livré le 2026-12-26, preuve dans
[`validation/chart-v1-increment-5-2026-12-26.md`](../validation/chart-v1-increment-5-2026-12-26.md).
Les autres types (histogramme, nuage, boîte à moustaches, heatmap) restent non
implémentés.

Les principes techniques antérieurs restent applicables lorsqu'ils ne sont pas
supersédés: PostgreSQL Olist en lecture seule, couche sémantique versionnée,
architecture modulaire, isolation des principaux (ADR-015), supervision et
preuves. ADR-001 est historique sur le périmètre global, ADR-013 décrit le
prototype de mémoire, et `plan.md` / `tasks.md` restent des documents du premier
incrément. Le statut actuel et la cible sont canoniquement séparés dans
`implementation-status.md` et `architecture-roadmap.md`.

## 8. Corrections documentaires — 2026-12-14

Ces corrections ne rouvrent aucune décision et ne ratifient rien. Elles
suppriment des affirmations devenues fausses et consignent ce qui reste à
trancher.

| Document | Écart constaté | Correction appliquée |
|---|---|---|
| `docs/capabilities.md` | « trois types » alors que `KINDS` en compte quatre depuis l'ajout de `conversation` | table et règle mises à jour ; la formalisation de ce quatrième type, encore en attente à cette date, est ensuite assurée par ADR-018 (2026-12-14) |
| `docs/capabilities.md` | `converse` absent du catalogue livré | ligne ajoutée avec le type `conversation` |
| `implementation-status.md` | « persistance des conversations » présentée comme acquise | scindée en quatre niveaux : écriture serveur, lecture API, liste/reprise dans l'interface, cycle de vie |
| `repository-audit-2026-12-13.md` | périmètre annoncé aux ADR-001 à ADR-015 | étendu aux ADR-016 et ADR-017; commit audité, contrôles exécutés et non-exécutés ajoutés |
| `docs/validation/e2e-2026-12-13.md` | répertoire de preuves brutes présenté comme conservé | requalifié : non archivé, le rapport fait trace |
| ADR-008 | exemple de message de couverture « sept 2016 — août 2018 » | non modifié : texte illustratif; la couverture effective est lue dans `schema.py` (`2016-09-04` → `2018-10-17`) et le champ `capability` n'est pas défini par l'ADR (constat N6) |

ADR-008 reste donc le contrat de forme; les deux points ouverts sont l'ajout ou
le retrait de `capability` (N6) et la qualification de la formule quand un
`status_filter` est fourni (N3). **Ces deux points ont depuis été traités par la
feature 003 (2026-12-14)** : `capability` est uniformisé sur `/api/ask`,
`/api/revenue/compare` et `/api/revenue/drivers`, et la définition canonique est
séparée du calcul effectif (`canonical_definition`, `effective_calculation`).
Voir [`implementation-status.md`](implementation-status.md) et
[`validation/e2e-2026-12-14.md`](../validation/e2e-2026-12-14.md).
