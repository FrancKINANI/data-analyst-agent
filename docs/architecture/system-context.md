# Contexte du système — v0.1 (validée)

> **Statut : référence validée le 2026-12-12 par le porteur du projet.** Ce
> document délimite le système : qui l'utilise, quels systèmes externes il touche,
> ce qui est dedans et dehors.

## 1. Acteurs

| Acteur | Rôle | Interaction |
|---|---|---|
| Analyste | pose des questions, conteste une réponse, enchaîne les analyses | interface web / API |
| Décideur | lit un rapport, vérifie la preuve et les limites | interface, export |
| Porteur du projet | valide les définitions métier et les décisions d'architecture | revue documentaire |
| Opérateur | configure la base, les secrets, les accès | variables d'environnement, déploiement |
| Agent de codage (dev-time) | implémente et propose, ne décide pas | dépôt, CI |

L'agent de codage n'est **pas** un acteur du système en production. Il
n'apparaît ici que pour rappeler la frontière de responsabilité : il propose, le
porteur du projet approuve.

## 2. Systèmes externes

| Système | Nature | Données échangées | Confiance |
|---|---|---|---|
| PostgreSQL Olist | source de données | schéma, agrégats, traces SQL | interne, lecture seule |
| Fournisseur LLM (NVIDIA NIM, compatible OpenAI) | service externe | question, prompt système, paramètres extraits | **externe** — minimisation |
| Dépôt documentaire (futur) | source de connaissance | documents, passages cités | **non fiable** — à valider |
| Source PMO (future) | source de données | projets, jalons | interne, à définir |
| GitHub Actions | CI | code, tests | interne au développement |
| Navigateur de l'utilisateur | client | question, réponse, trace | non fiable |

## 3. Diagramme de contexte

```
        Analyste / Décideur
                │  question, validation
                ▼
     ┌─────────────────────────┐        question + prompt        ┌──────────────┐
     │  Enterprise Data        │ ──────────────────────────────▶ │ Fournisseur  │
     │  Intelligence System    │ ◀────────────────────────────── │ LLM externe  │
     │                         │        paramètres / texte       └──────────────┘
     │  expérience             │
     │  orchestration          │        SQL lecture seule        ┌──────────────┐
     │  données + connaissance │ ──────────────────────────────▶ │ PostgreSQL   │
     │  vérification           │ ◀────────────────────────────── │ Olist        │
     └─────────────────────────┘        agrégats, métadonnées    └──────────────┘
                │
                │  documents (futur)          ┌──────────────────┐
                └────────────────────────────▶│ Dépôts           │
                                              │ documentaires    │
                                              └──────────────────┘
```

## 4. Frontières

### Dans le système

- interprétation de la question et validation des paramètres ;
- sélection et exécution des outils analytiques ;
- accès SQL en lecture seule et traçabilité ;
- définitions métier et leur version ;
- mémoire conversationnelle ;
- ingestion et récupération documentaire (à venir) ;
- monitoring des runs et des spans ;
- évaluation de la qualité (à venir).

### Hors du système

- la véracité des données sources (Olist est un jeu public, avec ses anomalies) ;
- les politiques internes de l'entreprise (le système les cite, ne les invente
  pas) ;
- l'identité et l'annuaire (à intégrer, pas à construire) ;
- le rendu final des rapports imprimés ;
- le fournisseur LLM lui-même : il est remplaçable, et son indisponibilité est un
  cas d'erreur, pas une panne du système.

## 5. Hypothèses

1. Une base PostgreSQL accessible en lecture est la source initiale.
2. Un fournisseur LLM compatible OpenAI est disponible ; sans clé, l'API répond
   `503` et le reste du système fonctionne.
3. Un utilisateur peut poser une question en français ou en anglais ; les
   définitions métier restent en anglais pour les identifiants.
4. Le volume documentaire initial est assez petit pour qu'une recherche lexicale
   suffise ; l'index vectoriel n'est pas une hypothèse de départ.
5. Mono-utilisateur en développement ; les permissions multi-utilisateur sont un
   incrément d'entreprise, pas un prérequis du prototype.

## 6. Ce que le contexte impose à l'architecture

- Le LLM est **externe** : ne jamais lui envoyer de secret, de chaîne de
  connexion ou de données non nécessaires.
- Les documents sont **non fiables** : ils ne déclenchent aucune action.
- La base est **la seule source de chiffres** : ni la mémoire, ni les documents.
- L'interface est **non fiable** : toute validation se refait côté serveur.
