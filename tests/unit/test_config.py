"""Testes unitários do módulo de configuração."""

import pytest

from src.common.config import Settings


@pytest.mark.unit
def test_settings_defaults_and_properties() -> None:
    """Valida propriedades derivadas de Settings sem depender de rede."""
    settings = Settings(
        _env_file=None,
        s3_endpoint_url="http://seaweedfs:8333",
        s3_access_key_id="key_test",
        s3_secret_access_key="secret_test",
        postgres_host="postgres",
        postgres_port=5432,
        postgres_db="camara_lakehouse",
        postgres_user="camara_user",
        postgres_password="pwd",
        camara_proposicoes_tipos="pl, pec , plp",
    )

    assert settings.s3_buckets == ("bronze", "silver", "gold")
    assert settings.duckdb_s3_endpoint == "seaweedfs:8333"
    assert settings.s3_use_ssl is False
    assert settings.postgres_dsn == "postgresql://camara_user:pwd@postgres:5432/camara_lakehouse"
    assert settings.dagster_postgres_dsn == "postgresql://camara_user:pwd@postgres:5432/dagster_meta"
    assert settings.camara_proposicoes_tipos_list == ["PL", "PEC", "PLP"]

    delta_opts = settings.deltalake_storage_options
    assert delta_opts["AWS_ENDPOINT_URL"] == "http://seaweedfs:8333"
    assert delta_opts["AWS_ALLOW_HTTP"] == "true"
    assert delta_opts["AWS_S3_ALLOW_UNSAFE_RENAME"] == "true"
