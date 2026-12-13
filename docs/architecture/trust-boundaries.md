# Frontières de confiance et architecture d'autorisation

**Statut** : architecture cible — guide pour l'implémentation OIDC/fédération  
**Références** : [modèle de sécurité](../security.md),
[architecture système](system-architecture.md),
[statut d'implémentation](implementation-status.md)

---

## 1. Principe : deux questions, deux frontières

> **Rappelle critique** (de `docs/security.md`) : il existe deux questions d'autorisation distinctes qu'il ne faut pas confondre.

| Question | Frontière | Mécanisme actuel | État |
|---|---|---|---|
| **1. Le système a-t-il le droit d'accéder à une source ?** | **Technique** — Code ↔ Base de données | `allowed_tables` par source (registre) | **Implémenté** |
| **2. L'utilisateur a-t-il le droit de consulter ces données ?** | **Métier** — Utilisateur ↔ Résultat | `Principal` + rôles (ADR-015) | **Partiel (local-dev seulement)** |

Ces deux frontières sont **orthogonales** et doivent le rester.

Le produit cible ajoute aussi des frontières utilisateur ↔ conversation,
utilisateur ↔ workspace/artefact, runtime ↔ worker isolé et récupérateur ↔
document. Elles n'élargissent pas par défaut les droits du compte technique sur
les données.

---

## 2. Frontière 1 — Technique : Code ↔ Source de données

### 2.1 Modèle actuel

```
┌─────────────────────────────────────────────────────────────────┐
│                      AGENT ORCHESTRATION                        │
│  Runner → Steps → Tools → Linter → PostgreSQL READ ONLY        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      DATA INTELLIGENCE LAYER                    │
│  Registre de sources → allowed_tables par DataSource           │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      POSTGRESQL (role olist_reader)             │
│  USAGE sur schémas, SELECT sur tables, default_transaction_ro  │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Règles

| Règle | Implémentation |
|---|---|
| Une source déclare ses tables autorisées | `DataSource.allowed_tables: frozenset[str]` |
| Le linter valide chaque requête contre cette liste | `guard.py:validate_query(sql, allowed_tables)` |
| PostgreSQL refuse toute écriture | Rôle `olist_reader` + `SET TRANSACTION READ ONLY` |
| Une source n'hérite jamais des droits d'une autre | `allowed_tables` isolé par `DataSource` |

### 2.3 Extension future — multi-sources

```python
# Chaque pack déclare son périmètre technique
class DataSource:
    allowed_tables: frozenset[str]  # ex: {"olist.orders", "olist.order_items", ...}
    
# Le registre isole les périmètres
registry.get_source("olist").allowed_tables   # {"olist.*"}
registry.get_source("crm").allowed_tables     # {"crm.contacts", "crm.deals", ...}
# Aucune croisement possible sans déclaration explicite
```

---

## 3. Frontière 2 — Métier : Utilisateur ↔ Données/Résultats

### 3.1 Modèle actuel (ADR-015)

```
┌─────────────────────────────────────────────────────────────────┐
│                      API FASTAPI                                │
│  get_principal() → Principal(user_id, tenant_id, roles)        │
│  Bearer token (API_ACCESS_TOKEN) ou local-dev (loopback only)  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      CONVERSATION STORE                         │
│  Indexé par (tenant_id, user_id, thread_id)                    │
│  Isolation : 404 si principal ≠ propriétaire                   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      ENDPOINTS ADMIN                            │
│  /api/runs, /api/spans, /api/stats → require_admin()           │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Limites du modèle actuel

| Limite | Impact |
|---|---|
| Identité statique (`local-dev`) | Pas de multi-utilisateur réel |
| Un seul rôle (`admin` / non-admin) | Pas de granularité analyste / viewer |
| Aucune permission par source | Tout utilisateur authentifié voit tout Olist |
| Aucune permission par document | RAG futur : tout le monde voit tout |
| Pas de sécurité lignes/colonnes | Pas de RLS PostgreSQL, pas de filtres sémantiques |

---

## 4. Architecture cible — 5 niveaux de permissions

### 4.1 Niveau 0 — Accès technique (existant)
> **Question** : Le code *peut-il* interroger cette table ?
> **Mécanisme** : `allowed_tables` par source + rôle PG `olist_reader`
> **Périmètre** : Technique, invisible pour l'utilisateur

### 4.2 Niveau 1 — Accès utilisateur par source (à construire)
> **Question** : *Qui* peut interroger quelle source ?

```yaml
# Exemple de politique cible
source_permissions:
  olist:
    roles: [analyst, data_engineer, admin]
    tenants: ["*"]  # tous les tenants
  crm:
    roles: [sales_analyst, admin]
    tenants: ["tenant-acme", "tenant-globex"]
  finance:
    roles: [finance_analyst, cfo, admin]
    tenants: ["tenant-acme"]
```

**Implémentation** : Middleware FastAPI `require_source_permission(source_id)` + table `source_acls(source_id, role, tenant_id)`.

### 4.3 Niveau 2 — Accès utilisateur par document (RAG futur)
> **Question** : *Qui* peut voir quel document ingéré ?

```yaml
# ACL par document
document_permissions:
  "doc-proc-cloture-mensuelle-v3":
    roles: [finance_analyst, controller, admin]
    tenants: ["*"]
  "doc-proc-remboursement-client":
    roles: [support_analyst, admin]
    tenants: ["tenant-acme"]
```

**Implémentation** : Index vectoriel avec métadonnées `allowed_roles`, `allowed_tenants` ; filtrage à la récupération.

### 4.4 Niveau 3 — Sécurité lignes/colonnes (RLS ou filtres sémantiques)
> **Question** : Quelle *partie* des données l'utilisateur voit-il ?

| Approche | Avantages | Inconvénients |
|---|---|---|
| **PostgreSQL RLS** | Appliqué au niveau DB, inévitable | Couplage schéma, complexité multi-tenant |
| **Filtres sémantiques** | Déclaratif dans Semantic Layer, portable | Dépend de la correction du code applicatif |

**Recommandation** : Filtres sémantiques dans le Semantic Layer (mesures avec `default_filters` par rôle/tenant) + RLS PostgreSQL en défense en profondeur pour les tables sensibles.

```json
// Dans measures.json — filtres par rôle
{
  "id": "revenue",
  "default_filters_by_role": {
    "sales_analyst": {"region": "EMEA"},
    "finance_analyst": {},
    "admin": {}
  }
}
```

### 4.5 Niveau 4 — Isolation conversations/données (existant)
> **Question** : Un utilisateur peut-il voir les conversations d'un autre ?

**Mécanisme actuel** : Index `(tenant_id, user_id, thread_id)` + vérification à chaque lecture/écriture dans `ConversationStore`. 404 si mismatch.

**Extension future** : Partage contrôlé de conversations (ex: analyste → manager) via `conversation_shares(thread_id, target_user_id, permission)`.

---

## 5. Matrice de décision OIDC / Fédération

| Décision | Options | Recommandation |
|---|---|---|
| **Provider d'identité** | Keycloak, Auth0, Azure AD, OIDC générique | OIDC générique (standard) + Keycloak pour self-hosted |
| **Mapping rôles** | Claims OIDC → rôles internes | `roles` claim → mapping config YAML |
| **Multi-tenant** | Tenant par claim `org_id` / `tenant_id` | Claim `org_id` obligatoire |
| **Session** | JWT stateless vs sessions server-side | JWT court (15min) + refresh token |
| **API Gateway** | Kong, Traefik, Cloudflare, nginx | Traefik (déjà utilisé pour dashboard) |

---

## 6. Plan d'implémentation

| Phase | Livrable | Dépendances |
|---|---|---|
| **P1** | Middleware `require_source_permission` + table `source_acls` | Schéma `source_acls`, migration alembic |
| **P2** | Intégration OIDC (Keycloak) + mapping rôles | Keycloak déployé, configuration client |
| **P3** | ACL documents pour RAG | Index vectoriel avec métadonnées ACL |
| **P4** | Filtres sémantiques par rôle dans Semantic Layer | Extension `measures.json` + `default_filters_by_role` |
| **P5** | RLS PostgreSQL sur tables sensibles | Rôle `olist_reader` + policies RLS |
| **P6** | Partage de conversations | Table `conversation_shares` + API |

---

## 7. Invariants à préserver

1. **Orthogonalité** : Frontière technique (allowed_tables) ≠ Frontière métier (Principal/ACL)
2. **Défense en profondeur** : Linter + Transaction RO + Rôle PG + ACL applicatif
3. **Aucun secret dans les artefacts** : Tokens, DSN, mots de passe uniquement en variables d'environnement
4. **Traçabilité** : Toute décision d'autorisation (allow/deny) loguée avec `principal_id`, `source_id`, `timestamp`
5. **Échec sûr** : Par défaut, tout est refusé (deny-by-default) sauf `local-dev` en loopback

---

## 8. Références

- `docs/security.md` — Modèle de sécurité actuel (4 barrières, identité ADR-015)
- `docs/architecture/system-architecture.md` §8 — Décisions ouvertes : Authentification et permissions
- `src/api/security.py` — Implémentation actuelle `get_principal`, `require_admin`
- `src/agent/core/registry.py` — `DataSource.allowed_tables`
- `src/agent/core/guard.py` — Validation contre `allowed_tables`
- `src/pipeline/sql/readonly_role.sql` — Rôle PostgreSQL `olist_reader`

---

## 9. Frontières cibles des espaces de travail, de la mémoire, des documents et des artefacts

Ces contrôles sont des exigences applicables aux capacités prévues; ils ne
signifient pas que celles-ci sont déjà opérationnelles.

| Frontière | Contrôles requis |
|---|---|
| Principal → conversation | Résoudre le principal côté serveur; associer chaque conversation/message au tenant et au propriétaire; ne pas traiter les identifiants comme des autorisations; filtrer les listes, lectures, écritures et suppressions selon la propriété. |
| Principal → espace de travail | Vérifier l’adhésion et le rôle à chaque opération; propriété privée par défaut; autorisation explicite du partage; auditer les changements d’adhésion; empêcher l’énumération des identifiants. |
| Espace de travail → exécution/artefact | L’exécution hérite du périmètre du principal et de l’espace; l’accès à l’artefact ne dépasse pas les permissions de l’espace et de la source d’entrée; les liens signés expirent et sont limités à un périmètre précis. |
| Moteur → capacité | Traiter les plans du modèle comme non fiables; revalider la capacité, les arguments typés, la source, les limites, le budget, l’idempotence et l’approbation à chaque appel. |
| API → processus de travail Python | Identité temporaire dédiée; aucun secret de l’API; montages d’entrée/sortie délimités; réseau refusé par défaut; plafonds de processeur/mémoire/processus/disque/durée/concurrence/sortie; arrêt et nettoyage du processus. |
| Récupération → documents | Authentifier et filtrer selon les ACL avant le classement et l’assemblage du contexte; conserver les métadonnées de version et de section; traiter le texte récupéré comme une donnée non fiable, jamais comme une politique ou une instruction d’outil. |
| Mémoire utilisateur | Distinguer ce périmètre facultatif de l’état du projet; permettre consultation/modification/suppression; limiter la finalité, tracer la provenance et la conservation; ne pas déduire silencieusement des préférences sensibles. |
| Source → instantané/artefact | Éviter les copies sauf nécessité; consigner dans les instantanés la source, le périmètre, la version/empreinte, le propriétaire, la conservation et la propagation de la suppression. |

## 10. Classes de risque et approbation

Les opérations réversibles à faible risque comprennent les analyses bornées en
lecture seule, les statistiques locales, les transformations effectuées dans
une tâche temporaire et les ébauches de visualisation. Elles peuvent s’exécuter
automatiquement uniquement si le principal est autorisé et si l’octroi
d’exécution respecte les limites configurées. L’accès à des données sensibles,
les exports volumineux, l’accès au réseau externe, le partage ou la publication,
les modifications destructives, le déploiement d’un modèle et la suppression
durable exigent une approbation explicite ou restent indisponibles.
L’approbation porte sur une opération, un périmètre, des entrées, une
destination et une durée de validité précis.

## 11. Menaces à valider avant d’activer les capacités cibles

- Les injections d’invite dans les messages, documents, cellules de jeux de
  données, commentaires de code et sorties d’outils ne doivent ni modifier les
  politiques ni élargir les permissions.
- L’exfiltration de données par les sorties, journaux, graphiques, modèles ou
  appels réseau est limitée par la minimisation, le périmètre des sorties, la
  politique réseau, la rédaction des données et des étapes de revue.
- L’épuisement des ressources est borné pour les appels LLM, le SQL, les
  tâches, les artefacts, la concurrence et les quotas de conservation.
- Les tests inter-utilisateurs et inter-espaces couvrent la recherche, les
  résumés, les caches, les URL d’artefacts, les index dérivés et les
  sauvegardes, et pas seulement les lectures dans la base principale.
- Les erreurs et traces évitent les secrets, les lignes sensibles et les
  invites complètes, sauf si une politique de débogage explicite et contrôlée
  par des permissions l’autorise.

L’identité OIDC/fédérée, l’autorisation des espaces de travail en production,
les ACL documentaires, le stockage d’artefacts et le bac à sable Python
demeurent des dépendances d’implémentation.
