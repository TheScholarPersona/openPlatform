-- Least privilege for the application role (created by db/init/01-roles.sh in Compose).
-- Audit and fact logs are append-only for the application: no UPDATE or DELETE grants.
-- Skipped when the role does not exist (e.g. throwaway test databases).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eventflow_app') THEN
        REVOKE UPDATE, DELETE, TRUNCATE ON audit, facts FROM eventflow_app;
        REVOKE ALL ON schema_migrations FROM eventflow_app;
        GRANT SELECT ON schema_migrations TO eventflow_app;
    END IF;
END
$$;
