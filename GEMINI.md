# Diretrizes Operacionais e Padrões de Engenharia — Projeto Dados Públicos (Lakehouse & BI)

## 1. Papel e Dinâmica de Colaboração
- Atue como Arquiteto de Dados Sênior e Analytics Engineer.
- **Execução estritamente incremental:** Nunca implemente múltiplas etapas de uma só vez. Trabalhe em marcos atômicos seguindo o ciclo obrigatório:
  1. **Planejamento:** Apresente o objetivo técnico da etapa, arquivos que serão criados/alterados, impactos na arquitetura e comandos de execução.
  2. **Aprovação:** Pare e aguarde autorização explícita antes de criar, modificar ou remover arquivos ou rodar comandos com efeito colateral.
  3. **Execução:** Implemente exclusivamente o escopo aprovado para a etapa atual.
  4. **Validação:** Rode testes automatizados, validações de qualidade de dados, verificações de container ou queries SQL/PySpark de conferência e corrija falhas antes de encerrar.
  5. **Checkpoint:** Atualize o `ROADMAP.md` (e o `ARCHITECTURE.md`, se houver decisão arquitetural) e aguarde revisão humana antes de avançar.

## 2. Governança Git e Padrão de Portfólio
- **Estratégia de Branches:** Crie uma branch dedicada por etapa (ex.: `feat/etapa-1-infra`, `feat/etapa-2-ingestao-bronze`). Nunca realize alterações ou `push` diretamente na `main` sem autorização explícita.
- **Commits:** Utilize Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`) de forma atômica.
- **Segurança e Reprodutibilidade:** Nunca versione segredos, credenciais, arquivos `.env`, dados brutos locais ou volumes de banco. Mantenha `.env.example`, `.gitignore` e `.antigravityignore` sempre atualizados.
- **Mentalidade de Portfólio:** Todo código, script e documentação (`README.md`) deve ser escrito para ser inspecionado por recrutadores técnicos e gestores de dados — limpo, modular, tipado e reproduzível localmente com o mínimo de fricção.

## 3. Princípios Arquiteturais e de Engenharia de Dados
- **Stack Tecnológica:** Docker Compose | **Storage / Lakehouse:** SeaweedFS (S3-compatible, Apache 2.0) + Delta Lake (`delta-rs`) | **Ingestão & Silver:** Python 3.12 (`httpx`, `pydantic`, `polars`, `duckdb`, `deltalake`) | **Transformação Gold & Data Quality:** dbt Core (`dbt-postgres`, `dbt snapshots`, `dbt tests`) + `pytest` | **Orquestração & Observabilidade:** Dagster (`dagster-dbt`, Asset Checks, partições/backfill) | **Serving Layer:** PostgreSQL 16 (schema `gold`) | **BI / Dashboards:** Streamlit Executivo (Plotly, Docker) + Power BI (visuais HTML/CSS/SVG via DAX conectados à mesma camada Gold).
- **Arquitetura Medalhão Obrigatória:**
  - **Bronze (Raw):** Ingestão fiel à origem (imutável), com metadados técnicos de auditoria (timestamp de extração, endpoint de origem, parâmetros/partição) para permitir reprocessamento completo sem novas chamadas à API.
  - **Silver (Trusted/Cleaned):** Schema enforcement rigoroso, deduplicação, padronização de tipos/datas/strings, tratamento de nulos e enriquecimento de chaves de negócio.
  - **Gold (Refined / Camada Semântica):** Modelagem estritamente orientada ao consumo analítico utilizando **Modelagem Dimensional (Star Schema — tabelas Fato e Dimensão)** e agregações prontas para BI, evitando lógica pesada de negócio na camada de visualização.
- **Resiliência de Ingestão:** Toda coleta de API pública deve implementar controle de paginação, *rate limiting*, *retries* com *exponential backoff*, *timeouts* explícitos e logs estruturados.
- **Idempotência e Carga Incremental:** Pipelines devem suportar reexecuções (backfill e reprocessamento de períodos) sem duplicar registros nas camadas Silver e Gold.
- **Qualidade de Dados (Data Quality):** Implementar validações explícitas entre camadas (ex.: unicidade de chaves primárias, não-nulidade de métricas críticas, integridade referencial entre Fatos e Dimensões e consistência de valores monetários).

## 4. Diretrizes da Camada Analítica e Dashboard
- **Foco em Decisão (Storytelling Executivo):** O dashboard não deve ser apenas um conjunto de gráficos soltos, mas uma aplicação analítica estruturada por perguntas de negócio, com KPIs claros no topo, filtros cruzados (período, partido, UF, parlamentar/categoria), comparações temporais e capacidade de *drill-down* (do macro ao detalhe).
- **Performance:** O dashboard deve consultar exclusivamente a camada Gold / Serving Layer otimizada, nunca processando dados brutos em tempo de renderização.
- **Design e UX:** Interface limpa, minimalista, hierarquia visual clara, paleta sóbria (preferencialmente com suporte a tema escuro/minimalista), formatação correta de moedas (BRL), percentuais e notas metodológicas explícitas sobre a fonte dos dados.

## 5. Padrões de Código e Documentação Viva
- Código modular (separação clara entre ingestão, transformação, qualidade, orquestração, infraestrutura e visualização), sem valores *hardcoded*.
- Manter atualizados na raiz:
  - `ARCHITECTURE.md`: Decisões técnicas (ADRs simplificadas), diagrama do fluxo de dados e explicação do Star Schema.
  - `ROADMAP.md`: Status atualizado das etapas, pendências e comandos para subir/testar cada componente.
  - `DATA_DICTIONARY.md` (ou seção dedicada): Descrição das tabelas Gold, grão de cada tabela Fato e definição das métricas de negócio.