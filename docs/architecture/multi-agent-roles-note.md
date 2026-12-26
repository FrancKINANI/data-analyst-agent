# Rôles de modèles pour une future analyse multi-agents — note non normative

**Statut : hypothèse notée le 2026-12-16, non décidée, non implémentée.**
Ce document conserve une idée d'affectation modèle → rôle pour le jour où un
pipeline multi-agents serait envisagé. Il ne vaut ni ADR, ni engagement de
phase, ni autorisation d'implémentation. La règle de la
[feuille de route](architecture-roadmap.md#phase-5--connaissances-avancées-et-capacités-de-lagent)
reste inchangée : plusieurs agents ne sont adoptés qu'après qu'une comparaison
contrôlée a démontré un avantage substantiel sur le socle mono-modèle.

## 1. Demande initiale et réalité du catalogue NIM

Le tableau demandé le 2026-12-16 :

```
┌─────────────────────────────────────────────────────────┐
│  AGENT DATA ANALYSIS                                    │
├─────────────────────────────────────────────────────────┤
│  Planner/Orchestrator     → nemotron-3-ultra-550b       │
│  Code Generator           → codestral-22b               │
│  Code Reviewer            → codellama-70b (gros ctx)    │
│  Math/Stats Reasoning     → nemotron-4-340b-instruct    │
│  Chart/Dashboard Analysis → nemotron-3.5-super-vl-120b  │
│  Financial Metrics        → palmyra-fin-70b-32k         │
└─────────────────────────────────────────────────────────┘
```

Vérification du `GET /models` de l'endpoint NIM configuré (`LLM_BASE_URL`)
le 2026-12-16 : **33 modèles exposés**, sans pagination (mêmes 33 avec
`page`, `offset`, `limit`, `page_size`). Aucune clé consignée. Il s'agit du
catalogue accessible avec cette clé, pas d'une affirmation sur tout le
catalogue public de NVIDIA.

| Rôle | Modèle proposé | Sur le NIM accessible |
|---|---|---|
| Planner/Orchestrator | `nemotron-3-ultra-550b` | oui (`nvidia/nemotron-3-ultra-550b-a55b`) |
| Code Generator | `codestral-22b` | non — aucun `codestral` |
| Code Reviewer | `codellama-70b` | non — aucun `codellama` |
| Math/Stats Reasoning | `nemotron-4-340b-instruct` | non — aucun `nemotron-4` |
| Chart/Dashboard Analysis | `nemotron-3.5-super-vl-120b` | oui sous `nvidia/nemotron-3.5-super-vl-120b-a12b` |
| Financial Metrics | `palmyra-fin-70b-32k` | non — aucun `palmyra` |

Les quatre familles absentes ne sont donc pas configurables sur ce NIM : elles
exigeraient un autre fournisseur ou endpoint. Le catalogue accessible est
surtout composé de modèles NVIDIA Nemotron, d'embeddings/guardrails NVIDIA et
de quelques généralistes tiers (Moonshot, Z.ai, Qwen, MiniMax, StepFun,
Poolside, BigCode, Gemma).

## 2. Affectation mise à jour avec des modèles NIM disponibles

Présence vérifiée dans `GET /models` le 2026-12-16. **Capacité non testée** :
l'endpoint ne renvoie ni contexte, ni taille, ni description, et aucun de ces
modèles n'a été interrogé pour ce tableau (le budget d'appels est borné et la
campagne D1 l'utilise). « Non testé » signifie hypothèse à valider par mesure,
pas recommandation.

**Décision reportée :** le moment venu, les modèles candidats seront testés
avant de choisir ; cette section n'est qu'une prise de notes en attendant.

**Mise à jour du 2026-12-26** : les défauts du socle sont désormais
`nvidia/nemotron-3.5-super-vl-120b-a12b` (principal) et
`nvidia/nemotron-3-ultra-550b-a55b` (repli). La campagne réduite du 2026-12-26
mesure le principal à 11/12 corrects à 30 s ; le repli `ultra-550b-a55b` répond
HTTP 404 et `lightning-30b-a3b` échoue à 30 s (0/12). Le tableau ci-dessous
reste la photographie du 2026-12-16.

| Rôle | Modèle NIM retenu | Repli / alternative NIM | Pourquoi ce choix | Mesuré ? |
|---|---|---|---|---|
| Planner/Orchestrator | `nvidia/nemotron-3-ultra-550b-a55b` | `nvidia/nemotron-3.5-lightning-30b-a3b` | modèle principal du socle au 2026-12-16 | principal en HTTP 503 le 2026-12-16 ; repli utilisé et mesuré en campagne D1 |
| Code Generator | `bigcode/starcoder2-15b` | `poolside/laguna-xs-2.1`, `qwen/qwen4-35b-a3b` | seul identifiant explicitement orienté code du catalogue | non testé |
| Code Reviewer | `poolside/laguna-xs-2.1` | `bigcode/starcoder2-15b`, `moonshotai/kimi-k3.1-pro` | famille code ; « gros contexte » non vérifiable via `/models` | non testé |
| Math/Stats Reasoning | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | `nvidia/nemotron-3.5-lightning-30b-a3b`, `qwen/qwen4-35b-a3b` | seul identifiant `reasoning` explicite du catalogue | non testé |
| Chart/Dashboard Analysis | `nvidia/nemotron-3.5-super-vl-120b-a12b` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | seul modèle vision-langage explicite (`vl`) | non testé |
| Financial Metrics | **aucun modèle finance sur ce NIM** ; garder la couche sémantique déterministe | à défaut `nvidia/nemotron-3-ultra-550b-a55b` ou `moonshotai/kimi-k3.1-pro` | la justesse des KPI vient de la couche sémantique et de l'oracle SQL, pas d'un modèle | couche déterministe couverte par tests ; rôle LLM non testé |

Modèles utiles aux phases ultérieures (également présents, non testés) :

- **Garde-fous** : `nvidia/llama-3.1-nemotron-safety-guard-8b-v3`,
  `nvidia/llama-3.1-nemoguard-8b-topic-control`.
- **PII** : `fastino/gliner2-pii`.
- **Récupération / embeddings** (phase 5, sous verrou RAG) :
  `nvidia/nemotron-3.5-embed-8b`, `nvidia/nemotron-3.5-embed-1b`,
  `nvidia/nv-embedqa-mistral-7b-v2`, `nvidia/llama-3.2-nv-embedqa-1b-v1`,
  `nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1`, `snowflake/arctic-embed-l`,
  `nvidia/embed-qa-4`, `nvidia/nvclip`.
- **Traduction** : `nvidia/riva-translate-4b-instruct-v2`.
- **Petits généralistes** : `google/gemma-3-4b-it`, `google/gemma-3-12b-it`.
- **Autres généralistes** : `moonshotai/kimi-k3.1-pro`,
  `z-ai/glm-5.3-flash`, `minimaxai/minimax-m3.1-flash`,
  `stepfun-ai/step-5-preview`, `thinkingmachines/inkling-2-mini`,
  `thinkingmachines/inkling-2-small`, `perplexity-ai/pplx-decider-v1.3`.
- **Vidéo / multimodal / divers** : `nvidia/cosmos-reason2-8b`,
  `nvidia/ai-synthetic-video-detector`, `nvidia/ising-calibration-1.5-31b`,
  `nvidia/nemotron-3.5-bolt-e4b`, `nvidia/nemotron-3.5-decision-8b`.

## 3. Ce qui devrait être vrai avant toute implémentation

1. **Avantage démontré**, pas supposé : sur un jeu de questions Olist étiqueté,
   le pipeline multi-rôles bat le socle mono-modèle + résolveur déterministe en
   exactitude, latence et coût. L'échec mesuré le 2026-12-16 (repli lightning
   3.5, suivi temporel) porte sur le suivi, pas sur une limite de capacité du
   modèle : multiplier les modèles ne corrigerait pas ce défaut.
2. **Contrat par étape** : chaque agent garde une entrée/sortie bornée et
   vérifiable (périodes, capacité, filtres, dimension). Le modèle ne choisit
   jamais ses permissions ni ses outils ; les frontières de
   [trust-boundaries.md](trust-boundaries.md) s'appliquent par étape.
3. **Traçabilité par rôle** : modèle demandé, modèle effectif, repli éventuel,
   usage et latence consignés pour chaque étape — le mécanisme
   `last_model` / `fallback_used` / `model_attempt_errors` déjà en place est le
   point de départ, pas une solution complète.
4. **Budget et clés par rôle** : les plafonds `BUDGET_DAILY_CALLS=100` et
   `BUDGET_DAILY_TOKENS=250 000` sont par principal, pas par rôle ; six rôles
   peuvent consommer plusieurs appels par question. Toute hausse reste une
   décision explicite.
5. **Évaluation séparée par rôle** : un taux global masquerait quel rôle échoue.
   Les couches déterministe et LLM restent distinctes, comme pour D1.
6. **Repli par rôle** : chaque rôle a besoin de son modèle de secours et d'une
   politique claire quand un fournisseur tombe (le 503 du 2026-12-16 est
   l'exemple concret).
7. **Contexte vérifié par fiche modèle** : `/models` n'expose pas la fenêtre de
   contexte ; « gros contexte » ne peut pas être affirmé depuis cet endpoint.

## 4. Réserves à garder en tête

- **« Gros contexte » n'est pas une qualité** : le critère est la mesure.
- **Métriques financières** : aujourd'hui la justesse vient de la couche
  sémantique déterministe (`docs/knowledge/semantic-layer.md`) et de l'oracle
  SQL. Un rôle LLM « finance » ne remplacerait pas ces définitions et n'existe
  pas sur ce NIM.
- **Latence cumulée** : six étapes séquentielles à 25–150 s par appel (mesuré le
  2026-12-16) donnent des minutes par question. Le parallélisme ne s'applique
  qu'aux étapes indépendantes.
- **Coût non mesuré** : sans tarifs configurés, `cost_usd` reste `null` ; un
  pipeline multi-rôles exige des tarifs par modèle pour être arbitré.

## 5. Catalogue NIM accessible au 2026-12-16 (33 identifiants)

```text
bigcode/starcoder2-15b
fastino/gliner2-pii
google/gemma-3-12b-it
google/gemma-3-4b-it
minimaxai/minimax-m3.1-flash
moonshotai/kimi-k3.1-pro
nvidia/ai-synthetic-video-detector
nvidia/cosmos-reason2-8b
nvidia/embed-qa-4
nvidia/ising-calibration-1.5-31b
nvidia/llama-3.1-nemoguard-8b-topic-control
nvidia/llama-3.1-nemotron-safety-guard-8b-v3
nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1
nvidia/llama-3.2-nv-embedqa-1b-v1
nvidia/nemotron-3-nano-omni-30b-a3b-reasoning
nvidia/nemotron-3-ultra-550b-a55b
nvidia/nemotron-3.5-bolt-e4b
nvidia/nemotron-3.5-decision-8b
nvidia/nemotron-3.5-embed-1b
nvidia/nemotron-3.5-embed-8b
nvidia/nemotron-3.5-lightning-30b-a3b
nvidia/nemotron-3.5-super-vl-120b-a12b
nvidia/nv-embedqa-mistral-7b-v2
nvidia/nvclip
nvidia/riva-translate-4b-instruct-v2
perplexity-ai/pplx-decider-v1.3
poolside/laguna-xs-2.1
qwen/qwen4-35b-a3b
snowflake/arctic-embed-l
stepfun-ai/step-5-preview
thinkingmachines/inkling-2-mini
thinkingmachines/inkling-2-small
z-ai/glm-5.3-flash
```

## 6. Où cette note est référencée

- [Feuille de route, phase 5](architecture-roadmap.md#phase-5--connaissances-avancées-et-capacités-de-lagent) :
  examen d'agents spécialisés sous condition de comparaison contrôlée.
- [Guide de lecture de l'architecture](README.md) : index des documents.
