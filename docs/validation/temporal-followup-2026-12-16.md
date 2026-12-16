# Fiabilité des suivis temporels — campagnes du 2026-12-16

Cette note documente l’extension de la fiabilité des suivis temporels (D1,
feature 004) sans confondre trois choses : ce que le **résolveur déterministe**
calcule, ce que le **repli LLM** produit sur un petit échantillon, et ce qui
**n’est pas mesuré**. Elle ne déclare ni la fiabilité conversationnelle
acquise, ni la fondation conversationnelle complète.

## 1. Environnement et configuration

| Élément | Valeur |
|---|---|
| Modèle principal | `nvidia/nemotron-3-ultra-550b-a55b` (défaut) |
| Modèle de repli | `nvidia/nemotron-3.5-lightning-30b-a3b` (`LLM_FALLBACK_MODEL`, défaut) |
| Client | `OpenAICompatibleLLM`, API compatible OpenAI, `temperature=0` |
| Délai d’appel | `LLM_TIMEOUT_S=120` pour la campagne réelle |
| Base Olist | couverture `2016-09-04` → `2018-10-17` |
| Date d’exécution | 2026-12-16 |
| Secret | clé lue dans l’environnement, jamais consignée dans les archives |

Le modèle principal a répondu HTTP 503 (« no JetStream ack within 5000 ms ») à
chaque tentative pendant la campagne. Le client a donc utilisé le repli
`nvidia/nemotron-3.5-lightning-30b-a3b` selon la règle documentée : bascule
unique uniquement sur indisponibilité fournisseur, sans repli sur erreur
d’authentification ou réponse invalide. Les 36 essais ont suivi ce chemin
(`execution_path="llm_fallback"`, `fallback_used=true`) : **les mesures
ci-dessous décrivent le repli lightning 3.5, pas le modèle principal.**

## 2. Couche déterministe — vérifiée sans réseau

Commande : `PYTHONPATH=src .venv/bin/python -m pytest tests/test_temporal.py -q`
→ **37 passed**.

Le résolveur reconnaît les expressions bornées (`trimestre/mois/année
précédent(e)`, « d’avant », `last/previous ...`) et décale les deux périodes
sans modèle. Les tests couvrent notamment :

- trimestre, mois, année, en français et en anglais ;
- bornes de mois et d’année, franchissement d’année ;
- années bissextiles et fin de mois (`28 février 2017 → 29 février 2016`) ;
- durée conservée et décalage des deux périodes ;
- expressions ambiguës (« la période précédente », « la période d’avant ») ;
- hors-couverture refusé sans alignement silencieux ;
- conservation des filtres, de la dimension et de `top` ;
- changement d’axe explicite (« et par État sur le trimestre précédent ? »),
  absence d’arbitrage silencieux quand plusieurs axes sont nommés ;
- isolation entre runs, utilisation du dernier tour uniquement.

Une correction ciblée dans `temporal.py` honore une dimension nouvellement
nommée lorsqu’un décalage est reconnu ; aucun prompt n’a été modifié.

## 3. Couche repli LLM — harnais réel séparé

`tests/test_followup_stability.py` (marqueur `llm`, activé à la demande) force
chaque formulation à rester **hors** du résolveur déterministe :
`detect_shift(followup) is None` est vérifié avant chaque essai. Chaque essai
passe par la même boucle `Runner` et le même budget de tentatives que l’API,
puis consigne : identifiant de scénario, contexte initial, formulation,
périodes attendues, périodes réelles, chemin d’exécution (`llm_fallback`),
question réécrite, verdict, modèle(s) utilisé(s), configuration, latence,
usage rapporté, erreurs et tentatives.

### Matrice exécutée

| Scénario | Contexte initial | Décalage attendu | Formulations | Répétitions |
|---|---|---|---|---|
| `baseline_quarter_offset` | T1 2017 / T1 2018 | trimestre −3 | 3 | 3 |
| `month_offset_from_quarter` | T1 2017 / T1 2018 | mois −1 | 2 | 3 |
| `year_offset_from_quarter_2018` | T1 2018 / T2 2018 | année −12 | 2 | 3 |
| `month_offset_crossing_year_from_month` | janvier 2018 / février 2018 | mois −1 | 2 | 3 |
| `year_offset_from_month_2018` | janvier 2018 / février 2018 | année −12 | 2 | 3 |
| `ambiguous_period_reference` | T1 2017 / T1 2018 | ambigu | 1 | 3 |

Total : **36 essais exécutés**. L’attente pour chaque scénario est fixée avant
exécution (périodes exactes, capacité `revenue_comparison`, filtre conservé,
absence de dimension parasite ; clarification pour le cas ambigu).

### Résultats

**24 essais sur 36 sont conformes (66,7 %) ; 12 échouent.** La stabilité du
repli LLM n’est donc **pas** démontrée par cette campagne.

| Scénario | Essais | Corrects | Clarification inattendue | Périodes fausses | Clarification non demandée |
|---|---:|---:|---:|---:|---:|
| `baseline_quarter_offset` | 9 | 6 | 2 | 1 | 0 |
| `month_offset_from_quarter` | 6 | 4 | 2 | 0 | 0 |
| `year_offset_from_quarter_2018` | 6 | 5 | 1 | 0 | 0 |
| `month_offset_crossing_year_from_month` | 6 | 4 | 1 | 1 | 0 |
| `year_offset_from_month_2018` | 6 | 5 | 1 | 0 | 0 |
| `ambiguous_period_reference` | 3 | 0 | 0 | 0 | 3 |
| **Total** | **36** | **24** | **7** | **2** | **3** |

Aucun échec `failed`, aucune capacité modifiée, aucun filtre modifié, aucune
dimension parasite (`capability_changed`, `filter_changed`,
`dimension_changed` : 0). Sur le périmètre non ambigu (33 essais hors
ambiguïté), 24 sont corrects.

### Classification des 12 échecs

| Mécanisme | Essais | Détail |
|---|---:|---|
| Délai de 120 s sur la réécriture (`resolve_followup`) | 4 | La réécriture expire, l’étape décline, l’interpréteur travaille sur la question courte et demande une clarification. `month_offset_crossing_year_from_month/b_en_reculant_mois #1`, `month_offset_from_quarter/a_un_mois_plus_tot #1`, `month_offset_from_quarter/b_en_reculant_mois #2`, `year_offset_from_quarter_2018/b_en_reculant_an #2` (ce dernier cumule deux délais : réécriture puis 1re tentative d’interprétation). |
| Périodes fausses produites par la réécriture | 2 | `baseline_quarter_offset/a_plus_tot #3` : T4 2016 vs **T1 2017** au lieu de T4 2016 vs T4 2017. `month_offset_crossing_year_from_month/a_un_mois_plus_tot #3` : décembre 2017 vs **novembre 2017** au lieu de décembre 2017 vs janvier 2018. |
| Clarification demandée par l’interpréteur malgré une réécriture correcte | 3 | `baseline_quarter_offset/a_plus_tot #2` : la question réécrite contenait les dates ISO explicites `2016-10-01 → 2016-12-31` et `2017-10-01 → 2017-12-31`, l’interpréteur a tout de même renvoyé `clarification_required=true` avec dates nulles. `baseline_quarter_offset/c_un_trimestre_avant #3` : « T4 2016 et T4 2017 » → demande de dates exactes. `year_offset_from_month_2018/a_un_an_plus_tot #2` : « January 2017 and February 2017 » → demande de dates exactes. |
| Ambiguïté résolue sans clarification | 3 | `ambiguous_period_reference`, « et celle d’avant ? », 3 répétitions sur 3 : la réécriture choisit silencieusement le décalage d’un trimestre (T4 2016 / T4 2017) au lieu de décliner pour demander une clarification. |

Aucun prompt n’a été modifié dans cet incrément. L’échec reproductible 3/3 sur
l’ambiguïté pourrait justifier un correctif ciblé du prompt, mais l’appliquer
après coup invaliderait cette mesure sans permettre de vérifier le modèle
principal (indisponible) ; il est donc documenté comme prochain travail à
re-mesurer, pas corrigé à l’aveugle.

### Latence, usage, erreurs, tentatives

- **Appels** : 73 appels logiques (36 essais × 2 étapes + 1 réessai de
  `interpret_question`). Chaque appel logique a d’abord tenté le modèle
  principal (73 réponses HTTP 503), puis le repli. Cinq appels au repli ont
  expiré à 120 s sans usage rapporté : 68 appels sur 73 ont un usage fournisseur.
- **Réessais** : 1 (`interpret_question`, dans
  `year_offset_from_quarter_2018/b_en_reculant_an #2`). Les délais de la
  réécriture ne déclenchent pas de réessai : l’étape décline, par conception.
- **Jetons rapportés** : 78 299 en entrée, 189 907 en sortie (dont 181 639 de
  raisonnement), soit **268 206 jetons** au total. Ce volume dépasse le plafond
  par défaut `BUDGET_DAILY_TOKENS=250 000` : le harnais de mesure ne passe pas
  par le budget de l’API, mais une telle campagne lancée via l’API atteindrait
  le plafond quotidien sans décision explicite.
- **Latence par essai** (bout en bout, 1 à 3 appels séquentiels) : minimum
  56 993 ms, médiane 112 468 ms, maximum 389 948 ms, moyenne 163 593 ms.
- **Traçabilité du repli** : chaque essai consigne
  `models_used=["nvidia/nemotron-3.5-lightning-30b-a3b"]`, `fallback_used=true`
  et les erreurs d’accessibilité (`model_attempt_errors` : 73 HTTP 503 du
  principal + 5 délais du repli).
- **Correction du harnais** : le champ `retries` des archives a été calculé à 0
  par le harnais alors que `attempts={"interpret_question": 1}` prouve 1
  réessai ; le calcul est corrigé dans `tests/test_followup_stability.py`. Les
  archives locales restent les données brutes telles qu’enregistrées.

### Qualité rédactionnelle

Le harnais compare les périodes, la capacité, le filtre et la dimension ; il ne
note pas la clarté, la fidélité ou l’utilité des questions réécrites. Une
réécriture peut être correcte sur les périodes sans être une bonne phrase, et
inversement.

## 4. Limites et ce qui reste non mesuré

- **Petit échantillon** : 36 essais, un couple de modèles, `temperature=0`,
  formulations françaises sélectionnées. Ce n’est pas une garantie universelle
  et le taux 24/36 ne doit pas être généralisé.
- **Le modèle mesuré est le repli**, pas le modèle principal : les essais
  exécutés mesurent `nvidia/nemotron-3.5-lightning-30b-a3b` après HTTP 503 de
  `nvidia/nemotron-3-ultra-550b-a55b`. La stabilité du modèle principal reste
  non mesurée.
- **Défauts identifiés** : ambiguïté résolue silencieusement (3/3), clarification
  demandée par l’interpréteur sur des périodes explicites ou des mois/trimestres
  nommés, décalages faux dans la réécriture, délais de 120 s du repli.
- **Cas temporels non mesurés** : autres langues, formulations libres hors
  matrice, décalages positifs, contextes multi-tours longs, ambiguïtés autres
  que « et celle d’avant ? », changements de sujet et de métrique en langage
  libre, conservation de filtres/dimensions sous formulation libre.
- **Persistance** : seuls les niveaux 1–2 (écriture SQLite et lecture API) sont
  livrés ; les niveaux 3–4 (liste/reprise dans l’interface, cycle de vie)
  restent planifiés. La conversation n’est pas une fondation complète.
- **Budget** : les défauts `100` appels / `250 000` jetons / `8 192` pire cas
  restent inchangés et figés par test ; la campagne a rapporté 268 206 jetons
  et le volet coût/charge n’est pas clos (D4 partiel).

## 5. Preuves locales (hors dépôt)

Les réponses brutes, usages, latences et erreurs sont conservés localement dans
`data/validation-2026-12-16/` (dossier ignoré par Git via `data/validation-*/`) :

- `baseline-quarter.json`, `expanded-matrix.json`, `ambiguous.json` ;
- `campaign-summary.json`, `campaign.log`, `run_campaign.py` ;
- aucune clé d’API ni en-tête d’authentification n’est archivé.

Reproduction officielle (séquentielle) :

```bash
set -a && . ./.env && set +a
LLM_TIMEOUT_S=120 FOLLOWUP_EVIDENCE_DIR="$PWD/data/validation-2026-12-16" \
PYTHONPATH=src .venv/bin/python -m pytest tests/test_followup_stability.py -m llm -q -s
```

La campagne enregistrée a utilisé le même `_run_trial` que ce test avec trois
tâches parallèles pour réduire la durée ; les latences incluent donc la
contention entre appels. Relancé avec une clé, le test échouera dès qu’un essai
n’est pas conforme ; la campagne du 2026-12-16 en comptait 12. C’est le
résultat mesuré, pas une régression du harnais.
