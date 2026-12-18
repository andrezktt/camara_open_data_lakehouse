{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_despesa'], 'unique': True},
            {'columns': ['ano_mes', 'sk_categoria_despesa']},
            {'columns': ['is_outlier_iqr']},
            {'columns': ['is_outlier_severo']}
        ]
    )
}}

with despesas_positivas as (
    select
        f.sk_despesa,
        f.ano,
        f.mes,
        f.ano_mes,
        f.sk_deputado,
        f.sk_partido,
        f.sk_fornecedor,
        f.sk_categoria_despesa,
        f.cod_documento,
        f.valor_liquido,
        f.is_lideranca_partidaria,
        f.url_documento
    from {{ ref('fct_despesas_ceap') }} f
    where f.is_estorno = false
      and f.valor_liquido > 0
),

stats_grupo as (
    select
        ano_mes,
        sk_categoria_despesa,
        count(*) as qtd_lancamentos_grupo,
        round(avg(valor_liquido)::numeric, 2) as media_categoria,
        round((percentile_cont(0.25) within group (order by valor_liquido))::numeric, 2) as q1_categoria,
        round((percentile_cont(0.50) within group (order by valor_liquido))::numeric, 2) as mediana_categoria_p50,
        round((percentile_cont(0.75) within group (order by valor_liquido))::numeric, 2) as q3_categoria,
        round((percentile_cont(0.95) within group (order by valor_liquido))::numeric, 2) as p95_categoria
    from despesas_positivas
    group by ano_mes, sk_categoria_despesa
),

mad_grupo as (
    select
        d.ano_mes,
        d.sk_categoria_despesa,
        round(
            (percentile_cont(0.50) within group (order by abs(d.valor_liquido - s.mediana_categoria_p50)))::numeric,
            2
        ) as mad_categoria
    from despesas_positivas d
    inner join stats_grupo s
        on s.ano_mes = d.ano_mes
       and s.sk_categoria_despesa = d.sk_categoria_despesa
    group by d.ano_mes, d.sk_categoria_despesa
),

scored as (
    select
        d.sk_despesa,
        d.ano,
        d.mes,
        d.ano_mes,
        d.sk_deputado,
        dep.id_deputado,
        dep.nome_parlamentar,
        dep.uf_eleicao,
        par.sigla_partido,
        d.sk_fornecedor,
        forn.nome_fornecedor_padronizado,
        forn.tipo_pessoa as tipo_pessoa_fornecedor,
        d.sk_categoria_despesa,
        cat.tipo_despesa,
        cat.macro_categoria,
        d.cod_documento,
        d.valor_liquido,
        s.qtd_lancamentos_grupo,
        s.media_categoria,
        s.mediana_categoria_p50,
        s.q1_categoria,
        s.q3_categoria,
        s.p95_categoria,
        (s.q3_categoria - s.q1_categoria) as iqr_categoria,
        m.mad_categoria,
        case
            when m.mad_categoria > 0
                then round((0.6745 * (d.valor_liquido - s.mediana_categoria_p50) / m.mad_categoria)::numeric, 3)
            else 0::numeric(10, 3)
        end as zscore_robusto_mad,
        d.is_lideranca_partidaria,
        d.url_documento
    from despesas_positivas d
    inner join stats_grupo s
        on s.ano_mes = d.ano_mes
       and s.sk_categoria_despesa = d.sk_categoria_despesa
    inner join mad_grupo m
        on m.ano_mes = d.ano_mes
       and m.sk_categoria_despesa = d.sk_categoria_despesa
    inner join {{ ref('dim_deputado') }} dep on dep.sk_deputado = d.sk_deputado
    inner join {{ ref('dim_partido') }} par on par.sk_partido = d.sk_partido
    inner join {{ ref('dim_fornecedor') }} forn on forn.sk_fornecedor = d.sk_fornecedor
    inner join {{ ref('dim_categoria_despesa') }} cat on cat.sk_categoria_despesa = d.sk_categoria_despesa
)

select
    *,
    (qtd_lancamentos_grupo >= 10 and iqr_categoria > 0 and valor_liquido > (q3_categoria + 1.5 * iqr_categoria)) as is_outlier_iqr,
    (
        qtd_lancamentos_grupo >= 10
        and (
            (iqr_categoria > 0 and valor_liquido > (q3_categoria + 3.0 * iqr_categoria))
            or (abs(zscore_robusto_mad) > 3.5 and valor_liquido > p95_categoria)
        )
    ) as is_outlier_severo
from scored
