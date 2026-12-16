# Interface — Agent d’intelligence des données d’entreprise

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
cp .env.example .env.local   # API_URL et, si nécessaire, API_ACCESS_TOKEN
npm install
npm run dev                  # http://localhost:3000
```

Le serveur Next.js est lié à `127.0.0.1` par défaut, comme l'API FastAPI.
Gardez les deux services locaux jusqu'à la configuration d'une authentification
de déploiement.

Le navigateur appelle l'API Next.js de même origine ; le route handler relaie
les requêtes vers FastAPI avec `API_URL` et `API_ACCESS_TOKEN` côté serveur.
Ne préfixez jamais ces variables par `NEXT_PUBLIC_`.

## Écrans

| Route | Rôle | Points d’accès |
|---|---|---|
| `/` | Espace d'analyse : conversation à droite, sortie de l'agent (réponse, graphiques, preuve) au centre | `POST /api/ask` |
| `/drivers` | Décomposition réconciliée par catégorie ou État | `POST /api/revenue/drivers`, `GET /api/metrics` |
| `/monitoring` | Supervision des exécutions, chronologie, traces, SQL exécuté et statistiques | `GET /api/runs`, `/api/spans`, `/api/stats` |

- **Preuve** : panneau repliable avec définition, grain, tables, filtres, SQL et
  badge `lignes · ms`. Une réponse sans preuve n'est pas masquée : la section
  reste vide, elle n'est pas inventée.
- **Graphiques** : seuls les specs `bar` validés par le serveur sont rendus. Le
  seau inconnu est distingué, jamais supprimé.
- **États** : chargement, erreur brute du serveur, réponse vide, demande de
  clarification (`needs_input`).
- **Supervision** : rafraîchissement manuel (ADR-014), sans flux en temps réel.
  Les jetons et le coût ne sont pas affichés dans l'interface. Les traces
  accessibles aux administrateurs exposent les jetons ; le coût en USD reste
  calculé hors ligne.

## Vérifier

```bash
npm test        # composants, vues, proxy API et formatage
npm run lint
npm run build
```

## Hors périmètre

Partage, export CSV/PNG, éditeur de tableau de bord et bibliothèque de
graphiques tierce. Le catalogue de spécifications est volontairement
minimal (ADR-012) : un besoin non couvert s'affiche en texte, pas en graphique
improvisé.
