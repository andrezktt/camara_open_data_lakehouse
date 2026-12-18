{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_partido'], 'unique': True},
            {'columns': ['sigla_partido'], 'unique': True}
        ]
    )
}}

with official as (
    select
        sigla_partido,
        min(id_partido) as id_partido,
        max(nome_partido) as nome_partido
    from {{ ref('stg_partidos') }}
    group by sigla_partido
),

all_siglas as (
    select sigla_partido from official
    union
    select sigla_partido from {{ ref('stg_deputados') }}
    union
    select sigla_partido from {{ ref('stg_despesas_ceap') }}
    union
    select sigla_partido_autor as sigla_partido from {{ ref('stg_proposicoes_autores') }}
    union
    select sigla_partido from {{ ref('stg_votacoes_votos') }}
    union
    select 'NAO_INFORMADO' as sigla_partido
)

select
    {{ surrogate_key(['s.sigla_partido']) }} as sk_partido,
    o.id_partido,
    s.sigla_partido,
    coalesce(
        o.nome_partido,
        case
            when s.sigla_partido = 'NAO_INFORMADO' then 'Partido Não Informado'
            else s.sigla_partido || ' (Legenda Histórica / Inferida)'
        end
    ) as nome_partido,
    (o.id_partido is not null) as is_partido_oficial_legislatura
from all_siglas s
left join official o on o.sigla_partido = s.sigla_partido
where s.sigla_partido is not null
