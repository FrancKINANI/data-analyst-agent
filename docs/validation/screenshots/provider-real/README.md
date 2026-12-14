# Captures navigateur — vrai fournisseur (2026-12-14)

Ces captures complètent celles de [`../feature-003/`](../feature-003/README.md),
produites avec un fournisseur factice. Ici, **le modèle est réel**
(`nvidia/nemotron-3-ultra-550b-a55b`, NVIDIA NIM), la base est Olist complète et
l'interface est servie en production locale (`next start`), relayée à l'API
FastAPI.

Elles ne remplacent pas les captures factices : celles-ci restent la preuve des
états d'erreur, de reprise et de retry, qu'un fournisseur réel ne produit pas à
la demande.

| Capture | Ce qui est vérifié |
|---|---|
| `01-conversation.png` | réponse rédigée par le vrai modèle ; trois suggestions affichées (décompte, comparaison, décomposition) et aucune mesure combinée (N2) |
| `02-analysis-evidence.png` | comparaison calculée par le parcours, capacité `revenue_comparison` visible, preuve et limites dépliables |
| `03-followup.png` | suivi « et un trimestre plus tôt ? » réécrit par le modèle (« relu : compare le revenu du T4 2016 et du T4 2017 »), graphique et montants T4 2016 → T4 2017 |
| `04-chart.png` | graphique déclaratif au centre, alimenté par la réponse réelle (2 points, revenu produit) |
| `05-supervision.png` | supervision remplie : runs réels, capacité (`revenue_comparison`, `converse`), étape et durées |

## Reproduire

```bash
# 1. base Olist + variables d'environnement
set -a && . ./.env && set +a

# 2. API réelle (terminal 1)
PYTHONPATH=src .venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8010

# 3. interface (terminal 2)
cd web && npm run build
API_URL=http://127.0.0.1:8010 npx next start -p 3012

# 4. captures (terminal 3)
cd web && npm run validate:browser:real
```

`web/scripts/browser-validation-real.mjs` échoue si l'interface affiche une
suggestion de mesure combinée (N2) ou si les montants T4 2016 ne sont pas
rendus. Aucun secret n'est lu : le script ne parle qu'à l'interface.

Les écrans d'erreur fournisseur, de reprise après deux HTTP 500 et de retry
restent couverts par les fournisseurs factices de `../feature-003/`.
