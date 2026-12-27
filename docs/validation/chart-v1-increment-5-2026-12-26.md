# Rapport de validation — incrément 5 `chart/v1` (2026-12-26)

**Périmètre** : types `grouped_bar` et `stacked_bar` de bout en bout — validation
interne, production depuis le résultat déjà calculé de `revenue_drivers`
(aucune nouvelle formule), sélection par objectifs explicites, adaptateur
public multi-séries, enveloppe et renderer Recharts dédiés chargés en différé,
sélecteur de vue dans la page Décomposition. `bar` et `line` restent
strictement inchangés (mono-série, `bar` multi-séries toujours refusé).
Aucun export, aucun autre type, aucun nouveau seuil métier ni modification de
prompt.

Références : [plan de préparation de l'incrément 5](../architecture/chart-v1-increment-5-plan.md),
[spécification `chart/v1`](../architecture/chart-v1-spec.md),
[plan de visualisation](../architecture/visualization-plan.md),
[rapport de l'incrément 4](chart-v1-increment-4-2026-12-25.md).

## 1. Décisions livrées

- **Option 1 retenue** : nouveaux types publics `grouped_bar` et `stacked_bar`,
  sans modifier le contrat `bar` existant. Le parcours par défaut
  `revenue_drivers` reste `bar` (contributions à la variation).
- **Deux producteurs sans nouvelle formule** :
  - `grouped_bar` (`segment_comparison_chart_v1`) : `x` = segments
    (`segments` + `others`), 2 séries `Référence` (`base`) et `Comparée`
    (`current`) ;
  - `stacked_bar` (`segment_composition_chart_v1`) : `x` = périodes
    `[référence, comparée]`, une série par segment (`[base, current]`),
    valeurs strictement identiques à la décomposition ; toute valeur négative
    ou manquante est refusée.
- **Seau inconnu et `others` conservés** explicitement, jamais fusionnés ni
  masqués. Preuve de complétude obligatoire : un résultat non complet est
  refusé (`data_incomplete`).
- **Sélection** : objectifs `composition` → `stacked_bar` et
  `segment_comparison` → `grouped_bar`, capacité `revenue_drivers`
  uniquement, `decomposition` → `bar` par défaut. Recommandation modèle
  toujours indicative (`recommendation_status`).
- **API** : `/api/revenue/drivers` accepte `objective` (défaut
  `decomposition`) ; `/api/ask` transmet l'objectif porté par l'état de
  sélection ; réponse publique rétrocompatible `bar`/`line`.
- **Frontend** : `ChartSpec.type` étendu, `chartIssue` accepte le multi-séries
  (2 à 8 séries alignées, sans `emphasis`, `stacked_bar` sans négatif) et
  continue de refuser `bar`/`line` multi-séries ; helpers `multiSeriesData`,
  `seriesColor`, `seriesDashArray` ; enveloppe accessible
  `MultiSeriesBarChart` avec légende, résumé, tableau multi-séries, fallback
  `role="status"` ; renderer Recharts vertical dédié (`stackId` pour
  `stacked_bar`) chargé via `next/dynamic` (`ssr: false`) ; dispatch dans
  `/` et `/drivers` ; sélecteur « Vue du graphique » ajouté au formulaire de
  décomposition.

## 2. Fichiers modifiés et ajoutés

| Fichier | Rôle |
|---|---|
| `src/agent/core/visualizations.py` | Types `grouped_bar`/`stacked_bar` validés, producteurs `segment_comparison_chart_v1` / `segment_composition_chart_v1`, adaptateur public multi-séries |
| `src/agent/core/chart_selection.py` | Objectifs `composition`/`segment_comparison`, catalogue activé, producteurs par type |
| `src/api/main.py` | Champ `objective` (drivers et ask), transmission à la sélection |
| `tests/test_visualizations.py`, `tests/test_chart_selection.py`, `tests/test_api.py` | Tests producteurs, validateur adverse, adaptateur, sélection et API |
| `web/src/lib/api.ts`, `web/src/lib/chart.ts`, `web/src/lib/chart.test.ts` | Types, helpers multi-séries et tests |
| `web/src/components/multi-series-bar-chart.tsx`, `multi-series-bar-chart-recharts.tsx`, `multi-series-bar-chart.test.tsx` *(nouveaux)* | Enveloppe accessible, renderer Recharts différé, tests |
| `web/src/app/page.tsx`, `web/src/app/drivers/page.tsx` | Dispatch par type et sélecteur de vue |
| `docs/architecture/chart-v1-spec.md`, `visualization-plan.md`, `implementation-status.md`, `architecture-roadmap.md`, `adr-review.md`, `docs/ui.md`, `README.md`, `specs/001-enterprise-data-agent/tasks.md` | Statut et documentation |
| `docs/validation/chart-v1-increment-5-2026-12-26.md` | Ce rapport |

## 3. Tests exécutés

- **Backend** : `PYTHONPATH=src .venv/bin/python -m pytest -q` →
  **530 passed, 42 skipped, 2 xfailed** (5,75 s ; tests `db`/`llm` ignorés
  faute de DSN/clé). Les nouveaux tests couvrent les producteurs (valeurs
  égales à l'oracle `revenue_drivers`, `others`, seau inconnu), le validateur
  adverse (séries manquantes, `emphasis`, négatif empilé, axe invalide),
  l'adaptateur public multi-séries, les objectifs de sélection, le refus si
  données incomplètes ou négatives, et les payloads `/api/ask` et
  `/api/revenue/drivers` pour `composition` et `segment_comparison`.
- **Frontend** : `npm test` → **7 fichiers, 51 tests passés** (5,25 s) dont
  4 tests `multi-series-bar-chart.test.tsx` et 9 tests multi-séries dans
  `chart.test.ts`. `npm run lint` OK. `npm run build` OK (Next.js 16.5.1,
  compilation TypeScript et génération des 6 pages réussies).
- **Non exécutés** : tests `-m db` (pas de `OLIST_TEST_DSN` local), tests
  `-m llm`, validation navigateur réelle et captures (aucun Chromium/backend
  réel lancé dans cette session).

## 4. Bundle (build de production Next 16.5.1)

Mesures locales `.next` (`route-bundle-stats.json`, gzip -9 ; brotli non
disponible dans l'environnement de mesure) :

| Route | Chunks initiaux | Brut (o) | gzip -9 (o) |
|---|---:|---:|---:|
| `/` | 8 | 524 100 | 156 391 |
| `/drivers` | 8 | 511 894 | 152 341 |
| `/monitoring` | 7 | 489 605 | 146 927 |

Chunks dynamiques des renderers (`react-loadable-manifest.json` de `/` et
`/drivers`, partagés par les deux routes) :

| Renderer | Fichiers | Brut (o) | gzip -9 (o) |
|---|---|---:|---:|
| `bar` | `3-tm1obfg06dw.js`, `2up7aiw5ut2j_.js`, `3r-44dl-o7awc.js` | 457 575 | 134 490 |
| `line` | `08fdt0gdot7ub.js`, `2up7aiw5ut2j_.js` | 446 268 | 129 194 |
| `grouped_bar` / `stacked_bar` | `0x8tfn5o1regy.js`, `2up7aiw5ut2j_.js`, `3r-44dl-o7awc.js` | 452 492 | 132 464 |

Le renderer multi-séries reste hors du chunk initial ; `/monitoring` ne
contient aucun chunk graphique. La comparaison directe avec les totaux du
rapport de l'incrément 4 est limitée par le découpage Turbopack et l'absence
de brotli dans cet environnement.

## 5. Limites et non-garanties

- Validation navigateur (clair/sombre, étroit, clavier réel) non rejouée dans
  cette session ; le rendu est couvert par les tests jsdom/Recharts et le build
  de production.
- Aucun test `-m db` ni `-m llm` exécuté localement ; aucune mesure de stabilité
  fournisseur ni clôture de D4 dans cet incrément.
- Le sélecteur de vue de `/drivers` expose les trois objectifs, mais les
  prompts ne choisissent pas encore d'eux-mêmes `composition` ou
  `segment_comparison` dans `/api/ask` (aucune modification de prompt dans cet
  incrément).
- Les incréments 6 à 9 (histogramme, nuage/heatmap, boîte à moustaches,
  export) restent non implémentés.
