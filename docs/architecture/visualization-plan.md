# Plan incrémental de visualisation (ADR-019)

**Statut** : plan approuvé le 2026-12-16 comme séquence de référence.
**Incréments 0 à 2 achevés le 2026-12-16** (architecture/spike, contrat
interne `chart/v1` avec validateur, adaptateur et producteurs migrés, puis
politique déterministe de sélection ; preuves dans les rapports de
[l'incrément 1](../validation/chart-v1-increment-1-2026-12-16.md) et de
[l'incrément 2](../validation/chart-v1-increment-2-2026-12-16.md)).
**Incrément 3 achevé le 2026-12-23** : renderer Recharts de `bar` chargé
différemment dans l'application réelle, parité du socle, accessibilité et
captures avant/après ; preuve dans le
[rapport de l'incrément 3](../validation/chart-v1-increment-3-2026-12-23.md).
**Incrément 4 achevé le 2026-12-25** : type `line` de bout en bout (parcours
`revenue_evolution` sur la série existante de `get_monthly_revenue`, preuve
structurée générique de complétude, recommandation indicative, renderer
Recharts `line` chargé en différé) ; preuve dans le
[rapport de l'incrément 4](../validation/chart-v1-increment-4-2026-12-25.md).
**Incrément 5 achevé le 2026-12-26** : types `grouped_bar` et `stacked_bar` de
bout en bout depuis le résultat déjà calculé de `revenue_drivers`, objectifs
`composition` et `segment_comparison`, renderer Recharts multi-séries chargé
en différé ; preuve dans
[le rapport de l'incrément 5](../validation/chart-v1-increment-5-2026-12-26.md).
Le plan initial reste dans [chart-v1-increment-5-plan.md](chart-v1-increment-5-plan.md).
**Les incréments 6 à 9 ne sont pas implémentés** ; `bar` et `line` restent
mono-série (multi-séries refusé explicitement), seuls `grouped_bar` et
`stacked_bar` acceptent le multi-séries.

Références : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[contrat `chart/v1`](chart-v1-spec.md),
[spike Recharts](../validation/recharts-spike-2026-12-16.md).

## Principes de séquencement

- Une étape = un incrément testable et réversible ; ne pas implémenter tous les
  types ensemble.
- Le backend construit, valide et sélectionne ; le LLM ne fournit jamais de
  valeurs ni de spécification non validée.
- Le résultat analytique est calculé avant et indépendamment du graphique ;
  toute régression analytique est bloquante.
- Aucun code généré, aucune expression, aucun callback, aucun HTML ; pas de
  Python, de SQL libre, de RAG ni de multi-agents dans ce plan.
- Les formules analytiques existantes ne changent pas.
- Chaque incrément met à jour les tests, la documentation et le statut canonique
  sans déclarer supporté ce qui n'est pas rendu.

## Incréments

| # | Incrément | Contenu | Critères de sortie |
|---|---|---|---|
| **0** | **Architecture et spike** *(achevé le 2026-12-16)* | ADR-019, amendement ADR-012, contrat `chart/v1`, spike Recharts mesuré, plan | Documents relus, liens valides, aucune capacité déclarée implémentée |
| **1** | **Contrat `chart/v1` et adaptateur rétrocompatible** *(achevé le 2026-12-16)* | Validateur backend récursif (champs inconnus, non-finis, échelles, encodages, tailles, combinaisons), types activés limités à `bar` et `line` (validation seule pour `line`) ; adaptateur produisant le format public actuel `charts`/`visualization` sans rupture ; producteurs existants migrés en interne ; multi-séries rejetées explicitement par l'adaptateur public | Tests adverses de validation ; réponses API existantes identiques ; aucune régression des tests actuels ; aucune modification de rendu visible ; rapport [chart-v1-increment-1-2026-12-16.md](../validation/chart-v1-increment-1-2026-12-16.md) |
| **2** | **Politique déterministe de sélection** *(achevé le 2026-12-16)* | Entrée structurée d'intention (objectif, capacité, type souhaité/recommandé, justification), vérification objectif → capacité → forme du résultat → type supporté → complétude → contraintes du type ; refus avec raison et repli texte/tableau | Tests de compatibilité et de refus ; un type invalide ou une donnée incomplète ne produit jamais de graphique ; recommandation modèle jamais prioritaire sur les contrôles ; rapport [chart-v1-increment-2-2026-12-16.md](../validation/chart-v1-increment-2-2026-12-16.md) |
| **3** | **Renderer Recharts et parité du socle** *(achevé le 2026-12-23)* | Intégration de Recharts dans `web/` ; **évaluation préalable du chargement différé** (`next/dynamic` ou import dynamique isolé du renderer) : mesurer le bundle initial et différé dans `web/`, vérifier que le chunk graphique n'alourdit pas les pages sans graphique, prévoir un état de chargement/fallback accessible et le comportement SSR ; remplacement du composant `bar` actuel derrière parité ; rendu horizontal/divergent et multi-séries complet ou rejet ; nom accessible, résumé contrôlé, tableau, clavier, infobulle, thème clair/sombre, `prefers-reduced-motion` ; mesure du bundle réel | Tests de parité et non-régression (backend, frontend, navigateur) verts ; captures avant/après ; **coût du bundle accepté uniquement après mesure dans l'application réelle, avec et sans chargement différé** (pas sur la seule base du spike minimal) ; audit d'accessibilité documenté ; ancien composant retiré seulement après parité ; rapport [chart-v1-increment-3-2026-12-23.md](../validation/chart-v1-increment-3-2026-12-23.md) |
| **4** | **Courbe et évolution temporelle** *(achevé le 2026-12-25)* | Type `line` de bout en bout ; parcours déterministe exposant la série mensuelle déjà calculée par `get_monthly_revenue` (aucune nouvelle formule) ; sélection pour objectif d'évolution ; clés temporelles ISO `YYYY-MM` ou `YYYY-MM-DD` de granularité uniforme et strictement croissantes, périodes absentes non fabriquées, valeurs manquantes explicites (`reject`/`gap`) et périodes partielles visibles | Benchmark évolution : valeurs égales à l'oracle, axe temporel ordonné, unité, limites visibles ; tests de sélection et de rendu ; aucun remplissage implicite de période ou de valeur ; rapport [chart-v1-increment-4-2026-12-25.md](../validation/chart-v1-increment-4-2026-12-25.md) |
| **5** | **Barres groupées et empilées** *(achevé le 2026-12-26)* | Types `grouped_bar`, `stacked_bar` ; résultats analytiques comparatifs par segment ; contraintes d'empilement (valeurs négatives) | Nouveaux résultats validés par oracle ; réconciliation et seau inconnu préservés ; tests de sélection/rendu ; rapport [chart-v1-increment-5-2026-12-26.md](../validation/chart-v1-increment-5-2026-12-26.md) |
| **6** | **Histogramme** *(deuxième étape, conditionnel)* | Type `histogram` avec bornes et effectifs calculés côté moteur analytique ; définition de mesure et d'intervalles approuvée avant tout code (ex. montants de commande, délais de livraison) ; convention fixée : intervalles `[lower, upper)` sauf le dernier fermé `[lower, upper]`, bornes strictement croissantes, effectifs entiers `>= 0` (zéro autorisé et visible) | Définition approuvée dans le registre ; effectifs recalculés par oracle ; refus explicite si la définition manque ; aucun intervalle ni effectif inventé ; test de l'intervalle vide et de la dernière borne incluse |
| **7** | **Relation et matrice** *(étapes ultérieures)* | Outil borné de paires/agrégats ; `scatter` ; `heatmap` bornée ; échantillonnage ou agrégation déclaré | Limites de cardinalité et de volume ; provenance et échantillonnage visibles ; pas de causalité affirmée |
| **8** | **Boîte à moustaches** *(étapes ultérieures)* | Statistiques descriptives définies (médiane, quartiles, moustaches, extrêmes) côté moteur analytique ; rendu `boxplot` | Définition des moustaches approuvée ; statistiques validées par oracle ; marques accessibles |
| **9** | **Export et audit d'accessibilité final** | Export SVG/PNG/CSV depuis le spec validé (métadonnées `export`), audit WCAG 2.2 AA documenté | Tests d'export, contraste, clavier et lecteurs d'écran ; aucune donnée recalculée côté client |

## Hors périmètre et différés

- **Carte géographique** : différée ; Olist ne fournit pas de frontières
  d'États fiables, les barres par État restent la représentation de référence.
- **Exécution Python** : hors périmètre ; réservée à la phase 3/ADR-017 et aux
  analyses génériques hors catalogue.
- **Exposition publique de `chart/v1`** : décision séparée ; l'API actuelle
  reste servie par l'adaptateur.
- **Artefacts persistés et lignage durable** : dépend de la phase 2/3 ; la
  provenance reste dans la réponse et le spec en attendant.
- **Refonte frontend étrangère aux graphiques** : exclue.
- **Nouveaux indicateurs** : suivent le cycle de validation du registre
  sémantique ; les définitions non approuvées ne débloquent aucun graphique.

## Portes de qualité transverses

1. Sélection évaluée séparément du rendu ; un graphique correct avec de
   mauvaises données, ou fidèle mais trompeur sur la question, est un échec.
2. Chaque type activé possède des tests de validation adverses, des tests de
   données (négatifs, nuls, manquants, tronqués, vide, cardinalité) et une
   vérification d'accessibilité.
3. Toute nouvelle capacité analytique est validée par un oracle SQL indépendant
   avant d'être graphable.
4. Aucun incrément ne casse le contrat API actuel sans décision explicite.
5. Les mesures de bundle et d'accessibilité sont consignées avec leur méthode ;
   aucune qualité n'est affirmée sans preuve. Une évaluation du chargement
   différé du renderer dans l'application réelle fait partie de la décision
   d'adoption.
6. Le résumé accessible est produit de façon contrôlée à partir des données
   validées ; aucune interprétation libre du LLM ne peut y introduire un fait
   absent des résultats. Les données temporelles suivent les règles du
   [contrat `chart/v1`](chart-v1-spec.md).
