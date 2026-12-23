# Rapport de validation — incrément 3 `chart/v1` (2026-12-23)

**Périmètre** : intégration de Recharts dans `web/` comme renderer du type
public `bar`, avec évaluation du chargement différé dans l'application réelle,
parité fonctionnelle du socle, accessibilité documentée et captures
avant/après. Le contrat public `charts` / `visualization` et le backend ne
changent pas ; aucun nouveau type, aucun producteur, aucune formule, aucune
exportation.

Références : [ADR-019](../../specs/001-enterprise-data-agent/ADR-019.md),
[spécification `chart/v1`](../architecture/chart-v1-spec.md),
[plan de visualisation](../architecture/visualization-plan.md),
[spike Recharts](recharts-spike-2026-12-16.md),
[rapport de l'incrément 2](chart-v1-increment-2-2026-12-16.md).

## 1. Décisions techniques

- **Recharts isolé derrière une enveloppe accessible** :
  `BarChart` (`web/src/components/bar-chart.tsx`) conserve le titre, le
  sous-titre, la pastille de synthèse, l'action éventuelle, les axes et la
  légende hors Recharts. Le canvas Recharts vit dans
  `web/src/components/bar-chart-recharts.tsx`.
- **Chargement différé** : `next/dynamic(..., { ssr: false, loading })` importe
  le renderer dans un chunk séparé. Le fallback est un bloc
  `role="status" aria-live="polite"` « Chargement du graphique… ». Aucun SVG
  Recharts n'est prérendu côté serveur ; le composant ne monte qu'après
  réception d'un spec par l'interface.
- **Refus explicite plutôt que troncature silencieuse** : `chartIssue` refuse
  un type autre que `bar`, une liste de séries vide, plus d'une série, zéro
  point ou une valeur non finie. Un spec multi-séries affiche un message
  (`role="note"`) et ne dessine qu'aucune série ; aucune première série n'est
  rendue à la place.
- **Rendu Recharts** : barres horizontales divergentes centrées sur zéro
  (`domain={[-bound, bound]}`, `ReferenceLine x=0`), `minPointSize={2}` pour
  rendre visible une valeur nulle, étiquettes de valeur `ValueLabel` sur une
  seule ligne à droite des valeurs positives et à gauche des négatives,
  libellés de catégorie tronqués à 18 caractères avec `<title>` complet,
  infobulle personnalisée (libellé, valeur formatée, emphase), grille
  horizontale désactivée, couleurs issues des variables CSS du thème
  (`--ok`, `--bad`, `--accent`, `--warn`).
- **Accessibilité** : résumé déterministe `chartSummary` dérivé uniquement des
  données validées et lié par `aria-describedby`, SVG nommé par `aria-label`
  et décrit par `<desc>`, tableau alternatif HTML dans un `<details>`
  (`caption`, `th scope="col"` et `scope="row"`), navigation clavier via la
  couche d'accessibilité Recharts (`accessibilityLayer`).
- **Correctif clavier ciblé** : Recharts 3.11.3 applique la direction verticale
  à l'envers au clavier sur un graphique `layout="vertical"` (`ArrowLeft`
  avance, `ArrowRight` recule). Un remappage local sur la surface SVG rétablit
  Droite/Bas = suivant et Gauche/Haut = précédent, sans désactiver la couche
  native. Aucun autre comportement Recharts n'est modifié.
- **Mouvement réduit** : `prefers-reduced-motion: reduce` désactive
  l'animation Recharts (`isAnimationActive={!reducedMotion}`) ; les anciennes
  règles CSS `.chart-bar` / `@keyframes bar-in` du rendu précédent ont été
  retirées.

## 2. Fichiers modifiés

| Fichier | Modification |
|---|---|
| `web/package.json`, `web/package-lock.json` | Ajout de `recharts@3.11.3` exact |
| `web/src/lib/chart.ts` | `fillFor`, `chartIssue`, `chartSummary` |
| `web/src/components/bar-chart-recharts.tsx` | Nouveau renderer Recharts (barres divergentes, labels, infobulle, clavier, thème, mouvement réduit) |
| `web/src/components/bar-chart.tsx` | Enveloppe accessible, résumé, tableau alternatif, refus explicites, chargement différé et fallback |
| `web/src/app/globals.css` | Retrait des styles et de l'animation de l'ancien rendu CSS |
| `web/src/lib/chart.test.ts` | Tests de `chartIssue`, `chartSummary`, `fillFor` |
| `web/src/components/bar-chart.test.tsx` | Tests de l'enveloppe : titre, légende, résumé, tableau, refus multi-séries et vide, fallback puis SVG nommé et valeurs |
| `docs/validation/screenshots/chart-v1-increment-3/` | Captures avant (baseline `4644965`) et après (final) |
| Documentation de statut | `visualization-plan.md`, `chart-v1-spec.md`, `implementation-status.md`, `adr-review.md`, `architecture-roadmap.md`, `docs/ui.md`, `tasks.md` |

Aucun fichier backend, aucun schéma public `charts`/`visualization` et aucune
formule ne sont modifiés. L'ancien rendu CSS du composant `bar` est retiré du
composant après vérification de parité.

## 3. Évaluation du chargement différé dans l'application réelle

### Méthode

- Application Next.js 16.5.1 (React 19.3.1, Turbopack), build de production
  `npm run build`, routes statiques `/`, `/drivers`, `/monitoring`.
- Script temporaire `/tmp/opencode/measure-bundle.mjs` : lit
  `.next/server/app/{index,drivers,monitoring}.html`, extrait les fichiers
  `/_next/static/chunks/*.js` réellement référencés par chaque route, puis
  mesure la somme brute, gzip niveau 9 et brotli des fichiers locaux.
- Trois états comparés sur le même poste :
  1. **baseline** : `HEAD` `4644965` (ancien composant CSS, sans Recharts),
     obtenu par `git stash` du travail en cours puis build ;
  2. **eager** : variante temporaire où `BarChart` importe directement
     `BarChartRecharts` (sans `next/dynamic`) ;
  3. **lazy** : état final livré avec `next/dynamic` et `ssr: false`.
- Le chunk dynamique est identifié via
  `.next/server/app/page/react-loadable-manifest.json` et mesuré avec le même
  script.

### Résultats

| Route | État | Chunks JS | Brut (o) | gzip -9 (o) | brotli (o) |
|---|---|---:|---:|---:|---:|
| `/` | baseline | 9 | 620 808 | 192 578 | 166 265 |
| `/` | eager | 11 | 1 053 459 | 315 539 | 268 659 |
| `/` | **lazy (livré)** | 9 | 627 262 | 194 849 | 168 355 |
| `/drivers` | baseline | 8 | 607 968 | 188 469 | 162 616 |
| `/drivers` | eager | 10 | 1 040 629 | 311 593 | 265 169 |
| `/drivers` | **lazy (livré)** | 9 | 614 528 | 190 712 | 164 677 |
| `/monitoring` | baseline | 8 | 602 199 | 186 575 | 160 916 |
| `/monitoring` | eager | 8 | 602 199 | 186 575 | 160 916 |
| `/monitoring` | **lazy (livré)** | 8 | 602 199 | 186 774 | 161 148 |

Chunk dynamique du renderer (manifeste de `/` en état lazy) :

| Fichier | Brut (o) | gzip -9 (o) | brotli (o) |
|---|---:|---:|---:|
| `static/chunks/2zgr4ocws9bkg.js` | 19 686 | 7 747 | 6 947 |
| `static/chunks/0x0cksu5j19n6.js` | 411 630 | 114 854 | 95 224 |
| **Total dynamique** | **431 316** | **122 601** | **102 171** |

### Lecture

- **Eager rejeté** : l'import direct ajoute environ 426–433 Ko bruts et
  119–123 Ko gzip/brotli au chunk initial de `/` et `/drivers`, soit +47 % de
  JS compressé, y compris avant qu'un graphique soit demandé.
- **Lazy accepté** : le surcoût du chunk initial par rapport à la baseline est
  limité à l'enveloppe accessible et au tableau alternatif : `/` +6 454 o bruts
  (+2 271 o gzip, +2 090 o brotli) et `/drivers` +6 560 o bruts (+2 243 o
  gzip, +2 061 o brotli), soit environ +1 % de brut. Le chunk Recharts
  (431 316 o bruts, 122 601 o gzip) n'est chargé que lorsqu'une carte
  `BarChart` monte.
- **Pages sans graphique** : `/monitoring` reste à 8 chunks et 602 199 o bruts,
  sans aucun chunk Recharts. En navigateur, la collecte des requêtes JS sur
  `/monitoring` et sur `/` avant question ne contient ni
  `2zgr4ocws9bkg.js` ni `0x0cksu5j19n6.js` ; ces deux fichiers n'apparaissent
  qu'après l'affichage d'un graphique. Les écarts gzip/brotli de `/monitoring`
  (+199 o gzip, +232 o brotli à brut identique) viennent du redécoupage des
  chunks communs entre baseline et build final, pas d'un ajout de code.
- **SSR** : les fichiers `.next/server/app/{index,drivers,monitoring}.html` ne
  contiennent ni `recharts`, ni `recharts-surface`, ni SVG de graphique. Le
  fallback `role="status"` est rendu côté client pendant le chargement du
  chunk (vérifié en retardant la requête réseau du chunk de 1,5 s).

## 4. Parité fonctionnelle et rendu

- **Comparaison** (`/api/ask` « Compare revenue between Q1 2017 and Q1 2018. ») :
  titre, sous-titre, pastille `2 points · revenu produits`, deux barres,
  valeurs `100 000,00 BRL` et `150 000,00 BRL` lisibles, axe et légende
  `neutre` conservés.
- **Décomposition** (`décomposition par catégorie`) : cinq catégories
  (`A`, `catégorie inconnue`, `B`, `C`, `autres`), barres divergentes autour de
  zéro, valeur négative `-2,00 BRL` à gauche, valeur nulle `0,00 BRL` visible
  avec sa barre minimale de 2 px, seau inconnu en `--warn` et libellé
  « seau inconnu ».
- **Multi-séries** : un spec à 2 séries affiche « Ce graphique déclare 2 séries :
  le rendu public n'en accepte qu'une. » et aucun graphique ni tableau ; le
  cas zéro série, zéro point, type non `bar` et valeur non finie est couvert
  par les tests unitaires.
- **Enveloppe** : `summaryLine` (pastille), titre, sous-titre, axes et légende
  d'emphase restent identiques au contrat public ; aucune valeur n'est
  recalculée côté client hors mise en forme d'affichage.
- **Infobulle** : contenu `libellé / valeur formatée / emphase` (ex.
  `catégorie inconnue`, `5,00 BRL`, `seau inconnu`), affichée au survol et au
  clavier.
- **Tableau alternatif** : `<details>` replié par défaut, libellé
  « Voir les données en tableau (5 points) », tableau avec légende
  `Contribution à la variation de revenu — variation (BRL)`, en-têtes
  `segment`, `variation`, `Mise en évidence` et lignes exactes (dont
  `0,00 BRL` / `neutre`, `-2,00 BRL` / `baisse`).
- **Thème** : bascule clair/sombre par `prefers-color-scheme` ; en sombre,
  `document.documentElement.dataset.theme === "dark"`, surface
  `rgb(13, 17, 24)`, texte `rgb(139, 149, 167)` sur les libellés et barre
  `var(--ok)` ; aucun changement de structure.

## 5. Audit d'accessibilité

| Point | Mise en œuvre | Preuve |
|---|---|---|
| Nom accessible | SVG `role="application"` avec `aria-label="Titre — axe y (unité)"`, `tabindex="0"` et `<desc>` indiquant l'utilisation des flèches | Snapshot ARIA Playwright et attributs DOM |
| Description | `section[aria-describedby]` pointe vers un résumé `sr-only` calculé par `chartSummary` (points, unité, bornes, mention du seau inconnu) | Texte exact vérifié au navigateur et en test unitaire |
| Alternative tabulaire | Tableau HTML dans `<details>` natif, `caption`, `th scope="col"`, `th scope="row"`, valeurs et emphases | Capture `after-03-table-alt.png`, tests `bar-chart.test.tsx` |
| Clavier | Focus sur le SVG (`tabindex="0"`), flèches Droite/Bas = valeur suivante, Gauche/Haut = précédente, `Enter` masque/affiche l'infobulle | Séquence vérifiée sur la décomposition : `A` → `catégorie inconnue` → `B` → `catégorie inconnue` → `A` ; infobulle mise à jour |
| Mouvement réduit | Animation Recharts désactivée si `prefers-reduced-motion: reduce` ; anciennes animations CSS du graphique supprimées | Contexte Playwright `reducedMotion: "reduce"` : les 5 étiquettes de valeur sont présentes dans les 300 ms suivant l'affichage |
| Thèmes | Couleurs des barres, libellés, grille et infobulle via variables CSS du thème clair/sombre | Captures `after-04`, `after-06` et valeurs calculées |
| Contraste | Ratios calculés sur la surface de la carte (`#ffffff` clair, `#0d1118` sombre) | Voir tableau ci-dessous |
| État de chargement | `role="status"` + `aria-live="polite"` avec texte « Chargement du graphique… » | Capture `after-07-loading-fallback.png` et test unitaire |

Contrastes (calcul WCAG 2.x, surface de carte) :

| Variable | Clair | Sombre |
|---|---:|---:|
| `--ink` | 18,09:1 | 16,11:1 |
| `--muted` | 5,77:1 | 6,26:1 |
| `--accent` | 6,20:1 | 8,28:1 |
| `--ok` | 5,08:1 | 10,85:1 |
| `--warn` | 5,04:1 | 11,33:1 |
| `--bad` | 6,29:1 | 7,03:1 |

Tous les ratios dépassent 4,5:1. L'emphase n'est jamais portée par la seule
couleur : elle est aussi écrite dans l'infobulle, la légende et le tableau.

**Limites de l'audit** : vérification sur Chromium/Playwright uniquement, avec
snapshot ARIA et attributs, sans lecteur d'écran réel (NVDA, VoiceOver) ni
outil automatisé de type axe. Le rôle `role="application"` est celui de la
couche d'accessibilité native de Recharts ; il n'a pas été testé avec un
lecteur d'écran. L'axe X numérique n'affiche pas de graduations (choix de
lisibilité) : les valeurs exactes restent dans les étiquettes, l'infobulle et
le tableau.

## 6. Tests exécutés

- **Frontend** : `npm test` → **32 passed (5 fichiers)** ; `npm run lint` OK ;
  `npx tsc --noEmit` OK ; `npm run build` OK ; `npm audit --audit-level=high`
  → 0 vulnérabilité.
- **Backend non-DB** :
  `PYTHONPATH=src .venv/bin/python -m pytest -m "not db" -q` →
  **462 passed, 3 skipped (`llm`), 38 deselected (`db`), 2 xfailed** ;
  `python -m compileall -q src` OK ; `git diff --check` OK.
- **Navigateur réel** : Next 16.5.1 et Chromium piloté par Playwright 1.56.0,
  avec la fausse API locale (`/api/sources`, `/api/health`, `/api/ask`) sur
  `127.0.0.1:8032` et l'application sur `127.0.0.1:3032`. Vérifications :
  rendu comparaison/décomposition, labels, négatif, zéro, multi-séries,
  tableau, clavier, infobulle, thèmes, mouvement réduit, fallback retardé,
  absence de chunk Recharts sur `/monitoring` et `/` avant question.
- **Non exécutés localement** : tests `-m db` (pas de `OLIST_TEST_DSN`, prévus
  en CI), tests `-m llm` et campagne fournisseur (hors périmètre ; aucune
  affirmation sur la stabilité du modèle ou la clôture de D4).

## 7. Captures

Dossier `docs/validation/screenshots/chart-v1-increment-3/` :

- **Avant** (baseline `4644965`, rendu CSS) :
  `before-01-comparison-light.png`, `before-02-decomposition-light.png`,
  `before-03-decomposition-dark.png`.
- **Après** (état final) : `after-01-comparison-light.png`,
  `after-02-decomposition-light.png`, `after-03-table-alt.png`,
  `after-04-keyboard-tooltip.png`, `after-05-multi-series-rejected.png`,
  `after-06-decomposition-dark.png`, `after-07-loading-fallback.png`.

## 8. Limites et écarts connus

- Le rendu multi-séries reste explicitement refusé par le renderer (choix de
  l'incrément) ; le contrat public ne rend toujours que `bar` mono-série.
- `line` reste validé en interne mais n'est ni produit ni rendu (incrément 4).
- Le chunk lazy ajoute environ 6,5 Ko bruts au chunk initial de `/` et
  `/drivers` par rapport à la baseline ; le gros du coût (431 Ko bruts,
  122 Ko gzip) n'est payé que lorsqu'une carte graphique apparaît.
- Le correctif clavier repose sur un remappage local des flèches autour de
  Recharts 3.11.3 ; une montée de version de Recharts devra vérifier que le
  défaut de direction verticale est corrigé ou que le remappage reste
  nécessaire et testé.
- L'audit d'accessibilité ne remplace pas un test lecteur d'écran ni un audit
  WCAG 2.2 AA complet (tâche de l'incrément 9).
- Aucun export SVG/PNG/CSV ; aucune modification des prompts ni des
  recommandations LLM.
