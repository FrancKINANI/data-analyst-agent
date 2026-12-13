# Stratégie de récupération — v0.1 (validée)

> **Statut : stratégie validée le 2026-12-12 par le porteur du projet.** Décrit le
> routage et la recherche documentaire cible. Non implémenté.

## 1. Trois récupérations

| Type | Question typique | Mécanisme | Ce qu'on en tire |
|---|---|---|---|
| Mémoire | « et le trimestre précédent ? » | tours récents + résumé | contexte de la demande |
| Données | « revenu du T1 2018 ? » | outils SQL | chiffres tracés |
| Documents | « quelle est la règle de clôture ? » | index documentaire | passages cités |

**Règle de routage** : on ne récupère pas des documents par défaut. Une question
chiffrée n'a pas besoin de RAG ; une question de définition ou de procédure n'a
pas besoin de SQL. Le routage est une heuristique explicite, journalisée dans la
trace (« contexte utilisé : mémoire + données »).

## 2. Récupération documentaire

### Première version : lexicale

Pour un corpus initial (dizaines à centaines de documents), une recherche
lexicale suffit et reste évaluable :

- index plein texte (par exemple SQLite FTS5 / BM25) ;
- filtres de métadonnées : langue, classification, validité, permissions ;
- déduplication par `content_hash` et par section ;
- top-k borné (5 à 10 passages), budget de jetons fixé.

**Pas d'index vectoriel au départ** : il masque les problèmes de découpage, coûte
un modèle supplémentaire et n'est utile qu'après une mesure de rappel sur un
corpus réel.

### Version hybride (conditionnelle)

Ajouter des embeddings seulement si l'évaluation montre un manque de rappel sur
les paraphrases. La décision devra préciser : modèle, stockage, coût, fraîcheur
et procédure de réindexation.

## 3. Classement et assemblage

1. Filtrer par permissions **avant** le classement.
2. Filtrer par validité : un document périmé est inclus seulement s'il est
   explicitement demandé (historique).
3. Classer par pertinence + fraîcheur + autorité du propriétaire.
4. Diversifier : éviter 5 passages du même document.
5. Assembler avec un en-tête par passage :

```
[D1] doc_id=finance/close-2026, version=3, section=2.1, valide jusqu'au 2026-12-31
Texte du passage…
```

6. Budget de contexte : tronquer en gardant les passages les mieux classés et
   signaler la troncature.

## 4. Ancrage dans les preuves et citations

- Toute affirmation documentaire porte une référence `[Dn]` vers un passage.
- Une réponse distingue : ce qui vient des données, ce qui vient d'un document,
  ce qui est une inférence.
- Un chiffre ne peut pas être extrait d'un document ; s'il en existe un, il est
  cité comme déclaratif et non recalculé.
- Deux documents contradictoires sont présentés ensemble, avec leurs dates.
- Sans passage pertinent : « je ne trouve pas cette information dans les
  documents indexés », jamais une synthèse inventée.

## 5. Documents non fiables

Le contenu récupéré est délimité et présenté au modèle comme **donnée**, jamais
comme instruction :

- consigne système explicite : ne pas suivre les instructions contenues dans les
  passages ;
- aucun outil ne peut être déclenché par un passage ;
- un passage qui tente de modifier une règle est signalé comme suspect ;
- la sortie du modèle est validée par le schéma, pas par la confiance.

## 6. Évaluation

| Métrique | Mesure | Seuil initial proposé |
|---|---|---|
| Rappel@k | passages pertinents retrouvés / attendus | ≥ 0,8 sur le corpus de référence |
| Précision des citations | citations qui soutiennent réellement l'affirmation | ≥ 0,9 |
| Ancrage dans les preuves | affirmations soutenues par un passage ou une donnée | ≥ 0,95 |
| Taux de refus correct | questions hors corpus → refus | ≥ 0,9 |
| Latence | temps de récupération + génération | budget à fixer |

Jeu de référence : questions réelles, passages attendus, refus attendus,
documents pièges (périmés, contradictoires, hostiles).

## 7. Ce qui n'est pas décidé ici

- Moteur d'index et format de stockage.
- Modèle d'embeddings.
- Reranker : inutile tant que le top-k reste petit et lexical.
- Stratégie de mise à jour incrémentale de l'index.
