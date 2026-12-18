-- Teste singular SCD Type 2:
-- Garante que cada id_deputado possui exatamente 1 versão ativa (is_current = true) em dim_deputado.

select
    id_deputado,
    count(*) as active_versions
from {{ ref('dim_deputado') }}
where is_current = true
group by id_deputado
having count(*) <> 1
