# Spike Recharts — résultats mesurés du 2026-12-16

**Objet** : vérifier les conditions techniques d'adoption de Recharts comme
renderer de visualisation (ADR-019), avant toute intégration dans
l'application réelle. **Ce rapport ne constitue pas une adoption du moteur de
visualisation** : le composant React/CSS actuel reste en place.

## 1. Environnement et méthode

- Application Next.js minimale isolée dans `/tmp/opencode/recharts-spike`
  (hors dépôt), sans backend ni données métier.
- Next.js `16.5.1`, React `19.3.1`, React DOM `19.3.1`, Recharts `3.11.3`
  (MIT), TypeScript `5`, Node `26.15.0`, npm `11.21.3`.
- Build de production Next.js (Turbopack), `tsc --noEmit`, serveur de
  production local, navigateur Chromium `141.0.7390.37` piloté par Playwright
  (`1.56.0`, cache existant du dépôt).
- Deux routes comparées : `/baseline` (SVG natif simple, sans Recharts) et
  `/recharts` (courbe à deux séries avec `ResponsiveContainer`, axes,
  légende, infobulle, thème sombre explicite, résumé textuel et tableau
  ajoutés par l'enveloppe).
- Le rendu `chart/v1` complet n'est pas implémenté dans ce spike ; il valide
  uniquement le comportement du renderer candidat.

## 2. Résultats mesurés

| Critère | Résultat mesuré | Statut |
|---|---|---|
| Compatibilité Next.js 16.5.1 | `next build` réussi : compilation en 7,0 s, TypeScript en 3,2 s, 5/5 pages statiques générées ; `next start` sert `/recharts` et `/baseline` en HTTP 200 | **Réussi** |
| Intégration TypeScript | `tsc --noEmit` réussi en mode strict ; les types Recharts sont fournis par le paquet | **Réussi** |
| Impact bundle production | Voir §2.1 : +429 961 octets bruts, **+121 328 octets gzip (+68,8 %)**, +101 152 octets brotli (+66,6 %) sur la page minimale | **Mesuré, à re-mesurer dans l'application réelle** |
| Rendu SVG | SVG Recharts présent après hydratation ; 2 courbes `.recharts-line-curve` pour 2 séries ; légende avec 2 entrées | **Réussi** |
| Responsive | `ResponsiveContainer` : largeur du SVG 900 px à viewport 1280 px, 432 px à viewport 480 px ; `scrollWidth` = 480 px, aucun débordement horizontal | **Réussi** |
| Thème sombre | Couleurs calculées des traits : `rgb(138, 169, 255)` et `rgb(251, 191, 36)` ; fond de l'infobulle `rgb(13, 17, 24)` ; aucun fond blanc ni style par défaut intrusif dans le test | **Réussi avec couleurs explicites/options à câbler** |
| Multi-séries | 2 séries rendues et légendées ; l'infobulle affiche les valeurs des 2 séries | **Réussi** |
| Navigation clavier | SVG focusable (`tabindex="0"`, `role="application"`) ; après focus et `ArrowRight`, l'index actif passe à `2018-02` et l'infobulle affiche les valeurs des deux séries | **Réussi** |
| Infobulle | Survol : infobulle visible avec `2018-02`, `comparée : 172 000 BRL`, `référence : 135 000 BRL` ; clavier : même contenu après `ArrowRight` | **Réussi** |
| Alternative lecteur d'écran | Recharts ne fournit ni résumé ni tableau de données ; le SVG est exposé comme `application` **sans nom accessible** (`aria-label` et `aria-labelledby` absents). L'enveloppe du spike fournit un résumé et un tableau, tous deux présents dans l'instantané ARIA | **À fournir par notre enveloppe** |
| Hydratation | Aucun message console `error`/`warning`, aucune erreur de page pendant le chargement et les interactions | **Réussi** |
| Rendu initial côté serveur | Le HTML prérendu contient le titre et les textes, mais **aucun SVG** : `ResponsiveContainer` rend le graphique après hydratation | **Limite à prévoir** (état/fallback) |

### 2.1 Détail du bundle mesuré

Méthode : somme des fichiers `/_next/static/chunks/*.js` référencés par le HTML
prérendu de chaque route en production, puis compression avec `zlib` (gzip
niveau 9, brotli par défaut). Next 16.5.1 n'affiche pas de tableau de tailles
dans ce build ; la mesure porte donc sur les chunks réellement servis à la
page.

| Route | Chunks JS | Brut (octets) | Gzip (octets) | Brotli (octets) |
|---|---:|---:|---:|---:|
| `/baseline` (sans Recharts) | 7 | 571 428 | 176 419 | 151 948 |
| `/recharts` (avec Recharts) | 9 | 1 001 389 | 297 747 | 253 100 |
| **Écart** | **+2** | **+429 961** | **+121 328** | **+101 152** |

Le chunk spécifique principal de Recharts mesure 409 847 octets bruts
(113 549 gzip ; 94 204 brotli) ; le second chunk ajouté mesure 20 114 octets
bruts. Le paquet `recharts@3.11.3` installé occupe environ 435 Mo avec toutes
ses dépendances de développement/build dans le dossier `node_modules` du
spike, mesure non représentative du bundle navigateur.

## 3. Limites du spike

- Application minimale : l'impact réel sur le bundle de `web/` dépend du
  découpage, des imports et des pages qui chargent le renderer ; il doit être
  re-mesuré lors de l'intégration. Le chargement différé (`next/dynamic` ou
  import dynamique) n'a pas été mesuré dans ce spike : son évaluation dans
  l'application réelle fait partie de l'incrément 3 du
  [plan](../architecture/visualization-plan.md) et le coût du bundle ne sera pas accepté sur
  la seule base de ces mesures minimales.
- Un seul navigateur (Chromium) et pas de test avec un vrai lecteur d'écran
  (NVDA, VoiceOver) ; l'accessibilité WCAG 2.2 AA n'est pas certifiée par ce
  spike.
- Le thème sombre a été mesuré avec des couleurs explicites ; le branchement
  aux jetons CSS clair/sombre de l'application reste à valider.
- Le rôle `application` du SVG et l'absence de nom accessible par défaut
  exigent une enveloppe fournissant un nom, un résumé, un tableau et un
  comportement clavier testé.
- Les icônes de légende Recharts exposent un libellé par défaut en anglais
  (`comparée legend icon`, `référence legend icon`) dans l'instantané ARIA ;
  leur remplacement ou leur masquage accessible reste à traiter.

## 4. Conclusion

Le spike satisfait les critères techniques mesurés : Next.js 16.5.1 et
TypeScript strict passent, le SVG est responsive et thémable, le multi-séries,
le clavier et l'infobulle fonctionnent, et les alternatives textuelles peuvent
être fournies par l'enveloppe. Le coût de bundle est réel (+121 Ko gzip sur une
page minimale) et doit être accepté en connaissance de cause puis re-mesuré
dans l'application réelle. L'adoption reste conditionnée aux tests de parité et
de non-régression avec le composant actuel, conformément à ADR-019.
