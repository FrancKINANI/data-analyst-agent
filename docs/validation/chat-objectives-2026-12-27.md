# Objectifs de graphique depuis le chat — validation du 2026-12-27

Vérifie la capacité ajoutée à Sabi de produire `stacked_bar` (composition) et
`grouped_bar` (comparaison par segment) depuis une question libre, sans champ
`objective` explicite. Aucun secret n'est affiché. Aucun commit n'a été créé.

## 1. Détection des trois objectifs avec le vrai modèle

Modèle principal isolé (`LLM_FALLBACK_MODEL=""`, aucun repli) :
`nvidia/nemotron-3.5-super-vl-120b-a12b`, température par défaut, appels réels
via `OpenAICompatibleLLM` et `interpret_question`. Les trois questions portent
sur les périodes T1 2017 / T1 2018 et l'axe `category`.

| Attendu | Question | Objet obtenu | Capacité | Objectif | Attribut `top` | Latence | Jetons | Verdict |
|---|---|---|---|---|---:|---:|---|---|
| `decomposition` | « quelles catégories de produits expliquent la variation du revenu entre le T1 2017 et le T1 2018 ? » | `PeriodsRequest` | `revenue_drivers` | `decomposition` | `null` | 14,4 s | 2 680 | OK (avec `LLM_TIMEOUT_S=60`) |
| `composition` | « quelle est la répartition du revenu par catégorie entre le T1 2017 et le T1 2018 ? » | `PeriodsRequest` | `revenue_drivers` | `composition` | `null` | 21,2 s | 2 839 | OK |
| `segment_comparison` | « compare le revenu de chaque catégorie entre le T1 2017 et le T1 2018 » | `PeriodsRequest` | `revenue_drivers` | `segment_comparison` | `null` | 18,4 s | 2 690 | OK |

Les trois appels renvoient les bonnes périodes
(`2017-01-01 → 2017-03-31` et `2018-01-01 → 2018-03-31`), la dimension
`category`, et l'objectif attendu.

**Timeout observé** : au premier passage avec le délai par défaut
`LLM_TIMEOUT_S=30`, la question `decomposition` a dépassé 30 s
(`LLMTimeout`) ; relancée seule avec `LLM_TIMEOUT_S=60`, elle a répondu
correctement en 14,4 s. Au total : **3/3 objectifs correctement classés** quand
le délai laisse au modèle le temps de raisonner, **2/3 avec le délai par
défaut de 30 s** (un timeout, pas une mauvaise classification). Ceci reste une
mesure ponctuelle, pas une garantie de stabilité.

## 2. Validation navigateur du chat

**Dispositif** : application Next.js de production (`npm run build` +
`next start`) sur `127.0.0.1:3015`, API FastAPI sur `127.0.0.1:8012` connectée à
PostgreSQL Olist complet (`99 441` commandes, `112 650` lignes
`olist.order_items`), fournisseur factice déterministe
`web/scripts/stub-llm.mjs` en mode `smart`. Chromium headless (Playwright
1.56), viewport `1440 × 980`. Le fournisseur factice renvoie l'objectif
attendu pour les deux formulations testées ; la classification réelle est
mesurée dans la section 1.

Commande : `npm run validate:browser:chat-charts`
(`web/scripts/browser-validation-chat-charts.mjs`).

**Vérifications** (aucune erreur console ni `pageerror`) :

- **Exemples** : cinq exemples visibles sur l'accueil, dont « Voir la
  composition » et « Comparer par segment » avec leurs questions complètes.
- **Composition via l'exemple** : un clic sur « Voir la composition » ouvre le
  graphique « Composition du revenu par segment » ; légende de 8 séries
  (segment `category inconnue` et « autres » inclus), résumé
  `2 catégories · 8 séries · revenu produits`, tableau alternatif à 2 lignes
  (référence, comparée), pied de graphique « barres empilées · axe des
  abscisses : période ».
- **Comparaison par segment via question libre** : la saisie de « compare le
  revenu de chaque catégorie entre le T1 2017 et le T1 2018 » ouvre
  « Revenu par segment et par période » ; légende « Référence » / « Comparée »
  (2 séries), 13 catégories (dont « autres » et « catégorie inconnue »), 26
  rectangles SVG, tableau alternatif à 13 lignes avec les deux séries
  alignées, pied de graphique « barres groupées · axe des abscisses :
  Catégorie produit ».

**Captures** (`docs/validation/screenshots/chat-charts/`) :
`01-examples.png`, `02-chat-composition-stacked.png`,
`03-chat-segment-comparison-grouped.png`.

## 3. Reproduction

```bash
# 1. PostgreSQL Olist en écoute, puis variables exportées
set -a && . ./.env && set +a

# 2. fournisseur factice
node web/scripts/stub-llm.mjs 8090 smart &

# 3. API avec le fournisseur factice
export LLM_API_KEY=stub-key LLM_BASE_URL=http://127.0.0.1:8090 LLM_FALLBACK_MODEL=""
export RUNS_DB=/tmp/chat-charts/runs.sqlite3 SPANS_FILE=/tmp/chat-charts/spans.jsonl
export CONVERSATIONS_DB=/tmp/chat-charts/conversations.sqlite3 BUDGET_DB=/tmp/chat-charts/budget.sqlite3
PYTHONPATH=src .venv/bin/uvicorn api.main:app --port 8012 &

# 4. interface de production
cd web && npm run build && API_URL=http://127.0.0.1:8012 npx next start -p 3015 &

# 5. validation navigateur
cd web && npm run validate:browser:chat-charts
```

## 4. Limites

- La validation navigateur utilise un fournisseur factice pour être
  déterministe : elle prouve les exemples, le parcours du chat et le rendu des
  deux types, pas la classification du modèle réel (mesurée séparément au
  § 1 sur un seul essai par question).
- Un seul viewport (`1440 × 980`), un seul thème ; les validations mobile et
  clair/sombre de l'incrément 5 restent celles du rapport
  [`chart-v1-increment-5-2026-12-26.md`](chart-v1-increment-5-2026-12-26.md).
- Pas d'audit lecteur d'écran réel ni de conformité WCAG complète.
