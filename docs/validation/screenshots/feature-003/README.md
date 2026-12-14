# Validation navigateur — feature 003 (D5)

Captures prises le **2026-12-14** avec Chromium 141 (Playwright 1.56),
viewport 1440 × 980, sur l’application Next.js servie en production locale
(`next build` + `next start`).

## Comment reproduire

Trois couples interface/API isolés, pour ne pas mélanger états sains et pannes :

| Interface | API | Fournisseur factice | Scénario |
|---|---|---|---|
| `:3012` | `:8012` | `smart` (`:8090`) | conversation, analyse, graphique, clarification, supervision |
| `:3013` | `:8013` | `down` (`:8091`) | panne fournisseur |
| `:3014` | `:8014` | `flaky` (`:8092`) | deux HTTP 500 puis succès |

```bash
# 1. fournisseurs factices (aucun secret, aucun appel sortant)
cd web
node scripts/stub-llm.mjs 8090 smart &
node scripts/stub-llm.mjs 8091 down &
node scripts/stub-llm.mjs 8092 flaky &

# 2. API, avec une base Olist locale et des fichiers d’exécution temporaires
cd ..
set -a && . ./.env && set +a
export LLM_API_KEY=stub-key
LLM_BASE_URL=http://127.0.0.1:8090 RUNS_DB=/tmp/d5/8012/runs.sqlite3 \
SPANS_FILE=/tmp/d5/8012/spans.jsonl PYTHONPATH=src \
  .venv/bin/uvicorn api.main:app --port 8012   # idem 8013 → 8091, 8014 → 8092

# 3. interface
cd web && npm run build
API_URL=http://127.0.0.1:8012 npx next start -p 3012   # idem 3013/3014

# 4. captures
npx playwright install chromium       # une fois
npm run validate:browser
```

`web/scripts/browser-validation.mjs` vérifie aussi une règle de la feature :
une suggestion non exécutable (« revenu total incluant le fret ») ne doit pas
apparaître dans l’interface (N2). Le script échoue si elle est présente.

## Captures et ce qu’elles prouvent

| Fichier | État | Ce qui est visible |
|---|---|---|
| `01-conversation.png` | conversation générale | dialogue ancré, limites explicites (marge indisponible, fret séparé), 2 suggestions exécutables — la suggestion combinée est filtrée |
| `02-analysis-evidence.png` | réponse analytique + preuve | comparaison T1 2017 / T1 2018, valeur, définition de référence, filtre effectif, panneau « Preuve et limites » |
| `03-chart.png` | graphique | histogramme déclaratif « Revenu comparable par période », valeurs BRL, badge `revenue v1` et `6 lignes · 320 ms` |
| `04-clarification.png` | clarification | question de période posée, aucun chiffre inventé, centre vide |
| `05-provider-error.png` | erreur de dépendance | `interpret_question : budget de 3 tentatives épuisé (Le fournisseur a refusé la requête (HTTP 500)).` — message brut, aucune clé ni corps du fournisseur |
| `06-retry-success.png` | reprise | même question, réponse complète après deux échecs transitoires, run `a680d9cc…` |
| `07-retry-supervision.png` | supervision d’un retry | `tentatives par étape : interpret_question × 2`, trois `step.interpret_question` et deux spans `llm.complete_json`, puis succès |
| `08-supervision.png` | supervision remplie | 11 runs (9 `done`, 2 `needs_input`), médiane 330 ms, détail d’un run `needs_input` |

## Limites assumées

- Le fournisseur est **factice et déterministe** : ces captures prouvent les
  états de l’interface et le contrat de réponse, pas le comportement du modèle
  réel ni la qualité rédactionnelle. La campagne avec le vrai fournisseur reste
  à rejouer.
- Les captures ne contiennent aucun secret : le fournisseur est local, la clé
  factice n’est jamais affichée, et les charges utiles sont déjà assainies par
  l’API.
- Aucun test de concurrence ni de reprise après rechargement de page n’est
  couvert ici (niveaux 3 et 4 de persistance non livrés).
