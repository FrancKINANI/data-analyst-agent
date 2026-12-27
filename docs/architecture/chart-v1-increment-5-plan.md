# Préparation de l’incrément 5 `chart/v1` — barres groupées et empilées

**Statut** : plan approuvé puis **livré le 2026-12-26** (option 1 retenue :
nouveaux types publics `grouped_bar` et `stacked_bar`). Voir le rapport
[chart-v1-increment-5-2026-12-26.md](../validation/chart-v1-increment-5-2026-12-26.md).

Références : [plan de visualisation](visualization-plan.md),
[spécification `chart/v1`](chart-v1-spec.md),
[ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[rapport incrément 4](../validation/chart-v1-increment-4-2026-12-25.md).

## 1. Objectif et périmètre du candidat

Activer deux types internes `grouped_bar` et `stacked_bar` de bout en bout
(validation, production, sélection, adaptation publique, rendu Recharts
accessible), **sans nouvelle formule analytique** : le producteur réutilise le
résultat déjà calculé de `revenue_drivers`.

Le résultat de `revenue_drivers` contient déjà, pour chaque segment
(`segments` + `others`), `base`, `current`, `unknown`, ainsi que les totaux et
la preuve `completeness`. Aucune valeur n’est recalculée ni inventée.

### 1.1 Deux producteurs proposés

| Type | Forme proposée | Source (inchangée) |
|---|---|---|
| `grouped_bar` | `x` = segments (top + `others`), 2 séries : `référence` = `base`, `comparée` = `current` | `decomposition.segments` / `others` |
| `stacked_bar` | `x` = `[période de référence, période comparée]`, séries = segments (valeurs `[base, current]` par série) | mêmes montants, seule la disposition change |

Règles communes :

- seaux `unknown` et `others` conservés explicitement (jamais fusionnés ni
  masqués) ;
- ordre des catégories identique à la décomposition ; valeurs strictement
  identiques, aucun arrondi ni recalcul ;
- complétude obligatoire : comme `bar`, un résultat non complet (mois partiel,
  manquant, tronqué, non réconcilié) est refusé (`data_incomplete`) ;
- `stacked_bar` refuse toute valeur négative ou `null` (empilement non
  ambigu) ; `grouped_bar` accepte des valeurs signées, mais le producteur
  `revenue_drivers` n’en produit pas.

### 1.2 Point de décision produit à valider

Le contrat `chart/v1` laisse déjà `presentation.stacking` à `null` uniquement.
Deux options pour le type public et l’intention de sélection :

1. **Option recommandée** : nouveaux types publics `grouped_bar` et
   `stacked_bar` ; le parcours par défaut `revenue_drivers` reste `bar`
   (contributions à la variation, comportement actuel inchangé). Les nouveaux
   types ne sont candidats que pour une intention explicite
   (`composition` → `stacked_bar`, `segment_comparison` → `grouped_bar`), avec
   les mêmes contrôles déterministes et la recommandation modèle toujours
   indicative.
2. Variante : étendre seulement `type: "bar"` public avec un champ
   `stacking`/`grouped` — plus compact mais elle modifie le contrat `bar`
   existant et le rendu divergent horizontal ; moins sûre pour la
   non-régression de l’incrément 3.

La suite de ce plan suit l’option 1.

## 2. Modifications du contrat `chart/v1`

- **Liste blanche** : ajouter `grouped_bar` et `stacked_bar` au validateur et au
  catalogue `CHART_CATALOG` (états `schema_known`, `catalog_enabled`,
  `public_renderer` activés seulement à la livraison).
- **Schéma** : mêmes sections que `bar` (`data.x` + `data.series[].values`
  alignés), sans `emphasis` (non applicable à ces deux types).
- **Axes** : `x` catégoriel `band`, `y` quantitatif `linear` avec `zero: true`
  et unité obligatoire.
- **Présentation** :
  - `grouped_bar` : `stacking: "grouped"` (ou `null` normalisé en `"grouped"`),
    légende visible si ≥ 2 séries ;
  - `stacked_bar` : `stacking: "stacked"`, légende visible ;
  - couleurs limitées aux identifiants de séries existants ;
  - `sort`/`top_n` reste réservé à `bar` (pas de tri silencieux sur ces types).
- **Validation adverse** : refus des séries de longueurs différentes, identifiants
  dupliqués, valeurs `null` ou non finies, `stacked_bar` avec valeur négative,
  `emphasis` présent, `stacking` incohérent avec le type, champs inconnus,
  dépassement des plafonds existants (`MAX_POINTS = 50`, `MAX_SERIES = 8`).
- **Accessibilité** : résumé contrôlé mentionnant nombre de séries, unité et
  seau inconnu si présent ; tableau alternatif multi-séries construit depuis
  `data`.

## 3. Adaptation publique et API

- `ChartSpec` public (backend `to_public_chart`, types TypeScript `api.ts`) :
  accepter `grouped_bar` et `stacked_bar` **multi-séries** (2 à 8 séries, mêmes
  libellés de catégories pour toutes les séries), points `{label, value}` sans
  `emphasis` ni `null`.
- `bar` et `line` publics conservent leur règle actuelle : `bar` et `line`
  mono-série ; un spec multi-séries reste refusé pour eux.
- API : brancher le producteur sur `revenue_drivers` (`_drivers_payload` ou
  équivalent) et sur la sélection `/api/ask` ; la réponse publique reste
  rétrocompatible pour `bar` et `line`.
- Traçabilité : la décision de sélection consigne le type retenu et
  `recommendation_status` comme aujourd’hui ; aucun prompt n’est modifié dans
  cet incrément.

## 4. Politique de sélection

- Ajouter les objectifs `composition` et `segment_comparison` (ou une table
  capacité → objectifs autorisés) sans casser le mapping actuel :
  `revenue_drivers` + `decomposition` → `bar` (défaut inchangé).
- `composition` → `stacked_bar`, `segment_comparison` → `grouped_bar`,
  uniquement si la capacité exécutable et la preuve de complétude passent.
- Si le type demandé est indisponible, incomplet ou contraint (négatif sur
  empilé), refus motivé et repli texte/tableau, jamais de rendu partiel.
- Recommandation modèle : syntaxe validée, sémantique toujours indicative
  (`ignored_unavailable`, `ignored_divergent`).

## 5. Frontend et rendu

- Étendre l’union `ChartSpec.type` et `chartIssue` : multi-séries autorisé
  **uniquement** pour `grouped_bar` et `stacked_bar` ; refus explicite pour
  `bar`/`line` multi-séries, valeurs non finies, `stacked_bar` négatif, séries
  désalignées, moins de 2 catégories si retenu.
- `chartRows` / `chartSummary` / `summaryLine` / tableau alternatif adaptés au
  multi-séries (aucune valeur recalculée).
- Nouveau renderer Recharts dédié (barres verticales groupées ou empilées,
  `next/dynamic` + `ssr: false`, fallback accessible), légende, infobulle
  libellé/séries/valeur/unité, `prefers-reduced-motion`, contraste et
  différenciation qui ne repose pas sur la seule couleur.
- Dispatch dans `page.tsx` et `drivers/page.tsx` ; aucun changement du rendu
  `bar` horizontal/divergent ni du `line`.

## 6. Tests et critères de sortie

**Backend déterministe**

- validateur `chart/v1` : cas adverses ci-dessus, négatifs empilés, tailles,
  champs inconnus ;
- producteur : valeurs égales à l’oracle `revenue_drivers` (segments, `others`,
  seau inconnu), complétude requise ;
- adaptateur : multi-séries accepté pour les deux nouveaux types, toujours
  refusé pour `bar`/`line` ;
- sélection : objectifs, refus motivés, complétude, recommandation indicative ;
- API : `/api/revenue/drivers` et `/api/ask` avec payload attendu, non-régression
  `bar`/`line`.

**Frontend**

- tests `chart.test.ts` (validation, lignes, résumé, multi-séries) ;
- tests composant/enveloppe (tableau multi-séries, fallback, légende) ;
- validation navigateur avec le vrai backend et captures clair/sombre/étroit,
  comme pour les incréments 3 et 4 ;
- `npm test`, `npm run lint`, build de production et mesure de bundle différé.

**Sortie d’incrément**

- `bar` et `line` strictement inchangés (tests de non-régression) ;
- aucun graphique produit si les données sont incomplètes ou négatives pour un
  empilement ;
- rapport `docs/validation/chart-v1-increment-5-<date>.md` avec preuves,
  limites et mesures de bundle.

## 7. Séquencement proposé

1. **5a** — schéma/validateur + producteur + tests backend de données ;
2. **5b** — adaptateur public, sélection, API, tests ;
3. **5c** — renderer, accessibilité, tests frontend et validation navigateur ;
4. **5d** — documentation, rapport et mise à jour du statut canonique.

## 8. Hors périmètre de l’incrément 5

- histogramme (incrément 6), nuage/heatmap (7), boîte à moustaches (8), export
  effectif (9) ;
- toute nouvelle formule analytique ou nouveau seuil métier ;
- modification des prompts ou des capacités conversationnelles.
