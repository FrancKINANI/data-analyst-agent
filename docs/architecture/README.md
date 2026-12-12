# Architecture — guide de lecture

> Les documents de ce dossier ont été **validés le 2026-12-12** par le porteur du
> projet comme référence de la cible. Ils n'autorisent pas à eux seuls une
> implémentation : chaque incrément garde ses critères de sortie et ses jalons de
> décision.

## Ordre de lecture

| # | Document | Question à laquelle il répond |
|---|---|---|
| 1 | `system-context.md` | Qui utilise le système, quels systèmes externes, quelles frontières ? |
| 2 | `system-architecture.md` | Quelles couches, quels composants, quels invariants ? |
| 3 | `component-responsibilities.md` | Que fait chaque composant, que ne doit-il pas faire ? |
| 4 | `data-flows.md` | Comment une question devient une réponse prouvée ? |
| 5 | `trust-boundaries.md` | Qu'est-ce qui est fiable, qu'est-ce qui ne l'est pas ? |
| 6 | `architecture-roadmap.md` | Dans quel ordre construire, avec quels critères de sortie ? |
| 7 | `adr-review.md` | Quelles décisions tiennent, lesquelles sont révisées ? |
| 8 | `mgh-note.md` | MGH change-t-elle ADR-005 ou l'orchestration actuelle ? (note non normative) |
| 9 | `../capabilities.md` | Quelles capacités le modèle peut-il choisir, et comment en ajouter une ? |

## Légende des statuts

| Statut | Sens |
|---|---|
| `livré` | existe, testé, utilisé |
| `partiel` | existe incomplètement ; la limite est connue |
| `prévu` | conçu, non construit |
| `proposition` | soumis à validation, non approuvé (aucun document actuel) |

## Règle

Un document d'architecture décrit des responsabilités et des frontières. Il ne
choisit pas une technologie à la place d'un ADR, et il ne transforme pas une
proposition en décision. Les points ouverts sont listés dans `adr-review.md`.
