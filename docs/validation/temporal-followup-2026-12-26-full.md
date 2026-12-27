# Suivi temporel — matrice complète à 3 répétitions du 2026-12-26

Campagne complète du principal `nvidia/nemotron-3.5-super-vl-120b-a12b` après
les correctifs du 2026-12-26 (délai propre au repli, ambiguïté « et celle
d’avant ? »), avec la charge soutenue multi-principaux réelle demandée pour D4.
Le coût USD réel est ignoré par décision du 2026-12-26 (endpoint NVIDIA
hébergé gratuit, sans facturation par jeton).

## 1. Protocole

| Élément | Valeur |
|---|---|
| Harnais | `tests/test_followup_stability.py -m llm`, `temperature=0` |
| Périmètre | 6 scénarios, 12 formulations, **3 répétitions** par formulation |
| Essais | **36** (33 essais LLM + 3 clarifications ambiguës déterministes) |
| Modèle | `nvidia/nemotron-3.5-super-vl-120b-a12b`, **isolé** (`LLM_FALLBACK_MODEL=""`) |
| Délai | `LLM_TIMEOUT_S=30`, `LLM_FALLBACK_TIMEOUT_S=120` (repli non sollicité) |
| Date | 2026-12-26 |
| Tarifs USD | non configurés ; `cost_usd` reste `null` (USD ignoré, endpoint gratuit) |
| Secret | clé lue dans l’environnement, jamais archivée |

Le scénario d’ambiguïté (`et celle d’avant ?`) est désormais traité par le garde
déterministe : chaque répétition demande une clarification sans appel modèle.
Les autres formulations restent hors du résolveur déterministe et passent par la
réécriture LLM puis l’interprétation.

## 2. Résultats

**36/36 essais corrects** (3 tests du harnais passés en 675 s).

| Scénario | Essais corrects |
|---|---:|
| `baseline_quarter_offset` (3 formulations × 3) | 9/9 |
| `month_offset_from_quarter` (2 × 3) | 6/6 |
| `year_offset_from_quarter_2018` (2 × 3) | 6/6 |
| `month_offset_crossing_year_from_month` (2 × 3) | 6/6 |
| `year_offset_from_month_2018` (2 × 3) | 6/6 |
| `ambiguous_period_reference` (1 × 3, déterministe) | 3/3 |
| **Total** | **36/36** |

### Appels fournisseur (33 essais LLM)

- **66 appels logiques, 66 tentatives**, toutes `ok` sur
  `super-vl-120b-a12b` ; **0 timeout, 0 réessai, 0 repli**.
- Usage rapporté : **81 224 jetons d’entrée, 59 770 de sortie** (dont 52 369 de
  raisonnement), **140 994 jetons** au total ; aucun usage manquant.
- Latence par appel : min 4,3 s, médiane 9,3 s, max 28,0 s.
- Latence par essai LLM : min 13,4 s, médiane 19,0 s, p95 27,3 s, max 38,2 s.

### Ambiguïté (3 répétitions)

Les 3 essais renvoient `needs_input` avec « La période visée n’est pas
déterminable : voulez-vous le mois, le trimestre ou l’année précédente ? »,
aucune période résolue (`base`/`current` absents), **0 appel modèle**.

## 3. Test de charge soutenue multi-principaux

Nouveau test `tests/test_multi_principal_load.py` (marqueur `llm`, ignoré sans
clé / hors `-m llm`) : 4 principaux × 4 appels réels en parallèle sur un budget
SQLite partagé, un budget/client/trace par appel, plafond 6 appels par
principal, repli désactivé (`replace(config, fallback_model=None)`).

Exécution réelle sur `super-vl-120b-a12b` : **1 passed** (20,8 s), 16 appels
réussis.

| Principal | Appels | Jetons rapportés | Jetons estimés | Restant (appels) |
|---|---:|---:|---:|---:|
| `charge-principal-0` | 4 | 756 | 0 | 2 |
| `charge-principal-1` | 4 | 655 | 0 | 2 |
| `charge-principal-2` | 4 | 1 541 | 0 | 2 |
| `charge-principal-3` | 4 | 841 | 0 | 2 |

- Total 3 793 jetons rapportés, égal à la somme des usages des tentatives, aucun
  jeton croisé, `tokens_estimated=0`.
- 16 tentatives (une par appel), aucune erreur, aucun repli ; 16 spans, chacune
  rattachée au bon principal.
- Durées d’appel : min 1,3 s, médiane 2,6 s, max 15,2 s.

Limite : 16 appels en une exécution ; ce test vérifie la ventilation et
l’isolation sous charge soutenue modérée, pas une montée en charge à grande
échelle.

## 4. Preuves locales et reproduction

Archives hors dépôt (ignorées par Git) dans `data/validation-2026-12-26-full/` :

- `principal/` : JSON par scénario (`baseline-quarter.json`,
  `expanded-matrix.json`, `ambiguous.json`) et `campaign.log` ;
- `load/result.json`, `load.log`.

Reproduction de la matrice :

```bash
set -a && . ./.env && set +a
export PYTHONPATH=src FOLLOWUP_REPETITIONS=3 LLM_TIMEOUT_S=30
export LLM_FALLBACK_MODEL=""
LLM_MODEL="nvidia/nemotron-3.5-super-vl-120b-a12b" \
FOLLOWUP_EVIDENCE_DIR="$PWD/data/validation-2026-12-26-full/principal" \
  .venv/bin/python -m pytest tests/test_followup_stability.py -m llm -q -s
```

Reproduction de la charge :

```bash
set -a && . ./.env && set +a
export PYTHONPATH=src LLM_MODEL="nvidia/nemotron-3.5-super-vl-120b-a12b"
export LLM_TIMEOUT_S=30 LLM_FALLBACK_MODEL=""
D4_LOAD_EVIDENCE_DIR="$PWD/data/validation-2026-12-26-full/load" \
  .venv/bin/python -m pytest tests/test_multi_principal_load.py -m llm -q -s
```

## 5. Limites

- Une seule exécution de la matrice ; 3 répétitions par formulation.
- Seules les 12 formulations de la matrice sont couvertes ; qualité
  rédactionnelle, `converse`, questions libres, changements de sujet et
  conversations multi-tours non évalués.
- Le repli n’est pas exercé dans cette matrice ; ses 4 appels réels à 120 s sont
  dans [`llm-reliability-2026-12-26-fix.md`](llm-reliability-2026-12-26-fix.md).
- La suite déterministe complète passe : 525 passed, 42 deselected, 2 xfailed.
