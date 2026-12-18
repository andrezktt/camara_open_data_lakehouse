{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_votacao'], 'unique': True},
            {'columns': ['id_votacao'], 'unique': True},
            {'columns': ['is_votacao_nominal']}
        ]
    )
}}

with votacoes_com_votos as (
    select
        id_votacao,
        count(*) as qtd_votos_individuais
    from {{ ref('stg_votacoes_votos') }}
    group by id_votacao
)

select
    {{ surrogate_key(['v.id_votacao']) }} as sk_votacao,
    v.id_votacao,
    v.id_proposicao_principal,
    v.sigla_orgao as orgao_sigla,
    v.descricao,
    v.aprovacao,
    v.votos_sim,
    v.votos_nao,
    v.votos_outros,
    coalesce(vv.qtd_votos_individuais, 0) as qtd_votos_individuais,
    (coalesce(vv.qtd_votos_individuais, 0) > 0 or (v.votos_sim + v.votos_nao + v.votos_outros) > 0) as is_votacao_nominal,
    v.data_votacao,
    v.data_hora_registro
from {{ ref('stg_votacoes') }} v
left join votacoes_com_votos vv on vv.id_votacao = v.id_votacao
