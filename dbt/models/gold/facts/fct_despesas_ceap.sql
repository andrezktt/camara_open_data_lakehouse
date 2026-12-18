{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_despesa'], 'unique': True},
            {'columns': ['sk_tempo_competencia']},
            {'columns': ['sk_deputado']},
            {'columns': ['sk_partido']},
            {'columns': ['sk_fornecedor']},
            {'columns': ['sk_categoria_despesa']},
            {'columns': ['ano', 'mes']}
        ]
    )
}}

with despesas as (
    select
        *,
        make_date(ano, mes, 1) as data_competencia,
        coalesce(
            id_legislatura,
            case
                when ano between 2023 and 2027 then 57
                when ano between 2019 and 2022 then 56
                else -1
            end
        ) as id_legislatura_resolvida
    from {{ ref('stg_despesas_ceap') }}
),

dep_current as (
    select
        id_deputado,
        sk_deputado
    from {{ ref('dim_deputado') }}
    where is_current = true
),

lideranca as (
    select sk_deputado
    from {{ ref('dim_deputado') }}
    where id_deputado = -1
    limit 1
)

select
    d.sk_despesa_hash as sk_despesa,
    case
        when d.data_documento between date '2015-01-01' and date '2028-12-31'
            then cast(to_char(d.data_documento, 'YYYYMMDD') as integer)
        when d.data_competencia between date '2015-01-01' and date '2028-12-31'
            then cast(to_char(d.data_competencia, 'YYYYMMDD') as integer)
        else -1
    end as sk_tempo_documento,
    case
        when d.data_competencia between date '2015-01-01' and date '2028-12-31'
            then cast(to_char(d.data_competencia, 'YYYYMMDD') as integer)
        else -1
    end as sk_tempo_competencia,
    coalesce(dep.sk_deputado, lid.sk_deputado) as sk_deputado,
    par.sk_partido,
    coalesce(leg.sk_legislatura, leg_fallback.sk_legislatura) as sk_legislatura,
    forn.sk_fornecedor,
    cat.sk_categoria_despesa,
    d.ano,
    d.mes,
    to_char(d.data_competencia, 'YYYY-MM') as ano_mes,
    d.cod_documento,
    d.num_documento,
    d.parcela,
    d.valor_documento,
    d.valor_glosa,
    d.valor_liquido,
    d.is_estorno,
    d.has_glosa,
    d.has_documento_fiscal,
    (d.data_documento is not null) as has_data_documento_original,
    d.is_lideranca_partidaria,
    d.url_documento
from despesas d
left join dep_current dep on dep.id_deputado = d.id_deputado
cross join lideranca lid
inner join {{ ref('dim_partido') }} par on par.sigla_partido = d.sigla_partido
left join {{ ref('dim_legislatura') }} leg on leg.id_legislatura = d.id_legislatura_resolvida
inner join {{ ref('dim_legislatura') }} leg_fallback on leg_fallback.id_legislatura = -1
inner join {{ ref('dim_fornecedor') }} forn on forn.documento_fornecedor_key = d.documento_fornecedor_key
inner join {{ ref('dim_categoria_despesa') }} cat on cat.tipo_despesa = d.tipo_despesa
