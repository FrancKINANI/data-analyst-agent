# Rapport de validation — incrément 1 `chart/v1` (2026-12-16)

**Périmètre** : contrat interne `chart/v1`, validateur backend récursif,
adaptateur rétrocompatible vers le contrat public `bar`, migration des
producteurs existants, traitement explicite des spécifications multi-séries.
Aucun nouveau graphique n'est rendu, aucun renderer n'est intégré, aucune
formule analytique ni aucun comportement conversationnel n'est modifié.

Références : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[spécification `chart/v1`](../architecture/chart-v1-spec.md),
[plan de visualisation](../architecture/visualization-plan.md).

## 1. Fichiers modifiés

| Fichier | Modification |
|---|---|
| `src/agent/core/visualizations.py` | Contrat `chart/v1`, validateur récursif, adaptateur `to_public_chart`, producteurs `comparison_chart_v1` et `contribution_chart_v1` |
| `src/api/main.py` | Les quatre points de production de graphique (`/api/revenue/compare`, `/api/revenue/drivers`, `/api/ask` comparaison et décomposition) construisent le `chart/v1` puis passent par l'adaptateur public |
| `tests/test_visualizations.py` | Tests de validation adverse, de temporalité, de tailles, de combinaisons invalides, de multi-séries et de compatibilité stricte de l'adaptateur |
| `tests/test_api.py` | Deux tests de non-régression HTTP sans base : contrat graphique exact de `/api/revenue/compare` et `/api/revenue/drivers` |
| `docs/architecture/chart-v1-spec.md` | Précisions histogramme, temporalité, résumé accessible contrôlé, adaptateur, plafonds, état d'implémentation |
| `docs/architecture/visualization-plan.md` | Incrément 1 marqué achevé ; chargement différé Recharts à évaluer dans l'application réelle ; conventions histogramme et temporalité |
| `docs/architecture/implementation-status.md` | Statut de visualisation mis à jour, toujours `partial` |
| `docs/architecture/adr-review.md`, `docs/architecture/architecture-roadmap.md`, `docs/ui.md` | Références de statut alignées |
| `specs/001-enterprise-data-agent/tasks.md` | Incrément 1 coché, incréments suivants non commencés |

Aucun fichier de `web/` n'est modifié ; aucune dépendance n'est ajoutée.

## 2. Décisions techniques

- **Contrat interne unique** : `schema_version: "chart/v1"` ; sections `data`,
  `axes`, `format`, `presentation`, `provenance`, `accessibility`, `export`.
  Une seule source de vérité par information ; aucun code, expression,
  callback ni HTML dans le spec.
- **Types activés** : `bar` (validé, produit, adapté) et `line` (validé
  seulement, multi-séries compris, sans producteur ni rendu public).
  `histogram`, `grouped_bar`, `stacked_bar`, `scatter`, `boxplot` et `heatmap`
  sont hors liste blanche et donc refusés. L'histogramme n'est pas implémenté.
- **Validation récursive stricte** : tout champ inconnu est refusé à chaque
  niveau ; nombres non finis, booléens déguisés en nombres, chaînes
  numériques, `null` sous politique `reject`, doublons de clés ou d'identifiants
  de séries, séries mal alignées, valeurs/emphases de mauvaise longueur,
  échelles ou combinaisons invalides sont rejetés sans correction silencieuse.
- **Plafonds** : 50 points, 8 séries, 200 caractères pour les textes courts
  (clé 120, identifiant de série 64, unité 50), résumé 2000, 20 messages de
  500 caractères, `top_n` entre 1 et 50, `decimals` entre 0 et 6, nom d'export
  100 caractères et 1 à 3 formats uniques.
- **Temporalité** : clés `YYYY-MM` ou `YYYY-MM-DD` ISO 8601, dates valides,
  granularité uniforme, strictement croissantes chronologiquement. Les périodes
  absentes ne sont jamais fabriquées. `presentation.missing` vaut `reject`
  (`null` refusé) ou `gap` (`null` conservé comme trou, jamais remplacé par 0).
- **Emphase** : option de série `bar` uniquement dans cet incrément, alignée sur
  `values` ; refusée sur `line`.
- **Résumé accessible contrôlé** : les producteurs construisent
  `accessibility.summary` par du code déterministe à partir des valeurs, unités,
  libellés et du nombre de segments ; le LLM ne rédige pas ce résumé et aucune
  interprétation libre ne peut ajouter un fait absent des résultats. Le
  validateur exige un texte non vide et borné.
- **Adaptateur** : `to_public_chart` valide d'abord le `chart/v1`, puis produit
  exactement le format public existant (`type: "bar"`, `x`, `y`, `series`,
  `source`, `title`, `subtitle?`). Valeurs, libellés, unités et emphases sont
  conservés à l'identique (`emphasis` par défaut `"neutral"`). Il refuse
  explicitement tout type autre que `bar`, toute spécification à zéro ou
  plusieurs séries et toute valeur manquante : aucune série n'est ignorée en
  silence.
- **Producteurs** : `comparison_chart_v1` et `contribution_chart_v1` remplacent
  les anciens `comparison_chart` / `contribution_chart` (aucun autre appelant
  dans le dépôt). Les anciens `build_bar_chart` / `validate_chart`, internes et
  sans appelant restant, sont remplacés par le validateur `chart/v1`.

## 3. Preuves de compatibilité API

- Deux tests HTTP non-DB dans `tests/test_api.py` injectent une étape factice
  dans `/api/revenue/compare` et `/api/revenue/drivers` et comparent l'égalité
  exacte de `visualization` et de `charts[0]` au contrat public historique
  (champs, ordre des segments, valeurs, unité, sous-titre, source, emphases
  `increase`/`unknown`/`decrease`/`neutral`).
- Les tests de compatibilité unitaire de l'adaptateur comparent l'égalité
  exacte de `to_public_chart(...)` aux mêmes réponses attendues.
- Les tests API existants (dont ceux marqués `db`, exécutés par la CI
  d'intégration) continuent d'affirmer le format public `bar`,
  `charts[0] == visualization`, l'unité et le nombre de points.
- Comparaison différentielle locale (script ponctuel hors dépôt) entre
  l'ancienne et la nouvelle implémentation : 4 comparaisons et 5 variantes de
  décomposition × 3 limites, **0 écart**. Les cas représentatifs sont couverts
  par les tests committés.
- Aucun champ public n'est ajouté ni retiré ; `chart/v1` reste interne et
  n'est pas exposé par l'API.

## 4. Tests exécutés

| Commande | Résultat |
|---|---|
| `.venv/bin/python -m compileall -q src` | OK |
| `PYTHONPATH=src .venv/bin/python -m pytest tests/test_visualizations.py -q` | **41 passed** |
| `PYTHONPATH=src .venv/bin/python -m pytest tests/test_visualizations.py tests/test_api.py -q` | **62 passed, 6 skipped** (tests `db` sans `OLIST_TEST_DSN`) |
| `PYTHONPATH=src .venv/bin/python -m pytest -m "not db" -q` | **424 passed, 3 skipped (`llm`), 38 deselected (`db`), 2 xfailed, 1 warning** |
| `git diff --check` | OK |

Les tests ajoutés couvrent : champs inconnus à tous les niveaux (racine,
`data`, `data.x[]`, `data.series[]`, `axes`, `axes.x`, `axes.y`, `format`,
`presentation`, `legend`, `tooltip`, `sort`, `provenance`, `accessibility`,
`accessibility.table`, `export`, champ arbitraire `onclick`), nombres non finis
(`NaN`, `±Infinity`) et types incorrects, séries dupliquées ou mal alignées,
tailles excessives, combinaisons invalides, clés temporelles, politique de
valeur manquante, multi-séries explicites et refus de l'adaptateur.

## 5. Limites et écarts connus

- **Aucun rendu nouveau** : `line` n'a ni producteur ni rendu ; `histogramme`,
  barres groupées/empilées, nuage, boîte à moustaches et heatmap ne sont pas
  implémentés. Seul `bar` est rendu publiquement, par le composant React/CSS
  existant inchangé.
- **Politique de sélection non implémentée** : elle relève de l'incrément 2.
- **Recharts non intégré** : pas de changement de frontend, pas de mesure de
  bundle dans `web/` à ce stade ; le chargement différé est ajouté au plan
  d'intégration (incrément 3) et le coût du bundle ne sera accepté qu'après
  mesure dans l'application réelle.
- **Accessibilité** : le résumé est déterministe et testé pour les deux
  producteurs, mais aucune vérification avec un vrai lecteur d'écran ni audit
  WCAG complet n'est réalisée dans cet incrément ; le rendu public actuel n'a
  pas d'alternative tableau intégrée.
- **Export** : métadonnées validées seulement ; export effectif différé.
- **Tests base et navigateur** : non exécutés localement faute de DSN ; la CI
  exécute la suite `db` sur PostgreSQL et le frontend (lint, tests, build).
  Aucun test `llm` ni campagne fournisseur n'a été lancé.
- **Plafonds** : les valeurs (50 points, 8 séries, longueurs de texte, etc.)
  sont des choix d'implémentation explicites pour l'incrément 1 ; toute
  évolution ultérieure devra être documentée et testée sans affaiblir le
  contrat.
- **Résumé accessible** : le validateur garantit sa forme (texte non vide et
  borné) ; la garantie qu'aucun fait absent n'est introduit repose sur les
  producteurs déterministes, et devra être maintenue par chaque nouveau
  producteur avec des tests dédiés.
