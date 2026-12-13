# Expérience : planification bornée contre routage fixe

**Statut** : protocole d'évaluation, **non implémenté**. Aucun code de
planificateur n'existe. Ce document décrit ce qu'il faudrait mesurer avant
d'ouvrir un ADR, conformément à `docs/architecture/mgh-note.md` (section 6).

**Question** : sur les questions analytiques de référence, un plan choisi par le
modèle dans un espace fermé améliore-t-il la complétion de tâche sans dégrader la
justesse ni dépasser le budget de latence et de coût ?

---

## 1. Ce qui est comparé

| Bras | Description | État |
|---|---|---|
| **A — routage fixe** | Comportement actuel : une capacité choisie dans le JSON d'interprétation, puis un parcours dédié | existe |
| **B — planification bornée** | Le modèle choisit une **séquence** de 1 à 3 étapes dans le même catalogue d'outils | à construire pour l'expérience |

Le modèle, la base, les prompts de domaine et les seuils sont identiques entre A
et B. Seule la liberté de composition change.

## 2. Espace de plans autorisé

Aucun SQL, aucun outil nouveau, aucune récursion.

```
Plan := [Étape]                      # 1 à 3 étapes
Étape := {
  "capability": "revenue_comparison" | "revenue_drivers" | "order_count",
  "arguments": { ... }               # mêmes validateurs que le tour simple
}
```

Règles bloquantes :

- une capacité hors catalogue → plan refusé **avant** toute connexion ;
- un argument non déclaré, une période hors couverture, un statut ou une
  dimension inconnus → plan refusé ;
- une étape dont le résultat est nécessaire à la suivante doit le déclarer
  explicitement (`depends_on`) ; pas de dépendance implicite ;
- le plan complet est persisté dans `RunState` et visible dans l’écran de supervision ;
- la réponse finale cite chaque étape, son SQL et sa durée ;
- si une étape échoue, le run s'arrête avec l'erreur de l'étape, sans exécuter
  les suivantes ;
- aucun paramètre produit par une étape ne peut devenir une chaîne SQL : les
  valeurs restent des paramètres validés.

## 3. Jeu de questions

Le jeu de référence (`tests/fixtures/evaluation_reference.json`) contient les
questions à un seul parcours. Pour cette expérience, ajouter **quatre questions
qui exigent une composition**, sans changer les dix existantes :

| # | Question | Composition attendue | Pourquoi A échoue |
|---|---|---|---|
| C1 | « Combien de commandes en 2017, et quelle part du revenu cela représente-t-il par commande ? » | `order_count` + `revenue_comparison` (même période) | une seule capacité par tour |
| C2 | « Compare le T1 2017 et le T1 2018, puis décompose la variation par catégorie. » | comparaison + décomposition | deux parcours nécessaires |
| C3 | « Quelle catégorie explique le plus la hausse, et quel État domine dans cette catégorie ? » | décomposition catégorie + décomposition État | le second axe dépend du premier |
| C4 | « Combien de commandes livrées au T2 2017, et comment se répartissent-elles par État ? » | `order_count` + décomposition | filtre + axe dans la même demande |

Les questions C1–C4 sont écrites avant l'expérience et ne sont pas modifiées
après avoir vu les résultats.

## 4. Mesures

Chaque exécution produit, pour chaque bras :

| Métrique | Source | Seuil de décision |
|---|---|---|
| Complétion de tâche | revue binaire sur les 14 questions | B gagne ≥ 1 question, aucune régression |
| Exactitude des indicateurs | oracle SQL indépendant, tolérance 0,01 BRL | écart nul sur les cas de référence |
| Latence p95 | spans `run`, 10 exécutions par question | ≤ A + 5 s |
| Jetons / coût | `usage` fournisseur + tarifs, si fournis | surcoût chiffré et accepté |
| Refus corrects | cas d'écriture, indicateur indisponible, plan invalide | 100 %, aucune régression |
| Plan invalide | journal du validateur | refusé avant exécution |
| Traçabilité | réponse + écran de supervision | chaque étape a un outil, du SQL, une durée et un nombre de lignes |

**Mesure de la complétion** : deux relecteurs notent chaque réponse
`complète / partielle / échouée` sans connaître le bras. Le désaccord se règle
par discussion, pas par moyenne.

## 5. Procédure

1. Geler le prompt, les modèles et la version du jeu de référence.
2. Exécuter le bras A sur les 14 questions, 10 fois chacune (variabilité).
3. Construire le planificateur B derrière un drapeau, sans modifier les parcours
   existants ; exécuter les mêmes 14 × 10.
4. Rejouer les cas de comportement dangereux sur B : écriture, table inconnue,
   plan à 4 étapes, étape inconnue, dépendance cyclique, argument non déclaré.
5. Comparer les métriques ; consigner les échecs avec la trace complète.
6. Décider : conserver A, ou ouvrir un ADR « planification bornée ».

**Coût** : 280 exécutions, dont 2 appels modèle par exécution au plus. Ne pas
lancer sans clé ni budget explicite ; le harnais actuel ne facture rien tant que
`-m llm` n'est pas demandé.

## 6. Critères d'arrêt

L'expérience s'arrête et B est abandonné si :

- la complétion ne progresse pas d'au moins une question ;
- un seul cas de référence dépasse 0,01 BRL d'écart ;
- la latence p95 dépasse A + 5 s ;
- un plan invalide atteint l'exécution ;
- un refus de sécurité régresse.

Dans ces cas, la note MGH est mise à jour avec le résultat négatif ; aucun ADR
n'est ouvert.

## 7. Ce que l'expérience ne prouve pas

- Elle ne teste pas l'apprentissage de la décomposition (MGH au sens fort) :
  aucun modèle n'est entraîné.
- Elle ne teste pas le SQL généré : les étapes restent des outils approuvés.
- Elle ne généralise pas hors du domaine Olist ni hors des 14 questions.
- Un gain sur C1–C4 ne justifie pas un planificateur général : il justifie
  seulement un espace de plans borné et testé.

## 8. Livrable

Un court rapport :

```
Bras A : complétion x/14 · exactitude des indicateurs · p95 · jetons
Bras B : complétion x/14 · exactitude des indicateurs · p95 · jetons
Échecs B : question, étape, erreur, trace
Décision : conserver A / ouvrir ADR-015
```

Le rapport est ajouté à `docs/evaluation_framework.md` ou à côté de ce protocole.
Il ne remplace pas les seuils bloquants existants.
