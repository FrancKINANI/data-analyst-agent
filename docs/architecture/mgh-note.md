# MGH, ADR-005 et l'orchestration actuelle — note d'analyse

**Statut** : note d'analyse, **non normative**. Elle ne modifie aucune décision,
aucun ADR et aucun critère de sortie. Si une expérience la contredit, c'est
l'expérience qui gagne ; si elle confirme une piste, un ADR dédié devra être
écrit avant toute implémentation.

**Date** : 2026-12-12.
**Question** : la *Mismanaged Geniuses Hypothesis* (MGH) change-t-elle quelque
chose à ADR-005 (SQL généré) et à l'orchestration actuelle de l'agent ?

> **Instantané daté.** Les sections 2 et 8.2 décrivent l'état du dépôt au
> 2026-12-12. Depuis, plusieurs manques d'exposition qui y sont listés ont été
> livrés : capacité `order_count` (T036), champ `top` dans l'interprétation,
> clarification sur période manquante. Le réessai de validation avec message
> d'erreur, en revanche, n'est pas implémenté (voir la note d'exécution du
> 2026-12-16 dans `tasks.md`) et reste un candidat. Le reste de l'analyse n'est
> pas rouvert ; l'état courant est dans
> [`implementation-status.md`](implementation-status.md).

---

## 1. Ce que dit MGH, précisément

Essai d'avril 2026 d'Alex Zhang, Zhening (Zed) Li et Omar Khattab
([référence](https://alexzhang13.github.io/blog/2026/mgh/)), non évalué par les
pairs. Trois affirmations :

1. **Les modèles de frontière sont sous-utilisés**, pas sous-dimensionnés. Le
   goulot n'est pas l'intelligence par appel, mais la manière dont les appels
   sont agencés.
2. **Les scaffolds humains sont de mauvais managers** : spécifiques à une tâche,
   fragiles, régulièrement réécrits. Ils donnent une image fausse de ce que le
   modèle sait faire.
3. **Le prochain gain viendra de la décomposition apprise** : définir l'espace
   des décompositions accessibles au modèle, puis entraîner la capacité à
   composer, plutôt que d'agrandir le modèle.

L'argument empirique principal : un RLM basé sur Qwen3-4B-Instruct échoue
quasiment totalement sur MRCRv2 en 1M de contexte avec 8 aiguilles ; après RL
sur une version plus simple (32k de contexte, 1 aiguille), le même système
atteint 100 %. La décomposition correcte était déjà dans la distribution du
modèle ; c'est la composition qui manquait. Les comparaisons chiffrées avec des
modèles de frontière qui circulent dans la presse ne figurent pas dans le billet
original : ne pas les utiliser comme preuve.

**Ce que MGH n'affirme pas** : qu'un petit modèle égale un grand en général ;
que les garde-fous sont inutiles ; que le SQL libre est sûr. L'essai conclut sur
« managing the geniuses (with guardrails, of course) ».

---

## 2. L'état actuel, sans embellissement

| Élément | Réalité du dépôt |
|---|---|
| Boucle d'exécution | `Runner` : étapes typées, routage explicite, budget de 3 tentatives, reprise après clarification (`ADR-011`) |
| Planification | **fixe** : le routeur enchaîne `resolve_followup` → `interpret_question` → étape choisie par la capacité |
| Choix du modèle | **un seul JSON d'interprétation** : capacité, périodes, statut, dimension ; tout est revalidé contre le domaine |
| Capacités analytiques | `revenue_comparison`, `revenue_drivers` ; la décomposition par catégorie/État est choisie, pas la séquence |
| Outils | 5 outils déclarés, SQL écrit par le projet (`ADR-005`, niveau 1) |
| Appels modèle | 0 à 2 par question (réécriture de suivi si historique, puis interprétation) |
| Exécution SQL | `READ ONLY`, timeout, plafond de lignes ; linter lexical en filet |
| SQL généré | **désactivé** : niveau 2 d'ADR-005, conditionné à six prérequis |
| Évaluation | oracle SQL indépendant, seuils 0,01 BRL / 5 s / 6 requêtes ; modèle réel activé à la demande |

Ce système est exactement ce que MGH appelle un scaffold humain : une
décomposition conçue à la main, volontairement étroite.

---

## 3. MGH contre ADR-005 : deux espaces différents

Le piège de lecture serait de conclure : « MGH dit d'élargir, ADR-005 dit de
restreindre, donc MGH contredit ADR-005. » Les deux textes ne parlent pas du
même espace.

| | ADR-005 | MGH |
|---|---|---|
| Espace élargi | **langage d'interrogation** : du SQL libre, validé | **décomposition de la tâche** : plans, sous-tâches, sous-appels |
| Risque traité | justesse métier, écriture, injection | plafond de capacité sur les tâches longues |
| Garantie visée | résultat conforme à une définition approuvée | généralisation hors distribution par composition |
| Mécanisme | validation syntaxique, autorisations, rôle lecture seule | apprentissage de la composition dans un espace de plans |
| Coût d'erreur | un chiffre faux présenté comme vrai | une tâche échouée, visible comme échec |

**Conséquence** : MGH ne fournit aucun argument pour activer le niveau 2
d'ADR-005. Un plan de décomposition appris n'améliore pas la sûreté d'un
`UPDATE` déguisé, et le banc d'essai MRCRv2 ne dit rien de la justesse d'un
`SUM(price)` sur un mauvais grain. Les six conditions d'ADR-005 restent la
référence ; aucune n'est levée par cette note.

En revanche, MGH éclaire une faiblesse distincte : **l'espace de décomposition
du système est presque vide**. Le modèle choisit une capacité et des paramètres,
pas un enchaînement. `revenue_drivers` est un parcours figé ; une question qui
demanderait « compare d'abord par catégorie, puis regarde l'État dans la
catégorie qui explique le plus » n'a pas de représentation.

---

## 4. MGH contre l'orchestration actuelle

### Là où les deux convergent

- **Le harness compte plus que la taille du modèle.** Le projet investit déjà
  dans les prompts bornés, le registre sémantique, les traces et l'évaluation ;
  MGH donne un cadre théorique à cet investissement.
- **Un appel de modèle doit rester dans sa distribution.** Ici, l'interprétation
  ne produit que des paramètres validés ; le SQL ne sort jamais du modèle. MGH
  dirait : garder chaque appel simple, faire porter la difficulté à la
  composition.
- **L'échec doit être visible.** Le système préfère une clarification ou un refus
  à une réponse inventée ; MGH préfère un échec de tâche explicite à un scaffold
  qui masque la capacité réelle.

### Là où les deux divergent

- **Qui décompose.** MGH veut que le modèle apprenne à décomposer ; le projet
  décompose en code, pour que la formule et le grain ne dépendent pas d'une
  génération. Ce n'est pas un oubli : c'est le prix de l’ancrage dans les preuves.
- **Ce qui est optimisé.** MGH optimise le plafond de capacité ; ADR-005 et
  ADR-008 optimisent la garantie et la traçabilité. Une réponse moins ambitieuse
  mais prouvée est préférée à une réponse plus riche mais invérifiable.
- **Le mode d'apprentissage.** MGH propose du RL sur des décompositions ; le
  projet n'entraîne aucun modèle et n'a pas de corpus de plans. La version
  applicable aujourd'hui n'est pas « entraîner la composition », c'est
  « **élargir l'espace de plans sans entraîner** », ce qui est une hypothèse plus
  faible et doit être évaluée comme telle.

---

## 5. Ce que MGH ne justifie pas

| Conclusion tentante | Pourquoi elle est fausse ici |
|---|---|
| « Ouvrir le SQL généré, puisque les modèles sont sous-utilisés » | MGH parle de composition, pas de langage d'interrogation ; ADR-005 reste intact |
| « Passer au multi-agent, c'est l'esprit de MGH » | MGH ne prescrit pas plusieurs agents ; ADR-003 exige des mesures avant tout découpage |
| « Un petit modèle suffit, donc supprimer les garde-fous » | L'essai exclut explicitement cette lecture ; le banc d'essai ne teste pas la justesse métier |
| « La structure actuelle est inutile » | MGH critique les structures *fragiles et spécifiques*, pas l'existence de contraintes ; un banc d'essai borné est précisément ce qui rend la composition sûre |
| « Les chiffres de la presse (100 % contre 76 %) prouvent la supériorité » | Ces comparaisons ne sont pas dans le billet original et portent sur une tâche de rappel en contexte long |

---

## 6. Expérience proposée : planification bornée, sans SQL libre

**Hypothèse** : sur les questions analytiques du jeu de référence, un plan
choisi par le modèle dans un espace **fermé et validé** améliore la complétion
de tâche sans dégrader la justesse, pour un surcoût de latence et de jetons
mesurable.

**Espace de plans** (aucun SQL, aucun outil nouveau) :

```
Plan := [Étape]
Étape := { capability: "revenue_comparison" | "revenue_drivers" | "order_count",
           arguments: { périodes, dimension?, top? } }
```

- Maximum 3 étapes, pas de récursion, pas de boucle.
- Chaque étape est validée par le code existant (`parse_interpretation`,
  `compare_revenue_periods`, `compare_revenue_drivers`).
- Une étape inconnue, un argument non déclaré ou une période hors couverture
  fait échouer le plan **avant** toute requête.
- Le plan est persisté dans `RunState` et visible dans l’écran de supervision ; la
  réponse finale doit citer chaque étape et sa preuve.

**Comparaison** : routage fixe actuel contre planificateur borné, sur les
10 questions-types, avec le même modèle, la même base et les mêmes seuils. Le
protocole détaillé, les questions de composition et les critères d'arrêt sont
dans [`docs/evaluation_planner_experiment.md`](../evaluation_planner_experiment.md).

| Métrique | Seuil de décision |
|---|---|
| Complétion de tâche | gain ≥ 1 question sur 10, sans régression de justesse |
| Exactitude des indicateurs | écart nul au-delà de 0,01 BRL sur les cas de référence |
| Latence p95 | ≤ budget actuel + 5 s (seuil du harnais) |
| Jetons / coût | surcoût explicite, mesuré par `tests/test_llm_evaluation.py` |
| Refus corrects | aucune régression sur les cas d'écriture et d'indicateur indisponible |
| Plan invalide | 100 % refusé avant exécution |

**Critère d'arrêt** : si le planificateur n'améliore pas la complétion, ou si le
surcoût dépasse le budget, on conserve le routage fixe et la note est classée
sans suite. Aucun ADR n'est ouvert.

**Si l'expérience réussit** : un ADR « planification bornée » devra fixer
l'espace de plans, les budgets, la trace et les tests adverses. Il ne devra pas
rouvrir le niveau 2 d'ADR-005 : les étapes restent des outils approuvés.

---

## 7. Recommandation

1. **Ne rien changer maintenant** à ADR-005, ADR-003 ni au routage.
2. **Écrire l'expérience** de planification bornée comme une tâche d'évaluation,
   pas comme une fonctionnalité ; elle se mesure avec le harnais existant.
3. **Ne pas entraîner de modèle** : la version testable de MGH ici est
   l'élargissement de l'espace de plans, pas l'apprentissage de la composition.
4. **Garder l'échec visible** : un plan invalide doit produire un refus explicite
   et une trace, jamais une exécution partielle silencieuse.

## 8. Audit : où le harnais limite le modèle sans raison de sécurité

Distinction utilisée : une limite est **essentielle** si elle protège la
justesse, la traçabilité ou l'absence d'écriture ; elle est **incidentelle** si
elle découle d'un choix d'implémentation et pourrait être levée sans rouvrir le
SQL libre ni dégrader les garanties.

### 8.1 Limites essentielles — ne pas toucher

| Limite | Pourquoi elle reste |
|---|---|
| Aucun SQL produit par le modèle | ADR-005, niveau 1 : la formule et le grain ne dépendent pas d'une génération |
| Catalogue de capacités fermé | Un nom inconnu est refusé avant toute connexion |
| Validation des périodes, statuts, dimensions | Empêche une requête hors couverture ou un vocabulaire inventé |
| Réponse textuelle assemblée par le code | Empêche un chiffre narré qui divergerait du résultat |
| Une seule capacité analytique par tour | Évite les enchaînements non tracés ; l'élargir est l'expérience de la section 6, pas un correctif |

### 8.2 Limites incidentielles, par ordre de coût croissant

| # | Limite observée | Preuve dans le code | Pourquoi elle est incidente | Correctif borné | Risque |
|---|---|---|---|---|---|
| 1 | Le modèle ne peut pas répondre à une question de **nombre de commandes**, alors que l'outil et la mesure existent | `get_order_count` est enregistré (`tools.py`) et `order_count` est `implemented` (`measures.json`) ; aucune capacité ne l'expose | La capacité manque, pas la donnée ni la sécurité | Capacité `order_count` en lecture seule, réutilisant l'outil existant | Très faible |
| 2 | Le modèle ne choisit pas le **top N** d'une décomposition | `RevenueDriversRequest.top` existe côté API ; le prompt et `parse_interpretation` n'ont pas de champ `top` | Le parcours sait déjà borner 1–50 et agréger le reste | Champ `top` validé (entier, 1–50), transmis à l'étape | Faible |
| 3 | Une période **manquante** produit une erreur 422 au lieu d'une clarification | `parse_interpretation` lève `ToolInputError` si `base_start` et consorts manquent | Le système sait déjà demander une précision (`Clarification`) ; c'est le chemin d'erreur qui est choisi | Si des périodes sont absentes mais que la capacité est analytique, renvoyer une `Clarification` nommant la période manquante | Faible |
| 4 | Une sortie **invalide** (date mal formée, dimension inconnue) n'est jamais rendue au modèle pour correction | `interpret_question` ne fait qu'un appel ; les erreurs de validation ne sont pas réessayées (`ADR-007`) | Le modèle peut corriger un paramètre sans écrire de SQL ; le budget de 3 tentatives existe déjà | **Un** réessai avec le message de validation dans le prompt, même schéma, même validation ; refus si toujours invalide | Moyen : coût d'un appel, risque de boucle maîtrisé par le budget |
| 5 | Le modèle ne peut pas filtrer par **catégorie** ou **État** dans une comparaison, alors que les outils le permettent | `get_revenue_by_category` et `get_state_distribution` sont enregistrés ; `revenue_comparison` n'expose que les périodes et le statut | Les valeurs sont déjà déclarées et validables ; le SQL reste écrit par le projet | Ajouter `category?` / `state?` aux arguments validés, résolus contre les vocabulaires de la source, et les transmettre aux outils existants | Moyen : touche le SQL des outils, donc tests de non-régression obligatoires |
| 6 | Un seul **statut** peut être retenu | `status_filter` est une chaîne unique dans `PeriodsRequest` et dans les outils | Le vocabulaire est fermé (`ORDER_STATUSES`) ; une liste validée reste aussi sûre qu'une valeur unique | `status_filters: list[str]` validée, dédoublonnée, compilée en `IN (...)` paramétré | Moyen : signature d'outil et tests |
| 7 | La réécriture de suivi appelle le modèle **dès qu'un historique existe**, même pour une question déjà autoportante | `FollowupResolutionStep.run` ne teste que `if not history` | C'est un coût de latence, pas une contrainte de capacité | Sauter l'appel si la question contient deux périodes explicites et aucun marqueur anaphorique ; sinon réécrire | Moyen : un faux saut dégrade le suivi, à mesurer sur le jeu de conversations |
| 8 | Les valeurs autorisées d'État (et les catégories) ne sont pas dans l'invite d'interprétation | `dimension_prompt_block` ne donne que l'identifiant, le libellé et le grain ; la source déclare `brazilian_state`, mais les catégories vivent dans la table `product_category` | Le modèle doit deviner un libellé ou passer par une découverte ; une liste bornée existe déjà pour les États | Injecter les États déclarés et, pour les catégories, un échantillon ou une consigne « demander la liste » | Moyen : jetons, et une liste tronquée peut induire en erreur |

### 8.3 Ce qui n'est pas un correctif mais une expérience

Les points 1 à 4 sont des **manques d'exposition** : le modèle pourrait déjà
faire mieux avec les outils et validateurs existants. Les points 5 et 6 élargissent
les paramètres d'outils approuvés, sans SQL libre. Le point 7 est une optimisation
de coût. Aucun ne demande de planification apprise : c'est précisément la
frontière avec la section 6.

**Ordre recommandé** : 1 → 3 → 2 → 4, puis 5 et 6 avec leurs tests de
non-régression, puis 7 et 8 seulement si les mesures le justifient. Les points 1
et 3 sont les moins risqués et les plus visibles pour l'utilisateur.

**Critère de refus** : si un correctif exige d'accepter une chaîne SQL, une table
non déclarée ou un vocabulaire non validé, il sort de cette liste et retombe sous
ADR-005.

## 9. Références

- A. Zhang, Z. Li, O. Khattab, *The Mismanaged Geniuses Hypothesis*, avril 2026 :
  <https://alexzhang13.github.io/blog/2026/mgh/>.
- `specs/001-enterprise-data-agent/ADR-005.md` — trois niveaux d'exécution SQL.
- `specs/001-enterprise-data-agent/ADR-003.md` — orchestration modulaire,
  recours facultatif à plusieurs agents sous conditions mesurées.
- `specs/001-enterprise-data-agent/ADR-011.md` — boucle d'exécution, reprise,
  télémétrie.
- `docs/evaluation_framework.md` — seuils et dimensions mesurées.
