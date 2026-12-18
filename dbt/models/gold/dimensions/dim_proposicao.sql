{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_proposicao'], 'unique': True},
            {'columns': ['id_proposicao'], 'unique': True},
            {'columns': ['sigla_tipo']},
            {'columns': ['is_tipo_principal']}
        ]
    )
}}

with temas_ranked as (
    select
        id_proposicao,
        tema,
        relevancia,
        row_number() over (
            partition by id_proposicao
            order by coalesce(relevancia, 0) desc, cod_tema asc, tema asc
        ) as rn
    from {{ ref('stg_proposicoes_temas') }}
),

temas_agg as (
    select
        id_proposicao,
        max(case when rn = 1 then tema end) as tema_principal,
        string_agg(distinct tema, ' | ' order by tema) as temas_lista
    from temas_ranked
    group by id_proposicao
)

select
    {{ surrogate_key(['p.id_proposicao']) }} as sk_proposicao,
    p.id_proposicao,
    p.sigla_tipo,
    p.cod_tipo,
    p.numero,
    p.ano,
    p.ementa,
    coalesce(t.tema_principal, 'Sem tema classificado') as tema_principal,
    t.temas_lista,
    p.status_tramitacao,
    p.sigla_orgao_status,
    p.data_apresentacao,
    p.is_tipo_principal,
    p.url_inteiro_teor
from {{ ref('stg_proposicoes') }} p
left join temas_agg t on t.id_proposicao = p.id_proposicao
