# Arquitetura — Câmara Open Data Lakehouse

> Documento vivo de decisões arquiteturais (ADRs), fluxo de dados e modelagem dimensional do projeto **Câmara Open Data Lakehouse** (57ª Legislatura: 2023–atual).

---

## 1. Visão Geral

O projeto implementa uma plataforma analítica moderna *end-to-end*, containerizada e reproduzível localmente, baseada na **Arquitetura Medalhão (Bronze → Silver → Gold)** e em **Modelagem Dimensional (Star Schema)** sobre os Dados Abertos da Câmara dos Deputados (API v2 e arquivos oficiais).

O foco arquitetural é equilibrar **maturidade de produção** (idempotência, backfills particionados, SCD Type 2, Data Quality automatizado, governança LGPD e Serving Layer desacoplada) com **eficiência operacional local** (baixo consumo de RAM em Docker Compose).

---

## 2. Diagrama de Fluxo de Dados

```mermaid
flowchart LR
    subgraph Sources["Fontes Públicas"]
        API["API Câmara v2 (REST)<br/>Entidades, Votações, Incremental CEAP"]
        BULK["Arquivos Oficiais Câmara (JSON)<br/>Backfill Anual CEAP & Proposições"]
        BRAPI["BrasilAPI CNPJ (Etapa 7)<br/>Top N Fornecedores (Curva ABC)"]
    end

    subgraph Lakehouse["Lakehouse — SeaweedFS (S3 / Apache 2.0)"]
        BRONZE["Camada Bronze (s3://bronze)<br/>Raw JSON/Parquet Imutável<br/>+ Metadados de Auditoria"]
        SILVER["Camada Silver (s3://silver)<br/>Delta Lake (delta-rs)<br/>Schema, Dedup, Estornos, LGPD"]
        GOLD_S3["Camada Gold Archive (s3://gold)<br/>Parquet/Delta Export"]
    end

    subgraph Processing["Processamento & Transformação"]
        ING["Python Ingestor<br/>httpx + Pydantic + Backoff"]
        TR["Python / Polars + DuckDB<br/>Bronze -> Silver (Delta) -> Staging"]
        DBT["dbt Core (dbt-postgres)<br/>Star Schema, SCD2 Snapshots,<br/>Marts & dbt Tests"]
    end

    subgraph Serving["Serving Layer — PostgreSQL 16"]
        STG["Schema: silver_staging"]
        GOLD_PG["Schema: gold<br/>Dimensões, Fatos & Data Marts"]
    end

    subgraph Orchestration["Orquestração & Observabilidade"]
        DAG["Dagster<br/>Assets Particionados, Backfill,<br/>dagster-dbt & Asset Checks"]
    end

    subgraph Consumption["Camada Analítica (BI)"]
        ST["Streamlit Executivo<br/>Docker + Plotly (Dark UI)"]
        PBI["Power BI Desktop<br/>Visuais HTML/CSS/SVG via DAX<br/>(bi/powerbi/)"]
    end

    API --> ING
    BULK --> ING
    BRAPI -.-> ING
    ING --> BRONZE
    BRONZE --> TR
    TR --> SILVER
    SILVER --> STG
    STG --> DBT
    DBT --> GOLD_PG
    GOLD_PG -.-> GOLD_S3
    GOLD_PG --> ST
    GOLD_PG --> PBI

    DAG -.-> ING
    DAG -.-> TR
    DAG -.-> DBT
```

---

## 3. Decisões Arquiteturais (ADRs Simplificadas)

### ADR-01: SeaweedFS (Apache 2.0) em vez de MinIO como Object Storage S3
- **Contexto:** Precisamos de armazenamento S3-compatível local para sustentar os buckets `bronze`, `silver` e `gold`.
- **Decisão:** Adotar **SeaweedFS** em modo single-node (`weed server -s3`).
- **Justificativa:** Entre 2025 e 2026, o MinIO Community Edition removeu recursos da console web, encerrou a publicação oficial de imagens Docker e teve seu repositório open-source formalmente arquivado em abril de 2026 em favor do produto comercial AIStor. O SeaweedFS possui licença permissiva **Apache 2.0**, desenvolvimento ativo, consumo mínimo de memória (~100–200 MB), UI web integrada e compatibilidade S3 com `delta-rs`, DuckDB, Polars e `boto3`.

### ADR-02: Python (`Polars` + `DuckDB` + `delta-rs`) em vez de PySpark na Bronze→Silver
- **Contexto:** O volume da 57ª Legislatura (2023–atual) é da ordem de ~1 milhão de registros de despesas CEAP e dezenas de milhares de proposições/votos.
- **Decisão:** Utilizar **Polars + DuckDB + `deltalake` (`delta-rs`)** para escrita/leitura de tabelas Delta Lake reais no SeaweedFS.
- **Justificativa:** Entrega formato aberto **Delta Lake** (ACID, `_delta_log`, time travel, merge/upsert) com uma fração do consumo de RAM de um cluster Spark local (~300 MB vs. ~2,5+ GB) e latência muito menor em volume médio, mantendo o ambiente Docker acessível a qualquer máquina avaliadora.

### ADR-03: dbt Core (`dbt-postgres`) + Serving Layer no PostgreSQL 16
- **Contexto:** A camada Gold exige Modelagem Dimensional rigorosa, SCD Type 2, linhagem documentada, testes automatizados de integridade referencial/reconciliação financeira e baixa latência para ferramentas de BI externas (incluindo Power BI).
- **Decisão:** Sincronizar a camada Silver Delta (SeaweedFS) de forma idempotente para `silver_staging` no PostgreSQL 16 e construir toda a camada Gold (`dim_*`, `fct_*`, `mart_*`, `dbt snapshots`) via **dbt Core (`dbt-postgres`)**, com exportação opcional de snapshots Gold para `s3://gold/`.
- **Justificativa:** Garante 100% de compatibilidade com `dbt snapshots` (SCD Type 2), índices analíticos, views semânticas e conexão direta tanto do Streamlit containerizado quanto do Power BI Desktop (`localhost:5432`).

### ADR-04: Dagster como Orquestrador e Camada de Observabilidade
- **Contexto:** Necessidade de orquestrar ingestão, carga Silver, modelos/testes dbt e backfills por período com observabilidade clara.
- **Decisão:** Adotar **Dagster** com *Software-Defined Assets*, partições mensais/anuais, `dagster-dbt` e *Asset Checks*.
- **Justificativa:** Alinhamento nativo com o paradigma de ativos de dados (tabelas Medalhão + modelos dbt), UI superior para backfills particionados, visualização de Data Quality diretamente nos ativos e menor footprint de memória que Apache Airflow.

### ADR-05: Estratégia Híbrida de Ingestão (REST v2 + Bulk JSON Oficial)
- **Contexto:** A API REST `/deputados/{id}/despesas` e sub-endpoints de proposições (`/{id}/autores`, `/{id}/temas`) sofrem com efeito N+1 (dezenas de milhares de chamadas HTTP para 4 anos de histórico).
- **Decisão:**
  - **API REST v2** (com paginação, rate limit, retry + exponential backoff + jitter): usada para `legislaturas`, `partidos`, `deputados` (lista + detalhe), `votacoes`/`votos` e **carga incremental mensal** da CEAP.
  - **Bulk JSON Oficial da Câmara (`dadosabertos.camara.leg.br/arquivos/...`):** usado para **backfill histórico anual** da CEAP e para `proposicoes`, `proposicoesAutores` e `proposicoesTemas`.
- **Justificativa:** Permite backfill completo da 57ª Legislatura em poucos minutos sem sobrecarregar a API pública, mantendo demonstração completa de resiliência HTTP no cliente REST e normalização unificada de schemas na Silver.

### ADR-06: Dupla Entrega Analítica (Streamlit Executivo + Power BI com HTML/DAX)
- **Contexto:** Demonstrar versatilidade tanto em aplicações analíticas open-source em código quanto em BI corporativo moderno (Power BI com visuais HTML/SVG).
- **Decisão:**
  1. **Streamlit Executivo** rodando no Docker Compose (Plotly, tema escuro minimalista, leitura exclusiva de `gold.*`).
  2. **Engenharia Power BI (`bi/powerbi/`)** consumindo o mesmo schema `gold` via PostgreSQL, versionando medidas DAX (incluindo medidas geradoras de HTML/CSS/SVG para o visual *HTML Content*), guia de relacionamentos do Star Schema e template `.pbit` / documentação visual.
- **Justificativa:** Zero duplicação de regras de negócio entre plataformas — toda a semântica vive na camada Gold.

### ADR-07: Enriquecimento Seletivo via BrasilAPI na Etapa 7 (Curva ABC)
- **Contexto:** A CEAP acumula 25k–45k fornecedores distintos por legislatura; a BrasilAPI possui rate limit restritivo.
- **Decisão:** Isolar o enriquecimento de CNPJs na **Etapa 7 (Evolutiva)**, restrito aos **Top N CNPJs por volume financeiro** (padrão: Top 500, cobrindo >50% do gasto total), com filtro prévio de CPFs, cache persistente (TTL 90 dias) e rate limit de 1 req/s.
- **Justificativa:** Evita fragilidade e bloqueios (`429`) no fluxo core, demonstrando análise de Pareto e consumo responsável de APIs públicas.

---

## 4. Modelagem Dimensional (Star Schema — Camada Gold)

```mermaid
erDiagram
    dim_tempo ||--o{ fct_despesas_ceap : "sk_tempo_documento / competencia"
    dim_legislatura ||--o{ fct_despesas_ceap : "sk_legislatura"
    dim_partido ||--o{ fct_despesas_ceap : "sk_partido"
    dim_deputado ||--o{ fct_despesas_ceap : "sk_deputado (SCD2)"
    dim_fornecedor ||--o{ fct_despesas_ceap : "sk_fornecedor"
    dim_categoria_despesa ||--o{ fct_despesas_ceap : "sk_categoria_despesa"

    dim_tempo ||--o{ fct_proposicoes_autoria : "sk_tempo_apresentacao"
    dim_legislatura ||--o{ fct_proposicoes_autoria : "sk_legislatura"
    dim_partido ||--o{ fct_proposicoes_autoria : "sk_partido"
    dim_deputado ||--o{ fct_proposicoes_autoria : "sk_deputado (SCD2)"
    dim_proposicao ||--o{ fct_proposicoes_autoria : "sk_proposicao"

    dim_tempo ||--o{ fct_votos_parlamentares : "sk_tempo"
    dim_legislatura ||--o{ fct_votos_parlamentares : "sk_legislatura"
    dim_partido ||--o{ fct_votos_parlamentares : "sk_partido"
    dim_deputado ||--o{ fct_votos_parlamentares : "sk_deputado (SCD2)"
    dim_votacao ||--o{ fct_votos_parlamentares : "sk_votacao"
```

### Pilares da Modelagem
- **SCD Type 2 em `dim_deputado`:** Captura trocas de partido e situação parlamentar ao longo do mandato via `dbt snapshot`, garantindo atribuição histórica precisa nas Fatos.
- **Estornos e Glosas na CEAP:** Registros com `valor_liquido < 0` não são descartados; recebem `is_estorno = true` para transparência contábil e reconciliação exata com a fonte oficial.
- **Chave Determinística de Despesas:** Como `codDocumento` pode vir `0` em passagens aéreas/reembolsos, `sk_despesa` é gerada por hash determinístico dos atributos naturais da transação, garantindo idempotência em reprocessamentos.
- **Governança e LGPD:** Fornecedores Pessoa Física (CPF) têm o documento mascarado/hasheado ainda na Silver; apenas CNPJs públicos permanecem abertos.
- **Camada Semântica Pré-Calculada (Marts):** `mart_ceap_outliers`, `mart_fornecedores_concentracao` e `mart_perfil_parlamentar` entregam benchmarks (mediana da Câmara/Partido/UF, Z-score robusto/IQR, HHI de concentração) prontos para os dashboards.

*(Detalhamento completo de colunas, tipos, grãos e fórmulas em [`DATA_DICTIONARY.md`](./DATA_DICTIONARY.md)).*

---

## 5. Estrutura de Diretórios Planejada

```text
camara_open_data_lakehouse/
├── .env.example
├── .gitignore
├── .antigravityignore
├── ARCHITECTURE.md
├── DATA_DICTIONARY.md
├── GEMINI.md
├── ROADMAP.md
├── README.md
├── Makefile
├── docker-compose.yml
├── pyproject.toml
├── infra/                       # Scripts de init (Postgres schemas, SeaweedFS buckets)
├── src/
│   ├── common/                  # Config (pydantic-settings), logging estruturado, clientes S3/PG
│   ├── bronze/                  # Cliente HTTP resiliente Câmara v2 + Bulk + BrasilAPI (Etapa 7)
│   ├── silver/                  # Transformações Polars/DuckDB -> Delta Lake (SeaweedFS) + sync staging
│   └── orchestration/           # Projeto Dagster (assets, partições, schedules, asset checks)
├── dbt/                         # Projeto dbt Core (staging, snapshots SCD2, gold dims/facts/marts, tests, seeds)
├── dashboard/                   # Aplicação Streamlit Executivo multipágina (Plotly + CSS dark)
├── bi/
│   └── powerbi/                 # Medidas DAX, templates HTML/CSS/SVG, guia de modelo e .pbit
├── tests/                       # Testes unitários e de integração (pytest + fixtures)
└── docs/
    └── assets/                  # Diagramas e screenshots de portfólio
```
