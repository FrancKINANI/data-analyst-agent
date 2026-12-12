-- Rôle applicatif en lecture seule, distinct du rôle d'ingestion.
--
-- À exécuter une fois par environnement, en superutilisateur :
--
--   psql -v reader_password='…' -d olist -f src/pipeline/sql/readonly_role.sql
--
-- Le mot de passe n'est jamais écrit dans ce fichier : il est fourni par psql
-- (`:'reader_password'`) et transmis au serveur déjà échappé. Rejouable : le rôle
-- est créé s'il manque, son mot de passe et ses privilèges sont réalignés.
--
-- Ce que le rôle ne peut pas faire :
--   - aucune écriture (default_transaction_read_only + aucun GRANT hors SELECT) ;
--   - aucun DDL (pas de CREATE sur le schéma) ;
--   - aucun accès aux autres schémas (search_path borné).

\set ON_ERROR_STOP on

\if :{?reader_password}
\else
\echo 'ERREUR : fournir -v reader_password=…'
\quit 1
\endif

-- Création idempotente. Le mot de passe est appliqué séparément, pour qu'un
-- rôle existant soit réaligné sans être recréé.
SELECT 'CREATE ROLE olist_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'olist_reader')
\gexec

ALTER ROLE olist_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE olist_reader PASSWORD :'reader_password';

-- Connexion à la base courante uniquement.
GRANT CONNECT ON DATABASE :"DBNAME" TO olist_reader;
REVOKE CREATE ON SCHEMA public FROM olist_reader;
REVOKE TEMPORARY ON DATABASE :"DBNAME" FROM olist_reader;

-- Lecture seule, limitée au schéma métier.
GRANT USAGE ON SCHEMA olist TO olist_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA olist TO olist_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA olist
    GRANT SELECT ON TABLES TO olist_reader;

-- Défense en profondeur : même une requête d'écriture acceptée par erreur
-- échouera côté serveur, et le schéma public n'est pas dans le chemin.
ALTER ROLE olist_reader SET default_transaction_read_only = on;
ALTER ROLE olist_reader SET search_path = olist, pg_catalog;
ALTER ROLE olist_reader SET statement_timeout = '15s';
ALTER ROLE olist_reader SET idle_in_transaction_session_timeout = '30s';

\echo 'Rôle olist_reader prêt : SELECT uniquement sur olist.*.'
