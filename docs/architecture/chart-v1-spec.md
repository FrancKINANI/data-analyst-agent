# Spécification `chart/v1` — contrat interne validé

**Statut** : conception approuvée le 2026-12-16 par ADR-019 ; **incréments 1
et 2 implémentés le 2026-12-16** (validateur récursif, adaptateur
rétrocompatible, migration des producteurs existants, puis politique
déterministe de sélection), **incrément 3 livré le 2026-12-23** (renderer
Recharts de `bar` chargé en différé, enveloppe accessible, tableau alternatif,
refus explicite du multi-séries), **incrément 4 livré le 2026-12-25** (type
`line` de bout en bout, preuve structurée générique de complétude, sémantique
indicative des recommandations, renderer Recharts `line` chargé en différé) et
**incrément 5 livré le 2026-12-26** : types `grouped_bar` et `stacked_bar` de
bout en bout depuis le résultat déjà calculé de `revenue_drivers`, sélection
par objectifs explicites puis déduits de la question en langage naturel dans
`/api/ask` (2026-12-27), renderer Recharts multi-séries chargé en différé.
Le contrat public expose `bar`, `line` (mono-série) et `grouped_bar` /
`stacked_bar` (multi-séries, 2 à 8 séries) ; les autres types restent non
implémentés.

Référence : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[ADR-012](../../specs/001-enterprise-data-agent/ADR-012.md).
Rapport de l'incrément 1 :
[chart-v1-increment-1-2026-12-16.md](../validation/chart-v1-increment-1-2026-12-16.md).
Rapport de l'incrément 2 :
[chart-v1-increment-2-2026-12-16.md](../validation/chart-v1-increment-2-2026-12-16.md).
Rapport de l'incrément 3 :
[chart-v1-increment-3-2026-12-23.md](../validation/chart-v1-increment-3-2026-12-23.md).
Rapport de l'incrément 4 :
[chart-v1-increment-4-2026-12-25.md](../validation/chart-v1-increment-4-2026-12-25.md).
Rapport de l'incrément 5 :
[chart-v1-increment-5-2026-12-26.md](../validation/chart-v1-increment-5-2026-12-26.md).
Rapport du spike renderer :
[recharts-spike-2026-12-16.md](../validation/recharts-spike-2026-12-16.md).

## 1. Principes

- Le backend construit et valide la spécification finale. Le modèle ne fournit
  jamais de valeurs, de séries ni de spécification non validée.
- Aucun code exécutable, aucune expression, aucun callback, aucun HTML dans la
  spécification.
- Une seule source de vérité par information : les valeurs sont dans `data`,
  les libellés d'axes dans `axes`, le format dans `format`. L'adaptateur et le
  renderer dérivent le reste sans recalculer les valeurs.
- Un champ inconnu est rejeté **récursivement**. Les nombres doivent être
  finis. Les tailles sont bornées.
- Une spécification multi-séries rend toutes les séries ou est rejetée : jamais
  de rendu silencieux de la première série seulement.
- Le contrat interne est `chart/v1`. L'API publique actuelle (`charts`,
  `visualization`) reste servie par un adaptateur rétrocompatible ; aucune
  migration cassante sans décision séparée.

## 2. Schéma simplifié

Exemple minimal multi-séries (courbe temporelle) :

```json
{
  "schema_version": "chart/v1",
  "type": "line",
  "title": "Revenu mensuel par période",
  "subtitle": "montants comparables, mois complets",
  "data": {
    "x": [
      {"key": "2018-01", "label": "janv. 2018"},
      {"key": "2018-02", "label": "févr. 2018"},
      {"key": "2018-03", "label": "mars 2018"}
    ],
    "series": [
      {"id": "reference", "label": "Référence", "values": [120000.0, 135000.0, 128000.0]},
      {"id": "courante", "label": "Comparée", "values": [150000.0, 172000.0, 161000.0]}
    ]
  },
  "axes": {
    "x": {"label": "Mois", "kind": "temporal", "scale": "time", "unit": null, "order": "asc"},
    "y": {"label": "Revenu produits", "kind": "quantitative", "scale": "linear", "unit": "BRL", "zero": false}
  },
  "format": {
    "values": "currency_BRL_fr",
    "x": "month_fr",
    "decimals": 2
  },
  "presentation": {
    "legend": {"show": true, "position": "bottom"},
    "tooltip": {"show": true, "fields": ["label", "value", "unit"]},
    "missing": "reject",
    "sort": {"by": "input", "top_n": null, "others_label": null},
    "stacking": null,
    "colors": {"reference": "accent", "courante": "warn"},
    "emphasis_legend": false
  },
  "provenance": {
    "source": "olist_postgres",
    "run_id": "run-…",
    "metric": "revenue",
    "metric_version": 1,
    "capability": "revenue_evolution",
    "generated_at": "2026-12-16T00:00:00Z",
    "warnings": ["mois partiels exclus"],
    "limitations": ["description descriptive, sans prévision"]
  },
  "accessibility": {
    "summary": "Revenu mensuel par période : 3 mois, 2 séries (Référence, Comparée), unité BRL.",
    "table": {"show": true, "caption": "Données du graphique"}
  },
  "export": {
    "filename": "revenu-mensuel",
    "formats": ["svg", "csv"],
    "title": "Revenu mensuel par période"
  }
}
```

### 2.1 Sections et propriétés

| Section | Propriétés | Règle |
|---|---|---|
| Racine | `schema_version`, `type`, `title`, `subtitle?` | `schema_version` obligatoire (`chart/v1`) ; `type` dans la liste blanche ; titres non vides et bornés |
| `data` | `x`, `series` | Tableau `x` de `{key, label}` ; séries `{id, label, values}` alignées par index ; `values[i]` numérique fini ou `null` selon politique |
| `axes` | `x`, `y` | `x` : `label`, `kind` (`category`, `temporal`, `quantitative`), `scale` (`band`, `time`, `linear`), `unit?` (texte ou `null`), `order` (`input`, `asc`, `desc`). `y` : `label`, `kind` (`quantitative`), `scale` (`linear`), `unit` (texte non vide obligatoire dans cet incrément), `zero` booléen |
| `format` | `values`, `x?`, `decimals?` | Jetons énumérés uniquement (`currency_BRL_fr`, `decimal_fr`, `integer`, `percent_1`, `month_fr`, `none`) ; `decimals` entier entre 0 et 6 ; jamais de fonction d'expression |
| `presentation` | `legend`, `tooltip`, `missing`, `sort`, `stacking`, `colors`, `emphasis_legend` | Options contrôlées ; combinaisons validées par type ; `stacking` vaut `null` pour `bar`/`line`, `"grouped"` pour `grouped_bar` et `"stacked"` pour `stacked_bar` |
| `provenance` | `source`, `run_id`, `metric`, `metric_version`, `capability`, `generated_at`, `warnings`, `limitations` | `source`, `warnings`, `limitations` obligatoires ; `metric` et `metric_version` vont ensemble ; avertissements et limites affichables |
| `accessibility` | `summary`, `table` | Résumé produit de façon contrôlée à partir des données validées (voir §5) ; tableau construit depuis `data`, sans dupliquer les valeurs dans le spec |
| `export` | `filename`, `formats`, `title` | Métadonnées seulement ; l'export effectif est différé |

`emphasis` (pour les contributions) est une option de série du type `bar` :
`emphasis?: ("neutral" | "increase" | "decrease" | "unknown")[]`, alignée sur
`values`, jamais interprétée comme une valeur métier. Une série `line` portant
`emphasis` est rejetée par le validateur ; le contrat public `line` n'a pas de
champ `emphasis` sur ses points.

### 2.2 Formes de données selon le type

Le socle `chart/v1` valide uniquement les types activés par le catalogue. La
liste blanche couvre `bar`, `line`, `grouped_bar` et `stacked_bar`, tous
produits, validés, adaptés et rendus publiquement depuis l'incrément 5 :

- `bar` est produit par `comparison_chart_v1` et `contribution_chart_v1`,
  validé, adapté et rendu en mono-série ; l'adaptateur public refuse
  explicitement le multi-séries ;
- `line` est produit par `evolution_chart_v1` (série mensuelle existante),
  validé en interne (multi-séries compris) puis adapté et rendu publiquement
  en mono-série, sans `emphasis` ; l'adaptateur public refuse explicitement le
  multi-séries et les valeurs manquantes ;
- `grouped_bar` et `stacked_bar` sont produits par
  `segment_comparison_chart_v1` et `segment_composition_chart_v1` depuis le
  résultat déjà calculé de `revenue_drivers` (mêmes montants, seau inconnu et
  `others` conservés) ; l'adaptateur public accepte 2 à 8 séries alignées sans
  `emphasis` et refuse toute valeur négative pour `stacked_bar` ;
- `histogram`, `scatter`, `boxplot` et `heatmap` sont refusés par le
  validateur (`type` inconnu) et ne sont pas implémentés.

| Type | Forme `data` | Contrainte |
|---|---|---|
| `bar` (horizontale/divergente), `line`, `grouped_bar`, `stacked_bar` | `x` + `series[].values` alignés | Pour `grouped_bar`/`stacked_bar` : mêmes catégories pour chaque série ; empilement interdit si valeurs négatives |
| `histogram` | `bins: [{lower, upper, count}]` | Voir convention ci-dessous ; définition de mesure et d'intervalles approuvée avant toute implémentation ; non implémenté dans l'incrément 1 |
| `scatter` | `series[].points: [{x, y}]` | Paires numériques finies, échantillonnage/agrégation déclaré |
| `boxplot` | `series[].stats: {min, q1, median, q3, max, outliers}` | Statistiques calculées côté moteur analytique, définition des moustaches déclarée |
| `heatmap` | `cells: [{x, y, value}]` | Matrice bornée, cellules uniques, cardinalité lignes × colonnes plafonnée |

**Convention d'histogramme (précisée, différée)** : les intervalles sont
contigus et semi-ouverts à gauche, `[lower, upper)`, sauf le **dernier** qui est
fermé à droite, `[lower, upper]`, afin que la borne supérieure soit incluse une
seule fois. Chaque intervalle vérifie `lower < upper` ; les bornes sont
**strictement croissantes** (`lower[i+1] = upper[i]`, sans chevauchement). Les
effectifs `count` sont des entiers **supérieurs ou égaux à zéro** : un
intervalle vide (`count = 0`) est valide et doit rester visible. Aucune borne,
aucun intervalle et aucun effectif ne sont inventés par le moteur de
visualisation. L'histogramme n'est pas activé dans l'incrément 1.

### 2.2.1 Données temporelles

Pour un axe `x` de type `temporal` (type `line`) :

- **Format des clés** : `data.x[].key` est une date ISO 8601 bornée à
  `YYYY-MM` (granularité mensuelle) ou `YYYY-MM-DD` (granularité journalière),
  date calendaire réellement valide, année `>= 0001` ; `label` est un libellé
  d'affichage non vide et borné ;
- **Granularité et ordre** : toutes les clés d'un graphique partagent la même
  granularité (pas de mélange mois/jour) ; elles sont uniques et **strictement
  croissantes chronologiquement** (`axes.x.order` vaut `asc` pour `line`) ;
- **Producteur et sélection** : `evolution_chart_v1` émet des clés mensuelles
  `YYYY-MM` à partir des lignes de `get_monthly_revenue` ; la sélection de
  `revenue_evolution` exige en plus des clés `YYYY-MM` valides, uniques et
  strictement croissantes. Le validateur interne admet aussi `YYYY-MM-DD`,
  mais aucun producteur public de courbe journalière n'existe dans cet
  incrément ;
- **Périodes absentes** : le validateur ne fabrique ni n'insère aucune période.
  Seules les clés fournies par le résultat analytique sont représentées ; une
  période absente entre deux clés reste absente (aucune interpolation ni
  complétion à zéro) et le workflow la déclare dans
  `completeness.missing_periods` ; le sélecteur refuse alors `line`
  (`data_incomplete`) plutôt que de dessiner une série trouée ;
- **Périodes partielles** : les mois de bord incomplets sont déclarés dans
  `completeness.partial_periods` ; ils restent autorisés et visibles pour
  `line` (sous-titre et résumé accessible), alors que `bar` exige une preuve
  complète ;
- **Valeurs manquantes** : le validateur interne accepte `presentation.missing`
  à `reject` (une valeur `null` est refusée) ou `gap` (un `null` explicite est
  conservé comme trou, jamais remplacé par `0`). L'adaptateur public refuse les
  valeurs manquantes (`null`) pour `bar` et `line` : aucun trou n'est masqué
  par le contrat public.

### 2.2.2 Plafonds de validation (incrément 1)

Les bornes appliquées par `src/agent/core/visualizations.py` sont :

| Élément | Plafond / règle |
|---|---|
| Points `data.x` | 1 à 50 (`MAX_POINTS`) |
| Séries `data.series` | 1 à 8 (`MAX_SERIES`), identifiants uniques |
| Textes courts (`title`, `subtitle`, libellés d'axes, `data.x[].label`, libellé de série) | 200 caractères non vides après nettoyage (`MAX_TEXT`) |
| Clés `data.x[].key` | 120 caractères |
| Identifiant de série `id` | 64 caractères |
| Unité d'axe | 50 caractères |
| `accessibility.summary` | 2000 caractères |
| `provenance.warnings`, `provenance.limitations` | 20 messages de 500 caractères maximum chacun |
| `presentation.sort.top_n` | entier entre 1 et 50, type `bar` uniquement, `others_label` requis |
| `format.decimals` | entier entre 0 et 6 |
| `export.filename` | 100 caractères, caractères sûrs `[A-Za-z0-9._-]` |
| `export.formats` | 1 à 3 formats parmi `svg`, `png`, `csv`, sans doublon |

### 2.3 Validation obligatoire côté backend

Le validateur rejette, sans corriger silencieusement :

- tout champ inconnu à n'importe quel niveau, y compris dans `data`, `axes`,
  `format`, `presentation`, `provenance`, `accessibility` et `export` ;
- `schema_version` ou `type` inconnus, ou type désactivé dans le catalogue ;
- nombres non finis (`NaN`, `Infinity`), booléens déguisés en nombres, chaînes
  numériques ;
- longueurs de `values` différentes de `data.x`, identifiants de séries
  dupliqués, libellés vides ;
- valeurs `null` si `presentation.missing` vaut `reject` (ou vides si la
  politique n'est pas déclarée) ;
- échelles non supportées, types d'axes incompatibles avec la forme des
  données, unité absente sur un axe quantitatif métier ;
- clés temporelles hors format `YYYY-MM`/`YYYY-MM-DD`, dates invalides,
  granularités mélangées, doublons ou ordre non strictement croissant ;
- combinaisons invalides : `stacking` non nul, `sort`/`top_n` sur `line`,
  emphase sur `line`, `others_label` sans `top_n`, `emphasis_legend` sans
  emphase, `metric` sans `metric_version` (et inversement), couleur référençant
  une série inconnue, `format.x='month_fr'` sur un axe non temporel, champ
  d'infobulle dupliqué ou inconnu ;
- pour `line` : `axes.x` temporal avec échelle `time` et ordre `asc`,
  `axes.y` quantitative/linéaire, clés temporelles valides, uniformes,
  uniques et croissantes, aucune emphase ; la sélection et le rendu exigent en
  outre au moins 2 points et au plus 50 points (sans troncature) ;
- taille excessive : plafonds du §2.2.2 ;
- formats non énumérés, options de présentation ou d'export inconnues ;
- tentative de code, d'expression, de callback, de HTML ou de champ libre
  exécutable.

Le validateur ne modifie pas l'objet d'entrée et renvoie une copie normalisée.
Le backend décide aussi de la compatibilité type ↔ résultat analytique selon la
politique de sélection (§3), implémentée dans l'incrément 2
(`src/agent/core/chart_selection.py`).

## 3. Politique déterministe de sélection

L'agent fournit au backend une intention structurée (objectif analytique,
capacité demandée, type souhaité ou recommandation, justification courte). Le
backend exécute la capacité analytique puis applique la politique :

1. objectif analytique identifié ;
2. capacité analytique disponible et exécutable ;
3. forme du résultat compatible avec le type ;
4. type supporté et activé dans le catalogue ;
5. complétude suffisante (périodes partielles signalées, pas de résultat vide
   ou tronqué non déclaré, effectifs suffisants) ;
6. contraintes du type respectées (base zéro pour les barres, bornes
   d'histogramme, statistiques de boîte, cardinalité, etc.).

Si une condition échoue, le graphique est refusé avec une raison et le résultat
est rendu en texte ou tableau. Une recommandation du LLM ne remplace jamais
cette décision. L'agent ne fournit aucune valeur au moteur de visualisation.

### 3.1 Sémantique des recommandations — appliquée depuis l'incrément 4

**Décidé le 2026-12-16, implémenté le 2026-12-25.** `select_chart()` ne rejette
plus une recommandation divergente ou non rendue : seule la syntaxe de
l'intention est strictement validée (motif `intent_invalid`), la recommandation
est consignée dans `recommendation_status` (`none`, `accepted`,
`ignored_unavailable`, `ignored_divergent`) et la politique poursuit avec le
candidat backend. Les prompts ne produisent encore aucune recommandation : le
statut reste donc `none` sur les parcours livrés.

- **Syntaxe stricte** : un `recommended_type` malformé, démesuré, d'un type
  incorrect ou accompagné de champs non autorisés est refusé à la validation de
  l'intention ; l'entrée ne bénéficie d'aucune tolérance.
- **Sémantique indicative** : une recommandation est une indication, pas un
  veto. Si le type recommandé n'est pas activé au catalogue ou diffère du type
  candidat déterminé par le backend, la politique l'ignore et poursuit avec ce
  candidat dès lors que les autres conditions passent. Un résultat complet qui
  justifie `bar` reste donc visualisé en `bar` même si le modèle recommande
  `line` ou un type inconnu.
- **Traçabilité** : la décision consigne l'écart de façon stable (recommandation
  acceptée, ignorée car indisponible, ou ignorée car divergente) afin de
  pouvoir mesurer la qualité des recommandations sans les laisser piloter le
  rendu.

### 3.2 Complétude par capacité — appliquée depuis l'incrément 4

**Constat au 2026-12-16.** La politique jugeait la complétude à partir des
indicateurs propres aux deux capacités existantes : `change.comparable` pour la
comparaison et `reconciled` pour la décomposition. C'était insuffisant à mesure
que les capacités se diversifient :

- `reconciled` garantit que les contributions s'additionnent au total, pas que
  les périodes soient complètes ni qu'il n'existe pas de mois partiels ou
  manquants non visibles dans ce booléen ;
- la politique codait en dur les noms `revenue_comparison` et `revenue_drivers`
  pour choisir ses contrôles, ce qui mêle politique générique et connaissance
  métier.

**Implémenté le 2026-12-25** (`src/agent/core/completeness.py`) : chaque
workflow graphable expose `result["completeness"]`, preuve structurée construite
à partir des mêmes données que la réponse analytique, avec exactement quatre
champs : `complete` (booléen), `partial_periods` et `missing_periods` (listes de
périodes), `truncated` (booléen). La politique lit et valide cette preuve au
lieu de connaître `change.comparable`, `reconciled` ou le nom des capacités.
Une preuve absente, mal formée, incohérente (complète malgré des périodes
partielles/manquantes ou une troncature) ou négative sans période partielle est
refusée explicitement (`completeness_invalid`, `data_incomplete`). Pour `bar`,
une preuve négative est toujours refusée ; pour `line`, des périodes partielles
déclarées restent visibles et autorisées, mais les périodes manquantes, la
troncature et une preuve négative sans période partielle sont refusées.
`reconciled` ne suffit plus : un résultat non réconcilié produit
`complete=False` (`totals_consistent=False`). Les formules et les résultats
analytiques restent inchangés ; seule la déclaration de complétude est
désormais générique.

**Durcissement du 2026-12-25** : `build_completeness()` et `traces_truncated()`
refusent explicitement les types incorrects au lieu de les convertir
(`bool("false")` n'est plus vrai ; `totals_consistent`, `truncated` et
`trace.truncated` doivent être de vrais booléens). Les périodes sont validées
strictement (`YYYY-MM` ou `YYYY-MM-DD` calendaire valide) et conservées telles
quelles : aucune troncature implicite au mois, deux dates journalières
distinctes ne sont jamais fusionnées. Les parcours mensuels déclarent
explicitement leur granularité en passant des clés `YYYY-MM` ; la politique de
sélection applique la même validation aux périodes de la preuve
(`completeness_invalid`).

## 4. Adaptateur rétrocompatible

Le contrat public actuel reste :

- `charts: ChartSpec[]` ;
- `visualization: ChartSpec | null` ;
- `type: "bar" | "line" | "grouped_bar" | "stacked_bar"` depuis l'incrément 5 ;
- `bar` : `x {label, type:"category"}`, `y {label, unit}`,
  `series [{name, points [{label, value, emphasis}]}]`, `source` ;
- `line` : `x {label, type:"temporal"}`, `y {label, unit}`,
  `series [{name, points [{label, value}]}]`, `source` (pas de champ
  `emphasis` sur les points) ;
- `grouped_bar` / `stacked_bar` : `x {label, type:"category"}`, `y {label, unit}`,
  `series [{name, points [{label, value}]}]` multi-séries (2 à 8 séries,
  libellés de catégories identiques et alignés), `source`, sans `emphasis` ;
  `stacked_bar` n'admet aucune valeur négative.

Le `bar` public est le rendu **horizontal/divergent** existant : les barres
partent de zéro et s'étendent de part et d'autre selon le signe de la valeur ;
`emphasis` porte la mise en évidence (`neutral`, `increase`, `decrease`,
`unknown`). Dans `chart/v1`, la même sémantique est portée par `type: "bar"`,
`axes.x.kind = "category"`, `axes.x.scale = "band"`, `axes.y.kind =
"quantitative"`, `axes.y.scale = "linear"`, `axes.y.zero = true` et l'option
`emphasis` de la série.

Le `line` public, ajouté par l'incrément 4, est une courbe temporelle
mono-série : points dans l'ordre chronologique du spec validé, sans `emphasis`,
sans interpolation ni remplissage implicite (le renderer trace des segments
linéaires, `fill="none"`, `connectNulls={false}`), et au moins 2 points (50
maximum, sans troncature). Dans `chart/v1`, il est porté par `type: "line"`,
`axes.x.kind = "temporal"`, `axes.x.scale = "time"`, `axes.x.order = "asc"`,
`axes.y.kind = "quantitative"`, `axes.y.scale = "linear"` et aucune emphase.

Conversion exacte `chart/v1` → contrat public (`to_public_chart`, adapté de
`comparison_chart_v1` / `contribution_chart_v1` / `evolution_chart_v1` vers
l'ancien format) :

| Champ public | Source `chart/v1` | Règle |
|---|---|---|
| `type` | `type` | `"bar"` ou `"line"` ; tout autre type est refusé |
| `title` | `title` | texte conservé |
| `subtitle?` | `subtitle?` | conservé s'il est présent |
| `x.label` | `axes.x.label` | texte conservé |
| `x.type` | `axes.x.kind` | `"category"` pour `bar`, `"temporal"` pour `line` |
| `y.label` | `axes.y.label` | texte conservé |
| `y.unit` | `axes.y.unit` | unité conservée telle quelle |
| `series[k].name` | `data.series[k].label` | une seule série exigée pour `bar`/`line` ; 2 à 8 séries pour `grouped_bar`/`stacked_bar` |
| `series[k].points[i].label` | `data.x[i].label` | ordre et libellés conservés, identiques pour chaque série |
| `series[k].points[i].value` | `data.series[k].values[i]` | nombre fini strictement identique (aucun arrondi, aucun recalcul) |
| `series[k].points[i].emphasis` | `data.series[k].emphasis[i]` | `bar` : conservé, `"neutral"` si absent ; `line`, `grouped_bar`, `stacked_bar` : champ absent |
| `source` | `provenance.source` | conservé |

Pour les producteurs `bar`, les clés internes sont synthétiques et stables
(`p0`, `p1`, … dans l'ordre des points) et ne modifient pas les libellés. Pour
`line`, les clés sont les mois `YYYY-MM` fournis par le workflow, dans l'ordre
chronologique. Les informations internes sans équivalent public (`format`,
`presentation`, `provenance` hors `source`, `accessibility`, `export`, clés
`data.x[].key`) restent internes et ne sont pas exposées. L'adaptateur valide
d'abord le spec `chart/v1`, puis refuse explicitement :

- un type autre que `bar`, `line`, `grouped_bar` ou `stacked_bar` ;
- une spécification multi-séries pour `bar`/`line` (0 ou plus d'une série)
  plutôt que de n'en rendre qu'une en silence, ou un nombre de séries hors
  `2..8` pour `grouped_bar`/`stacked_bar` ;
- une valeur `null`/manquante (le contrat public n'a pas de représentation du
  trou).

Les producteurs (`comparison_chart_v1`, `contribution_chart_v1`,
`evolution_chart_v1`) construisent le `chart/v1` à partir du résultat
analytique, puis l'API applique l'adaptateur avant `sanitize`. Les valeurs,
libellés, unités et emphases des réponses `bar` restent identiques à l'ancien
format (preuve dans le rapport de l'incrément 1). Si le contrat public doit
exposer `chart/v1` ou d'autres types, une décision séparée sera nécessaire.

## 5. Accessibilité et export

- **Résumé accessible contrôlé** : `accessibility.summary` est produit par du
  code déterministe à partir des données validées (valeurs, libellés, unité,
  nombre de points/séries, mention du seau inconnu lorsqu'il est présent). Le
  LLM ne rédige pas ce résumé et aucune interprétation libre du modèle ne peut
  introduire un fait absent des résultats. Le validateur impose un texte non
  vide et borné ; il ne remplace pas la responsabilité des producteurs, qui ne
  dérivent le résumé que de `data`, `axes`, `format` et de la provenance
  calculée. Les producteurs actuels en donnent des exemples testés.
- **Tableau et nom accessible** : le tableau est construit à partir de `data`,
  sans dupliquer les valeurs dans le spec ; le renderer expose aussi un nom
  accessible au graphique (`aria-labelledby`/`aria-describedby`).
- Cible **WCAG 2.2 AA** : navigation clavier, contraste, alternatives
  textuelles, respect de `prefers-reduced-motion`, pas de dépendance unique à
  la couleur.
- Export : `export` ne contient que des métadonnées ; l'implémentation
  PNG/SVG/CSV est différée à un incrément ultérieur avec sa propre évaluation.

## 6. État de l'implémentation (incréments 1 à 5)

Implémenté dans `src/agent/core/visualizations.py` : schéma interne `chart/v1`,
validateur récursif, producteurs `comparison_chart_v1`,
`contribution_chart_v1`, `evolution_chart_v1`,
`segment_comparison_chart_v1` et `segment_composition_chart_v1`, adaptateur
`to_public_chart` (`bar`/`line` mono-série, `grouped_bar`/`stacked_bar`
multi-séries), branchement de l'API. Implémenté dans
`src/agent/core/completeness.py` : preuve structurée générique de complétude
(`complete`, `partial_periods`, `missing_periods`, `truncated`), lue par la
politique. Implémenté dans `src/agent/packs/olist/workflows/revenue_evolution.py`
et exposé par `POST /api/revenue/evolution` et `POST /api/ask` : série mensuelle
issue de `get_monthly_revenue` sans nouvelle formule, mois absents non fabriqués,
mois partiels déclarés et visibles.

Implémenté dans `src/agent/core/chart_selection.py` et branché aux quatre
points de production : intention structurée, catalogue explicite à trois
niveaux (schéma, catalogue, rendu public), ordre fixe des contrôles, décision
`selected`/`rejected`/`not_applicable` avec motif stable et
`recommendation_status` indicatif ; `bar`, `line`, `grouped_bar` et
`stacked_bar` sont sélectionnables et rendus, `revenue_drivers` garde `bar`
par défaut et accepte les objectifs explicites `composition` et
`segment_comparison` ; `line` exige une preuve de complétude permettant les
seules périodes partielles déclarées et 2 à 50 points.

Implémenté dans `web/` (incréments 3 à 5) : renderers Recharts des types
publics `bar`, `line`, `grouped_bar` et `stacked_bar`, chacun dans un chunk
chargé en différé (`next/dynamic`, `ssr: false`), fallback `role="status"`
accessible, enveloppe conservant titre/sous-titre/axes/légende, résumé
déterministe `chartSummary`, tableau alternatif HTML, infobulle, navigation
clavier, thèmes clair/sombre, respect de `prefers-reduced-motion`. Un spec
multi-séries reste refusé pour `bar`/`line` ; un spec vide, non fini, hors
type, désaligné, avec emphase sur `line` ou multi-séries, ou négatif sur
`stacked_bar` est refusé explicitement (`chartIssue`) sans rendu partiel.

Non implémenté : histogramme, nuage, boîte à moustaches, heatmap et export
effectif. Détail et résultats des tests :
[chart-v1-increment-1-2026-12-16.md](../validation/chart-v1-increment-1-2026-12-16.md),
[chart-v1-increment-2-2026-12-16.md](../validation/chart-v1-increment-2-2026-12-16.md),
[chart-v1-increment-3-2026-12-23.md](../validation/chart-v1-increment-3-2026-12-23.md),
[chart-v1-increment-4-2026-12-25.md](../validation/chart-v1-increment-4-2026-12-25.md),
[chart-v1-increment-5-2026-12-26.md](../validation/chart-v1-increment-5-2026-12-26.md).
