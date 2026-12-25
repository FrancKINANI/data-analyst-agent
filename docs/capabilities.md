# Catalogue de capacités

> **Statut : livré le 2026-12-12; révisé le 2026-12-14** pour le quatrième type
> (`conversation`) et la capacité `converse`, puis le **2026-12-25** pour la
> capacité `revenue_evolution`. Source de vérité :
> `src/agent/core/capabilities.py` (capacités du cœur) et
> `src/agent/packs/olist/__init__.py` (capacités analytiques du pack Olist).
> Ce document est un reflet : si les deux divergent, le code a raison.

## 1. Rôle

Le catalogue est **fermé et borné**. C'est la liste de ce que le modèle a le
droit de choisir, et rien d'autre :

- il choisit un **nom** et des **arguments déclarés** ;
- il ne peut pas inventer une capacité, passer un argument non prévu (un DSN,
  une table hors périmètre) ni contourner les bornes de l'outil ;
- une sélection hors catalogue est **refusée** avec la liste des choix possibles,
  jamais devinée.

Quatre types (`KINDS` dans `core/capabilities.py`) :

| Type | Sens | Exécution |
|---|---|---|
| `inspection` | introspection de schéma bornée | `CapabilityStep` |
| `discovery` | ce que le registre contient déjà | `CapabilityStep` |
| `analysis` | parcours analytique existant | une étape dédiée, pas `CapabilityStep` |
| `conversation` | réponse en langage naturel, sans exécution analytique | `DialogueStep` |

Le type `conversation` a été introduit le 2026-12-13 avec le parcours `converse`,
conformément à la cible d'ADR-016, et **formalisé par ADR-018 le 2026-12-14**.
Il décrit ce que `converse` fait réellement : une réponse en langage naturel
ancrée dans le registre, sans calcul, sans SQL et sans graphique. Il n'implique
ni espace de travail, ni mémoire longue, ni plan multi-étapes : la vision
d'ADR-016 reste une direction, pas un état livré.

Chaque réponse qui nomme une capacité porte la même métadonnée (ADR-018) :
`name`, `kind`, `source_id`, `measures`, `dimension`, `executable`, `arguments`.
Elle est produite par `capability_metadata()` dans `src/api/main.py`, exposée par
`/api/ask`, `/api/revenue/compare`, `/api/revenue/drivers` et
`/api/revenue/evolution`, et inscrite dans le run persisté.

## 2. Qui décide quoi

| Moment | Où | Ce qui se passe |
|---|---|---|
| Déclaration | `core/capabilities.py`, `packs/olist/__init__.py` | `register_capability()` à l'import ; un nom déjà pris est refusé |
| Choix | `workflows/interpret_question.py` | le modèle renvoie `capability` + arguments ; `capability_prompt()` lui donne une ligne par entrée |
| Validation | `parse_interpretation()` | nom connu, type respecté, arguments déclarés, domaine validé |
| Exécution | `CapabilityStep` ou le workflow du pack | seule la couche outil touche PostgreSQL |
| Exposition | `GET /api/capabilities` | `selectable = catalogue_payload()` |
| Interface | `web/src/app/page.tsx` | le sélecteur est dérivé de `selectable`, sans liste écrite à la main |

## 3. Catalogue livré

Les arguments optionnels portent un `?` dans `inputs` et dans le prompt.

| Nom | Type | Arguments | Exécution | Mesure |
|---|---|---|---|---|
| `describe_schema` | inspection | `source_id`, `table?` | `CapabilityStep` | — |
| `list_data_sources` | discovery | aucun | `CapabilityStep` | — |
| `describe_data_source` | discovery | `source_id` | `CapabilityStep` | — |
| `list_capabilities` | discovery | aucun | `CapabilityStep` | — |
| `revenue_comparison` | analysis | `base_start`, `base_end`, `current_start`, `current_end`, `status_filter?` | `RevenueComparisonStep` | `revenue` |
| `revenue_drivers` | analysis | mêmes périodes, `dimension?`, `top?` | `RevenueDriversStep` | `revenue` |
| `revenue_evolution` | analysis | `start_date`, `end_date`, `status_filter?` | `RevenueEvolutionStep` | `revenue` |
| `order_count` | analysis | `start_date?`, `end_date?`, `status_filter?` | `OrderCountStep` | `order_count` |
| `converse` | conversation | aucun argument analytique | `DialogueStep` | — |

Le format de réponse est celui d'ADR-008 (`response`, `evidence`, `result`,
`trace`, `limitations_globales`) ; les capacités analytiques y ajoutent
`charts` / `visualization` quand un graphique est justifié (`docs/ui.md`).

`order_count` sans période ni contexte temporel actif prend **toute la
couverture disponible** (`COVERAGE_START` → `COVERAGE_END`) et l'indique dans la
réponse, avec la définition, les exclusions de statut par défaut et la règle
« une commande sans ligne d'article n'est pas comptée ». Une période explicite
ou un suivi réécrit reste prioritaire.

## 4. Ce que la sélection ne peut pas faire

- **Inventer un nom** : `get_capability()` lève `ToolInputError` en listant les
  noms disponibles.
- **Passer un argument non déclaré** : refus explicite, arguments acceptés
  rappelés. `status_filter` doit appartenir aux statuts du domaine.
- **Exécuter une analyse via `CapabilityStep`** : une capacité `analysis` n'a
  pas de gestionnaire ; elle passe par son parcours.
- **Sortir du périmètre** : `source_id` inconnu et `table` absente de
  `allowed_tables` sont refusés avant tout accès.
- **Dépasser la couverture** : les dates sont validées contre
  `COVERAGE_START` / `COVERAGE_END`, les bornes sont incluses.
- **Choisir une dimension indisponible** : `semantic.get_dimension()` refuse une
  dimension absente, non `usable` ou un libellé au lieu d'un identifiant.

## 5. Ajouter une capacité

Exemple réel : `order_count`, livré pour une mesure déjà déclarée mais non
exécutable.

### 5.1 La mesure existe dans le registre sémantique

`packs/olist/measures.json` porte l'identifiant, la version, la formule, le
grain, l'unité et le propriétaire. Une capacité analytique **cite** cette
définition (`semantic.get_measure`) ; elle ne réécrit jamais la formule ni la
liste des statuts exclus.

### 5.2 L'outil borné

Si la mesure n'a pas d'outil, l'ajouter dans `packs/olist/tools.py` : validation
des entrées, requête en lecture seule, `LIMIT` explicite, trace
(`sql_generated`, `row_count`, `truncated`) et avertissements. Aucun SQL hors de
cette couche.

### 5.3 L'analyse pure

Le calcul vit dans `packs/olist/analysis/` (ex. `period_comparison.py`) et reste
testable sans base : c'est là que se prennent les décisions (mois incomplets,
réconciliation, direction de la variation), avec leurs tests unitaires.

### 5.4 Le parcours

`workflows/<nom>.py` expose une étape (`name`, `run(state)`) :

- lit ses paramètres dans `state.data` ;
- appelle l'outil, puis l'analyse ;
- écrit le résultat structuré et `state.data["answer"]`, met `next` à `None` ;
- sur `ToolInputError`, renvoie `Outcome.FAILED` sans réessayer (ADR-007).

### 5.5 L'enregistrement

Dans `packs/olist/__init__.py`, à côté des capacités existantes :

```python
register_capability(
    Capability(
        name="order_count",
        kind="analysis",
        description=(
            "Compte les commandes distinctes d'une période, avec la définition "
            "versionnée et les filtres de statut."
        ),
        inputs=("start_date", "end_date", "status_filter?"),
        source_id=OLIST.id,
        measures=("order_count",),
    )
)
```

`inputs` est un contrat : il est montré au modèle et à l'interface, et il borne
les arguments acceptés. Une capacité `analysis` n'a pas de `handler`.

### 5.6 L'interprétation

Dans `workflows/interpret_question.py` :

- ajouter le nom et ses arguments au contrat JSON du prompt ;
- ajouter une règle disant ce que la capacité attend (périodes, axe, etc.) ;
- dans `parse_interpretation()`, valider les arguments propres à la capacité et
  renvoyer la requête typée correspondante.

Un argument absent qui empêche de répondre donne une **clarification**, pas une
valeur par défaut inventée. Exception documentée : `order_count` sans période
utilise toute la couverture disponible, parce que c'est un défaut explicite du
domaine (bornes connues, signalées dans la réponse), pas une période devinée.

### 5.7 L'API

Dans `src/api/main.py` :

- importer et enregistrer l'étape dans la table de routage de `_runner()` ;
- traiter le résultat dans `/api/ask` (branche dédiée ou `_capability_payload`) ;
- respecter le format ADR-008 et l'assainissement (`sanitize`) ;
- n'ajouter aucune donnée que le résultat ne contient pas.

### 5.8 L'interface

Rien à coder : le sélecteur lit `selectable` de `/api/capabilities`. En revanche,
le rendu de la réponse doit rester honnête si le résultat ne produit pas de
graphique (`charts: []`, pas de graphique improvisé).

### 5.9 Tests et documentation

- tests de l'analyse et du parcours (cas nominal, entrée invalide, hors
  couverture, filtre de statut) ;
- tests de `parse_interpretation` (nom refusé, argument en trop, clarification) ;
- test de l'API pour la nouvelle capacité ;
- mise à jour de ce document, de `docs/KPI_definitions.md` si la mesure est
  nouvelle, et de `specs/001-enterprise-data-agent/tasks.md`.

## 6. Règles à ne pas contourner

- **Aucun SQL dans la couche capacité** : elle choisit et valide, l'outil exécute.
- **Aucun nouveau `kind` sans ADR** : les quatre types sont un contrat public
  (ADR-018) ; en ajouter un exige un ADR, un test de contrat et une mise à jour
  de ce document.
- **Aucune suggestion non exécutable** : le dialogue ne propose que des actions
  du catalogue. Une suggestion qui nomme une mesure indisponible ou combine deux
  mesures est écartée, et une mesure combinée demandée explicitement reçoit une
  note qui dit qu'elle n'est pas définie (N2).
- **Les noms sont stables** : ils apparaissent dans les conversations, les
  traces et les tests.
- **Refuser plutôt que deviner** : une question qui ne correspond à aucune
  capacité donne une clarification.
- **La description est de la documentation exécutable** : elle est lue par le
  modèle ; une description vague produit une mauvaise sélection.

## 7. Vérifier

```bash
pytest tests/test_capabilities.py tests/test_interpret_question.py tests/test_api.py -m "not db"
curl -s localhost:8000/api/capabilities | jq '.selectable[].name'
curl -s -H 'Content-Type: application/json' \
  -d '{"base_start":"2017-01-01","base_end":"2017-03-31","current_start":"2018-01-01","current_end":"2018-03-31"}' \
  localhost:8000/api/revenue/compare | jq '.capability'
```

La seconde commande doit lister exactement le catalogue du tableau §3.
