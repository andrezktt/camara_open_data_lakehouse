"""Script idempotente de bootstrap e verificação da infraestrutura base (Etapa 1)."""

import sys

from src.common.config import get_settings
from src.common.db import check_postgres_health
from src.common.logging import configure_logging, get_logger
from src.common.storage import ensure_buckets


def main() -> int:
    """Provisiona buckets S3 no SeaweedFS e valida schemas/bancos no PostgreSQL."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("bootstrap_infra")

    logger.info("bootstrap_started", environment=settings.environment)

    created_buckets = ensure_buckets(settings)
    pg_status = check_postgres_health(settings)

    expected_schemas = {settings.postgres_schema_staging, settings.postgres_schema_gold}
    missing_schemas = expected_schemas - set(pg_status.schemas_found)
    if missing_schemas or not pg_status.dagster_db_exists:
        logger.error(
            "bootstrap_validation_failed",
            missing_schemas=sorted(missing_schemas),
            dagster_db_exists=pg_status.dagster_db_exists,
        )
        return 1

    logger.info(
        "bootstrap_completed",
        buckets=list(settings.s3_buckets),
        buckets_created=created_buckets,
        postgres_schemas=list(pg_status.schemas_found),
        dagster_db_exists=pg_status.dagster_db_exists,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
