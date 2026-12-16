# Spécification `chart/v1` — proposition architecturale validée

**Statut** : conception approuvée le 2026-12-16 par ADR-019. **Aucun code
d'implémentation n'est livré par ce document** ; le contrat actuel `bar` reste
le seul produit par l'API.

Référence : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[ADR-012](../../specs/001-enterprise-data-agent/ADR-012.md).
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
    "summary": "Le revenu comparé dépasse la référence sur les trois mois affichés.",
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
| `axes` | `x`, `y` | `x` : `label`, `kind` (`category`, `temporal`, `quantitative`), `scale` (`band`, `time`, `linear`), `unit?`, `order` (`input`, `asc`, `desc`). `y` : `label`, `kind` (`quantitative`), `scale` (`linear`), `unit?`, `zero` booléen |
| `format` | `values`, `x?`, `decimals?` | Jetons énumérés uniquement (`currency_BRL_fr`, `integer`, `percent_1`, `month_fr`, `none`) ; jamais de fonction d'expression |
| `presentation` | `legend`, `tooltip`, `missing`, `sort`, `stacking`, `colors`, `emphasis_legend` | Options contrôlées ; combinaisons validées par type |
| `provenance` | `source`, `run_id`, `metric`, `metric_version`, `capability`, `generated_at`, `warnings`, `limitations` | Champs de provenance obligatoires ; avertissements et limites affichables |
| `accessibility` | `summary`, `table` | Résumé textuel généré à partir des données validées ; tableau construit depuis `data`, sans dupliquer les valeurs dans le spec |
| `export` | `filename`, `formats`, `title` | Métadonnées seulement ; l'export effectif est différé |

`emphasis` (si nécessaire pour les contributions) est une option de série :
`emphasis?: ("neutral" | "increase" | "decrease" | "unknown")[]`, alignée sur
`values`, jamais interprétée comme une valeur métier.

### 2.2 Formes de données selon le type

Le socle `chart/v1` valide uniquement les types activés par le catalogue. Les
formes suivantes sont réservées aux incréments ultérieurs et ne sont pas
implémentées :

| Type | Forme `data` | Contrainte |
|---|---|---|
| `bar` (horizontale/divergente), `line`, `grouped_bar`, `stacked_bar` | `x` + `series[].values` alignés | Pour `grouped_bar`/`stacked_bar` : mêmes catégories pour chaque série ; empilement interdit si valeurs négatives |
| `histogram` | `bins: [{lower, upper, count}]` | Bornes croissantes, effectifs entiers positifs, définition de mesure et d'intervalles approuvée avant implémentation |
| `scatter` | `series[].points: [{x, y}]` | Paires numériques finies, échantillonnage/agrégation déclaré |
| `boxplot` | `series[].stats: {min, q1, median, q3, max, outliers}` | Statistiques calculées côté moteur analytique, définition des moustaches déclarée |
| `heatmap` | `cells: [{x, y, value}]` | Matrice bornée, cellules uniques, cardinalité lignes × colonnes plafonnée |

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
- combinaisons invalides : `stacking` sur `line`/`scatter`, `sort`/`top_n` sur
  série temporelle, emphase sur un type qui ne la supporte pas, légende ou
  infobulle avec des champs inconnus ;
- taille excessive : nombre de points, séries, catégories, cellules, longueur
  des textes et des libellés (plafonds exacts fixés par l'implémentation et
  testés) ;
- formats non énumérés, options de présentation ou d'export inconnues ;
- tentative de code, d'expression, de callback, de HTML ou de champ libre
  exécutable.

Le backend décide aussi de la compatibilité type ↔ résultat analytique selon la
politique de sélection (§3).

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

## 4. Adaptateur rétrocompatible

Le contrat public actuel reste :

- `charts: ChartSpec[]` ;
- `visualization: ChartSpec | null` ;
- `type: "bar"`, `x {label, type:"category"}`, `y {label, unit}`,
  `series [{name, points [{label, value, emphasis}]}]`, `source`.

L'adaptateur produit ce format depuis `chart/v1` pour les réponses existantes,
sans changer les valeurs ni les champs métier. Jusqu'à l'incrément de parité,
le comportement livré reste inchangé. Si le contrat public doit exposer
`chart/v1`, une décision séparée sera nécessaire.

## 5. Accessibilité et export

- Alternative accessible : `accessibility.summary` (texte dérivé des données
  validées) et tableau construit à partir de `data` ; le renderer expose aussi
  un nom accessible au graphique (`aria-labelledby`/`aria-describedby`).
- Cible **WCAG 2.2 AA** : navigation clavier, contraste, alternatives
  textuelles, respect de `prefers-reduced-motion`, pas de dépendance unique à
  la couleur.
- Export : `export` ne contient que des métadonnées ; l'implémentation
  PNG/SVG/CSV est différée à un incrément ultérieur avec sa propre évaluation.
