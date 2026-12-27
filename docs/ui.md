# Interface cible — Onda

**Statut** : décidé le 2026-12-11 par le porteur du projet.
**Remplace** : l'hypothèse Streamlit de `plan.md`.

## Technologies

| Couche | Technologie | Rôle |
|---|---|---|
| Interface frontale | **Next.js + React + TypeScript** | Interface utilisateur |
| Système de design | **Tailwind CSS**, primitives locales au style shadcn/ui | Composants et jetons de thème (clair / sombre / système) |
| Serveur dorsal | **FastAPI** | API HTTP, expose l'agent et ses outils |
| Données | **PostgreSQL** | Entrepôt analytique (premier temps : Olist) |

Streamlit est écarté : l'interface demandée est un produit (éditeur de tableau de
bord, panneau assistants, états d'édition, partage), pas un script de démonstration.

## Le principe de présentation

L'agent se comporte comme **un véritable analyste de données**, pas comme un
terminal SQL :

- si la question appelle **une valeur ou une réponse directe** → **du texte**,
  court, avec la définition de l'indicateur et les limites ;
- si elle appelle **une évolution, une répartition ou une comparaison** →
  **un graphique**, choisi selon la forme des données ;
- dans les deux cas, la **preuve est accessible** : SQL exécuté, durée, nombre de
  lignes, source interrogée ;
- l'agent **n'affiche jamais un tableau brut** en guise de réponse : il conclut,
  puis laisse la preuve consultable.

### Règle de choix graphique / texte

| Forme du résultat | Rendu |
|---|---|
| Une valeur unique (total, moyenne, écart) | Texte + carte de métrique |
| Série temporelle (revenu par mois) | Courbe / aire |
| Répartition par catégorie ou État | Barres verticales ou horizontales |
| Comparaison de deux périodes | Barres groupées ou deux courbes |
| Corrélation entre deux mesures | Nuage de points |
| Distribution d'une variable | Histogramme |
| Plus de ~12 catégories | Barres horizontales triées, top N + « autres » |
| Aucune donnée | Texte explicite, jamais un graphique vide |

## Anatomie de l’écran

Référence visuelle : tableau de bord sombre « Q4 Sales Analysis » fourni par le
porteur du projet.

### 1. Barre latérale de navigation (gauche, ~68 px)

Icônes verticales : espace d'analyse, décomposition, supervision. Un seul élément
actif à la fois, surligné par un trait vertical. En bas du rail : sélecteur de
thème (système → clair → sombre) et état de l'API, lu via `/api/health`.

### 2. Habillage de page

Pas de barre supérieure ni de barre d'onglets : elles dupliquaient la navigation
du rail. Chaque page porte un titre court et une ligne de contexte ; le contenu
commence immédiatement.

### 3. Nommage

- **Onda** : nom de l'application (« l'onde » du signal dans les données).
- **Sabi** : nom de l'assistant (le sabiá, l'oiseau qui chante — un compagnon
de dialogue, pas un terminal SQL).

Le nom et les couleurs ne sont jamais codés en dur dans un composant : le thème
passe par les jetons CSS (`--canvas`, `--surface`, `--ink`, `--accent`…) et
l'application par `layout.tsx`.

### 4. Rangée de filtres (cartes)

| Carte | Contenu |
|---|---|
| **Plage de dates** | boutons rapides `7d` `30d` `90d` `MTD`, puis deux sélecteurs de date (`mm/dd/yyyy`) |
| **Région** | sélecteur « Sélectionner… » alimenté par les valeurs déclarées par la source |
| **Produit** | sélecteur « Sélectionner… » alimenté par les valeurs de la source |

Les options ne sont **jamais devinées** : elles viennent de
`describe_data_source()`, qui publie les vocabulaires et entités disponibles.

### 5. Rangée de métriques (cartes)

Chaque carte porte un titre, un bouton d'expansion et un onglet **SQL**.

- **Chiffre d’affaires total** : valeur principale en gros, formatée (`$2.8M`), unité et devise.
- **Indicateurs de santé** : lignes clé/valeur (`Croissance MRR 18.5`, `Taux d’attrition 2.3`).
- **Synthèse des commandes** : plusieurs sous-métriques en colonnes
  (`ORDERS 12.8K`, `REVENUE $2.8M`, `AVG_ORDER $221`).

### 6. Rangée de graphiques (cartes)

En-tête : icône, titre, badge **SQL** avec contexte (`6 rows · 156ms`), sélecteur
de type, plein écran.

- **Évolution du chiffre d’affaires** : courbe multi-séries, légende, axes libellés.
- **Chiffre d’affaires par catégorie** : barres verticales, valeurs sur l'axe.

Le badge de preuve (`rows · ms`) est obligatoire : c'est la trace d'ADR-006
rendue visible.

### 7. Panneau Sabi (conversation détachable)

- panneau ancré à droite par défaut (~392 px), **détachable** : onglet ou double
  clic sur l'en-tête, déplacement par glisser, redimensionnement par le coin,
  agrandissement, réduction en pastille ; sous 1024 px, feuille plein écran ;
- en-tête : identité de l'assistant, nombre d'échanges, nouvelle conversation ;
- historique des conversations du principal (`GET /api/conversations`), de la
  plus récemment active à la plus ancienne, avec filtre « archivées incluses »,
  sélection d'un fil, renommage, archivage/restauration et suppression avec
  confirmation explicite ; le fil sélectionné est porté par l'URL
  (`?thread=<id>`) et rechargé depuis l'API au rechargement de page ;
- fil de conversation : texte enrichi léger (puces, gras, code inline), questions
  suggérées cliquables, et un bouton « voir au centre » **uniquement** quand la
  réponse porte un schéma, un graphique ou une preuve SQL ; seuls les tours
  terminés (`done`) sont persistés et repris ; les tours legacy sans réponse
  enregistrée affichent une mention explicite, les demandes de précision et
  erreurs restent éphémères ;
- le centre reste vide pour une réponse en texte : pas de carte inutile ;
- zone de saisie fixée en bas (Entrée envoie, Maj+Entrée ajoute une ligne).

### 8. États d'interface à prévoir

`idle`, `loading` (étapes de l'agent : découverte → requête → analyse),
`empty` (aucune donnée), `error` (requête refusée, source indisponible),
`truncated` (résultat partiel — doit être visible, pas silencieux).

Rendu effectif au 2026-12-13 :

| État | Espace d'analyse | Décomposition | Supervision |
|---|---|---|---|
| `idle` | canvas vide, exemples, catalogue fermé | formulaire prérempli | liste des runs |
| `loading` | libellé des phases + **secondes écoulées mesurées** | libellé d'attente | indicateur de chargement |
| `empty` | réponse sans graphique ni requête métier | aucun segment : message explicite, pas de tableau vide | « aucun run » |
| `error` | détail brut du serveur | idem | idem |
| `truncated` | bandeau au-dessus du résultat | bandeau sous les graphiques | `tronqué` dans la trace SQL |

L'indicateur d'état en barre supérieure lit `GET /api/health` : « API
connectée », « API sans base » ou « API injoignable ». Aucun état n'est supposé.
Le délai de réponse du modèle (~13 s) est rendu par un compteur, pas par une
barre de progression inventée.

## Contrat d'API (esquisse)

| Endpoint | Rôle |
|---|---|
| `GET /api/sources` | `list_data_sources()` |
| `GET /api/sources/{id}` | `describe_data_source(id)` |
| `GET /api/capabilities` | `list_capabilities()` |
| `POST /api/ask` | question → réponse structurée (`result`, `charts`, `trace`, `limitations`) ; capacité choisie par le modèle (`capability`) ; `thread_id` optionnel pour un suivi |
| `POST /api/revenue/drivers` | décomposition de la variation par `category` ou `customer_state`, réconciliée au centime ; pas de causalité |
| `POST /api/revenue/evolution` | série mensuelle du revenu produits sur une période (issue de `get_monthly_revenue`), avec preuve de complétude et graphique `line` mono-série |
| `GET /api/conversations` | liste des conversations du principal (`include_archived=false` par défaut) : titre, résumé, dates, nombre de tours, indicateur d'archivage |
| `GET /api/conversations/{thread_id}` | tours d'une conversation : question, réécriture, périodes, run, résumé et réponse d'affichage assainie ; 404 si inconnue ou étrangère |
| `PATCH /api/conversations/{thread_id}` | renomme et/ou archive/restaure une conversation du principal ; 404 si inconnue ou étrangère |
| `DELETE /api/conversations/{thread_id}` | supprime la conversation et ses tours ; 404 si inconnue ou étrangère |
| `POST /api/conversations/{thread_id}/summary` | génère le résumé de session (action explicite, coût d'un appel modèle) |
| `POST /api/dashboards` | créer / enregistrer une page de tableau de bord |

Le catalogue exposé par `GET /api/capabilities` — noms, types, arguments
acceptés, refus et procédure d'ajout — est documenté dans
[`docs/capabilities.md`](capabilities.md). L'écran ne code aucune liste de
capacités en dur : l'état vide de l'espace d'analyse lit `selectable` et la
matrice mesures × outils, et signale « aucun outil » pour une mesure sans
implémentation. L'écran de décomposition lit les dimensions dans
`GET /api/metrics` ; les deux dimensions Olist ne servent que de repli déclaré
si le registre est indisponible, et le serveur refuse de toute façon une
dimension inconnue.

La réponse de `POST /api/ask` réutilise le format d'ADR-008 :
`response`, `evidence`, `result`, `trace`, `limitations_globales`, auxquels
s'ajoutent `charts` et `visualization` (premier graphique, ou `null`).

### Spec de graphique (ADR-012, amendée par ADR-019)

Une spécification est **déclarative** : l'interface la rend, elle ne l'exécute
pas. Quatre types sont livrés : `bar` (barres horizontales divergentes, appelées
« histogramme » dans les premiers textes), `line` depuis l'incrément 4 (courbe
temporelle mono-série sans `emphasis`, sans aire ni interpolation) et, depuis
l'incrément 5, `grouped_bar` et `stacked_bar` (barres verticales multi-séries,
2 à 8 séries alignées, sans `emphasis`, négatif refusé à l'empilement). Le
rendu multi-séries reste refusé pour `bar` et `line`. Un besoin non couvert
renvoie `charts: []`, jamais un graphique improvisé.

La cible architecturale est le contrat versionné
[`chart/v1`](architecture/chart-v1-spec.md) (ADR-019). Les incréments 1 et 2
sont livrés le 2026-12-16 : contrat interne, validateur récursif, adaptateur
rétrocompatible et politique déterministe de sélection (`bar` seul
sélectionnable, refus explicite avec repli texte/tableau) côté backend.
L'incrément 3, livré le 2026-12-23, remplace le rendu CSS de `bar` par un
renderer Recharts chargé en différé (`next/dynamic`, `ssr: false`, fallback
`role="status"` accessible) dans une enveloppe conservant titre, sous-titre,
pastille, axes et légende. Le graphique expose un nom accessible, un résumé
déterministe (`aria-describedby`), un tableau alternatif dans un `<details>`,
une infobulle clavier/survol, le thème clair/sombre et le respect de
`prefers-reduced-motion`. Un spec multi-séries est refusé explicitement (le
contrat public reste `bar` mono-série). Une valeur nulle est rendue par un
marqueur ponctuel sur l'axe zéro (aucune barre minimale) et les étiquettes
négatives restent à droite de zéro pour ne pas heurter les libellés de
catégorie sur les fenêtres étroites (correctif du 2026-12-24). Preuve et
mesures de bundle :
[`chart-v1-increment-3-2026-12-23.md`](validation/chart-v1-increment-3-2026-12-23.md).
L'incrément 4, livré le 2026-12-25, ajoute le type `line` et le parcours
`revenue_evolution` (série mensuelle existante de `get_monthly_revenue`, preuve
structurée générique de complétude, recommandation LLM purement indicative).
Le renderer `line` Recharts est chargé dans son propre chunk différé
(`next/dynamic`, `ssr: false`, fallback `role="status"`), trace des segments
linéaires sans aire (`fill="none"`, `connectNulls={false}`), expose le même
socle accessible (nom, résumé, tableau alternatif sans colonne d'emphase,
clavier, thèmes, mouvement réduit) et refuse explicitement une courbe à moins
de deux points, multi-séries, avec emphase ou sur axe non temporel. Preuve et
mesures :
[`chart-v1-increment-4-2026-12-25.md`](validation/chart-v1-increment-4-2026-12-25.md).
L'incrément 5, livré le 2026-12-26, ajoute `grouped_bar` (comparaison par
segment) et `stacked_bar` (composition) depuis le résultat de
`revenue_drivers`, sélectionnés par les objectifs `segment_comparison` et
`composition` (le défaut `decomposition` reste `bar`). L'enveloppe
`MultiSeriesBarChart` rend une légende avec couleur et motif de contour, un
résumé contrôlé, un tableau multi-séries et un renderer Recharts vertical
différé (`stackId` pour l'empilement) ; un sélecteur « Vue du graphique » est
proposé dans la page Décomposition. Refus explicites : séries désalignées,
2 à 8 séries hors borne, emphase, valeur non finie, négatif sur empilement ;
`bar`/`line` restent mono-série. Preuve :
[`chart-v1-increment-5-2026-12-26.md`](validation/chart-v1-increment-5-2026-12-26.md).

```json
{
  "type": "bar",
  "title": "Contribution à la variation de revenu",
  "subtitle": "par catégorie (v1) — décrit où, pas pourquoi",
  "x": {"label": "segment", "type": "category"},
  "y": {"label": "variation", "unit": "BRL"},
  "series": [{
    "name": "contribution",
    "points": [{"label": "…", "value": 12.5, "emphasis": "increase"}]
  }],
  "source": "olist_postgres"
}
```

Règles vérifiées côté serveur (`core/visualizations.py`) : type dans le
catalogue, libellés non vides, valeurs finies, 50 points maximum, `emphasis`
parmi `neutral` / `increase` / `decrease` / `unknown`, aucun champ supplémentaire.
Le seau inconnu porte `emphasis: "unknown"` : il reste visible.

L'écart de réconciliation est visible dans la réponse (`reconciled`,
`warnings`), pas masqué par le client.

## Implications pour l'implémentation

- Le serveur dorsal expose les outils **déjà écrits** (`core/`, `packs/`) ; il n'accède
  jamais à PostgreSQL autrement que par eux.
- L'interface frontale ne calcule **aucun chiffre** : elle affiche ce que l'API retourne, y
  compris la trace et les limites.
- Les filtres (plage de dates, région, produit) deviennent des paramètres d'outils,
  pas des requêtes écrites côté client.
- Aucune donnée sensible dans les résultats : les outils n'exposent que des agrégats.

## Écran de supervision — tout ce que l'agent fait est visible

Accès depuis le rail de navigation. Deux colonnes.

### Colonne gauche — liste des exécutions

`GET /api/runs` alimente une liste triée du plus récent au plus ancien :

| Colonne | Contenu |
|---|---|
| Statut | `done` / `needs_input` / `failed` / `running`, avec pastille de couleur |
| Question | question posée, tronquée |
| Capacité | capacité sélectionnée (`revenue_comparison`, `converse`, …), absente des exécutions antérieures au 2026-12-14 |
| Étapes | nombre d'étapes exécutées |
| Mise à jour | horodatage relatif |

Un clic sélectionne l'exécution et charge son détail.

### Colonne droite — chronologie de l'exécution

`GET /api/runs/{id}` puis `GET /api/spans`.

1. **En-tête** : identifiant d'exécution (copiable), statut, question, durée totale (`span run`).
2. **Chronologie** : une ligne par étape — nom, statut, durée, attributs. Les
   attributs reprennent la trace d'ADR-006 : `provider`, `sql_generated`,
   `row_count`, `row_limit`, `truncated`.
3. **SQL exécuté** : bloc repliable, en police monospace, avec le nombre de lignes
   et la durée. C'est la preuve, pas un détail de débogage. Une étape `capability`
   (introspection, découverte) affiche `sql_generated: null` : aucune requête
   métier n'a été exécutée.
4. **Événements** : `step_started`, `step_finished`, `needs_input`, `failed`.
5. **Résultat** : `GET /api/runs/{id}/result`, tel que l'utilisateur l'a reçu.

### Bandeau d'indicateurs

`GET /api/stats` : nombre d'exécutions, répartition par statut, durée médiane
et maximale. Une exécution en état `failed` ou d'une durée anormale doit être
visible sans cliquer.

### Règles d'affichage

- **Aucune donnée inventée** : si un champ manque, l'afficher vide plutôt que de
  calculer une valeur plausible.
- **Aucun secret** : les charges utiles sont déjà assainies par l'API ; l'interface ne
  doit pas contourner cet assainissement.
- **Erreurs lisibles** : `error` brut, jamais reformulé en message rassurant.
- **États vides** : « aucune exécution » est une information, pas une page blanche.
- **Horodatages** : `datetime('now')` de SQLite est en UTC sans fuseau ; la
  liste affiche un temps relatif et garde la valeur exacte dans l'infobulle.

### Latence du modèle

L'appel au modèle est instrumenté depuis le 2026-12-11 (`core/llm/tracing.py`) :
chaque appel écrit une span `llm.complete_json` avec le fournisseur, le modèle, le
statut, la durée et les jetons d'entrée/sortie quand le fournisseur les renvoie.
La latence du modèle est distincte de celle du SQL ; l'écran peut afficher
la consommation estimée de jetons sans calculer de tarif. Le repli éventuel
est visible dans les spans (`fallback_used`, `model_attempts`) de l'écran
Monitoring, mais l'interface de chat n'affiche pas encore de bandeau « mode
dégradé » : avec les délais par défaut, un appel logique peut attendre jusqu'à
150 s (30 s principal + 120 s repli), et un suivi jusqu'à 600 s si tout expire.

Deux zones restent aveugles dans l'interface, et elle ne doit pas les combler :

- **Coût en USD** : aucun tarif n'est appliqué en ligne. L'évaluation hors ligne
  (`tests/test_llm_evaluation.py`, marqueur `llm`) ne calcule le coût que si les
  prix explicites sont configurés ;
- **Consommation estimée** : si le fournisseur n'envoie pas de compteurs, le budget
  facture un pire cas configuré et la trace porte `usage_estimated: true` ;
- **Corrélation fine** : la span LLM porte le `run_id` mais pas encore de
  `parent_id` ; le regroupement se fait par run, pas par étape.

## Ce qui reste à décider

- Bibliothèque de graphiques : les types livrés (`bar`, `line`, `grouped_bar`,
  `stacked_bar`) sont rendus par Recharts (`recharts@3.11.3`, chacun dans un
  chunk chargé en différé — incréments 3 à 5) ; les autres types
  (histogramme, nuage, boîte à moustaches, heatmap) restent hors périmètre
  jusqu'à leurs incréments respectifs.
- Pagination et export (CSV, PNG) des cartes : export différé par ADR-019.
- Fédération OIDC et partage entre utilisateurs : hors périmètre du MVP local.
  Les appels passent par le BFF Next.js et l'API exige un principal ;
  voir ADR-015.
