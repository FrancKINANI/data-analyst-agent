# Rapport de validation — incrément 4 `chart/v1` (2026-12-25)

**Périmètre** : type public `line` de bout en bout — parcours déterministe
d'évolution mensuelle du revenu fondé sur la série existante de
`get_monthly_revenue` (aucune nouvelle formule), preuve structurée générique de
complétude, recommandation du modèle purement indicative, adaptateur public
`line` mono-série, enveloppe et renderer Recharts `line` chargés en différé.
Le contrat public `bar` reste inchangé ; aucun autre type de graphique n'est
implémenté, aucune formule analytique ni export.

Références : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[spécification `chart/v1`](../architecture/chart-v1-spec.md),
[plan de visualisation](../architecture/visualization-plan.md),
[rapport de l'incrément 3](chart-v1-increment-3-2026-12-23.md).

## 1. Décisions techniques

### 1.1 Backend

- **Aucune nouvelle formule** : `src/agent/packs/olist/workflows/revenue_evolution.py`
  appelle `get_monthly_revenue` sur une période unique (`start_date`,
  `end_date` inclusives, `status_filter` optionnel). Chaque ligne existante
  devient un point (`month`, `label`, `revenue`, `freight`, `orders`) trié
  chronologiquement. Aucun mois absent n'est fabriqué ni complété à zéro ; un
  mois dupliqué ou une clé de mois invalide renvoyée par l'outil est refusé
  (`ToolInputError`). Les mois partiels aux bornes et les mois manquants sont
  calculés avec `is_partial_month` / `missing_months` (`analysis/period_comparison.py`,
  fonctions rendues réutilisables) et exposés dans `partial_months` /
  `missing_months`. Une trace d'outil `truncated` rend la preuve tronquée.
- **Preuve générique de complétude** (`src/agent/core/completeness.py`) :
  `build_completeness()` produit exactement `complete`, `partial_periods`,
  `missing_periods`, `truncated` (`PROOF_FIELDS`). `complete` vaut vrai seulement
  sans période partielle, sans période manquante, sans troncature et avec
  `totals_consistent=True`. `traces_truncated()` agrège les traces d'outils.
  `revenue_comparison`, `revenue_drivers` (avec
  `totals_consistent=self.decomposition.reconciled`) et `revenue_evolution`
  exposent tous `completeness` dans leur résultat.
- **Politique de sélection** (`src/agent/core/chart_selection.py`) : ne lit plus
  `change.comparable` ni `reconciled` ; elle lit et valide
  `result["completeness"]` (champs exacts, types, cohérence d'une preuve
  déclarée complète). Règles par type :
  - `truncated` ou `missing_periods` non vide → refus (`data_truncated` /
    `data_incomplete`) pour `bar` comme pour `line` ;
  - `bar` exige `complete=True` ;
  - `line` accepte des `partial_periods` déclarées et visibles, mais refuse une
    preuve négative sans période partielle ;
  - `line` exige aussi 2 à 50 points et des clés mensuelles `YYYY-MM` valides,
    uniques et strictement croissantes ; aucune troncature silencieuse.
- **Recommandation purement indicative** : seule la syntaxe de l'intention est
  strictement validée (`intent_invalid`). Le type recommandé ne sert jamais de
  veto ; la décision trace `recommendation_status` parmi `none`, `accepted`,
  `ignored_unavailable`, `ignored_divergent` et poursuit avec le candidat
  backend. Les prompts ne produisent pas encore de recommandation, le statut est
  donc `none` en pratique sur les parcours actuels.
- **Contrat `chart/v1` et adaptateur** (`src/agent/core/visualizations.py`) :
  `evolution_chart_v1` émet un spec `line` (`axes.x.kind="temporal"`,
  `scale="time"`, `order="asc"`, `axes.y.kind="quantitative"`, `scale="linear"`,
  clés `YYYY-MM` validées par `_MONTH_KEY`, sous-titre avec mois partiels,
  résumé déterministe). `to_public_chart` adapte désormais `bar` **et** `line` :
  `x.type` vaut `"category"` pour `bar` et `"temporal"` pour `line` ; les points
  `line` n'ont pas de champ `emphasis` ; multi-séries, valeurs `null` et autres
  types restent refusés explicitement.
- **API** (`src/api/main.py`) : nouvelle route `POST /api/revenue/evolution`
  (`RevenueEvolutionRequest`), branchement de `revenue_evolution` dans
  `/api/ask` (`EvolutionRequest` dans `interpret_question.py`, règle de prompt
  dédiée), payload `_evolution_payload` au format ADR-008 ; `completeness` est
  ajouté à `evidence` et à `result.valeurs_annexes` pour comparaison,
  décomposition et évolution, ainsi qu'au tour de conversation persisté.

### 1.2 Frontend

- **Types et helpers** (`web/src/lib/api.ts`, `web/src/lib/chart.ts`) :
  `ChartSpec.type` accepte `"bar" | "line"`, `x.type` `"category" | "temporal"`,
  `ChartPoint.emphasis` devient optionnelle (absente pour `line`). `chartRows`
  normalise l'emphase absente en `null` ; `chartIssue` refuse explicitement un
  type inconnu, un axe incompatible, une série vide, une valeur non finie, et
  pour `line` : moins de 2 points ou présence d'une emphase. `chartSummary`
  n'interprète `unknown` que pour `bar`.
- **Enveloppe accessible** (`web/src/components/line-chart.tsx`) : titre,
  sous-titre (mois partiels visibles), pastille `summaryLine`, résumé
  déterministe lié par `aria-describedby`, fallback `role="status"
  aria-live="polite"` « Chargement du graphique… », tableau alternatif dans un
  `<details>` **sans colonne de mise en évidence**, message `role="note"` si
  spec non rendable.
- **Renderer Recharts différé** (`web/src/components/line-chart-recharts.tsx`) :
  `next/dynamic(..., { ssr: false, loading })` ; `LineChart` Recharts avec
  `accessibilityLayer`, `Line` `type="linear"`, `fill="none"`,
  `connectNulls={false}`, points `r=3`, animation désactivée sous
  `prefers-reduced-motion`, infobulle personnalisée libellé/valeur formatée,
  libellés d'axe temporel tronqués à 14 caractères avec `<title>` complet.
  Aucune courbe lissée, aucune aire, aucune interpolation ni point implicite.
- **Dispatch** (`web/src/app/page.tsx`, `web/src/app/drivers/page.tsx`) :
  `chart.type === "line"` rend `LineChart`, sinon `BarChart` (non-régression
  `bar`).

## 2. Fichiers modifiés et ajoutés

| Fichier | Rôle |
|---|---|
| `src/agent/core/completeness.py` *(nouveau)* | Preuve structurée générique (`PROOF_FIELDS`, `build_completeness`, `traces_truncated`) |
| `src/agent/packs/olist/workflows/revenue_evolution.py` *(nouveau)* | Parcours mensuel sur `get_monthly_revenue`, mois partiels/manquants, preuve de complétude |
| `src/agent/core/chart_selection.py` | Lecture de la preuve générique, règles `bar`/`line`, recommandations indicatives tracées |
| `src/agent/core/visualizations.py` | `evolution_chart_v1`, `_MONTH_KEY`, validateur `line`, adaptateur public `bar`/`line` |
| `src/agent/packs/olist/analysis/period_comparison.py` | `is_partial_month`, `missing_months` exposés |
| `src/agent/packs/olist/workflows/revenue_change.py`, `revenue_drivers.py` | Ajout de `completeness` au résultat |
| `src/agent/packs/olist/workflows/interpret_question.py` | `EvolutionRequest`, règle de prompt, routage `revenue_evolution` |
| `src/agent/packs/olist/__init__.py`, `workflows/__init__.py` | Capacité `revenue_evolution` et exports |
| `src/api/main.py` | Route `/api/revenue/evolution`, branchement `/api/ask`, `_evolution_payload`, `completeness` dans les payloads |
| `tests/test_completeness.py`, `tests/test_revenue_evolution.py` *(nouveaux)* | 5 + 7 tests dédiés |
| `tests/test_api.py`, `tests/test_chart_selection.py`, `tests/test_interpret_question.py`, `tests/test_visualizations.py` | Tests adaptés/ajoutés pour `line`, preuve de complétude, recommandations, API |
| `web/src/lib/api.ts`, `web/src/lib/chart.ts`, `web/src/lib/chart.test.ts` | Types, helpers et tests `line` |
| `web/src/components/line-chart.tsx`, `line-chart-recharts.tsx`, `line-chart.test.tsx` *(nouveaux)* | Enveloppe accessible, renderer Recharts différé, tests |
| `web/src/app/page.tsx`, `web/src/app/drivers/page.tsx` | Dispatch par type |
| `web/src/components/bar-chart.tsx`, `bar-chart-recharts.tsx` | Gestion de l'emphase optionnelle sans régression |
| `docs/validation/screenshots/chart-v1-increment-4/` *(nouveau)* | Six captures navigateur |
| Documentation | `chart-v1-spec.md`, `visualization-plan.md`, `implementation-status.md`, `adr-review.md`, `architecture-roadmap.md`, `docs/ui.md`, `docs/capabilities.md`, `README.md`, `specs/001-enterprise-data-agent/tasks.md`, ce rapport |

## 3. Tests exécutés

- **Backend** :
  `PYTHONPATH=src .venv/bin/python -m pytest -m "not db and not llm" -q` →
  **497 passed, 41 deselected, 2 xfailed** (12,54 s). Les tests ajoutés couvrent
  notamment : ordre chronologique et égalité aux valeurs de la série existante,
  mois manquant jamais fabriqué, mois partiels déclarés et visibles, trace
  tronquée, série vide, mois dupliqué/invalide, preuve de réconciliation
  (`totals_consistent`), refus `bar` sur périodes partielles, acceptation `line`
  avec périodes partielles déclarées mais refus des périodes manquantes / de la
  troncature / d'une preuve négative sans partiel, recommandations `accepted` /
  `ignored_unavailable` / `ignored_divergent`, syntaxe d'intention invalide,
  contrat API `/api/revenue/evolution` et `/api/ask`.
- **Frontend** : `npm test` → **6 fichiers, 42 tests passés** (6,63 s),
  dont 5 tests `line-chart.test.tsx` et les cas `chart.test.ts` (ordre/libellés,
  refus un point, emphase, axe non temporel, multi-séries, résumé).
  `npm run lint` OK.
- **Non exécutés localement** : tests `-m db` (pas de `OLIST_TEST_DSN`, prévus
  en CI), tests `-m llm` et campagne fournisseur (aucune affirmation sur la
  stabilité du modèle ni clôture de D4).

## 4. Validation navigateur

Dispositif : application Next.js 16.5.1 (build de production) servie sur
`127.0.0.1:3032`, fausse API locale sur `127.0.0.1:8032` (routes `/api/health`,
`/api/sources`, `/api/capabilities`, `/api/ask` renvoyant les payloads
`line`/`bar`), Chromium piloté par Playwright 1.56.0. Le script temporaire
`web/tmp-line-validation.mjs` a été supprimé après capture.

Résultats :

- **Desktop clair 1440 px** (`line-01-desktop-light.png`) : courbe rendue avec
  6 points, pas de `.recharts-area`, `fill="none"`, segment linéaire (aucune
  courbe lissée), sous-titre « mois partiels : 2017-06 » visible, aucun
  débordement, SVG dans le viewport, aucun chevauchement de textes.
- **Tableau alternatif** (`line-02-table-alt.png`) : ouverture du `<details>`,
  6 lignes, valeurs exactes (dont `juin 2017` / `142 500,00 BRL`), **aucune
  colonne « Mise en évidence »**.
- **Clavier et infobulle** (`line-03-keyboard-tooltip.png`) : focus sur le SVG
  puis flèche affiche l'infobulle du point courant (`févr. 2017` /
  `112 000,00 BRL`).
- **Non-régression `bar`** (`line-04-bar-non-regression.png`) : le même parcours
  avec un payload `bar` affiche 2 rectangles de barre, 0 courbe, titre correct,
  aucun débordement.
- **Fenêtres étroites 432 px** (`line-05-narrow-432-light.png`,
  `line-06-narrow-432-dark.png`) : pas de débordement horizontal, SVG contenu,
  aucun chevauchement de textes ; en thème sombre `data-theme="dark"` est
  appliqué.

**Limites de cette validation** : Chromium/Playwright uniquement, avec une API
factice pour le rendu (le backend réel est couvert par les tests pytest, pas par
ce parcours navigateur) ; pas de lecteur d'écran réel ni d'audit WCAG automatisé
complet ; validations à 1440 px et 432 px, pas de matrice exhaustive
d'écrans.

## 5. Bundle

Mesures sur le build de production Next 16.5.1 (fichiers locaux `.next`,
brut / gzip -9 / brotli) :

| Route | État | Chunks | Brut (o) | gzip -9 (o) | brotli (o) |
|---|---|---:|---:|---:|---:|
| `/` | incrément 3 (référence) | 9 | 627 262 | 194 849 | 168 355 |
| `/` | **incrément 4** | 9 | 630 736 | 195 160 | 168 623 |
| `/drivers` | incrément 3 (référence) | 9 | 614 528 | 190 712 | 164 677 |
| `/drivers` | **incrément 4** | 9 | 618 020 | 191 026 | 164 913 |
| `/monitoring` | incrément 3 (référence) | 8 | 602 199 | 186 575 | 160 916 |
| `/monitoring` | **incrément 4** | 8 | 602 199 | 186 774 | 161 148 |

Chunks dynamiques du renderer (manifeste `react-loadable-manifest.json` de
`/`) :

| Entrée | Fichiers | Brut (o) | gzip -9 (o) | brotli (o) |
|---|---|---:|---:|---:|
| Renderer `bar` | `400jazo3x-b8a.js` + `2up7aiw5ut2j_.js` | 457 216 | 133 800 | 111 795 |
| Renderer `line` | `08fdt0gdot7ub.js` + `2up7aiw5ut2j_.js` | 446 268 | 129 514 | 108 045 |

- Le surcoût en chunk initial par rapport à l'incrément 3 reste limité à
  l'enveloppe et au dispatch : `/` **+3 474 o bruts** (+311 o gzip, +268 o
  brotli), `/drivers` **+3 492 o bruts** (+314 o gzip, +236 o brotli).
- `/monitoring` conserve 8 chunks et le même brut ; les micro-écarts gzip/brotli
  proviennent du redécoupage des chunks communs, aucun chunk graphique n'y est
  référencé.
- Les deux renderers restent hors chunk initial (`next/dynamic`, `ssr: false`) ;
  le chunk `line` n'est chargé qu'à l'affichage d'une carte `line`. Les fichiers
  HTML prérendus ne contiennent pas `recharts`.

## 6. Limites et non-garanties

- Aucun test `-m db` ni `-m llm` exécuté localement ; campagne réelle non
  relancée ; aucune preuve de stabilité du modèle et D4 n'est pas clôturé.
- Les prompts ne produisent pas encore de recommandation de type : la sémantique
  indicative est implémentée et testée, mais sans effet observable en production.
- Aucun nouvel incrément (barres groupées/empilées, histogramme, nuage, boîte à
  moustaches, heatmap, export) n'est commencé.

## 7. Correctif post-livraison du 2026-12-25

La CI du commit `998ebc2` (run `51855396100`) a validé les tests unitaires
Python 3.12/3.13 et le frontend (lint, tests, build), mais l'intégration
PostgreSQL a échoué sur deux tests `db` de `tests/test_api.py` :
`test_revenue_drivers_endpoint_reconciles` et
`test_ask_can_select_revenue_drivers`. Ces tests demandaient une comparaison
`2017-01-01 → 2017-03-31` vs `2018-01-01 → 2018-03-31` sur le jeu de CI réduit,
qui ne contient que janvier → juin 2017. La seconde période était donc
entièrement manquante, la preuve de complétude de `revenue_drivers` valait
`complete=False` avec `missing_periods` non vide, et la politique refusait — à
raison — le graphique `bar` (`data_incomplete`). Les deux tests attendaient
encore l'ancien comportement fondé sur `reconciled` seul.

Correctif : les deux tests `db` utilisent désormais deux périodes complètes et
présentes dans le jeu de CI (`2017-01-01 → 2017-03-31` et
`2017-04-01 → 2017-06-30`), sans modifier le code de production ni la règle de
complétude. Les tests `-m db` ne sont pas exécutables localement sans
`OLIST_TEST_DSN` ; ils sont rejoués par la CI PostgreSQL après ce correctif.
