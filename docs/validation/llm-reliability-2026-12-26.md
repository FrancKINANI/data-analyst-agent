# Fiabilité LLM — campagne du 2026-12-26 (nouveaux modèles)

Cette campagne courte vérifie la configuration du 2026-12-26 (principal
`nvidia/nemotron-3.5-super-vl-120b-a12b`, repli
`nvidia/nemotron-3.5-lightning-30b-a3b`) et compare le principal au repli sur
les scénarios de suivi temporel. Un candidat de repli testé ce jour-là a
renvoyé HTTP 404 et a été retiré. Elle ne déclare ni la stabilité
conversationnelle acquise, ni D4 clôturé.

## 1. Environnement et protocole

| Élément | Valeur |
|---|---|
| Date d’exécution | 2026-12-26 |
| Harnais | `tests/test_followup_stability.py` (`-m llm`), `temperature=0` |
| Périmètre | 6 scénarios de suivi temporel, 12 formulations, **1 répétition** par formulation |
| Essais par modèle | 12 (soit 24 appels logiques : réécriture + interprétation) |
| Modèles comparés | `nvidia/nemotron-3.5-super-vl-120b-a12b` et `nvidia/nemotron-3.5-lightning-30b-a3b`, **isolés** (`LLM_FALLBACK_MODEL=""`) dans deux exécutions séquentielles |
| Délai d’appel | `LLM_TIMEOUT_S=30` (valeur par défaut livrée) |
| Tarifs USD | non configurés : aucun coût USD inventé |
| Budget API | non traversé par le harnais ; chaque essai consigne ses tentatives réelles (`attempts`) |
| Secret | clé lue dans l’environnement, jamais consignée dans les archives |

La matrice historique complète utilise 3 répétitions (36 essais). Cette
campagne réduite à 1 répétition couvre les 6 scénarios mais ne permet pas de
comparer directement les taux avec les 24/36 du 2026-12-16. Le harnais
`RecordingLLM` archive désormais, pour chaque appel, le journal
`last_attempts` du client (modèle, statut, erreur, usage par tentative) afin
d’appliquer la comptabilité D4 par tentative.

### Pré-vol (appels minimaux, hors matrice)

| Modèle | Résultat | Latence | Usage |
|---|---|---:|---|
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | OK | ~1,5 s | 30 entrée / 96 sortie |
| Candidat de repli testé ce jour-là (retiré depuis) | **HTTP 404** (`provider_invalid_response`) | ~0,4 s | aucun |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | OK | ~3,3 s | 30 entrée / 218 sortie |

Ce candidat figurait pourtant dans `GET /models` ; deux tentatives réelles ont
renvoyé HTTP 404. **Il était inutilisable comme repli** et n’a donc pas été
inclus dans la matrice ; il a été retiré et remplacé par `lightning-30b-a3b`.

## 2. Résultats par modèle

| Modèle (isolé) | Essais corrects | Clarifications inattendues | Échecs timeout | Appels logiques | Tentatives OK / timeout | Temps essai (min / médian / p95 / max) |
|---|---:|---:|---:|---:|---|---|
| `super-vl-120b-a12b` | **11/12** | 0 | 0 | 24 | 24 / 0 | 17,1 s / 20,4 s / 25,3 s / 26,1 s |
| `lightning-30b-a3b` | **0/12** | 9 | 3 | 43 | 9 / 34 | 58,5 s / 116,3 s / 121,0 s / 121,1 s |

### Détail `super-vl-120b-a12b`

- Les 11 essais non ambigus sont corrects : périodes exactes, capacité
  `revenue_comparison`, filtre et dimension conservés.
- Échec unique : `ambiguous_period_reference` (« et celle d’avant ? ») résout
  silencieusement un trimestre (T4 2016 / T4 2017) au lieu de demander une
  clarification. Le défaut d’ambiguïté est donc toujours présent.
- 24 tentatives fournisseur, toutes réussies, aucune tentative de repli,
  0 réessai.
- Usage rapporté : 28 551 jetons d’entrée, 20 569 de sortie (dont 17 852 de
  raisonnement), **49 120 jetons au total**, aucun usage manquant.
- Latence par appel : min 5,9 s, médiane 9,4 s, max 18,3 s ; latence d’un essai
  (deux appels séquentiels) : médiane 20,4 s, max 26,1 s.
- Tarifs non configurés : coût USD `null`.

### Détail `lightning-30b-a3b` à 30 s

- 0 essai correct sur 12 : 9 clarifications inattendues et 3 échecs
  `provider_timeout` après épuisement des réessais de l’étape d’interprétation.
- 43 tentatives fournisseur : **34 timeouts** (aucun usage rapporté) et
  9 réussies ; 22 réessais déclenchés par le runner.
- Les appels réussis rapportent 16 213 jetons d’entrée, 19 010 de sortie (dont
  17 579 de raisonnement), **35 223 jetons**.
- Si les 34 timeouts avaient traversé le budget D4, ils auraient été débités au
  pire cas : 34 × 8 192 = 278 528 jetons estimés, soit 313 751 jetons débités
  au total, au-delà du plafond quotidien par défaut de 250 000 (et 43 appels
  sur 100). Le harnais hors budget ne masque pas ce coût : il montre qu’une
  telle campagne via l’API atteindrait le plafond sans décision explicite.
- Latence par essai : médiane 116,3 s ; les appels expirés consomment 30 s
  chacun et les réessais s’ajoutent.
- Le timeout par défaut de 30 s est **inadapté à ce modèle** pour la
  réécriture de suivi ; la campagne précédente du 2026-12-16 avait utilisé
  `LLM_TIMEOUT_S=120` et obtenu 24/36 corrects sur 36 essais. Ces deux mesures
  ne sont pas directement comparables (timeout, répétitions et parallélisme
  différents), mais elles convergent : lightning est lent et peu fiable pour
  ce rôle.

## 3. Ce que la campagne établit et ce qu’elle n’établit pas

**Établi le 2026-12-26 :**
- `super-vl-120b-a12b` répond correctement aux 11 scénarios non ambigus dans le
  délai par défaut de 30 s, avec un usage fournisseur complet.
- Le candidat de repli testé ce jour-là renvoie HTTP 404 et ne peut pas servir
  de repli ; il a été retiré.
- `lightning-30b-a3b` échoue à 30 s sur cette matrice (timeouts massifs) ; son
  usage précédent à 120 s reste incomplet (24/36).
- L’ambiguïté « et celle d’avant ? » n’est toujours pas clarifiée par le
  modèle principal.
- La comptabilité D4 par tentative est bien alimentée par le harnais : chaque
  appel consigne ses tentatives et leurs usages, sans clé ni prompt.

**Non établi :**
- Taux de réussite stable : 1 répétition par formulation, une seule exécution,
  échantillon réduit.
- Qualité rédactionnelle des réécritures, réponses générales (`converse`),
  questions libres, changements de sujet, conversations multi-tours.
- Coût USD réel : aucun tarif `LLM_PRICE_*` configuré, donc `cost_usd` reste
  `null`.
- Charge multi-principaux réelle contre le fournisseur : non mesurée ; seuls
  les tests déterministes de concurrence SQLite locale existent.
- Correction d’un éventuel prompt : aucun prompt n’a été modifié pendant cette
  mesure.

## 4. Preuves locales (hors dépôt)

Archives et logs dans `data/validation-2026-12-26/` (ignoré par Git) :
- `principal/` et `lightning/` : JSON par scénario avec essais, tentatives,
  usages, latences et erreurs ;
- `campaign-summary.json` : agrégats calculés par `summarize.py` ;
- `principal.log`, `lightning.log` : sorties des deux exécutions.

Reproduction :

```bash
set -a && . ./.env && set +a
export PYTHONPATH=src FOLLOWUP_REPETITIONS=1 LLM_TIMEOUT_S=30
export LLM_FALLBACK_MODEL=""
LLM_MODEL="nvidia/nemotron-3.5-super-vl-120b-a12b" \
FOLLOWUP_EVIDENCE_DIR="$PWD/data/validation-2026-12-26/principal" \
  .venv/bin/python -m pytest tests/test_followup_stability.py -m llm -q -s
```

Remplacer `LLM_MODEL` par `nvidia/nemotron-3.5-lightning-30b-a3b` et le dossier
d’archive pour le second modèle. Sans clé, la CI continue d’ignorer ces essais.
