{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_fornecedor'], 'unique': True},
            {'columns': ['documento_fornecedor_key'], 'unique': True},
            {'columns': ['tipo_pessoa']}
        ]
    )
}}

with supplier_names as (
    select
        documento_fornecedor_key,
        documento_fornecedor_mascarado,
        tipo_pessoa_fornecedor as tipo_pessoa,
        nome_fornecedor,
        count(*) as freq,
        max(ano) as ultimo_ano
    from {{ ref('stg_despesas_ceap') }}
    group by
        documento_fornecedor_key,
        documento_fornecedor_mascarado,
        tipo_pessoa_fornecedor,
        nome_fornecedor
),

ranked as (
    select
        *,
        row_number() over (
            partition by documento_fornecedor_key
            order by freq desc, ultimo_ano desc, nome_fornecedor asc
        ) as rn
    from supplier_names
)

select
    {{ surrogate_key(['documento_fornecedor_key']) }} as sk_fornecedor,
    documento_fornecedor_key,
    documento_fornecedor_mascarado,
    tipo_pessoa,
    nome_fornecedor as nome_fornecedor_padronizado,
    -- Colunas estruturais preparadas para enriquecimento seletivo BrasilAPI (Etapa 7)
    false as is_enriquecido,
    cast(null as varchar(20)) as cnae_principal_codigo,
    cast(null as text) as cnae_principal_descricao,
    cast(null as varchar(50)) as porte_empresa,
    cast(null as date) as data_abertura,
    cast(null as numeric(6, 2)) as idade_empresa_anos,
    cast(null as varchar(2)) as uf_fornecedor,
    cast(null as text) as municipio_fornecedor,
    cast(null as varchar(50)) as situacao_cadastral,
    cast(null as timestamptz) as enriquecido_em
from ranked
where rn = 1
