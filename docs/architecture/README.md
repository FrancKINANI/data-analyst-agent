# Architecture — guide de lecture

Les documents de ce dossier distinguent le socle actuel, la cible acceptée par
la mission produit du 2026-12-13 et les propositions encore ouvertes. Ils
n'autorisent pas à eux seuls une implémentation : chaque incrément garde ses
critères de sortie et ses décisions d'architecture. L'état opérationnel est
tenu dans `implementation-status.md`.

## Ordre de lecture

| # | Document | Question à laquelle il répond |
|---|---|---|
| 1 | `constitution.md` | Quels principes ratifiés gouvernent le projet, et où sont-ils amendés ? |
| 2 | `../product-vision.md` | Quel produit et quels parcours sont visés ? |
| 3 | `repository-audit-2026-12-13.md` | Que démontre le dépôt, qu'est-ce qui est obsolète ou ouvert ? |
| 4 | `implementation-status.md` | Quel est le statut réel, avec code, tests, limites et date de vérification ? |
| 5 | `system-context.md` | Qui utilise le système, quels systèmes externes, quelles frontières ? |
| 6 | `system-architecture.md` | Quelles couches, quels composants, quels invariants ? |
| 7 | `component-responsibilities.md` | Que fait chaque composant, que ne doit-il pas faire ? |
| 8 | `data-flows.md` | Comment une question devient une réponse prouvée, et comment le travail reprend ? |
| 9 | `trust-boundaries.md` | Qu'est-ce qui est fiable, qu'est-ce qui ne l'est pas, et où l'approbation est requise ? |
| 10 | `../security.md` | Quelles protections sont opérationnelles et quelles limites demeurent ? |
| 11 | `../../specs/001-enterprise-data-agent/data-model.md` | Quels liens conceptuels et quelles données font autorité ? |
| 12 | `architecture-roadmap.md` | Dans quel ordre construire, avec quels critères de sortie ? |
| 13 | `adr-review.md` | Quelles décisions sont ratifiées, historiques ou encore ouvertes ? |
| 14 | `data-context-and-relationships.md` | Comment décrire le schéma, les grains, les jointures, la multiplication des lignes et la provenance ? |
| 15 | `mgh-note.md` | MGH change-t-elle ADR-005 ou l'orchestration actuelle ? (note non normative) |
| 16 | `multi-agent-roles-note.md` | Quels modèles pour quels rôles si un pipeline multi-agents était envisagé ? (hypothèse non normative) |
| 17 | `../capabilities.md` | Quelles capacités peuvent être choisies aujourd'hui, et comment en ajouter une ? |
| 18 | `../validation/e2e-2026-12-13.md` | Qu'a mesuré la campagne réelle, quels défauts (D1–D5, N1–N6) restent ouverts ? |
| 19 | `../validation/llm-reliability-2026-12-26.md` | Que valent les nouveaux modèles par défaut sur les suivis temporels, et quel repli est utilisable ? |

## Légende des statuts

| Statut | Sens |
|---|---|
| `implemented / livré` | existe et possède des preuves appropriées; voir le statut exact dans le registre |
| `partial / partiel` | existe incomplètement; la limite est documentée |
| `planned / prévu` | conçu, non construit |
| `proposition` | soumis à validation, non approuvé |

## Règle

Un document d'architecture décrit des responsabilités et des frontières. Il ne
choisit pas une technologie à la place d'un ADR, et il ne transforme pas une
proposition en décision. Les points ouverts sont listés dans `adr-review.md`.
Les statuts publiés ailleurs doivent rester cohérents avec
`implementation-status.md`.

## Tenue à jour

La documentation se met à jour **dans le même changement que le code**, pas
après coup. Concrètement : `tasks.md` pour l'avancement, ce dossier et
`implementation-status.md` pour le statut et sa date, le document de domaine
concerné pour le comportement, un ADR pour toute décision structurante, et
`specs/001-enterprise-data-agent/plan.md` seulement si le périmètre ou le
séquencement change. Un document qui décrit un état ancien porte une bannière
historique datée et un pointeur vers la référence courante, comme `plan.md`.
