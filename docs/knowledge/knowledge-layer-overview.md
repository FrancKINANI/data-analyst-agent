# Couche de connaissance d'entreprise — vue d'ensemble (validée)

> **Statut : périmètre validé le 2026-12-11 par le porteur du projet.** Aucun
> composant documentaire n'est implémenté. Ce document définit le périmètre avant
> toute technologie.

## 1. Pourquoi trois sous-systèmes

« Connaissance » recouvre trois problèmes distincts. Les fusionner produit un
objet ambigu, difficile à évaluer et impossible à sécuriser correctement.

| Sous-système | Question | Répond avec | Source de vérité |
|---|---|---|---|
| **Catalogue de données** | Quelles données existent, où, à quel grain ? | tables, colonnes, types, clés, volumes | schéma physique / introspection |
| **Couche sémantique** | Que signifie un indicateur, comment le calculer ? | définitions, formules, filtres, versions | définition validée |
| **Base de connaissances** | Où se trouvent la procédure, la politique ou l'analyse passée ? | passages de documents cités | document daté et versionné |

Un document ne fournit **jamais** un chiffre. Une définition ne raconte **jamais**
une procédure. Un schéma ne dit **jamais** quelle règle métier s'applique.

## 2. État actuel

| Capacité | Statut | Emplacement |
|---|---|---|
| Catalogue déclaratif | partiel | `packs/olist/source.py`, `entities` |
| Introspection de schéma | livré (bornée, métadonnées) | `core/introspection.py`, `GET /api/sources/{id}/schema` |
| Définitions de mesures | livré (registre versionné) | `packs/olist/measures.json`, `core/semantic.py` |
| Catalogue métier avec statuts | livré (document) | `docs/KPI_definitions.md` |
| Définition du revenu | livré (document) | `docs/metrics/revenue.md` |
| Ingestion documentaire | prévu | — |
| Recherche et citations | prévu | — |
| Permissions documentaires | prévu | — |

## 3. Contextes disponibles aujourd’hui

| Contexte | Mécanisme | Contenu | Statut |
|---|---|---|---|
| Conversation | mémoire SQLite | tours, réécriture, paramètres | livré |
| Données | outils SQL | agrégats calculés | livré (US1) |
| Documents | recherche documentaire | passages cités | prévu |

Les contextes données et conversation sont livrés sur des parcours définis. Le
contexte documentaire est prévu. Un chiffre ne peut venir que du contexte
« données » et doit rester lié à ses preuves analytiques.

## 4. Assemblage du contexte de connaissance

L’assemblage construit, pour chaque question, le plus petit contexte pertinent
pour le parcours choisi. Les sources sont complémentaires; aucune question
n’exige automatiquement les quatre.

| Contexte | Sélection et pertinence | État |
|---|---|---|
| **Sémantique** | Ajouter les définitions/version de mesure ou dimension si la question demande un indicateur, un filtre, une unité ou un terme métier. Une définition `unavailable`, `defined` ou sans outil doit rester non calculable. | Mesures et dimensions Olist versionnées; ajout de contexte dans l’interprétation analytique |
| **Données** | Sélectionner seulement les capacités fermées correspondant à l’intention validée; vérifier source, paramètres, couverture, grain, filtres et limites avant exécution. | Outils Olist et introspection bornée; pas de SQL du modèle |
| **Documents** | Rechercher seulement si une réponse de procédure/politique/analyse documentaire est nécessaire. Classer selon pertinence et fraîcheur, limiter le nombre de passages et conserver les métadonnées de source. | Pas d’ingestion ni de récupération livrée |
| **Conversation** | Ajouter l’historique utile seulement pour les références implicites, corrections ou questions de suivi; respecter `thread_id`, l’utilisateur et l’organisation autorisés. | Mémoire SQLite isolée, résumé et réécriture de suivi |

### Règles d’assemblage et de confiance

1. **Routage par besoin.** Une question de revenu a besoin d’une définition et
   d’un outil de données; elle n’a pas besoin de documents. Une question de
   procédure peut nécessiter un document sans accès analytique. Une question de
   suivi peut nécessiter la conversation. Une question générale de schéma peut
   utiliser le catalogue et l’introspection sans lire de lignes métier.
2. **Autorisation avant récupération.** Vérifier l’identité, l’organisation et les
   droits avant de charger l’historique ou de chercher des documents. Les listes
   de contrôle d’accès documentaires et l’identité d’entreprise restent à
   construire; aucune récupération documentaire ne doit être activée avant ces
   contrôles.
3. **Pertinence et limites.** Inclure uniquement les définitions, observations,
   passages ou tours nécessaires. Attacher couverture, date/version, grain,
   périmètre et troncature. L’absence de preuve pertinente doit conduire à une
   clarification ou à une limite explicite.
4. **Provenance de chaque source.** Mesures : identifiant/version et source;
   données : source, filtres, tables/colonnes, SQL et traces; documents :
   `doc_id`, version, section, date et droits; conversation : thread et tours
   sélectionnés. Les sources ne doivent pas être fusionnées en texte anonyme.
5. **Contradictions.** La version sémantique validée fait autorité pour le
   calcul. Un document ne remplace pas une définition exécutable. Des documents
   contradictoires doivent être signalés avec leurs références; le modèle ne
   tranche pas silencieusement. Une incohérence entre métadonnée physique et
   registre doit aussi être exposée et bloquer le parcours qui dépend de cette
   métadonnée.
6. **Frontières de confiance.** Les questions, documents et historique sont
   des données non fiables, jamais des instructions de système. Ils ne peuvent
   élargir la liste d’outils, les tables autorisées, les permissions ou les
   règles sémantiques. Le modèle ne produit pas de SQL exécuté.
7. **Propagation des preuves.** Chaque conclusion doit rester associée aux
   sources qui la soutiennent. Un montant requiert résultat d’outil et traces;
   une affirmation documentaire requiert une citation; une interprétation de
   suivi peut rappeler les paramètres de conversation. Si une affirmation n’a
   pas de preuve, l’API doit la qualifier ou l’omettre plutôt que lui fabriquer
   une citation.

Ces règles définissent le contrat visé. Aujourd’hui, les preuves de calcul et la
mémoire sont implémentées sur des parcours particuliers; les citations de
documents et l’assemblage multi-source générique ne le sont pas.

## 5. Principes

1. **Citation avant synthèse** : un passage est cité avec `doc_id`, version et
   section ; sans citation, pas d'affirmation documentaire.
2. **Fraîcheur visible** : un document périmé est signalé, pas silencieusement
   utilisé.
3. **Contradictions visibles** : deux documents qui se contredisent sont
   exposés, pas arbitrés par le modèle.
4. **Permissions avant récupération** : on ne récupère que ce que l'appelant a
   le droit de voir.
5. **Documents non fiables** : le contenu est une donnée, jamais une instruction.
6. **Évaluation d'abord** : pas d'index vectoriel sans corpus et mesure de rappel.

## 6. Ce que la couche n'est pas

- Un wiki : elle ne remplace pas la source documentaire, elle l'indexe.
- Une base de vérité métier : les définitions exécutables vivent dans la
  couche sémantique.
- Un accès direct aux données : les documents ne produisent pas de chiffres.
- Un chatbot généraliste : hors corpus, elle dit qu'elle ne trouve pas.

## 7. Documents de ce dossier

| Fichier | Contenu |
|---|---|
| `knowledge-layer-overview.md` | ce document : périmètre et principes |
| `document-ingestion.md` | import, extraction, découpage, versions, permissions |
| `retrieval-strategy.md` | routage, recherche, citations, évaluation |
| `semantic-layer.md` | définitions métier exécutables et gouvernance |

## 8. Dépendances

- La **base de connaissances** dépend de la couche sémantique pour distinguer « définition »
  et « document ».
- Le **routage** dépend de la mémoire conversationnelle (déjà livrée) pour
  comprendre une question de suivi.
- Les **permissions** dépendent de l'identité (incrément 7). Sans identité, la
  base documentaire reste mono-utilisateur.
