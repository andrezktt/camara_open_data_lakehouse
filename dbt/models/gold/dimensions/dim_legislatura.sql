{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_legislatura'], 'unique': True},
            {'columns': ['id_legislatura'], 'unique': True}
        ]
    )
}}

with base as (
    select
        {{ surrogate_key(['id_legislatura']) }} as sk_legislatura,
        id_legislatura,
        data_inicio,
        data_fim
    from {{ ref('stg_legislaturas') }}
),

sentinel as (
    select
        {{ surrogate_key(['-1']) }} as sk_legislatura,
        -1 as id_legislatura,
        cast(null as date) as data_inicio,
        cast(null as date) as data_fim
)

select * from base
union all
select * from sentinel
