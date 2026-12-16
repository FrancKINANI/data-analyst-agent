# Rapport de validation — incrément 2 `chart/v1` (2026-12-16)

**Périmètre** : politique déterministe de sélection des visualisations,
intégrée aux quatre points de production existants. Aucun nouveau graphique,
aucune nouvelle capacité analytique, aucune modification des formules, des
outils, des preuves ou du contrat public `charts` / `visualization`. Aucun
fichier de `web/` n'est modifié.

Références : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[spécification `chart/v1`](../architecture/chart-v1-spec.md),
[plan de visualisation](../architecture/visualization-plan.md),
[rapport de l'incrément 1](chart-v1-increment-1-2026-12-16.md).

## 1. Audit préalable

- Les quatre points de production (`/api/revenue/compare`,
  `/api/revenue/drivers`, `_ask_payload` et `_drivers_payload` dans
  `src/api/main.py`) construisaient directement un `chart/v1` via
  `_public_chart(...)`, sans décision explicite ni motif conservé.
- Le registre fermé `src/agent/core/capabilities.py` expose `kind`, `measures`
  et `handler`, mais aucune métadonnée de visualisation : la correspondance
  capacité → besoin de graphique devait être déclarée par une politique
  dédiée, pas déduite.
- Les résultats analytiques fournissent déjà les informations utiles à la
  complétude et à la compatibilité : `partial_months`, `missing_months`,
  `change.comparable`, `warnings` pour la comparaison ; `reconciled`,
  `segments`, `others`, `warnings` pour la décomposition. Les pratiques de
  calcul de période (`period_comparison.py`) et de réconciliation
  (`analysis/revenue_drivers.py`) n'ont pas été touchées.
- L'interprétation (`interpret_question.py`) ne produit aujourd'hui aucune
  recommandation de type de graphique ni justification. La politique accepte
  néanmoins ces champs facultatifs dans son entrée structurée, sans modifier
  les prompts ni le comportement conversationnel.
- État du catalogue : `bar` est validable, produit et rendu ; `line` est
  validable en interne seulement ; `histogram`, `grouped_bar`, `stacked_bar`,
  `scatter`, `boxplot` et `heatmap` ne sont pas supportés par le schéma. Ces
  trois niveaux (schéma / catalogue / rendu public) sont désormais explicites
  dans une table unique.

## 2. Fichiers modifiés

| Fichier | Modification |
|---|---|
| `src/agent/core/chart_selection.py` | Politique déterministe : `ChartIntent`, `ChartTypeState`, `CHART_CATALOG`, `SelectionDecision`, codes de motif, `select_chart`, `build_public_chart` |
| `src/api/main.py` | Les quatre points appellent `_visualization`, qui sélectionne, construit, valide et adapte le graphique, puis enregistre la décision dans l'état du run ; `_describe_run` expose `visualization_decision` (motif stable) |
| `tests/test_chart_selection.py` | 32 tests unitaires de la politique (catalogue, sélection, refus, robustesse, déterminisme, non-mutation) |
| `tests/test_api.py` | 5 tests d'intégration des quatre points : sélection positive avec contrat public exact et refus avec réponse analytique conservée |
| `docs/architecture/visualization-plan.md` | Incrément 2 marqué achevé ; incréments 3 à 9 non implémentés |
| `docs/architecture/chart-v1-spec.md` | État de la politique de sélection et du catalogue mis à jour |
| `docs/architecture/implementation-status.md`, `adr-review.md`, `architecture-roadmap.md`, `docs/ui.md` | Statut aligné, toujours `partial` pour le rendu |
| `specs/001-enterprise-data-agent/tasks.md` | Incrément 2 coché, incréments 3 à 8 non commencés |

## 3. Décisions techniques

- **Entrée structurée bornée** : `ChartIntent(objective, capability,
  recommended_type=None, justification=None)`. Champs inconnus, types
  incorrects, valeurs vides pour `objective`/`capability`, textes démesurés
  (`objective` 100, `capability` 100, `recommended_type` 40, `justification`
  500 caractères) sont refusés sans correction. Une justification vide est
  tolérée et normalisée à `None`. Un objet construit directement est revalidé.
- **Résultat explicite** : `SelectionDecision(status, chart_type, reason,
  detail, objective, capability)` avec `selected`, `rejected` ou
  `not_applicable`. Le motif (`reason`) est stable et testé ; `detail` est
  explicatif. La décision est conservée dans `state.data` et visible dans le
  détail du run (`/api/runs/{id}`), sans être ajoutée au contrat public de la
  réponse analytique.
- **Ordre fixe des contrôles** : objectif reconnu → capacité connue, analytique
  et exécutable → résultat cohérent avec la capacité (capacité exécutée,
  objectif/capacité, résultat présent) → structure du résultat compatible avec
  le type candidat → type autorisé et sélectionnable (recommandation contrôlée
  puis type candidat déterminé par le backend) → complétude suffisante
  (vide, période partielle, décomposition non réconciliée) → contraintes du
  type (`bar` : 50 points maximum) → construction, validation `chart/v1` et
  adaptation publique. Le premier échec arrête la chaîne ; aucun graphique
  n'est produit et le résultat analytique reste intact.
- **Catalogue à trois niveaux** : `bar` (schéma ✓, catalogue ✓, rendu ✓) ;
  `line` (schéma ✓, catalogue ✓, rendu ✗) : toute recommandation `line` est
  refusée (`type_not_publicly_rendered`) ; les six autres types documentés
  sont `schema_known=False`. Deux motifs distincts couvrent un type connu mais
  désactivé au catalogue (`type_not_catalog_enabled`) et un type inconnu
  (`type_not_supported`).
- **Non-troncature** : `contribution_chart_v1` limite par défaut l'affichage à
  12 segments. La politique vérifie qu'aucun point attendu du résultat n'est
  perdu par le producteur ; une troncature silencieuse est refusée
  (`data_truncated`) plutôt que présentée comme complète.
- **Capacités sans graphique** : une capacité non analytique (`describe_schema`,
  `converse`) ou analytique sans producteur (`order_count`) renvoie
  `not_applicable` ; aucun graphique n'est inventé pour ces parcours.
- **Sécurité et déterminisme** : aucune exécution de code, d'expression, de
  callback ou de HTML issus du modèle ; les producteurs restent des fonctions
  Python du dépôt ; la politique n'utilise ni LLM ni réseau ; les données
  d'entrée ne sont jamais mutées ; une recommandation du modèle ne peut ni
  activer un type désactivé, ni autoriser une capacité inconnue, ni rendre
  complet un résultat incomplet, ni changer les valeurs ou contourner le
  validateur.
- **Intégration sans changement de contrat** : `_visualization` remplace
  `_public_chart` aux quatre points ; `to_public_chart` et les producteurs
  existants sont réutilisés sans modification ; aucune réponse historique
  valide n'est modifiée dans ses champs, valeurs, libellés, unités, emphases
  ou provenance.

## 4. Tests exécutés et preuves

### Tests unitaires de la politique (sans LLM ni réseau)

`PYTHONPATH=src .venv/bin/python -m pytest tests/test_chart_selection.py -q`
→ **32 passed**.

Couvrent notamment : les trois états du catalogue ; sélection positive d'une
comparaison et d'une décomposition avec égalité exacte au contrat public ;
recommandation absente, identique, contradictoire ; justification vide,
à la limite et excessive ; entrée malformée (non-objet, champ inconnu, types
incorrects) ; objectif inconnu ; capacité inconnue, non exécutable, non
analytique, non graphable ; capacité exécutée différente ; objectif
incompatible avec la capacité ; recommandation `line`, type non supporté, type
désactivé, conflit de recommandation ; résultat absent, vide, incomplet,
incompatible (valeurs non finies, booléens, libellés/valeurs manquants),
tronqué avant ou pendant la production ; spécification finale invalide ou
absente ; déterminisme et non-mutation du résultat ; refus sans altération du
résultat analytique.

### Tests d'intégration des parcours (sans LLM ni réseau)

`PYTHONPATH=src .venv/bin/python -m pytest tests/test_api.py -q`
→ **54 passed, 6 skipped** (tests `db` sans `OLIST_TEST_DSN`).

Dont les 5 nouveaux tests : refus sur `/api/revenue/compare` et
`/api/revenue/drivers` avec `charts: []`, `visualization: null`, réponse
analytique conservée et motif dans le détail du run ; sélection positive de
`_ask_payload` (comparaison) et `_drivers_payload` (décomposition) avec
égalité exacte au contrat public historique et décision `selected` ; refus de
`_drivers_payload` avec réponse conservée. Ces tests passent par des étapes
factices et vérifient le branchement backend, pas le comportement d'un modèle
réel.

### Non-régression API et contrat graphique

`PYTHONPATH=src .venv/bin/python -m pytest tests/test_visualizations.py
tests/test_api.py -q` → **100 passed, 6 skipped**.

Les tests historiques de non-régression (`test_revenue_compare_keeps_legacy_visualization_contract`,
`test_revenue_drivers_keeps_legacy_visualization_contract`) restent verts sans
modification de leurs attentes : valeurs, libellés, unités, emphases,
sous-titres, source et structure `charts`/`visualization` sont identiques.
Les 41 tests du validateur, de l'adaptateur et des producteurs restent verts.

### Suite complète non-DB

`PYTHONPATH=src .venv/bin/python -m pytest -m "not db" -q` →
**462 passed, 3 skipped (`llm`), 38 deselected (`db`), 2 xfailed, 1 warning**.
`python -m compileall -q src` et `git diff --check` sont OK.

### PostgreSQL, frontend et CI

- **PostgreSQL** : aucun test `db` exécuté localement (pas de
  `OLIST_TEST_DSN`) ; la CI d'intégration les exécute sur Olist complet. Les
  endpoints `/api/revenue/compare` et `/api/revenue/drivers` conservent leurs
  tests `db` inchangés.
- **Frontend / Recharts** : aucun fichier de `web/` modifié, aucune dépendance
  ajoutée ; la CI exécute `npm test`, `npm run lint` et `npm run build` sans
  changement.
- **LLM** : aucun test `-m llm` ni campagne fournisseur lancé ; la politique
  est purement déterministe et les tests unitaires ne valident pas un
  comportement de modèle réel.

## 5. Limites et écarts connus

- **Aucun rendu nouveau** : seul `bar` est rendu publiquement par le composant
  React/CSS existant inchangé ; `line` reste validé sans producteur ni rendu ;
  les autres types ne sont pas implémentés. Le renderer Recharts relève de
  l'incrément 3.
- **Recommandation de modèle non branchée dans les prompts** : la politique
  accepte `recommended_type` et `justification` et les contrôle, mais
  `interpret_question.py` ne produit pas encore ces champs ; les brancher
  demanderait une modification de prompt et une nouvelle campagne, hors
  périmètre de cet incrément.
- **Décision exposée dans le détail du run uniquement** : le contrat public
  `charts`/`visualization` n'est pas étendu ; le motif est conservé dans
  l'état du run pour l'audit et les tests.
- **Contraintes de type encore minimales** : seule la cardinalité de `bar` est
  contrôlée dans cet incrément ; les contraintes propres à `line` (temporalité,
  périodes manquantes) seront activées avec son producteur (incrément 4).
- **Accessibilité, export, artefacts persistés** : inchangés par rapport à
  l'incrément 1.
- **D4** : toujours partiel (coût USD et charge multi-principaux non mesurés) ;
  aucune affirmation de stabilité LLM ajoutée.
