# Dicionário de Dados — Camada Gold (v1 — Especificação Inicial)

> Especificação do modelo dimensional (**Star Schema**), grãos das tabelas Fato, Data Marts analíticos, métricas de negócio e notas metodológicas da camada Gold (`schema: gold` no PostgreSQL 16 e exportação em `s3://gold/`).
>
> *Este documento evolui junto com a Etapa 4 (dbt Core) e Etapa 7 (BrasilAPI).*

---

## 1. Dimensões Conformadas

### `gold.dim_tempo`
- **Grão:** 1 dia calendário.
- **Chave Primária:** `sk_tempo` (`INTEGER`, formato `YYYYMMDD`).
- **Principais Colunas:** `data_calendario` (`DATE`), `ano`, `trimestre`, `mes`, `nome_mes`, `ano_mes` (`YYYY-MM`), `dia_semana`, `is_fim_de_semana`, `is_ano_eleitoral`, `id_legislatura_vigente`.

### `gold.dim_legislatura`
- **Grão:** 1 legislatura da Câmara dos Deputados.
- **Chave Primária:** `sk_legislatura` (`VARCHAR` / hash ou `INTEGER`).
- **Chave Natural:** `id_legislatura` (ex.: `57`).
- **Principais Colunas:** `id_legislatura`, `data_inicio`, `data_fim`.

### `gold.dim_partido`
- **Grão:** 1 partido político.
- **Chave Primária:** `sk_partido`.
- **Chave Natural:** `id_partido` / `sigla_partido`.
- **Principais Colunas:** `id_partido`, `sigla_partido`, `nome_partido`, `situacao`.

### `gold.dim_deputado` *(SCD Type 2 via `dbt snapshot`)*
- **Grão:** 1 versão histórica do mandato/cadastro de um deputado federal.
- **Chave Primária:** `sk_deputado` (surrogate key única por versão histórica).
- **Chave Natural:** `id_deputado`.
- **Principais Colunas:** `id_deputado`, `nome_parlamentar`, `nome_civil`, `sexo`, `data_nascimento`, `escolaridade`, `uf_eleicao`, `regiao_eleicao`, `uf_nascimento`, `sigla_partido`, `situacao`, `url_foto`, `valid_from`, `valid_to`, `is_current`.
- **Nota de Modelagem:** O controle SCD Type 2 preserva mudanças de legenda partidária ou situação cadastral ao longo da legislatura, permitindo cruzar Fatos com o partido vigente na data do evento.

### `gold.dim_fornecedor`
- **Grão:** 1 fornecedor único identificado na CEAP.
- **Chave Primária:** `sk_fornecedor`.
- **Chave Natural:** `documento_fornecedor_key` (CNPJ limpo de 14 dígitos para PJ; hash SHA-256 truncado + máscara LGPD para PF; sentinel `NAO_INFORMADO` quando ausente).
- **Principais Colunas (Core — Etapa 4):** `tipo_pessoa` (`PJ`, `PF`, `NAO_INFORMADO`), `cnpj_ou_cpf_mascarado`, `nome_fornecedor_padronizado`.
- **Colunas de Enriquecimento (Etapa 7 — BrasilAPI):** `is_enriquecido`, `cnae_principal_codigo`, `cnae_principal_descricao`, `porte_empresa`, `data_abertura`, `idade_empresa_anos`, `uf_fornecedor`, `municipio_fornecedor`, `situacao_cadastral`, `enriquecido_em`.

### `gold.dim_categoria_despesa`
- **Grão:** 1 tipo oficial de despesa da Cota Parlamentar (CEAP).
- **Chave Primária:** `sk_categoria_despesa`.
- **Principais Colunas:** `tipo_despesa` (descrição oficial padronizada), `macro_categoria` (agrupamento analítico via dbt seed: *Transporte Aéreo*, *Divulgação da Atividade*, *Escritório & Locação*, *Combustíveis & Locomoção*, *Consultoria & Pesquisas*, *Telefonia & Correios*, *Segurança & Alimentação*, *Outros*).

### `gold.dim_proposicao`
- **Grão:** 1 proposição legislativa (filtrada pelos tipos legislativos principais configurados, ex.: `PL`, `PEC`, `PLP`, `MPV`, `PDL`, `PRC`).
- **Chave Primária:** `sk_proposicao`.
- **Chave Natural:** `id_proposicao`.
- **Principais Colunas:** `id_proposicao`, `sigla_tipo`, `numero`, `ano`, `ementa`, `tema_principal`, `temas_lista`, `status_tramitacao`, `data_apresentacao`, `url_inteiro_teor`.

### `gold.dim_votacao`
- **Grão:** 1 votação registrada em plenário/comissão.
- **Chave Primária:** `sk_votacao`.
- **Chave Natural:** `id_votacao`.
- **Principais Colunas:** `id_votacao`, `id_proposicao_principal`, `orgao_sigla`, `descricao`, `aprovacao`, `is_votacao_nominal`, `data_hora_registro`.

---

## 2. Tabelas Fato

### `gold.fct_despesas_ceap`
- **Tipo:** Fato Transacional.
- **Grão:** 1 linha por lançamento/parcela de documento de despesa da Cota Parlamentar (CEAP).
- **Chave Primária:** `sk_despesa` (hash determinístico de `id_deputado + ano + mes + cod_documento + num_documento + parcela + tipo_despesa + cnpj_cpf + valor_documento + valor_liquido`, garantindo unicidade mesmo quando `codDocumento = 0`).
- **Chaves Estrangeiras:**
  - `sk_tempo_documento` → `dim_tempo` (data de emissão do documento; fallback para 1º dia da competência se nulo, sinalizado por flag)
  - `sk_tempo_competencia` → `dim_tempo` (1º dia do `ano`/`mes` de competência CEAP)
  - `sk_deputado` → `dim_deputado`
  - `sk_partido` → `dim_partido` (partido vigente no lançamento)
  - `sk_legislatura` → `dim_legislatura`
  - `sk_fornecedor` → `dim_fornecedor`
  - `sk_categoria_despesa` → `dim_categoria_despesa`
- **Métricas Monetárias (BRL — `NUMERIC(14,2)`):**
  - `valor_documento`: valor bruto da nota/comprovante.
  - `valor_glosa`: valor glosado (não reembolsado pela Câmara).
  - `valor_liquido`: valor efetivamente reembolsado/debitado da cota (`valor_documento - valor_glosa`, podendo ser negativo em estornos).
- **Flags Analíticas:** `is_estorno` (`valor_liquido < 0`), `has_glosa` (`valor_glosa > 0`), `has_documento_fiscal` (`cod_documento > 0`), `has_data_documento_original`.

### `gold.fct_proposicoes_autoria`
- **Tipo:** Fato de Relacionamento / Produção Legislativa.
- **Grão:** 1 linha por vínculo de autoria entre um Deputado e uma Proposição (`id_proposicao` + `id_deputado` + `tipo_autoria`).
- **Chave Primária:** `sk_proposicao_autoria`.
- **Chaves Estrangeiras:** `sk_tempo_apresentacao`, `sk_deputado`, `sk_partido`, `sk_legislatura`, `sk_proposicao`.
- **Métricas & Atributos:**
  - `ordem_assinatura` (`INTEGER`): posição do parlamentar na lista de autores.
  - `is_autor_principal` (`BOOLEAN`): verdadeiro quando `ordem_assinatura = 1`.
  - `qtd_coautores` (`INTEGER`): total de deputados signatários na proposição.
  - `peso_autoria_fracionado` (`NUMERIC(10,6)`): `1.0 / qtd_coautores` — métrica complementar que evita distorção por coautoria em massa (ex.: PECs com 171+ assinaturas).

### `gold.fct_votos_parlamentares`
- **Tipo:** Fato de Evento.
- **Grão:** 1 linha por voto individual registrado de um Deputado em uma Votação nominal (`id_votacao` + `id_deputado`).
- **Chave Primária:** `sk_voto`.
- **Chaves Estrangeiras:** `sk_tempo`, `sk_deputado`, `sk_partido`, `sk_legislatura`, `sk_votacao`.
- **Atributos & Flags:** `tipo_voto` (`Sim`, `Não`, `Abstenção`, `Obstrução`, `Art. 17`), `is_voto_efetivo` (`tipo_voto IN ('Sim', 'Não', 'Abstenção', 'Obstrução')`).

---

## 3. Data Marts Analíticos (Camada Semântica para BI)

### `gold.mart_ceap_outliers`
- **Objetivo:** Identificar lançamentos individuais e gastos mensais de parlamentares estatisticamente atípicos sem lógica pesada na camada de visualização.
- **Grão:** 1 linha por lançamento/agregado mensal por `(ano_mes, sk_categoria_despesa, sk_deputado)`.
- **Métricas Estatísticas:** `media_categoria`, `mediana_categoria_p50`, `p95_categoria`, `iqr_categoria`, `zscore_robusto_mad`, `is_outlier_iqr` (`valor > Q3 + 1.5 * IQR`), `is_outlier_severo` (`valor > Q3 + 3.0 * IQR` ou `|zscore_robusto_mad| > 3.5`).

### `gold.mart_fornecedores_concentracao`
- **Objetivo:** Medir dependência/concentração de gastos em fornecedores específicos e abrangência de mercado.
- **Grão:** 1 linha por `(ano, sk_deputado)` (e visão complementar por `(ano, sk_fornecedor)`).
- **Métricas:** `total_gasto_ceap`, `qtd_fornecedores_distintos`, `share_top1_fornecedor_pct`, `share_top5_fornecedores_pct`, `indice_hhi` (soma dos quadrados dos shares de fornecedores — `0` a `10.000`), `meses_recorrencia_top1`.

### `gold.mart_perfil_parlamentar`
- **Objetivo:** Consolidar o perfil anual e acumulado na 57ª Legislatura para rankings, scatter plots (custo × atividade legislativa) e tela de *drill-down* individual.
- **Grão:** 1 linha por `(ano, sk_deputado)` (com atributo de recorte atual e benchmarks pré-calculados).
- **Métricas:**
  - Financeiras: `total_gasto_liquido`, `total_glosa`, `qtd_documentos`, `ticket_medio_documento`, `mediana_camara_ano`, `mediana_partido_ano`, `mediana_uf_ano`, `desvio_vs_mediana_camara_pct`, `ranking_gasto_camara`, `ranking_gasto_uf`.
  - Legislativas: `qtd_proposicoes_autor_principal`, `qtd_proposicoes_total`, `soma_peso_autoria_fracionado`, `qtd_votos_nominais_registrados`, `taxa_participacao_votacoes_pct`.

---

## 4. Regras de Negócio, Governança e Notas Metodológicas

1. **Fonte Oficial:** Todos os dados derivam exclusivamente dos Dados Abertos da Câmara dos Deputados (`dadosabertos.camara.leg.br`) e, na Etapa 7, de dados cadastrais públicos de CNPJ via BrasilAPI.
2. **Estornos (Valores Negativos):** Passagens aéreas canceladas ou reembolsos compensados aparecem com `valor_liquido < 0`. O somatório líquido (`SUM(valor_liquido)`) reflete o gasto real auditado; contagens e análises de outliers consideram explicitamente o filtro `is_estorno = false` quando aplicável.
3. **Diferenças Regionais de Teto CEAP:** O teto mensal da Cota Parlamentar varia por **UF** (em função do custo médio de passagens aéreas entre o estado e Brasília). Por isso, comparações executivas sempre disponibilizam o benchmark da **UF** além da mediana geral da Câmara.
4. **Rigor Estatístico e Neutralidade Política:** O cruzamento entre gasto CEAP e volume de proposições/votações **não representa ranking de qualidade ou eficiência parlamentar**, pois mandatos têm perfis distintos (ex.: relatorias, articulação em comissões, presidências, tamanho de bancada). Notas metodológicas explícitas acompanharão os dashboards.
5. **Privacidade e LGPD:** Embora a API pública exponha CPFs de alguns fornecedores pessoa física, o pipeline aplica mascaramento e hash determinístico na camada Silver, impedindo exposição de CPF em texto claro nas camadas Gold e BI.
