-- Provisionamento inicial idempotente do PostgreSQL (Serving Layer + Dagster Metadata)

CREATE SCHEMA IF NOT EXISTS silver_staging;
CREATE SCHEMA IF NOT EXISTS gold;

COMMENT ON SCHEMA silver_staging IS 'Camada de staging sincronizada a partir das tabelas Delta Silver no SeaweedFS';
COMMENT ON SCHEMA gold IS 'Camada semântica Star Schema (Dimensões, Fatos e Data Marts) para consumo de BI';

SELECT 'CREATE DATABASE dagster_meta'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'dagster_meta'
)\gexec
