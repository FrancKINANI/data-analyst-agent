# Modèle de sécurité de la couche outils

**Périmètre** : `src/agent/core/` (exécution, linter, bornes) et `src/agent/packs/`
(autorisations déclarées par domaine). Mis à jour : 2026-12-11.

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
- Une clé d'API LLM (`NVIDIA_NIM_API_KEY`) est prévue pour les phases suivantes :
  elle sera lue de la même façon, jamais écrite, jamais journalisée.

## Traçabilité

Chaque appel produit une `trace` : outil, `provider` (source réellement
interrogée), entrées, SQL exécuté avec paramètres rendus, durée, nombre de
lignes, plafond, troncature. Une réponse sans trace n'est pas acceptable.

Pour les outils de découverte, `sql_generated` vaut `None` : l'extension du
contrat ADR-006 est explicite, pas implicite.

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
| Données personnelles (commentaires d'avis, villes) exposées dans les résultats | Non traité — les outils actuels n'exposent que des agrégats |
| Rôle PostgreSQL en lecture seule distinct du rôle d'ingestion | **Traité** — script idempotent `src/pipeline/sql/readonly_role.sql`, à appliquer sur chaque environnement ; reste à vérifier en déploiement que `DATABASE_URL` utilise bien ce rôle |
| Injection via prompt (LLM) | Partiellement traité — le modèle ne reçoit que la question et un prompt fixe, ne déclenche aucun outil librement et ne peut pas écrire de SQL. Aucun document externe n'est encore ingéré ; les documents seront traités comme des données non fiables (ADR-013, `docs/knowledge/`) |
| Injection via document récupéré (RAG futur) | Non traité — règle posée : un passage récupéré n'est jamais une instruction |
| Coût d'une requête lourde | Partiellement traité (`statement_timeout`) ; pas de `EXPLAIN` préalable |
