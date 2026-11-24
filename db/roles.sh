#!/bin/bash
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    -- 1. Rollen anlegen (falls Passwörter in .env gesetzt sind)
    DO \$\$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_BACKEND_USER:-backend_writer}') THEN
            CREATE ROLE ${DB_BACKEND_USER:-backend_writer} LOGIN PASSWORD '${DB_BACKEND_PASSWORD:-CHANGE_ME_BACKEND_PASS}';
        END IF;
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_FRONTEND_USER:-frontend_app}') THEN
            CREATE ROLE ${DB_FRONTEND_USER:-frontend_app} LOGIN PASSWORD '${DB_FRONTEND_PASSWORD:-CHANGE_ME_FRONTEND_PASS}';
        END IF;
    END
    \$\$;

    -- 2. Rechte für Backend (Schreiben in Ringpuffer & Lesen der Modul-Konfiguration)
    GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO ${DB_BACKEND_USER:-backend_writer};
    GRANT USAGE ON SCHEMA public TO ${DB_BACKEND_USER:-backend_writer};
    GRANT SELECT, INSERT, UPDATE ON TABLE modules, module_data TO ${DB_BACKEND_USER:-backend_writer};
    GRANT SELECT ON TABLE static_entries TO ${DB_BACKEND_USER:-backend_writer};
    GRANT EXECUTE ON FUNCTION upsert_module_data(VARCHAR, VARCHAR, JSONB) TO ${DB_BACKEND_USER:-backend_writer};

    -- 3. Rechte für Frontend & Push-Engine (Monitor-View lesen, Admin-Tables pflegen, LISTEN)
    GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO ${DB_FRONTEND_USER:-frontend_app};
    GRANT USAGE ON SCHEMA public TO ${DB_FRONTEND_USER:-frontend_app};
    GRANT SELECT ON TABLE v_active_monitor_tiles, module_data TO ${DB_FRONTEND_USER:-frontend_app};
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE modules, static_entries TO ${DB_FRONTEND_USER:-frontend_app};
    GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ${DB_FRONTEND_USER:-frontend_app};
EOSQL