# Modèle de sécurité — socle outils et cible des espaces de travail

**Périmètre** : `src/agent/core/` (exécution, linter, bornes) et `src/agent/packs/`
(autorisations déclarées par domaine), plus les frontières futures du produit.
État du socle vérifié le 2026-12-11; les exigences cibles sont documentées le
2026-12-13.

Le détail des frontières utilisateur/espace de travail, des classes de risque, des
approbations et des menaces à valider est dans
[trust-boundaries.md](architecture/trust-boundaries.md). Les exigences ci-dessous
distinguent explicitement les protections présentes des capacités futures.

## Principe

L'agent ne doit jamais pouvoir **modifier** une donnée. Les calculs doivent être
**bornés** et **traçables**. Chaque défense est indépendante : si l'une est
contournée, la suivante tient.

## Les quatre barrières, dans l'ordre d'application

| # | Barrière | Où | Ce qu'elle garantit |
|---|---|---|---|
| 1 | Linter SQL | `core/guard.py` | Une seule instruction ; SELECT/WITH seulement ; mots-clés d'écriture refusés ; tables limitées à `source.allowed_tables` |
| 2 | Transaction `READ ONLY` | `core/postgres.py` | Le serveur refuse toute écriture, même si le linter se trompe |
| 3 | `statement_timeout` | `core/postgres.py` | La requête ne bloque pas indéfiniment (10 s par défaut) |
| 4 | Plafond de lignes | `core/postgres.py` | `SELECT ... LIMIT n+1` appliqué **par le serveur**, pas après réception (500 lignes par défaut) |

La troncature est signalée : la trace porte `truncated: true` et un
avertissement accompagne le résultat. Une réponse partielle ne peut donc pas
passer pour complète.

## Autorisation par source

`allowed_tables` n'est **pas** une constante globale : chaque source déclare ses
tables autorisées. Vérifié : une requête sur `staging.customers` est acceptée par
la source qui déclare `staging.*` et refusée par la source Olist. Une nouvelle
source n'hérite jamais des droits d'une autre.

Corollaire pour la revue de code : `allowed_tables` est une déclaration à relire.
Une liste trop large élargit la surface d'accès pour cette source uniquement.

## Ce que le linter ne protège pas

Le linter est **lexical, pas syntaxique**. Il ne construit pas d'arbre SQL.

- Il attrape : `DELETE`, `DROP`, SQL empilé (`;`), tables hors périmètre,
  mots-clés d'écriture en clair.
- Il n'attrape pas : une écriture déguisée dans une construction exotique que
  le lexique ne reconnaît pas, une fonction dangereuse autorisée par le moteur.
- **La garantie d'absence d'écriture ne vient donc pas du linter**, mais de la
  transaction `READ ONLY`.

Conséquence assumée : ce dispositif est adapté à du SQL **écrit par le projet**
(les outils de `packs/<nom>/tools.py`). Il ne serait pas suffisant pour du SQL
généré librement par un LLM. Si ce mode est ajouté un jour, il faudra une
validation syntaxique (AST) en plus, et un ADR dédié.

## SQL généré par un modèle (niveau 2) — non activé

Le dispositif décrit ci-dessus est adapté au SQL **écrit par le projet**. Il ne
suffit pas pour du SQL généré librement : le linter est lexical et ne voit pas
les constructions exotiques.

L'activation d'un mode « SQL généré » est donc conditionnée, dans la révision
d'ADR-005, à six exigences : validation syntaxique (AST), autorisation par
source, rôle PostgreSQL dédié en lecture seule, bornes d'exécution et estimation
de coût, corpus de tests adverses, évaluation de la justesse SQL. Tant que ces
conditions ne sont pas réunies, une question hors outils reçoit une réponse
honnête ou une clarification — jamais un SQL approximatif.

## Secrets et identifiants

- Aucun identifiant n'est écrit dans le code. La connexion vient de
  `os.environ[source.dsn_env]` (par défaut `DATABASE_URL`), puis d'un défaut local.
- `.env` n'est **jamais** lu par le code de l'agent : seul l'environnement du
  processus est consulté. `.env` est couvert par `.gitignore`.
- La chaîne de connexion n'apparaît ni dans la trace, ni dans les avertissements,
  ni dans les erreurs retournées.
- Les paramètres SQL sont passés en **requêtes paramétrées** ; `render_sql()` ne
  sert qu'à l'affichage de la preuve, sur des valeurs déjà validées.
- La clé d'API LLM (`LLM_API_KEY` ou `NVIDIA_NIM_API_KEY`) est lue depuis
  l'environnement, jamais écrite dans le code ou les traces ; `LLMConfig` la
  retire aussi de son `repr` (un échec de test ne peut pas la recopier dans le
  journal de campagne).
- Le client compatible OpenAI peut se replier **une seule fois** vers
  `LLM_FALLBACK_MODEL` (défaut `nvidia/nemotron-3.5-lightning-30b-a3b`) si le
  modèle principal est indisponible (délai dépassé, panne réseau, HTTP 429 ou
  5xx). Le repli utilise la même clé et la même URL de base, avec son propre
  délai `LLM_FALLBACK_TIMEOUT_S` (120 s par défaut, distinct de `LLM_TIMEOUT_S`
  à 30 s pour le principal) ; il n'intervient
  ni sur une erreur d'authentification (401/403) ni sur une réponse invalide.
  Les erreurs et traces ne contiennent jamais le corps brut d'une erreur HTTP.
- **Mode dégradé explicite** : le repli n'est pas traité comme un équivalent
  du modèle principal. Avec les délais par défaut, un appel logique peut
  attendre jusqu'à **30 s + 120 s = 150 s** avant une réponse ou une erreur
  (timeout principal puis timeout repli). Sur un suivi conversationnel, l'API
  peut enchaîner la réécriture (un appel logique) et jusqu'à trois tentatives
  d'interprétation (ADR-007), soit jusqu'à **600 s (10 min)** si tout expire ;
  les traces exposent `fallback_used` et `model_attempts`. Pour borner ce
  délai, désactiver le repli avec `LLM_FALLBACK_MODEL=""`. Sa qualité est
  suivie séparément de celle du principal (voir
  `docs/evaluation_framework.md` et `docs/architecture/implementation-status.md`).

## Traçabilité

Chaque appel produit une `trace` : outil, `provider` (source réellement
interrogée), entrées, SQL exécuté avec paramètres rendus, durée, nombre de
lignes, plafond, troncature. Une réponse sans trace n'est pas acceptable.

Pour les outils de découverte, `sql_generated` vaut `None` : l'extension du
contrat ADR-006 est explicite, pas implicite.

## Identité API et isolation — deux questions distinctes

Il existe **deux questions d'autorisation différentes** qu'il ne faut pas confondre :

| Question | Mécanisme actuel | Périmètre |
|---|---|---|
| **1. Le système a-t-il le droit d'accéder à une source ?** | `allowed_tables` par source (registre) | Technique — protège le périmètre d'exécution SQL |
| **2. L'utilisateur a-t-il le droit de consulter ces données ?** | `Principal` + rôles (ADR-015) | Métier — protège l'accès aux résultats |

> **Distinction critique** : `allowed_tables` n'est **pas** un système
> d'autorisations utilisateur. C'est une *liste d'autorisation technique* qui
> limite ce que le code *peut* interroger. Les autorisations utilisateur (qui
> voit quoi) sont gérées au niveau API via `Principal` et les rôles.

### Implémentation actuelle

- Chaque route HTTP, y compris le schéma OpenAPI, passe par `get_principal` et
  retourne un `Principal(user_id, tenant_id, roles)`.
- Si `API_ACCESS_TOKEN` est défini, l'API exige un jeton porteur comparé en temps
  constant. `API_USER_ID`, `API_TENANT_ID` et `API_ROLES` définissent l'identité
  et les rôles associés à ce jeton statique.
- Sans jeton configuré, le principal `local-dev` n'est accepté que depuis une
  adresse de boucle locale. La commande Uvicorn documentée conserve sa liaison
  locale ; ne publiez pas l'API derrière un relais sans configurer le jeton
  porteur.
- Le navigateur appelle les routes Next.js de même origine. Le BFF relaie les
  requêtes avec `API_URL` et `API_ACCESS_TOKEN` côté serveur ; aucune variable
  d'identité ne doit être préfixée par `NEXT_PUBLIC_`.
- Les conversations et leurs tours sont indexés par le triplet
  `(tenant_id, user_id, thread_id)`. L'UUID créé par le client est isolé par
  principal ; un autre propriétaire reçoit 404. Les anciennes lignes SQLite
  sont migrées vers `local/local-dev`.
- La liste (`GET /api/conversations`, archivées incluses sur demande
  `include_archived=true`), la lecture, le renommage/archivage
  (`PATCH /api/conversations/{thread_id}`) et la suppression
  (`DELETE /api/conversations/{thread_id}`, qui efface aussi les tours dans la
  même transaction) ne voient que les conversations du principal porteur du
  jeton. Une conversation inconnue ou étrangère renvoie 404. Les noms
  d'index SQLite sont recréés lors d'une migration de table legacy afin
  qu'aucun index ne reste rattaché à l'ancienne table.
- Seuls les tours terminés (`done`) sont persistés ; les demandes de précision
  (`needs_input`) et les erreurs restent éphémères. Pour la reprise UI, la
  réponse d'affichage assainie est conservée dans `turns.response_json`, hors
  de l'historique envoyé au modèle ; les tours legacy sans réponse affichent
  une mention explicite.
- Les endpoints runs, résultats de runs, spans et statistiques exigent le rôle
  `admin`. Les listes, lectures et opérations de cycle de vie des conversations
  restent limitées au principal.

### Architecture cible — permissions granulaires

À terme, il faudra distinguer :

1. **Accès technique à la source** : déjà fait via `allowed_tables` par source
2. **Permissions utilisateur par source** : qui peut interroger `olist` vs `crm`
3. **Permissions par document** : ACL sur la base documentaire (RAG)
4. **Sécurité lignes/colonnes** : politiques PostgreSQL (RLS) ou filtres sémantiques
5. **Isolation conversations/données** : déjà fait par `(tenant_id, user_id, thread_id)`

Le tableau ci-dessus est une orientation, pas une décision d'implémentation
ratifiée ni une preuve de livraison. Les frontières cible incluent aussi les
espaces de travail, exécutions, outils, documents, mémoire et artefacts. Leur contrôle
doit être vérifié avant toute récupération ou exécution; le modèle ne décide
jamais de ses propres permissions. Les détails et statuts sont tenus dans
[les frontières de confiance](architecture/trust-boundaries.md) et le
[registre d'implémentation](architecture/implementation-status.md).

Cette distinction doit apparaître dans `trust-boundaries.md` et guider l'implémentation OIDC/fédération.

## Limites d'usage LLM

- `BUDGET_DAILY_CALLS` (défaut 100) et `BUDGET_DAILY_TOKENS` (défaut 250 000)
  appliquent des plafonds UTC par principal, persistés dans SQLite (`BUDGET_DB`).
  Chaque tentative fournisseur réelle est réservée avant le réseau : un appel
  logique qui bascule sur le modèle de repli consomme deux appels. Le plafond de
  **tokens est préventif** : la même transaction atomique réserve l'appel et son
  pire cas `BUDGET_WORST_CASE_TOKENS`, puis la réservation est régularisée avec
  l'usage réel ou estimé après la tentative. Plusieurs requêtes concurrentes du
  même principal ne peuvent donc pas démarrer si leur pire cas cumulé dépasse
  le budget restant. Seul un usage rapporté supérieur au pire cas réservé peut
  encore dépasser le plafond ; il est débité puis signalé (`429`). Le restant
  exposé tient compte du débité et des réservations en cours
  (`tokens_reserved`). La date UTC est capturée une seule fois par opération
  (`reserve_call`, `record_tokens`, `snapshot`) : lecture et écriture visent
  le même compteur journalier même si l'horloge franchit minuit pendant la
  transaction. `reserve_call` retourne cette date et `TracedLLM` la repasse à
  `record_tokens` : une réponse reçue après minuit libère la réservation et
  débite l'usage sur le compteur du jour où la tentative a été réservée, sans
  laisser de réservation orpheline la veille ni créer de compteur le lendemain.
  Chaque réservation est aussi horodatée dans la table SQLite `reservations`.
  Si le processus disparaît entre la réservation et la réponse, la réservation
  expire après `DailyUsageBudget.RESERVATION_TTL_S = 600 s` (supérieur au pire
  cas de 150 s d'un appel logique) : elle n'est **pas** libérée gratuitement
  mais convertie en débit estimé au pire cas (`tokens` et `tokens_estimated`
  augmentent, la réservation est retirée). L'appel reste compté et le plafond
  demeure borné. Une migration d'une base sans table `reservations` remet
  `reserved_tokens` à 0.
  Ces valeurs par défaut ne doivent pas être augmentées
  sans décision explicite : le durcissement de la comptabilité (réel / estimé /
  débité) ne les modifie pas, et un dépassement reste un `429`.
- Chaque tentative est comptabilisée séparément :
  - si elle renvoie un usage exploitable (même si le contenu JSON est ensuite
    invalide), cet usage est débité comme rapporté ;
  - sinon (délai, 429/5xx, panne réseau, usage absent), elle est débitée du pire
    cas `BUDGET_WORST_CASE_TOKENS` (8 192 par défaut) et marquée estimée. La
    consommation réelle d'une tentative échouée côté fournisseur reste
    inconnue : le pire cas est un plafond de sécurité, pas une mesure.
- Les traces LLM incluent l'usage agrégé des tentatives (`prompt_tokens`,
  `completion_tokens`, `usage_estimated`), le détail `model_attempts` par
  tentative (modèle, statut, usage, coût, erreur) et `model_attempt_errors`.
  Aucune clé ni contenu de prompt n'y figure.
- **Usage réel et usage estimé ne sont pas confondus** :
  - `tokens_reported` = usage renvoyé par le fournisseur (réel) ;
  - `tokens_estimated` = pire cas réservé quand il n'en renvoie pas ;
  - `tokens_total` = total **débité** du budget, estimations comprises ;
  - `remaining` est calculé sur le total débité, donc il peut sous-estimer le
    disponible réel après une estimation.
  Ces distinctions sont exposées explicitement dans le bloc `accounting` de
  `GET /api/usage`, et en résumé (`calls`, `remaining`, `tokens_reported`,
  `tokens_estimated`) dans `GET /api/stats`. Un plafond de sécurité n'est jamais
  présenté comme une consommation mesurée.
- Le coût en USD est estimé par tentative uniquement si les tarifs sont
  configurés : `LLM_PRICE_INPUT_PER_1M` et `LLM_PRICE_OUTPUT_PER_1M` pour le
  modèle principal, `LLM_FALLBACK_PRICE_INPUT_PER_1M` et
  `LLM_FALLBACK_PRICE_OUTPUT_PER_1M` pour le repli (les anciens noms `*_PER_M`
  restent acceptés). Si un tarif manque pour une tentative, le coût total de
  l'appel reste `null` : il n'est jamais inventé. Ces montants sont des
  estimations fondées sur des tarifs configurés, pas des factures. Le 2026-12-26,
  la charge multi-principaux réelle a été mesurée sur 4 principaux concurrents
  (et couverte par `tests/test_multi_principal_load.py`, marqueur `llm`) ; le
  coût USD réel est ignoré sur l’endpoint NVIDIA gratuit (aucune facturation
  par jeton), donc `cost_usd` reste `null` sans tarif configuré.
- La concurrence locale des réservations SQLite est couverte par
  `tests/test_provider_errors.py` (plafond d'appels respecté sous 40
  réservations concurrentes, plafond de tokens respecté sous 30 réservations
  concurrentes du même principal, régularisation libérant le pire cas, quotas et
  jetons isolés entre quatre principaux).
- Les questions sont limitées à 4 000 caractères ; les limites de pagination
  sont bornées par le serveur.

## Validation des entrées

Aucun outil ne s'exécute avec une entrée douteuse : dates ISO, période cohérente,
période dans la couverture, statut et État limités aux vocabulaires déclarés par
la source, catégorie vérifiée en base. L'erreur est informative et ne contient
aucun extrait de données.

## Rôle PostgreSQL en lecture seule

`src/pipeline/sql/readonly_role.sql` crée (ou réaligne) `olist_reader`, distinct
du rôle d'ingestion :

```bash
psql -v reader_password="$OLIST_READER_PASSWORD" -d olist \
  -f src/pipeline/sql/readonly_role.sql
```

Le rôle ne reçoit que `USAGE` sur `olist` et `SELECT` sur ses tables ;
`default_transaction_read_only`, un `search_path` borné (`olist, pg_catalog`),
un `statement_timeout` de 15 s et aucun `CREATE` sur `public` complètent la
défense en profondeur. Le mot de passe n'est jamais dans le fichier. C'est le
rôle que `DATABASE_URL` doit utiliser en déploiement ; l'ingestion garde le sien.

## Risques connus et non traités à ce stade

| Risque | État |
|---|---|
| Authentification OIDC et identité multi-utilisateur | Non traité : l'identité statique par environnement est le point d'extension de développement (ADR-015) |
| Données personnelles (commentaires d'avis, villes) exposées dans les résultats | Non traité — les outils actuels n'exposent que des agrégats |
| Rôle PostgreSQL en lecture seule distinct du rôle d'ingestion | **Traité** — script idempotent `src/pipeline/sql/readonly_role.sql`, à appliquer sur chaque environnement ; reste à vérifier en déploiement que `DATABASE_URL` utilise bien ce rôle |
| Injection via prompt (LLM) | Partiellement traité — le modèle ne reçoit que la question et un prompt fixe, ne déclenche aucun outil librement et ne peut pas écrire de SQL. Aucun document externe n'est encore ingéré ; les documents seront traités comme des données non fiables (ADR-013, `docs/knowledge/`) |
| Injection via document récupéré (RAG futur) | Non traité — règle posée : un passage récupéré n'est jamais une instruction |
| Coût d'une requête lourde | Partiellement traité (`statement_timeout`) ; pas de `EXPLAIN` préalable |

Espaces de travail, autorisations de partage, ACL documentaires, contrôle des
artefacts et bac à sable Python restent non livrés. Aucune des règles cibles de
ce document ne
doit être interprétée comme autorisant leur activation avant implémentation,
tests d'isolation et vérification des politiques applicables.
