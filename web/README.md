# Interface — Enterprise Data Intelligence

Next.js + React + TypeScript + Tailwind CSS. L'interface **ne calcule aucun
chiffre** : elle affiche les réponses de l'API FastAPI, leurs preuves, leurs
graphiques déclaratifs et leurs limites (ADR-010, ADR-012).

## Démarrer

```bash
# 1. API (depuis la racine du projet)
PYTHONPATH=src DATABASE_URL=postgresql://… \
  .venv/bin/uvicorn api.main:app --port 8000

# 2. Interface
cd web
cp .env.example .env.local   # NEXT_PUBLIC_API_URL si l'API n'est pas sur :8000
npm install
npm run dev                  # http://localhost:3000
```

`NEXT_PUBLIC_API_URL` est lue **au build** : en production, la définir avant
`npm run build`.

## Écrans

| Route | Rôle | Endpoints |
|---|---|---|
| `/` | Espace d'analyse : conversation à droite, sortie de l'agent (réponse, graphiques, preuve) au centre | `POST /api/ask` |
| `/drivers` | Décomposition réconciliée par catégorie ou État | `POST /api/revenue/drivers`, `GET /api/metrics` |
| `/monitoring` | Runs, chronologie, spans, SQL exécuté, statistiques | `GET /api/runs`, `/api/spans`, `/api/stats` |

- **Preuve** : panneau repliable avec définition, grain, tables, filtres, SQL et
  badge `lignes · ms`. Une réponse sans preuve n'est pas masquée : la section
  reste vide, elle n'est pas inventée.
- **Graphiques** : seuls les specs `bar` validés par le serveur sont rendus. Le
  seau inconnu est distingué, jamais supprimé.
- **États** : chargement, erreur brute du serveur, réponse vide, demande de
  clarification (`needs_input`).
- **Monitoring** : rafraîchissement manuel (ADR-014), pas de flux temps réel.
  Les tokens et le coût ne sont pas affichés : l'API ne les expose pas.

## Vérifier

```bash
npm test        # géométrie des barres et formatage
npm run lint
npm run build
```

## Hors périmètre

Authentification, partage, export CSV/PNG, éditeur de tableau de bord,
bibliothèque de graphiques tierce. Le catalogue de specs est volontairement
minimal (ADR-012) : un besoin non couvert s'affiche en texte, pas en graphique
improvisé.
