# Roadmap — Câmara Open Data Lakehouse

> Acompanhamento incremental das etapas do projeto conforme o ciclo obrigatório definido em [`GEMINI.md`](./GEMINI.md): **Planejamento → Aprovação → Execução → Validação → Checkpoint**.

## Legenda de Status
- `[x]` Concluída e validada
- `[-]` Em andamento
- `[ ]` Pendente

---

## Visão Geral das Etapas

| Etapa | Branch | Escopo Principal | Status |
| :--- | :--- | :--- | :---: |
| **Etapa 0** | `chore/etapa-0-setup-docs` | Kickoff, governança Git/ignore, ADRs, Roadmap e Dicionário v1 | `[x]` |
| **Etapa 1** | `feat/etapa-1-infra` | Docker Compose (SeaweedFS, Postgres, Python/dbt), Makefile e healthchecks | `[x]` |
| **Etapa 2** | `feat/etapa-2-ingestao-bronze` | Ingestão resiliente (REST v2 + Bulk JSON), 57ª Legislatura, Bronze imutável + testes | `[x]` |
| **Etapa 3** | `feat/etapa-3-silver` | Padronização, dedup determinística, estornos, LGPD, Delta Lake (`delta-rs`) + sync staging | `[x]` |
| **Etapa 4** | `feat/etapa-4-gold-star-schema` | dbt Core: Star Schema, SCD Type 2, Marts analíticos e suíte de Data Quality | `[x]` |
| **Etapa 5** | `feat/etapa-5-orquestracao` | Dagster: Assets particionados, `dagster-dbt`, backfills e Asset Checks | `[ ]` |
| **Etapa 6A** | `feat/etapa-6a-dashboard-streamlit` | Dashboard Streamlit Executivo multipágina (Plotly, Dark UI, consumo exclusivo Gold) | `[ ]` |
| **Etapa 6B** | `feat/etapa-6b-powerbi-html` | Camada Power BI: medidas DAX + visuais HTML/CSS/SVG, guia de modelo e template `.pbit` | `[ ]` |
| **Etapa 7** | `feat/etapa-7-enriquecimento-brasilapi` | Enriquecimento seletivo Top N CNPJs (BrasilAPI, Curva ABC, cache TTL) + atualização BI | `[ ]` |
| **Etapa 8** | `docs/etapa-8-portfolio-polish` | `README.md` executivo, CI (GitHub Actions), revisão final `DATA_DICTIONARY.md` e prints | `[ ]` |

---

## Detalhamento e Critérios de Aceitação

### Etapa 0 — Kickoff, Governança e Documentação Base (`chore/etapa-0-setup-docs`)
- [x] Ajustar `.gitignore` e `.antigravityignore` (ancoragem `/raw/`, `/bronze/`, `/silver/`, `/gold/`, exceções para seeds/fixtures, `.pbix` ignorado).
- [x] Atualizar `GEMINI.md` com a stack oficial fechada.
- [x] Criar `.env.example`, `ARCHITECTURE.md`, `ROADMAP.md` e `DATA_DICTIONARY.md` (v1).
- [x] Validar regras de ignore via `git check-ignore -v`.

### Etapa 1 — Infraestrutura Containerizada (`feat/etapa-1-infra`)
- [x] Criar `pyproject.toml` (dependências core, grupos opcionais `dev`, `dbt`, `orchestration`, `dashboard`, ruff e pytest).
- [x] Configurar `docker-compose.yml` com **SeaweedFS** (`weed server -s3`), **PostgreSQL 16** (init schemas `silver_staging`, `gold` e db `dagster_meta`) e container de aplicação Python (`Dockerfile` com `uv`).
- [x] Criar script de bootstrap de buckets S3 (`bronze`, `silver`, `gold`), módulos base `src/common/` e `Makefile` (`make up`, `make down`, `make bootstrap`, `make health`, `make lint`, `make test`, `make test-infra`).
- [x] **Validação:** Todos os containers `healthy` (~118 MiB RAM total: SeaweedFS 65 MiB, Postgres 43 MiB, App 10 MiB), `bootstrap_infra.py` OK, `ruff check` limpo e `pytest` 4/4 verde (incluindo Delta Lake `delta-rs` + DuckDB S3 no SeaweedFS e PostgreSQL).

### Etapa 2 — Ingestão Resiliente & Camada Bronze (`feat/etapa-2-ingestao-bronze`)
- [x] Implementar cliente HTTP resiliente (`httpx` + rate limit token-bucket + retry com *exponential backoff + jitter* + `Retry-After` + timeouts + logs estruturados JSON).
- [x] Implementar extratores para a 57ª Legislatura (2023–atual):
  - REST v2: `legislaturas`, `partidos`, `deputados` (+ detalhes), `votacoes` + `votos`, carga incremental mensal de `despesas`.
  - Bulk JSON/ZIP oficial: backfill anual de `despesas` (`Ano-{ano}.json.zip`), `proposicoes`, `proposicoes_autores`, `proposicoes_temas`, `votacoes` e `votacoes_votos`.
- [x] Gravar dados imutáveis em `s3://bronze/<entidade>/...` (`.json.gz`) com envelope de auditoria (`extracted_at`, `source_url`, `source_mode`, `partition_key`, `record_count`, `payload_sha256`).
- [x] **Validação:** `ruff check` limpo, `pytest` 13/13 verde (9 unitários com mocks HTTP + 4 integração SeaweedFS/Postgres) e smoke real validado contra a API REST v2 (`legislaturas`, `partidos`, `deputados` 9 páginas / 881 regs, `deputados_detalhes`, `despesas` REST) e Bulk oficial 2025 (**655.688 registros** em ~20s / ~26 MB comprimidos no SeaweedFS).

### Etapa 3 — Camada Silver & Padronização (`feat/etapa-3-silver`)
- [x] Implementar transformações `Polars` com schema enforcement rigoroso e normalização unificada (REST + Bulk) para as 9 tabelas Silver.
- [x] Implementar chave determinística `sk_despesa_hash` (tratando `codDocumento = 0`), flag de estornos (`is_estorno`), deduplicação idempotente e mascaramento/hash LGPD de CPFs.
- [x] Escrever tabelas **Delta Lake** (`delta-rs`) em `s3://silver/<entidade>` com suporte a reprocessamento idempotente.
- [x] Implementar sincronização atômica e idempotente `Silver Delta -> PostgreSQL (silver_staging)` via `psycopg3 COPY`.
- [x] **Validação:** `ruff check` limpo, `pytest` 26/26 verde (21 unitários + 5 integração), 9 tabelas Silver processadas em ~22s (649 deputados, 163.314 despesas / R$ 213.481.428,56, 98 estornos, 9.872 glosas, 1.837 CPFs mascarados LGPD, 937 lideranças, 107.635 proposições / 8.123 principais, 175.067 votos), idempotência comprovada (`delta_version` 0→1 sem duplicidade) e inspeção visual validada no SeaweedFS UI (`:8888`) e PostgreSQL (`:5433`).

### Etapa 4 — Camada Gold (Star Schema) & Data Quality (`feat/etapa-4-gold-star-schema`)
- [x] Estruturar projeto `dbt/` (`dbt-postgres`) com `seeds` auxiliares (`uf_regiao.csv`, `ceap_macro_categorias.csv`) e macros (`generate_schema_name`, `surrogate_key`).
- [x] Implementar `dbt snapshot` (`snap_deputado`) para **SCD Type 2** de `dim_deputado`.
- [x] Construir dimensões conformadas (`dim_tempo`, `dim_legislatura`, `dim_partido`, `dim_deputado`, `dim_fornecedor`, `dim_categoria_despesa`, `dim_proposicao`, `dim_votacao`).
- [x] Construir tabelas Fato (`fct_despesas_ceap`, `fct_proposicoes_autoria`, `fct_votos_parlamentares`) com índices nas FKs.
- [x] Construir Data Marts analíticos (`mart_ceap_outliers`, `mart_fornecedores_concentracao`, `mart_perfil_parlamentar`).
- [x] Implementar testes dbt (`unique`, `not_null`, `relationships`, `accepted_values` + 4 testes singulares incluindo reconciliação financeira Silver vs. Gold e LGPD) e exportação Gold Delta para `s3://gold/` (`scripts/export_gold_to_s3.py`).
- [x] **Validação:** `dbt build` **122/122 PASS (0 WARN, 0 ERROR)** em **6,54s** (`2 seeds`, `9 views`, `1 snapshot SCD2`, `14 tabelas Gold`, `96 data tests` incluindo reconciliação financeira centavo a centavo e LGPD), **14 tabelas Gold** exportadas em Delta Lake para `s3://gold/` (`export_gold_to_s3.py`) e inspeção visual concluída no **dbt Docs / Lineage Graph (`:8080`)**, PostgreSQL (`gold.*`) e SeaweedFS (`buckets/gold/`).

### Etapa 5 — Orquestração, Partições & Observabilidade (`feat/etapa-5-orquestracao`)
- [ ] Estruturar projeto Dagster (`src/orchestration/`) com *Software-Defined Assets* para Bronze, Silver e integração `dagster-dbt` para Gold.
- [ ] Configurar partições mensais/anuais para backfill controlado da 57ª Legislatura e schedule mensal incremental.
- [ ] Implementar *Asset Checks* de qualidade e metadados de materialização (contagens, totais BRL, duração).
- [ ] **Validação:** Subir UI do Dagster (`localhost:3000`), materializar uma partição end-to-end (Bronze → Silver → Gold) e validar backfill sem duplicação.

### Etapa 6A — Dashboard Analítico Executivo (Streamlit) (`feat/etapa-6a-dashboard-streamlit`)
- [ ] Construir aplicação multipágina em `dashboard/` conectada exclusivamente ao schema `gold` do PostgreSQL (com cache de queries).
- [ ] Implementar as 4 visões analíticas:
  1. **Visão Executiva & Financeira (CEAP):** KPIs, evolução temporal, ranking/média por partido/UF/categoria e detector de outliers estatísticos.
  2. **Fornecedores & Transparência:** Curva ABC, concentração (HHI / Top 5 share), recorrência mensal e abrangência de gabinetes.
  3. **Atividade Legislativa:** Volume por tipo/tema, participação em votações nominais e dispersão custo × produção legislativa (com notas metodológicas claras).
  4. **Drill-Down (Parlamentar / Partido):** Perfil individual comparado à mediana da Câmara, do Partido e da UF.
- [ ] Aplicar design system dark/minimalista, formatação BRL/percentuais e notas metodológicas explícitas.
- [ ] **Validação:** Container Streamlit no ar (`localhost:8501`), testes de queries da camada Gold e verificação de filtros cruzados sem erros.

### Etapa 6B — Camada Power BI com Visuais HTML/DAX (`feat/etapa-6b-powerbi-html`)
- [ ] Validar views/índices do schema `gold` para consumo otimizado via conector PostgreSQL do Power BI Desktop (`localhost:5432`).
- [ ] Criar `bi/powerbi/` com biblioteca de medidas DAX (`measures_core.dax` e `measures_html_visuals.dax`) para cards KPI executivos, barras de benchmark vs. mediana, badges de outlier e rodapés metodológicos usando o visual *HTML Content*.
- [ ] Documentar relacionamentos do Star Schema, instruções de importação no Power BI Desktop e adicionar template `.pbit` / screenshots de evidência.
- [ ] **Validação:** Conferência de consistência numérica das métricas DAX frente às queries da camada Gold.

### Etapa 7 (Evolutiva) — Enriquecimento de Fornecedores via BrasilAPI (`feat/etapa-7-enriquecimento-brasilapi`)
- [ ] Implementar ingestor seletivo dos Top N CNPJs (Curva ABC da CEAP) com rate limit estrito (1 req/s), cache persistente em Bronze/Silver (TTL 90 dias) e degradação graciosa.
- [ ] Enriquecer `dim_fornecedor` (CNAE, porte, UF/município, data de abertura, situação cadastral) e adicionar novos checks de qualidade.
- [ ] Expandir aba de Fornecedores no Streamlit e medidas HTML/DAX no Power BI (ex.: empresas recém-abertas, distribuição por CNAE e UF).
- [ ] **Validação:** Testes unitários com mocks, execução controlada de amostra real e verificação de cache (zero rechamada para CNPJs já cacheados).

### Etapa 8 — Polimento de Portfólio & CI (`docs/etapa-8-portfolio-polish`)
- [ ] Escrever `README.md` de nível executivo (contexto de negócio, diagrama de arquitetura, guia "up & running" em poucos comandos, screenshots dos dois dashboards).
- [ ] Revisar `DATA_DICTIONARY.md` e `ARCHITECTURE.md` refletindo 100% do estado final implementado.
- [ ] Configurar GitHub Actions (`.github/workflows/ci.yml`) rodando `ruff`, `pytest` e validação de parsing `dbt parse`.
- [ ] **Validação:** Workflow CI verde e teste limpo de reprodutibilidade a partir de `.env.example`.

---

## Comandos Úteis (Atualizado a cada Etapa)

- **Etapa 0 — Validar regras de `.gitignore`:**
  ```bash
  git check-ignore -v src/bronze/test.py dbt/models/gold/dim_deputado.sql dbt/seeds/uf_regiao.csv bronze/raw.parquet bi/powerbi/demo.pbix
  ```

- **Etapa 1 — Subir, provisionar e validar a infraestrutura (Linux/macOS/WSL):**
  ```bash
  make up && make bootstrap && make health && make lint && make test && make test-infra
  ```
- **Etapa 1 — Equivalente Windows PowerShell (caso `POSTGRES_EXTERNAL_PORT=5433` no `.env`):**
  ```powershell
  if (-not (Test-Path .env)) { Copy-Item .env.example .env }
  docker compose up -d --build
  docker compose exec -T app python scripts/bootstrap_infra.py
  docker compose exec -T app ruff check src scripts tests
  docker compose exec -T app pytest -m "not integration"
  docker compose exec -T app pytest -m integration -v
  ```
- **Etapa 2 — Ingestão Bronze (Smoke rápido e Backfill completo 57ª Legislatura):**
  ```powershell
  # Smoke rápido (referência + despesas REST + Bulk 2025)
  docker compose exec -T app python scripts/ingest_bronze.py --entities reference --limit-deputados 10
  docker compose exec -T app python scripts/ingest_bronze.py --entities despesas --mode rest --year 2025 --month 1 --limit-deputados 5
  docker compose exec -T app python scripts/ingest_bronze.py --entities despesas proposicoes votacoes --mode bulk --years 2025

  # Backfill completo 57ª Legislatura (2023–2026)
  docker compose exec -T app python scripts/ingest_bronze.py --entities all --mode bulk --years 2023 2024 2025 2026
  ```
- **Etapa 3 — Processamento Silver (Delta Lake no SeaweedFS + `silver_staging` no PostgreSQL):**
  ```powershell
  docker compose exec -T app python scripts/run_silver.py --entities all --years 2025
  # Inspeção visual: SeaweedFS Filer UI em http://localhost:8888/buckets/ e PostgreSQL em localhost:5433 (schema silver_staging)
  ```
- **Etapa 4 — Camada Gold (dbt Core Star Schema, Data Quality, Export Delta S3 e dbt Docs UI):**
  ```powershell
  docker compose exec -T app dbt build --project-dir /app/dbt --profiles-dir /app/dbt
  docker compose exec -T app python scripts/export_gold_to_s3.py
  # Catálogo visual + Lineage Graph em http://localhost:8080:
  docker compose exec -T app dbt docs generate --project-dir /app/dbt --profiles-dir /app/dbt
  docker compose exec app dbt docs serve --project-dir /app/dbt --profiles-dir /app/dbt --host 0.0.0.0 --port 8080
  ```
*(Comandos de Dagster e dashboards serão adicionados aqui à medida que cada etapa for concluída).*
