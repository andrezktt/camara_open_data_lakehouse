{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_perfil'], 'unique': True},
            {'columns': ['ano', 'sk_deputado'], 'unique': True},
            {'columns': ['sigla_partido']},
            {'columns': ['uf_eleicao']}
        ]
    )
}}

with ceap_agg as (
    select
        f.ano,
        f.sk_deputado,
        round(sum(f.valor_liquido)::numeric, 2) as total_gasto_liquido_brl,
        round(sum(f.valor_glosa)::numeric, 2) as total_glosa_brl,
        count(*) as qtd_documentos,
        count(*) filter (where f.is_estorno) as qtd_estornos,
        count(distinct f.mes) as meses_com_gasto,
        round(avg(f.valor_liquido) filter (where f.is_estorno = false)::numeric, 2) as ticket_medio_documento_brl
    from {{ ref('fct_despesas_ceap') }} f
    group by f.ano, f.sk_deputado
),

prop_agg as (
    select
        a.ano,
        a.sk_deputado,
        count(*) filter (where a.is_tipo_principal) as qtd_proposicoes_total,
        count(*) filter (where a.is_tipo_principal and a.is_autor_principal) as qtd_proposicoes_autor_principal,
        round(coalesce(sum(a.peso_autoria_fracionado) filter (where a.is_tipo_principal), 0)::numeric, 4) as soma_peso_autoria_fracionado
    from {{ ref('fct_proposicoes_autoria') }} a
    group by a.ano, a.sk_deputado
),

votos_agg as (
    select
        v.ano,
        v.sk_deputado,
        count(distinct v.sk_votacao) as qtd_votos_nominais_registrados,
        count(distinct v.sk_votacao) filter (where v.is_voto_efetivo) as qtd_votos_efetivos
    from {{ ref('fct_votos_parlamentares') }} v
    group by v.ano, v.sk_deputado
),

total_votacoes_ano as (
    select
        extract(year from data_votacao)::integer as ano,
        count(distinct sk_votacao) as total_votacoes_nominais_ano
    from {{ ref('dim_votacao') }}
    where is_votacao_nominal = true
      and data_votacao is not null
    group by 1
),

deputado_anos as (
    select ano, sk_deputado from ceap_agg
    union
    select ano, sk_deputado from prop_agg
    union
    select ano, sk_deputado from votos_agg
),

base as (
    select
        da.ano,
        da.sk_deputado,
        dep.id_deputado,
        dep.nome_parlamentar,
        dep.sigla_partido,
        dep.uf_eleicao,
        dep.nome_uf_eleicao,
        dep.regiao_eleicao,
        dep.sexo,
        dep.escolaridade,
        dep.situacao,
        dep.url_foto,
        dep.teto_ceap_mensal_uf,
        round((dep.teto_ceap_mensal_uf * 12)::numeric, 2) as teto_ceap_anual_estimado_uf,
        coalesce(c.total_gasto_liquido_brl, 0::numeric(14, 2)) as total_gasto_liquido_brl,
        coalesce(c.total_glosa_brl, 0::numeric(14, 2)) as total_glosa_brl,
        coalesce(c.qtd_documentos, 0) as qtd_documentos,
        coalesce(c.qtd_estornos, 0) as qtd_estornos,
        coalesce(c.meses_com_gasto, 0) as meses_com_gasto,
        coalesce(c.ticket_medio_documento_brl, 0::numeric(14, 2)) as ticket_medio_documento_brl,
        coalesce(p.qtd_proposicoes_autor_principal, 0) as qtd_proposicoes_autor_principal,
        coalesce(p.qtd_proposicoes_total, 0) as qtd_proposicoes_total,
        coalesce(p.soma_peso_autoria_fracionado, 0::numeric(10, 4)) as soma_peso_autoria_fracionado,
        coalesce(v.qtd_votos_nominais_registrados, 0) as qtd_votos_nominais_registrados,
        coalesce(v.qtd_votos_efetivos, 0) as qtd_votos_efetivos,
        coalesce(tv.total_votacoes_nominais_ano, 0) as total_votacoes_nominais_ano
    from deputado_anos da
    inner join {{ ref('dim_deputado') }} dep on dep.sk_deputado = da.sk_deputado
    left join ceap_agg c on c.ano = da.ano and c.sk_deputado = da.sk_deputado
    left join prop_agg p on p.ano = da.ano and p.sk_deputado = da.sk_deputado
    left join votos_agg v on v.ano = da.ano and v.sk_deputado = da.sk_deputado
    left join total_votacoes_ano tv on tv.ano = da.ano
    where dep.is_lideranca_sentinel = false
      and da.ano is not null
),

mediana_camara as (
    select
        ano,
        round((percentile_cont(0.50) within group (order by total_gasto_liquido_brl))::numeric, 2) as mediana_camara_ano
    from base
    where total_gasto_liquido_brl > 0
    group by ano
),

mediana_partido as (
    select
        ano,
        sigla_partido,
        round((percentile_cont(0.50) within group (order by total_gasto_liquido_brl))::numeric, 2) as mediana_partido_ano
    from base
    where total_gasto_liquido_brl > 0
    group by ano, sigla_partido
),

mediana_uf as (
    select
        ano,
        uf_eleicao,
        round((percentile_cont(0.50) within group (order by total_gasto_liquido_brl))::numeric, 2) as mediana_uf_ano
    from base
    where total_gasto_liquido_brl > 0
    group by ano, uf_eleicao
)

select
    {{ surrogate_key(['b.ano', 'b.sk_deputado']) }} as sk_perfil,
    b.ano,
    b.sk_deputado,
    b.id_deputado,
    b.nome_parlamentar,
    b.sigla_partido,
    b.uf_eleicao,
    b.nome_uf_eleicao,
    b.regiao_eleicao,
    b.sexo,
    b.escolaridade,
    b.situacao,
    b.url_foto,
    b.total_gasto_liquido_brl,
    b.total_glosa_brl,
    b.qtd_documentos,
    b.qtd_estornos,
    b.meses_com_gasto,
    b.ticket_medio_documento_brl,
    b.teto_ceap_mensal_uf,
    b.teto_ceap_anual_estimado_uf,
    case
        when b.teto_ceap_anual_estimado_uf > 0
            then round((b.total_gasto_liquido_brl / b.teto_ceap_anual_estimado_uf * 100.0)::numeric, 2)
        else null
    end as pct_uso_teto_anual_estimado,
    mc.mediana_camara_ano,
    mp.mediana_partido_ano,
    mu.mediana_uf_ano,
    case
        when mc.mediana_camara_ano > 0
            then round(((b.total_gasto_liquido_brl - mc.mediana_camara_ano) / mc.mediana_camara_ano * 100.0)::numeric, 2)
        else null
    end as desvio_vs_mediana_camara_pct,
    rank() over (partition by b.ano order by b.total_gasto_liquido_brl desc) as ranking_gasto_camara,
    rank() over (partition by b.ano, b.uf_eleicao order by b.total_gasto_liquido_brl desc) as ranking_gasto_uf,
    rank() over (partition by b.ano, b.sigla_partido order by b.total_gasto_liquido_brl desc) as ranking_gasto_partido,
    b.qtd_proposicoes_autor_principal,
    b.qtd_proposicoes_total,
    b.soma_peso_autoria_fracionado,
    b.qtd_votos_nominais_registrados,
    b.qtd_votos_efetivos,
    b.total_votacoes_nominais_ano,
    case
        when b.total_votacoes_nominais_ano > 0
            then round((b.qtd_votos_nominais_registrados::numeric / b.total_votacoes_nominais_ano * 100.0)::numeric, 2)
        else 0::numeric(6, 2)
    end as taxa_participacao_votacoes_pct
from base b
left join mediana_camara mc on mc.ano = b.ano
left join mediana_partido mp on mp.ano = b.ano and mp.sigla_partido = b.sigla_partido
left join mediana_uf mu on mu.ano = b.ano and mu.uf_eleicao = b.uf_eleicao
