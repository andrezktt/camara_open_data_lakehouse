{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_categoria_despesa'], 'unique': True},
            {'columns': ['tipo_despesa'], 'unique': True}
        ]
    )
}}

with distinct_tipos as (
    select distinct
        tipo_despesa,
        rtrim(upper(trim(tipo_despesa)), '.') as tipo_despesa_match_key
    from {{ ref('stg_despesas_ceap') }}
),

seed_map as (
    select
        rtrim(upper(trim(tipo_despesa_normalizado)), '.') as tipo_despesa_match_key,
        max(macro_categoria) as macro_categoria
    from {{ ref('ceap_macro_categorias') }}
    group by 1
)

select
    {{ surrogate_key(['d.tipo_despesa']) }} as sk_categoria_despesa,
    d.tipo_despesa,
    coalesce(s.macro_categoria, 'Outros') as macro_categoria
from distinct_tipos d
left join seed_map s on s.tipo_despesa_match_key = d.tipo_despesa_match_key
