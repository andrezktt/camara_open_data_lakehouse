.PHONY: help env up down down-v restart logs bootstrap health lint format test test-infra ingest-smoke ingest-backfill silver-run dbt-build dbt-docs gold-export

COMPOSE := docker compose

help: ## Mostra os comandos disponíveis
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

env: ## Cria o arquivo .env a partir de .env.example se ainda não existir
	@if [ ! -f .env ]; then cp .env.example .env && echo ".env criado a partir de .env.example"; else echo ".env já existe"; fi

up: env ## Sobe a infraestrutura containerizada (SeaweedFS, PostgreSQL, App)
	$(COMPOSE) up -d --build

down: ## Para e remove os containers (mantendo volumes de dados)
	$(COMPOSE) down

down-v: ## Para containers e remove volumes locais (reset completo)
	$(COMPOSE) down -v

restart: ## Reinicia os containers
	$(COMPOSE) restart

logs: ## Exibe logs dos serviços
	$(COMPOSE) logs -f --tail=100

bootstrap: ## Cria buckets S3 (bronze, silver, gold) e valida schemas do PostgreSQL
	$(COMPOSE) exec -T app python scripts/bootstrap_infra.py

health: ## Exibe status dos containers e consumo atual de memória/CPU
	$(COMPOSE) ps
	@echo ""
	docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}" camara_seaweedfs camara_postgres camara_app

lint: ## Executa linter Ruff em src/, scripts/ e tests/
	$(COMPOSE) exec -T app ruff check src scripts tests

format: ## Formata código Python com Ruff
	$(COMPOSE) exec -T app ruff format src scripts tests

test: ## Executa testes unitários (sem dependência de rede externa)
	$(COMPOSE) exec -T app pytest -m "not integration"

test-infra: ## Executa testes de integração da infraestrutura (SeaweedFS S3, Delta Lake, DuckDB e PostgreSQL)
	$(COMPOSE) exec -T app pytest -m integration -v

ingest-smoke: ## Executa ingestão Bronze de amostra rápida (referência limitada + despesas REST + despesas Bulk 2025)
	$(COMPOSE) exec -T app python scripts/ingest_bronze.py --entities reference --limit-deputados 10
	$(COMPOSE) exec -T app python scripts/ingest_bronze.py --entities despesas --mode rest --year 2025 --month 1 --limit-deputados 5
	$(COMPOSE) exec -T app python scripts/ingest_bronze.py --entities despesas --mode bulk --years 2025

ingest-backfill: ## Executa backfill completo da 57ª Legislatura (2023-2026) na camada Bronze
	$(COMPOSE) exec -T app python scripts/ingest_bronze.py --entities all --mode bulk --years 2023 2024 2025 2026

silver-run: ## Processa todas as tabelas Bronze -> Silver (Delta Lake + PostgreSQL silver_staging)
	$(COMPOSE) exec -T app python scripts/run_silver.py --entities all

dbt-build: ## Executa seeds, snapshots (SCD2), modelos Gold Star Schema e todos os testes de Data Quality
	$(COMPOSE) exec -T app dbt build --project-dir /app/dbt --profiles-dir /app/dbt

dbt-docs: ## Gera e serve o catálogo visual dbt Docs + Lineage Graph em http://localhost:8080
	$(COMPOSE) exec -T app dbt docs generate --project-dir /app/dbt --profiles-dir /app/dbt
	$(COMPOSE) exec app dbt docs serve --project-dir /app/dbt --profiles-dir /app/dbt --host 0.0.0.0 --port 8080

gold-export: ## Exporta as 14 tabelas Gold do PostgreSQL para Delta Lake em s3://gold/ (SeaweedFS)
	$(COMPOSE) exec -T app python scripts/export_gold_to_s3.py
