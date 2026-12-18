{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_deputado'], 'unique': True},
            {'columns': ['id_deputado']},
            {'columns': ['is_current']}
        ]
    )
}}

with snap as (
    select
        dbt_scd_id as sk_deputado,
        id_deputado,
        id_legislatura,
        nome_parlamentar,
        nome_civil,
        sexo,
        data_nascimento,
        escolaridade,
        uf_nascimento,
        municipio_nascimento,
        uf_eleicao,
        sigla_partido,
        situacao,
        condicao_eleitoral,
        email,
        url_foto,
        has_detalhe_cadastral,
        false as is_lideranca_sentinel,
        false as is_inferred_member,
        cast(dbt_valid_from as timestamptz) as valid_from,
        cast(dbt_valid_to as timestamptz) as valid_to,
        (dbt_valid_to is null) as is_current
    from {{ ref('snap_deputado') }}
),

referenced_ids as (
    select id_deputado, max(nome_parlamentar) as nome_ref, max(sigla_partido) as partido_ref, max(sigla_uf) as uf_ref
    from {{ ref('stg_despesas_ceap') }}
    where id_deputado is not null
    group by id_deputado

    union all

    select id_deputado_autor as id_deputado, max(nome_autor) as nome_ref, max(sigla_partido_autor) as partido_ref, max(sigla_uf_autor) as uf_ref
    from {{ ref('stg_proposicoes_autores') }}
    where id_deputado_autor is not null
    group by id_deputado_autor

    union all

    select id_deputado, max(nome_deputado) as nome_ref, max(sigla_partido) as partido_ref, max(sigla_uf) as uf_ref
    from {{ ref('stg_votacoes_votos') }}
    where id_deputado is not null
    group by id_deputado
),

inferred_members as (
    select
        {{ surrogate_key(['r.id_deputado', "'INFERRED'"]) }} as sk_deputado,
        r.id_deputado,
        57 as id_legislatura,
        coalesce(max(r.nome_ref), 'Parlamentar #' || r.id_deputado::text) as nome_parlamentar,
        cast(null as text) as nome_civil,
        cast(null as text) as sexo,
        cast(null as date) as data_nascimento,
        cast(null as text) as escolaridade,
        cast(null as text) as uf_nascimento,
        cast(null as text) as municipio_nascimento,
        coalesce(max(r.uf_ref), 'NI') as uf_eleicao,
        coalesce(max(r.partido_ref), 'NAO_INFORMADO') as sigla_partido,
        'Fora de exercício / Inferido' as situacao,
        'Não informado' as condicao_eleitoral,
        cast(null as text) as email,
        cast(null as text) as url_foto,
        false as has_detalhe_cadastral,
        false as is_lideranca_sentinel,
        true as is_inferred_member,
        timestamptz '2023-02-01 00:00:00+00' as valid_from,
        cast(null as timestamptz) as valid_to,
        true as is_current
    from referenced_ids r
    left join (select distinct id_deputado from snap) s on s.id_deputado = r.id_deputado
    where s.id_deputado is null
    group by r.id_deputado
),

sentinel_lideranca as (
    select
        {{ surrogate_key(['-1', "'LIDERANCA'"]) }} as sk_deputado,
        -1 as id_deputado,
        57 as id_legislatura,
        'LIDERANÇA PARTIDÁRIA / ÓRGÃO' as nome_parlamentar,
        'LIDERANÇA PARTIDÁRIA / ÓRGÃO' as nome_civil,
        cast(null as text) as sexo,
        cast(null as date) as data_nascimento,
        cast(null as text) as escolaridade,
        cast(null as text) as uf_nascimento,
        cast(null as text) as municipio_nascimento,
        'DF' as uf_eleicao,
        'NAO_INFORMADO' as sigla_partido,
        'Órgão / Liderança' as situacao,
        'Institucional' as condicao_eleitoral,
        cast(null as text) as email,
        cast(null as text) as url_foto,
        false as has_detalhe_cadastral,
        true as is_lideranca_sentinel,
        false as is_inferred_member,
        timestamptz '2023-02-01 00:00:00+00' as valid_from,
        cast(null as timestamptz) as valid_to,
        true as is_current
),

unioned as (
    select * from snap
    union all
    select * from inferred_members
    union all
    select * from sentinel_lideranca
)

select
    u.sk_deputado,
    u.id_deputado,
    u.id_legislatura,
    u.nome_parlamentar,
    u.nome_civil,
    u.sexo,
    u.data_nascimento,
    u.escolaridade,
    u.uf_nascimento,
    u.municipio_nascimento,
    u.uf_eleicao,
    coalesce(uf.nome_uf, 'Não informado') as nome_uf_eleicao,
    coalesce(uf.regiao, 'Não informado') as regiao_eleicao,
    uf.teto_ceap_mensal_brl as teto_ceap_mensal_uf,
    u.sigla_partido,
    u.situacao,
    u.condicao_eleitoral,
    u.email,
    u.url_foto,
    u.has_detalhe_cadastral,
    u.is_lideranca_sentinel,
    u.is_inferred_member,
    u.valid_from,
    u.valid_to,
    u.is_current
from unioned u
left join {{ ref('uf_regiao') }} uf on uf.sigla_uf = u.uf_eleicao
