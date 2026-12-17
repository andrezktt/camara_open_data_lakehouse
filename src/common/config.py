"""Configurações centralizadas e tipadas do projeto via pydantic-settings."""

from functools import lru_cache
from urllib.parse import urlparse

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações carregadas a partir de variáveis de ambiente e arquivo .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Ambiente geral
    environment: str = Field(default="local")
    log_level: str = Field(default="INFO")
    tz: str = Field(default="America/Sao_Paulo")

    # SeaweedFS (S3-compatible)
    s3_endpoint_url: str = Field(default="http://seaweedfs:8333")
    s3_external_endpoint_url: str = Field(default="http://localhost:8333")
    s3_access_key_id: str = Field(default="camara_lakehouse_key")
    s3_secret_access_key: str = Field(default="camara_lakehouse_secret")
    s3_region: str = Field(default="us-east-1")
    s3_bucket_bronze: str = Field(default="bronze")
    s3_bucket_silver: str = Field(default="silver")
    s3_bucket_gold: str = Field(default="gold")
    aws_allow_http: bool = Field(default=True)
    aws_s3_allow_unsafe_rename: bool = Field(default=True)

    # PostgreSQL 16
    postgres_host: str = Field(default="postgres")
    postgres_external_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="camara_lakehouse")
    postgres_user: str = Field(default="camara_user")
    postgres_password: str = Field(default="camara_password_change_me")
    postgres_schema_staging: str = Field(default="silver_staging")
    postgres_schema_gold: str = Field(default="gold")
    postgres_dagster_db: str = Field(default="dagster_meta")

    # API Câmara dos Deputados (v2 + Bulk)
    camara_api_base_url: str = Field(default="https://dadosabertos.camara.leg.br/api/v2")
    camara_bulk_base_url: str = Field(default="https://dadosabertos.camara.leg.br/arquivos")
    camara_cotas_bulk_base_url: str = Field(default="https://www.camara.leg.br/cotas")
    camara_legislatura_id: int = Field(default=57)
    camara_start_year: int = Field(default=2023)
    camara_http_timeout_seconds: float = Field(default=30.0)
    camara_http_max_retries: int = Field(default=5)
    camara_http_rate_limit_rps: float = Field(default=4.0)
    camara_http_max_concurrency: int = Field(default=3)
    camara_proposicoes_tipos: str = Field(default="PL,PEC,PLP,MPV,PDL,PRC")

    # BrasilAPI (Etapa 7)
    brasilapi_base_url: str = Field(default="https://brasilapi.com.br/api/cnpj/v1")
    brasilapi_rate_limit_rps: float = Field(default=1.0)
    brasilapi_top_n_fornecedores: int = Field(default=500)
    brasilapi_cache_ttl_days: int = Field(default=90)

    @property
    def s3_buckets(self) -> tuple[str, str, str]:
        """Retorna os buckets das camadas Bronze, Silver e Gold."""
        return (self.s3_bucket_bronze, self.s3_bucket_silver, self.s3_bucket_gold)

    @property
    def duckdb_s3_endpoint(self) -> str:
        """Retorna host:porta do endpoint S3 sem esquema para configuração do DuckDB."""
        parsed = urlparse(self.s3_endpoint_url)
        return parsed.netloc or self.s3_endpoint_url

    @property
    def s3_use_ssl(self) -> bool:
        """Indica se o endpoint S3 utiliza HTTPS."""
        return urlparse(self.s3_endpoint_url).scheme == "https"

    @property
    def deltalake_storage_options(self) -> dict[str, str]:
        """Retorna storage_options padronizadas para delta-rs (deltalake) sobre SeaweedFS S3."""
        return {
            "AWS_ENDPOINT_URL": self.s3_endpoint_url,
            "AWS_ACCESS_KEY_ID": self.s3_access_key_id,
            "AWS_SECRET_ACCESS_KEY": self.s3_secret_access_key,
            "AWS_REGION": self.s3_region,
            "AWS_ALLOW_HTTP": str(self.aws_allow_http).lower(),
            "AWS_S3_ALLOW_UNSAFE_RENAME": str(self.aws_s3_allow_unsafe_rename).lower(),
        }

    @property
    def postgres_dsn(self) -> str:
        """Retorna a string de conexão PostgreSQL para o banco principal do Lakehouse."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def dagster_postgres_dsn(self) -> str:
        """Retorna a string de conexão PostgreSQL para o banco de metadados do Dagster."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_dagster_db}"
        )

    @property
    def camara_proposicoes_tipos_list(self) -> list[str]:
        """Retorna os tipos de proposição legislativa como lista normalizada."""
        return [item.strip().upper() for item in self.camara_proposicoes_tipos.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna instância singleton cacheada de Settings."""
    return Settings()
