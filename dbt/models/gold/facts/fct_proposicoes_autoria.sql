{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_proposicao_autoria'], 'unique': True},
            {'columns': ['sk_deputado']},
            {'columns': ['sk_proposicao']},
            {'columns': ['sk_tempo_apresentacao']},
            {'columns': ['is_tipo_principal']}
        ]
    )
}}

with autores_dedup as (
    select
        id_proposicao,
        id_deputado_autor as id_deputado,
        min(ordem_assinatura) as ordem_assinatura,
        max(sigla_partido_autor) as sigla_partido_autor,
        max(tipo_autor) as tipo_autor
    from {{ ref('stg_proposicoes_autores') }}
    where is_deputado = true and id_deputado_autor is not null
    group by id_proposicao, id_deputado_autor
),

coautores_count as (
    select
        id_proposicao,
        count(*) as qtd_coautores
    from autores_dedup
    group by id_proposicao
),

dep_current as (
    select
        id_deputado,
        sk_deputado
    from {{ ref('dim_deputado') }}
    where is_current = true
)

select
    {{ surrogate_key(['a.id_proposicao', 'a.id_deputado']) }} as sk_proposicao_autoria,
    case
        when p.data_apresentacao between date '2015-01-01' and date '2028-12-31'
            then cast(to_char(p.data_apresentacao, 'YYYYMMDD') as integer)
        else -1
    end as sk_tempo_apresentacao,
    dep.sk_deputado,
    par.sk_partido,
    coalesce(leg.sk_legislatura, leg_fallback.sk_legislatura) as sk_legislatura,
    p.sk_proposicao,
    p.ano,
    p.is_tipo_principal,
    a.ordem_assinatura,
    (a.ordem_assinatura = 1) as is_autor_principal,
    c.qtd_coautores,
    round((1.0 / nullif(c.qtd_coautores, 0))::numeric, 6) as peso_autoria_fracionado
from autores_dedup a
inner join {{ ref('dim_proposicao') }} p on p.id_proposicao = a.id_proposicao
inner join coautores_count c on c.id_proposicao = a.id_proposicao
inner join dep_current dep on dep.id_deputado = a.id_deputado
inner join {{ ref('dim_partido') }} par on par.sigla_partido = coalesce(a.sigla_partido_autor, 'NAO_INFORMADO')
left join {{ ref('dim_legislatura') }} leg
    on leg.id_legislatura = case when p.ano between 2023 and 2027 then 57 when p.ano between 2019 and 2022 then 56 else -1 end
inner join {{ ref('dim_legislatura') }} leg_fallback on leg_fallback.id_legislatura = -1
