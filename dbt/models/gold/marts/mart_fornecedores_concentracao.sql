{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_concentracao'], 'unique': True},
            {'columns': ['ano', 'sk_deputado'], 'unique': True},
            {'columns': ['indice_hhi']}
        ]
    )
}}

with gastos_por_fornecedor as (
    select
        f.ano,
        f.sk_deputado,
        f.sk_fornecedor,
        sum(f.valor_liquido) as gasto_fornecedor_brl,
        count(*) as qtd_notas_fornecedor,
        count(distinct f.mes) as meses_recorrencia
    from {{ ref('fct_despesas_ceap') }} f
    inner join {{ ref('dim_deputado') }} dep on dep.sk_deputado = f.sk_deputado
    where dep.is_lideranca_sentinel = false
      and f.valor_liquido > 0
    group by f.ano, f.sk_deputado, f.sk_fornecedor
),

totais_deputado as (
    select
        ano,
        sk_deputado,
        sum(gasto_fornecedor_brl) as total_gasto_positivo_brl,
        count(*) as qtd_fornecedores_distintos
    from gastos_por_fornecedor
    group by ano, sk_deputado
),

ranked as (
    select
        g.ano,
        g.sk_deputado,
        g.sk_fornecedor,
        forn.nome_fornecedor_padronizado,
        g.gasto_fornecedor_brl,
        g.meses_recorrencia,
        t.total_gasto_positivo_brl,
        t.qtd_fornecedores_distintos,
        (g.gasto_fornecedor_brl / nullif(t.total_gasto_positivo_brl, 0)) * 100.0 as share_pct,
        row_number() over (
            partition by g.ano, g.sk_deputado
            order by g.gasto_fornecedor_brl desc, g.sk_fornecedor asc
        ) as rn
    from gastos_por_fornecedor g
    inner join totais_deputado t
        on t.ano = g.ano
       and t.sk_deputado = g.sk_deputado
    inner join {{ ref('dim_fornecedor') }} forn on forn.sk_fornecedor = g.sk_fornecedor
)

select
    {{ surrogate_key(['r.ano', 'r.sk_deputado']) }} as sk_concentracao,
    r.ano,
    r.sk_deputado,
    dep.id_deputado,
    dep.nome_parlamentar,
    dep.sigla_partido,
    dep.uf_eleicao,
    dep.regiao_eleicao,
    round(max(r.total_gasto_positivo_brl)::numeric, 2) as total_gasto_ceap_brl,
    max(r.qtd_fornecedores_distintos) as qtd_fornecedores_distintos,
    round(coalesce(max(case when r.rn = 1 then r.share_pct end), 0)::numeric, 2) as share_top1_fornecedor_pct,
    round(coalesce(sum(case when r.rn <= 5 then r.share_pct else 0 end), 0)::numeric, 2) as share_top5_fornecedores_pct,
    round(least(10000.0, sum(power(r.share_pct, 2)))::numeric, 2) as indice_hhi,
    max(case when r.rn = 1 then r.nome_fornecedor_padronizado end) as nome_top1_fornecedor,
    max(case when r.rn = 1 then r.meses_recorrencia end) as meses_recorrencia_top1
from ranked r
inner join {{ ref('dim_deputado') }} dep on dep.sk_deputado = r.sk_deputado
group by
    r.ano,
    r.sk_deputado,
    dep.id_deputado,
    dep.nome_parlamentar,
    dep.sigla_partido,
    dep.uf_eleicao,
    dep.regiao_eleicao
