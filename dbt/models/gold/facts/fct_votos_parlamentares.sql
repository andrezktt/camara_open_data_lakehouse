{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_voto'], 'unique': True},
            {'columns': ['sk_deputado']},
            {'columns': ['sk_votacao']},
            {'columns': ['sk_tempo']},
            {'columns': ['ano']}
        ]
    )
}}

with dep_current as (
    select
        id_deputado,
        sk_deputado
    from {{ ref('dim_deputado') }}
    where is_current = true
)

select
    {{ surrogate_key(['vv.id_votacao', 'vv.id_deputado']) }} as sk_voto,
    case
        when v.data_votacao between date '2015-01-01' and date '2028-12-31'
            then cast(to_char(v.data_votacao, 'YYYYMMDD') as integer)
        else -1
    end as sk_tempo,
    dep.sk_deputado,
    par.sk_partido,
    coalesce(leg.sk_legislatura, leg_fallback.sk_legislatura) as sk_legislatura,
    v.sk_votacao,
    extract(year from v.data_votacao)::integer as ano,
    vv.tipo_voto,
    vv.is_voto_efetivo,
    vv.data_hora_voto
from {{ ref('stg_votacoes_votos') }} vv
inner join {{ ref('dim_votacao') }} v on v.id_votacao = vv.id_votacao
inner join dep_current dep on dep.id_deputado = vv.id_deputado
inner join {{ ref('dim_partido') }} par on par.sigla_partido = vv.sigla_partido
left join {{ ref('dim_legislatura') }} leg on leg.id_legislatura = coalesce(vv.id_legislatura, 57)
inner join {{ ref('dim_legislatura') }} leg_fallback on leg_fallback.id_legislatura = -1
