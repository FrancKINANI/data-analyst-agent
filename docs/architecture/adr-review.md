# Revue des ADR — v0.1 (proposition)

> **Statut : revue soumise au porteur du projet (2026-12-11).** Cette revue ne
> ratifie rien. Elle distingue les décisions solides, les écarts constatés et les
> révisions proposées. Une proposition n'est pas une décision approuvée.

## 1. Méthode

Chaque ADR a été confronté à trois sources : le code réel, les tests, et les
autres documents. Une décision est jugée :

- **solide** : cohérente avec le code et les autres décisions ;
- **écart** : la décision est bonne mais le document ou le code ne la respecte
  pas ;
- **révision proposée** : la décision elle-même mérite de changer.

## 2. Synthèse

| ADR | Sujet | Évaluation | Action |
|---|---|---|---|
| 001 | Vision et périmètre | solide | préciser « SQL validé » = outils ou niveau 2 |
| 002 | Problème et contraintes | solide | ajouter la connaissance documentaire aux contraintes |
| 003 | Multi-agent | **révision proposée** | orchestration modulaire, agent optionnel |
| 004 | Découverte du schéma | **révision proposée** | séparer registre et introspection |
| 005 | SQL : génération, validation | **révision proposée** | trois niveaux, conditions d'activation |
| 006 | Contrat agent ↔ outils | solide | — |
| 007 | Erreurs et tentatives | solide | — |
| 008 | Format des réponses | **écart** | l'API ne suit pas encore le format cible |
| 009 | Cœur générique et packs | solide | décision la plus structurante du dépôt |
| 010 | Interface Next.js / FastAPI | solide | non implémentée, statut à garder explicite |
| 011 | Orchestration et observabilité maison | solide | — |
| 012 | Rendu déclaratif | solide | non implémenté |
| 013 | Conversation augmentée | **révision de périmètre proposée** | séparer mémoire, données, documents |
| 014 | Monitoring maison | solide | `parent_id` non propagé (documenté) |

## 3. Détail des révisions proposées

### ADR-003 — le multi-agent n'est plus une cible

La décision initiale fait du multi-agent un objectif produit, tout en admettant
que les seuils qui le justifieraient ne sont pas mesurés. C'est une contradiction
interne : on ne peut pas décider d'une architecture en reconnaissant l'absence
des preuves qui la motivent.

La révision proposée conserve l'orchestration modulaire et les étapes
indépendantes, mais conditionne le découpage en agents à des seuils (erreur de
routage, complexité de planification, besoin de vérification indépendante,
latence, coût). Voir la section « Révision proposée » d'ADR-003.

### ADR-004 — deux mécanismes, pas un

L'ADR annonce une découverte dynamique, puis conclut que la découverte est
déclarative. Les deux sont vrais, mais pour deux problèmes différents : le
registre dit ce que le système a le droit de connaître ; l'introspection dit ce
qui existe réellement. La révision formalise la séparation et les garanties de
l'outil d'introspection.

### ADR-005 — trois niveaux, six conditions

Les outils prédéfinis restent la base. Le SQL généré n'est ni interdit ni ouvert :
il est conditionné. Six exigences sont posées (AST, rôle dédié, bornes, tests
adverses, évaluation, approbation). Tant qu'elles ne sont pas réunies, une
question hors outils reçoit une réponse honnête.

### ADR-013 — mémoire, données, documents

Le document mélangeait la mémoire du dialogue et un futur RAG documentaire. La
révision distingue trois récupérations et pose la règle : un document est une
donnée non fiable, jamais une instruction, et jamais une source de chiffre.

## 4. Écarts constatés et corrections

| Écart | Correction |
|---|---|
| Constitution marquée « ratification en attente » alors que le projet a évolué | proposition 0.2.0, **statut toujours en attente** |
| Constitution : « aucun code avant validation » alors que du code existe | clause remplacée par « tests avant fonctionnalité » |
| `plan.md` : « aucun code applicatif », « aucun framework de test » | en-tête historique ajouté ; l'état réel est ailleurs |
| `spec.md` FR-010 : multi-agent « cible d'architecture » | requalifié en option conditionnée |
| `README.md` : « implémentation ultérieure » | remplacé par l'état réel et le renvoi à `docs/architecture/` |
| `KPI_definitions.md` : marge brute et retours présentés comme officiels | statuts `unavailable`, formules fautives documentées |
| `security.md` : « aucun LLM branché » | corrigé : LLM branché, injection partiellement traitée |

## 5. Écart non corrigé : ADR-008

Le format cible d'ADR-008 décrit `evidence` comme un objet (indicateur, formule,
grain, tables, colonnes) et des champs `charts` / `visualization`. L'API actuelle
expose :

- `evidence` = liste de traces SQL ;
- `result` = `{base, current, change}` ;
- pas de `visualization`.

Deux options, à trancher par le porteur du projet :

1. **aligner l'API sur ADR-008** (plus riche, plus coûteux) ;
2. **mettre à jour ADR-008** pour décrire le format réel et marquer les champs
   cible comme prévus.

En attendant, aucun des deux n'est fait : le document reste un contrat cible, et
l'écart est documenté ici plutôt que masqué.

## 6. Ce qui reste à décider

| Sujet | Décision attendue |
|---|---|
| ADR-003 | approuver ou rejeter l'orchestration modulaire |
| ADR-004 | approuver la séparation registre / introspection |
| ADR-005 | approuver les six conditions du niveau 2 |
| ADR-013 | approuver la séparation mémoire / données / documents |
| Constitution 0.2.0 | ratifier ou amender |
| Architecture cible | valider `system-architecture.md` |
| Roadmap | valider l'ordre, notamment semantic layer avant knowledge |
| ADR-008 | choisir entre aligner l'API ou le document |

Tant que ces points ne sont pas tranchés, les documents concernés portent la
mention « proposition ». L'agent ne les présente pas comme approuvés.
