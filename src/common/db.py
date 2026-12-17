"""Helpers de conexão e verificação de saúde do PostgreSQL (Serving Layer)."""

from dataclasses import dataclass

import psycopg

from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class PostgresHealthStatus:
    """Resultado estruturado da verificação de saúde do PostgreSQL."""

    connected: bool
    database: str
    schemas_found: tuple[str, ...]
    dagster_db_exists: bool


def get_pg_connection(settings: Settings | None = None, dbname: str | None = None) -> psycopg.Connection:
    """Abre conexão psycopg3 com o PostgreSQL."""
    cfg = settings or get_settings()
    return psycopg.connect(
        host=cfg.postgres_host,
        port=cfg.postgres_port,
        dbname=dbname or cfg.postgres_db,
        user=cfg.postgres_user,
        password=cfg.postgres_password,
        connect_timeout=5,
    )


def check_postgres_health(settings: Settings | None = None) -> PostgresHealthStatus:
    """Valida conectividade, schemas obrigatórios (silver_staging, gold) e banco dagster_meta."""
    cfg = settings or get_settings()
    required_schemas = (cfg.postgres_schema_staging, cfg.postgres_schema_gold)

    with get_pg_connection(cfg) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name = ANY(%s)
            ORDER BY schema_name
            """,
            (list(required_schemas),),
        )
        schemas_found = tuple(row[0] for row in cur.fetchall())

        cur.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname = %s)",
            (cfg.postgres_dagster_db,),
        )
        dagster_db_exists = bool(cur.fetchone()[0])

    status = PostgresHealthStatus(
        connected=True,
        database=cfg.postgres_db,
        schemas_found=schemas_found,
        dagster_db_exists=dagster_db_exists,
    )
    logger.info(
        "postgres_health_checked",
        database=status.database,
        schemas_found=list(status.schemas_found),
        dagster_db_exists=status.dagster_db_exists,
    )
    return status
