# Revue des ADR — v0.2 (validée)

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
| 010 | Interface Next.js / FastAPI | solide | frontend partiel, routes API livrées |
| 011 | Orchestration et observabilité maison | solide | — |
| 012 | Rendu déclaratif | solide | spécifications graphiques simples livrées; couverture partielle |
| 013 | Conversation augmentée | **révision ratifiée** | mémoire, données, documents séparés |
| 014 | Monitoring maison | solide | `parent_id` non propagé (limite connue) |

## 3. Révisions ratifiées

### ADR-003 — le multi-agent n'est plus une cible

La décision initiale faisait du multi-agent un objectif produit tout en admettant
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
| `plan.md` : « aucun code applicatif », « aucun framework de test » | en-tête historique ; l'état réel est dans le README |
| `spec.md` FR-010 : multi-agent « cible d'architecture » | requalifié en option conditionnée |
| `README.md` : « implémentation ultérieure », prochaine étape frontend | état réel et revue d'architecture d'abord |
| `KPI_definitions.md` : marge brute et retours « officiels » | statuts `unavailable`, formules fautives documentées |
| `security.md` : « aucun LLM branché » | corrigé : LLM branché, injection partiellement traitée |
| `tasks.md` : « 128 tests » | corrigé à 157 |

## 5. ADR-008 — décision et alignement

Le porteur du projet a tranché : **le format d'ADR-008 est nécessaire** à la
traçabilité (FR-006), au badge de preuve de l'interface et au critère
« groundedness » du framework d'évaluation. L'option retenue est donc d'aligner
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

## 6. Ce qui reste à décider

Aucune ratification bloquante. Les décisions restantes sont des choix
d'implémentation, à traiter au moment de l'incrément concerné :

| Sujet | Décision attendue | Jalon |
|---|---|---|
| Gouvernance du semantic layer | processus métier de validation et propriété durable | incrément 3 (registre JSON et validation technique livrés) |
| Activation du SQL généré | les six conditions d'ADR-005 | J1 |
| Index documentaire | lexical d'abord, embeddings après mesure | J2 |
| Découpage en agents | seuils d'ADR-003 | J3 |
| Frontend | après les capacités 1, 3 et 4 | J4 |
| Second domaine | pack PMO sans toucher au cœur | J5 |

Tant qu'une décision n'est pas prise, le document concerné le dit explicitement.
L'agent ne transforme pas une proposition en décision approuvée.
