# Onda — Espace conversationnel de science des données

**Onda** est un espace conversationnel de travail avec les données ; **Sabi** est
l'assistant qui collabore avec l'utilisateur. Les utilisateurs décrivent une
question ou un objectif en langage naturel. L'agent clarifie, propose une
approche, utilise des capacités autorisées, examine les résultats et explique
les preuves et limites. Les analyses sont **calculées sur des sources
autorisées, définies par un référentiel sémantique et accompagnées de preuves
vérifiables**.

Le produit cible deux expériences persistantes : des conversations générales
sans projet obligatoire et des espaces de travail consacrés à des objectifs
durables. Une conversation peut être explicitement promue en espace de travail;
un espace de travail accueille aussi des questions ponctuelles sans créer de
tâches superflues.

Le dépôt contient un prototype fonctionnel centré sur le premier pack de données
**Olist** : API FastAPI, interface Next.js, chaîne de traitement PostgreSQL, orchestration
par étapes et capacités analytiques fermées. Ce socle borné est l'état actuel,
pas la limite de l'intelligence visée. Les espaces de travail, l'exécution
Python isolée, le cycle d’apprentissage automatique, l’ingestion documentaire
et les visualisations étendues restent planifiés. Voir la
[vision produit](docs/product-vision.md) et le
[statut d'implémentation](docs/architecture/implementation-status.md).

## Pourquoi ce projet ?

Une réponse analytique n’est utile que si l’on peut comprendre d’où elle vient.
L’agent vise donc à fournir plus qu’un chiffre :

- **Une définition métier explicite** : mesure, formule, grain, unité et filtres
  proviennent du registre sémantique versionné.
- **Un calcul borné** : les capacités disponibles et leurs arguments sont
  déclarés ; le modèle ne peut pas ajouter une table ou une opération.
- **Des preuves** : les réponses analytiques exposent notamment la source, les
  filtres, le SQL exécuté, les limites et les résultats de réconciliation.
- **Une sécurité en profondeur** : accès aux tables autorisées, requêtes en
  lecture seule, durée et nombre de lignes plafonnés.
- **Une mémoire séparée par finalité** : l'historique garde les échanges, le
  contexte sélectionne les éléments utiles, et le projet conserve objectifs,
  décisions et tâches dans des données structurées. Les espaces de travail sont la cible
  et ne sont pas encore implémentés.

Par exemple, le **montant produit** est défini comme la somme de
`order_items.price`, attribuée au mois de `orders.purchase_ts`, hors commandes
`canceled` et `unavailable`. Le fret est une mesure distincte : il n’est pas
ajouté silencieusement au revenu.

## Ce qui fonctionne aujourd’hui

| Domaine | Fonctionnalités disponibles |
|---|---|
| **Données** | Ingestion des CSV Olist dans PostgreSQL, schémas `staging` et `olist`, profilage et jeu minimal de test reproductible. |
| **Analyses** | Comparaison de revenus entre deux périodes, décomposition par catégorie ou État du client, décompte des commandes et découverte bornée du schéma. |
| **Agent** | Interprétation de questions, sélection dans un catalogue de capacités fermé, orchestration par étapes, suivi conversationnel et mémoire par principal (liste, reprise, renommage, archivage/restauration, suppression). |
| **Référentiel métier** | Mesures et dimensions Olist versionnées ; définitions, filtres, unités et grains consultables par l’API. |
| **API** | Points d’accès de découverte, d’analyse, de conversation et de supervision, documentés avec OpenAPI. |
| **Interface web** | Espace d’analyse, vue de décomposition, écran de supervision et historique des conversations (reprise après rechargement via `?thread=`, renommage, archivage, suppression avec confirmation). L’interface restitue les preuves de l’API et ne calcule pas les indicateurs. |
| **Qualité** | Tests unitaires et d’intégration PostgreSQL, banc d’évaluation avec oracle SQL et intégration continue pour Python et l’interface frontale. |

Les résultats de décomposition conservent les segments inconnus et sont conçus
pour se réconcilier avec le total. La comparaison de périodes valide les dates,
les filtres et la couverture disponible ; elle signale les limites plutôt que
de présenter une réponse partielle comme complète.

L’application web et les visualisations déclaratives existent sous forme
partielle : leurs parcours et types de graphiques ne couvrent pas encore toute
la cible. Les statuts, preuves de tests, limites et date de vérification sont
centralisés dans [la référence d’implémentation](docs/architecture/implementation-status.md).

### Ce qui n’est pas encore livré

- **SQL libre généré par un modèle** : non activé. Les analyses passent par des
  capacités déclarées et des outils écrits et validés dans le projet.
- **Autres sources de données** : le pack Olist est le seul connecteur
  opérationnel.
- **Base documentaire et RAG** : ingestion, récupération avec citations et
  permissions documentaires restent à construire.
- **Identité d’entreprise** : l’authentification OIDC, les permissions granulaires
  et un déploiement de production complet ne sont pas fournis.
- **Visualisations** : l’API peut fournir des spécifications déclaratives ; les
  types de graphiques pris en charge par l’interface restent limités.
- **Conversations — limites restantes** : la liste, la reprise après
  rechargement, le renommage, l’archivage/restauration et la suppression avec
  confirmation sont livrés et isolés par principal (voir le
  [registre](docs/architecture/implementation-status.md#persistance-des-conversations--quatre-niveaux-distincts)).
  Seuls les tours terminés (`done`) sont persistés : les demandes de précision
  et les erreurs restent éphémères ; les tours legacy sans réponse enregistrée
  affichent une mention explicite ; l’export n’est pas livré.
- **Espaces de travail persistants** : objectifs, tâches, décisions et liens
  d’artefacts restent une cible d’ADR-016.

Ce dépôt est un prototype de développement, pas une distribution prête à exposer
sur Internet. Voir [docs/security.md](docs/security.md) avant toute exposition
hors de la boucle locale.

## Architecture

```text
Navigateur
   │
   ▼
Interface Next.js ── proxy serveur ──► API FastAPI
                                         │
                            orchestration + capacités
                               │                 │
                               ▼                 ▼
                    Registre sémantique     PostgreSQL
                    mesures/dimensions      Olist, lecture seule
                               │
                               ▼
                    résultat, provenance, artefacts, limites
```

Cette vue résume l’implémentation actuelle. La cible ajoute un moteur
conversationnel, un moteur des espaces de travail, une mémoire à plusieurs
niveaux, une politique d’exécution et un environnement isolé de science des
données. Ces composants logiques restent dans une application modulaire jusqu’à
ce qu’une exigence mesurée justifie un déploiement séparé. Les détails figurent
dans [l’architecture système](docs/architecture/system-architecture.md).

- `src/agent/core/` contient le cœur générique : orchestration, registre des
  sources, interprétation, couche sémantique, outils SQL, mémoire et télémétrie.
- `src/agent/packs/olist/` contient les définitions et analyses propres au
  domaine Olist.
- `src/api/` expose les parcours via FastAPI.
- `src/pipeline/` charge et transforme les données.
- `web/` contient l’application Next.js.
- `tests/` contient les tests Python et les fixtures d’intégration.
- `docs/` et `specs/` documentent les décisions, définitions et évolutions.

Pour le détail, consulter [l’architecture système](docs/architecture/system-architecture.md),
[les capacités disponibles](docs/capabilities.md) et
[les définitions KPI](docs/KPI_definitions.md).

## Démarrage local

### Prérequis

- Python **3.12 ou 3.13**
- PostgreSQL (la CI utilise PostgreSQL 16)
- Node.js **22** et npm pour l’interface

### 1. Installer les dépendances Python

Depuis la racine du dépôt :

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install \
  -r src/pipeline/requirements.txt \
  -r src/api/requirements.txt \
  -r requirements-dev.txt
```

### 2. Préparer PostgreSQL et les données

Choisissez **une** des deux options ci-dessous.

#### Option A — jeu minimal reproductible

Cette option convient pour démarrer rapidement et exécuter les tests
d’intégration. Elle crée quelques commandes de démonstration ; ce n’est pas le
jeu de données Olist complet.

```bash
createdb olist

DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/olist \
PYTHONPATH=src python -m alembic -c alembic.ini upgrade head

psql -h 127.0.0.1 -U postgres -d olist \
  -v ON_ERROR_STOP=1 -f tests/fixtures/seed_olist.sql
```

Adaptez l’utilisateur, le mot de passe et l’adresse à votre installation
PostgreSQL.

#### Option B — jeu de données Olist complet

Placez les neuf CSV attendus dans `data/raw/olist/`, puis lancez la chaîne de traitement.
Les fichiers de données ne sont pas versionnés avec le code.

```bash
createdb olist

DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/olist \
python src/pipeline/ingest_olist.py
```

Le script crée les schémas de staging et de destination, charge les CSV, puis
applique les transformations. Les noms de fichiers et le format attendu sont
décrits dans [ingest_olist.py](src/pipeline/ingest_olist.py).

### 3. Démarrer l’API

```bash
DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/olist \
PYTHONPATH=src \
.venv/bin/uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

Documentation interactive : <http://127.0.0.1:8000/api/docs>

Vérifier que l’API répond :

```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/capabilities
```

Parcours analytiques disponibles notamment via `POST /api/revenue/compare`,
`POST /api/revenue/drivers` et `POST /api/revenue/evolution`. La route
`POST /api/ask` interprète une question en langage naturel et nécessite un
fournisseur de modèle configuré.

Pour activer l’interprétation en langage naturel, configurez une clé compatible
avec l’API OpenAI dans l’environnement du processus FastAPI :

```bash
export LLM_API_KEY="votre-clé"
# Facultatif : surcharge du fournisseur ou du modèle
export LLM_BASE_URL="https://integrate.api.nvidia.com/v1"
export LLM_MODEL="nvidia/nemotron-3.5-super-vl-120b-a12b"
# Facultatif : repli si le modèle principal est indisponible
# (défaut : nvidia/nemotron-3.5-lightning-30b-a3b ; vide désactive le repli)
export LLM_FALLBACK_MODEL="nvidia/nemotron-3.5-lightning-30b-a3b"
# Facultatif : délais d’appel distincts (principal 30 s par défaut, repli 120 s)
export LLM_TIMEOUT_S=30
export LLM_FALLBACK_TIMEOUT_S=120
```

`NVIDIA_NIM_API_KEY` est également accepté à la place de `LLM_API_KEY`. Sans
clé, les routes analytiques explicites restent utilisables, mais la route
conversationnelle ne peut pas appeler le modèle. Si le modèle principal est
indisponible (délai dépassé, erreur réseau, HTTP 429 ou 5xx), le client réessaie
**une seule fois** avec `LLM_FALLBACK_MODEL`, avec son propre délai
`LLM_FALLBACK_TIMEOUT_S` (120 s par défaut, contre 30 s pour le principal). Les
erreurs d’authentification
et les réponses invalides ne déclenchent pas de repli ; le modèle réellement
utilisé et le repli éventuel figurent dans les traces. Chaque tentative
fournisseur, repli compris, est comptée par le budget et tracée dans
`model_attempts` ; un repli réussi consomme donc deux appels et l’échec
principal est débité au pire cas estimé si aucun usage n’a été renvoyé. Une
réservation jamais régularisée (crash entre la réservation et la réponse)
expire après 600 s et est convertie en débit estimé au pire cas, jamais
libérée gratuitement.

Le repli est un **mode dégradé explicite**, pas un équivalent du modèle
principal : avec les délais par défaut, un appel logique peut attendre jusqu’à
**150 s** (30 s principal + 120 s repli) avant une réponse ou une erreur, et un
suivi conversationnel jusqu’à **600 s (10 min)** si la réécriture puis les
trois tentatives d’interprétation expirent toutes. Pour un délai borné,
désactiver le repli avec `LLM_FALLBACK_MODEL=""`. Sa qualité reste suivie à
part : `lightning-30b-a3b` a mesuré 0/12 à 30 s sur la matrice de suivi, 24/36
à 120 s le 2026-12-16 (avant correctif d’ambiguïté) et 4/4 replis réussis à
120 s le 2026-12-26 sur un seul scénario ; il n’est pas considéré comme
équivalent au principal avant une matrice complète dédiée (voir
`docs/evaluation_framework.md`).

### 4. Démarrer l’interface web (facultatif)

Dans un second terminal, à la racine du dépôt :

```bash
cd web
cp .env.example .env.local
npm ci
npm run dev
```

Ouvrir <http://localhost:3000>. Le proxy Next.js utilise `API_URL` et
`API_ACCESS_TOKEN` côté serveur ; ne placez jamais ces valeurs dans une variable
`NEXT_PUBLIC_*`.

### Accès et sécurité en développement

Sans `API_ACCESS_TOKEN`, l’API n’accepte que les requêtes locales. Si un jeton
est configuré, le même secret doit être disponible pour l’API et le proxy
Next.js. Gardez les services liés à la boucle locale pour le développement et
ne publiez pas l’API derrière un proxy sans configurer et vérifier
l’authentification. Les routes de supervision nécessitent le rôle `admin`.

La lecture seule, le linter SQL, les délais et les plafonds de lignes constituent
des barrières complémentaires ; ils ne rendent pas sûr l’usage de SQL arbitraire
généré par un modèle. Celui-ci n’est donc pas activé.

## Essais et vérifications

```bash
# Tests Python hors base de données et hors fournisseur LLM
PYTHONPATH=src python -m pytest -m "not db"

# Tests d’intégration, après préparation de PostgreSQL avec le jeu minimal
OLIST_TEST_DSN=postgresql://postgres:postgres@127.0.0.1:5432/olist \
PYTHONPATH=src python -m pytest -m db

# Vérifications de l’interface frontale
cd web
npm test
npm run lint
npm run build
```

La CI exécute les tests Python sur Python 3.12 et 3.13, les tests d’intégration
sur PostgreSQL, puis le lint, les tests et le build de l’interface.

## Documentation de référence

- [Architecture système](docs/architecture/system-architecture.md) — couches,
  responsabilités, cible et limites actuelles.
- [Vision produit](docs/product-vision.md) — interactions générales, espaces de
  travail, parcours utilisateur et principes de l’espace conversationnel de
  science des données.
- [Audit du dépôt (2026-12-13)](docs/architecture/repository-audit-2026-12-13.md) —
  état documentaire/code, conflits et constats E2E.
- [Statut d’implémentation](docs/architecture/implementation-status.md) —
  référence canonique, code, tests, limites et date de vérification.
- [Contexte et relations des données](docs/architecture/data-context-and-relationships.md) —
  schéma, relations, grains, cardinalités, provenance et responsabilités du catalogue.
- [Feuille de route de l’architecture](docs/architecture/architecture-roadmap.md) —
  critères initiaux, livraisons et extensions restantes par incrément.
- [Cadre d’évaluation](docs/evaluation_framework.md) — évaluation déterministe,
  essais avec modèle réel et évaluation humaine.
- [Catalogue de capacités](docs/capabilities.md) — opérations que le modèle peut
  sélectionner et règles d’ajout.
- [Définitions KPI](docs/KPI_definitions.md) et
  [couche sémantique](docs/knowledge/semantic-layer.md) — mesures, dimensions,
  formules et cycle de validation.
- [Sécurité](docs/security.md) — limites, secrets, identité et contrôles SQL.
- [Validation de bout en bout (2026-12-13)](docs/validation/e2e-2026-12-13.md) —
  campagne réelle, défauts constatés et recommandation.
- [Rejeu N1–N3 avec le vrai fournisseur (2026-12-14)](docs/validation/e2e-2026-12-14.md)
  — montants confrontés à l’oracle, qualification des variations et champs de
  preuve.
- [Fiabilité des suivis temporels (2026-12-16)](docs/validation/temporal-followup-2026-12-16.md)
  — résolveur déterministe vérifié, campagne de repli LLM (24/36 corrects sous
  `lightning-30b-a3b`, modèle principal indisponible) et limites.
- [Fiabilité LLM — nouveaux modèles (2026-12-26)](docs/validation/llm-reliability-2026-12-26.md)
  — principal `super-vl-120b-a12b` 11/12 corrects à 30 s ; l’ancien repli
  (HTTP 404) est remplacé par `lightning-30b-a3b`, mesuré à 0/12 à 30 s.
- [Guide de l’interface](web/README.md) — pages, relais API et commandes de
  l’interface frontale.
- [Spécification](specs/001-enterprise-data-agent/spec.md) et
  [plan](specs/001-enterprise-data-agent/plan.md) — exigences et évolution
  planifiée.

## Contribuer

Avant de modifier une analyse, vérifiez la définition correspondante dans le
registre sémantique et ses tests. Toute nouvelle capacité doit valider ses
entrées, rester dans le périmètre de sa source et exposer ses preuves et limites.
Lorsqu’une fonctionnalité n’est pas implémentée, documentez-la comme prévue
plutôt que de la présenter comme acquise. La documentation se met à jour dans le
même changement que le code : `tasks.md`, le
[registre de statut](docs/architecture/implementation-status.md), le document de
domaine concerné, et un ADR pour toute décision structurante (règle détaillée
dans [docs/architecture/README.md](docs/architecture/README.md)).
