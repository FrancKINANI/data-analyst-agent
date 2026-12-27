# Fiabilité LLM — correctif et revalidation du 2026-12-26 (avant incrément 5)

Suite du rapport [`llm-reliability-2026-12-26.md`](llm-reliability-2026-12-26.md).
Deux correctifs minimaux ont été livrés avant l’incrément 5, puis revalidés par
une campagne courte et deux mesures D4 (charge multi-principaux réelle, repli
`lightning` à 120 s). Aucun commit ni push n’a été effectué par l’agent.

## 1. Correctifs livrés

### 1.1 Délai propre au repli

- `LLMConfig.fallback_timeout_s = 120.0`, lu dans `LLM_FALLBACK_TIMEOUT_S`.
- `LLM_TIMEOUT_S` reste à **30 s** pour le modèle principal ; le repli
  `lightning-30b-a3b` utilise **120 s** au lieu de relever le délai global.
- Chaque tentative fournisseur conserve son propre délai dans
  `OpenAICompatibleLLM` (requête HTTP et message d’erreur) et reste comptée par
  D4 dans `last_attempts` (principal puis repli).
- Tests déterministes : `tests/test_llm.py` (lecture des deux variables,
  délais observés 30 s puis 120 s sur un repli après timeout, les deux
  tentatives journalisées, délai de repli configurable reflété dans l’erreur).

### 1.2 Ambiguïté « et celle d’avant ? »

- `resolve_followup.py` : règle explicite dans le prompt système — une
  expression relative **sans unité explicite** (« et celle d’avant ? », « la
  période précédente », « et celui d’avant ? ») doit renvoyer
  `standalone_question: null`, jamais choisir trimestre/mois/année.
- `temporal.py` : garde déterministe pour `celle/celui/celles/ceux d’avant`
  → statut `ambiguous`, avec la demande de clarification habituelle, afin que
  ce cas ne dépende pas du modèle.
- Tests déterministes : `tests/test_temporal.py` (détection à décalage nul,
  `resolve_shift` ambigu, étape `NEEDS_INPUT` sans périodes, aucune période
  devinée) et `tests/test_resolve_followup.py` (règle du prompt).

## 2. Campagne courte — principal seul

Protocole : `tests/test_followup_stability.py -m llm`, 6 scénarios, 12
formulations, **1 répétition**, principal seul (`LLM_FALLBACK_MODEL=""`),
`LLM_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b`, `temperature=0`,
`LLM_TIMEOUT_S=30`.

| Mesure | Résultat |
|---|---|
| Essais corrects | **12/12** |
| Traités par le modèle | 11 essais (22 appels logiques, 22 tentatives) |
| Ambiguïté « et celle d’avant ? » | clarifiée **sans appel modèle** par le garde déterministe |
| Timeouts / réessais / repli | 0 / 0 / 0 |
| Tentatives OK | 22/22 sur `super-vl-120b-a12b` |
| Jetons rapportés (11 essais LLM) | 27 017 entrée, 19 422 sortie, **46 439** au total, aucun usage manquant |
| Latence par appel | min 6,2 s, médiane 9,5 s, max 20,5 s |
| Latence par essai LLM | min 15,5 s, médiane 19,1 s, p95 22,2 s, max 31,6 s |
| Coût USD | `null` (aucun tarif configuré) |

La clarification sur l’ambiguïté est bien demandée : statut `needs_input`,
question en attente « La période visée n’est pas déterminable : voulez-vous le
mois, le trimestre ou l’année précédente ? », aucune période résolue, 0 appel
fournisseur. Les 11 autres formulations restent hors du résolveur déterministe
et sont correctes (périodes exactes, capacité `revenue_comparison`, filtre et
dimension conservés).

## 3. Repli `lightning-30b-a3b` à 120 s (quelques appels)

Quatre appels réels au repli via le chemin de repli réel : le principal est
forcé en HTTP 503 localement (aucune requête principale envoyée), le client
utilise `LLM_TIMEOUT_S=30` et `LLM_FALLBACK_TIMEOUT_S=120`.

- Délais observés sur les requêtes : principal **30 s**, repli **120 s** (4/4).
- 4/4 replis réussis, JSON exploitable, réponses cohérentes avec le suivi
  demandé (T4 2016 / T4 2017).
- Latences des appels (repli) : 20,5 s / 45,5 s / 57,8 s / 74,6 s.
- Jetons rapportés : 2 476 entrée, 13 802 sortie (dont 13 611 de raisonnement),
  **16 278** au total.
- Chaque appel journalise deux tentatives D4 : principal en erreur
  `provider_unavailable` sans usage, puis repli `ok` avec usage.
- Ce contrôle ne vaut pas matrice complète : il vérifie le délai et le
  mécanisme de repli sur quelques appels.

**Mode dégradé explicite (décision du 2026-12-27).** Le repli est conservé
comme filet, pas comme équivalent du principal. Avec les délais par défaut,
un appel logique peut attendre jusqu’à **150 s** (30 s principal + 120 s
repli) ; sur un suivi, réécriture + trois tentatives d’interprétation peuvent
enchaîner jusqu’à **600 s (10 min)** si tout expire, d’où la possibilité de
désactiver le repli (`LLM_FALLBACK_MODEL=""`) pour borner le délai. Sa qualité
reste suivie séparément : 0/12 à 30 s le 2026-12-26, 4/4 sur le chemin de
repli à 120 s le 2026-12-26, et 24/36 à 120 s le 2026-12-16 (campagne
antérieure au correctif d’ambiguïté). Il ne sera pas considéré comme équivalent
avant une matrice complète dédiée à 120 s et des scénarios `converse` /
questions libres / multi-tours. Détail :
[`llm-reliability-2026-12-26.md`](llm-reliability-2026-12-26.md),
[`temporal-followup-2026-12-16.md`](temporal-followup-2026-12-16.md).

## 4. D4 — charge multi-principaux réelle

Quatre principaux (`principal-0` à `principal-3`) exécutés en parallèle sur un
même budget SQLite partagé, **1 appel réel chacun** vers
`super-vl-120b-a12b`, via `TracedLLM` + `DailyUsageBudget` (plafond 2 appels
par principal, 100 000 jetons, pire cas 8 192).

- 4/4 appels réussis, une seule tentative chacun, aucun repli, aucun réessai.
- Durées : 1,8 s / 1,8 s / 2,3 s / 2,8 s.
- Compteurs isolés : chaque principal `calls=1`, `tokens_reported` = 194 / 196 /
  195 / 207, `tokens_estimated=0`, `remaining.calls=1` ; total 792 jetons
  rapportés, égal à la somme des usages des appels (aucun jeton croisé).
- Ceci mesure une charge concurrente réelle côté client et fournisseur sur
  **4 appels** ; ce n’est pas un test de charge à grande échelle.

## 5. Coût USD — source officielle et décision

Source officielle consultée le 2026-12-26 :

- FAQ NVIDIA NIM (`docs.api.nvidia.com/nim/docs/product`) et FAQ
  `build.nvidia.com` : les endpoints hébergés sont **gratuits pour le
  prototypage** via le NVIDIA Developer Program, avec une limite indicative de
  jusqu’à **40 requêtes/minute** et **sans facturation par jeton**.
- Page « Run NIM Anywhere » (`docs.api.nvidia.com/nim/docs/run-anywhere`) et
  FAQ produit : l’usage en production exige une licence **NVIDIA AI Enterprise**
  à partir de **4 500 USD par GPU et par an** (≈ 1 USD/GPU/heure), tarif par
  GPU et non par jeton ; aucune grille tarifaire par jeton n’est publiée pour
  `super-vl-120b-a12b` ou `lightning-30b-a3b` sur l’endpoint
  `integrate.api.nvidia.com`.

Conséquence : l’endpoint utilisé ne facture pas de USD au jeton et aucune
consommation de crédits n’est exposée par l’appel (paiement par licence GPU ou
offre partenaire). Les prix par jeton publiés par des hébergeurs partenaires
(par exemple `lightning` à 0,020 / 0,096 USD par million d’entrée/sortie, et
`super-vl` autour de 0,10–0,30 / 0,40–0,90 USD selon le partenaire) ne
s’appliquent pas à l’endpoint NVIDIA utilisé et ne sont donc pas injectés dans
`LLM_PRICE_*`. **Décision du 2026-12-26** : le coût USD réel est ignoré sur
cet endpoint gratuit ; D4 est clos sur le périmètre décidé (comptabilité,
concurrence, charge mesurée), seuls les jetons et la charge sont mesurés et
`cost_usd` reste `null` sans tarif configuré, sans invention.

## 6. Vérifications locales

- `PYTHONPATH=src .venv/bin/python -m pytest -m "not db and not llm" -q` :
  **525 passed, 42 deselected, 2 xfailed** après ajout du test de charge `llm`.
- Tests ciblés `test_llm.py`, `test_temporal.py`, `test_resolve_followup.py` :
  **88 passed** avant la campagne ; la suite complète ci-dessus couvre les
  mêmes fichiers après les derniers ajustements.
- Archives locales (hors dépôt, ignorées par Git) dans
  `data/validation-2026-12-26-fix/` : `principal/` (JSON par scénario, journal
  de campagne), `lightning-fallback/result.json`,
  `d4-concurrency/result.json` et `d4-concurrency/spans.jsonl`.

## 7. Ce qui reste ouvert

- Matrice complète à **3 répétitions** : relancée ensuite, **36/36 corrects**
  (voir [`temporal-followup-2026-12-26-full.md`](temporal-followup-2026-12-26-full.md)).
- Coût USD réel ignoré par décision du 2026-12-26 (endpoint NVIDIA gratuit
  sans facturation par jeton) ; D4 est clos sur ce périmètre.
- Charge soutenue couverte par `tests/test_multi_principal_load.py` (4
  principaux × 4 appels réels, 16/16 réussis) ; pas de test de charge large.
- Qualité rédactionnelle, `converse`, questions libres et conversations
  multi-tours toujours non évaluées.
