-- Teste singular de reconciliação contábil e volumétrica:
-- Garante que 100% dos registros e do valor líquido BRL de silver_staging.despesas_ceap
-- estão refletidos sem perdas nem duplicações em gold.fct_despesas_ceap.

with silver_totals as (
    select
        count(*) as silver_rows,
        coalesce(round(sum(valor_liquido)::numeric, 2), 0) as silver_total_brl
    from {{ source('silver_staging', 'despesas_ceap') }}
),

gold_totals as (
    select
        count(*) as gold_rows,
        coalesce(round(sum(valor_liquido)::numeric, 2), 0) as gold_total_brl
    from {{ ref('fct_despesas_ceap') }}
)

select
    s.silver_rows,
    g.gold_rows,
    s.silver_total_brl,
    g.gold_total_brl,
    abs(s.silver_total_brl - g.gold_total_brl) as diff_brl
from silver_totals s
cross join gold_totals g
where s.silver_rows <> g.gold_rows
   or abs(s.silver_total_brl - g.gold_total_brl) >= 0.01
