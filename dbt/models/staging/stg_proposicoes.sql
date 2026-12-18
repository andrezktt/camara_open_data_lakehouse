select
    cast(id_proposicao as bigint) as id_proposicao,
    coalesce(nullif(upper(trim(sigla_tipo)), ''), 'OUTROS') as sigla_tipo,
    cast(cod_tipo as integer) as cod_tipo,
    cast(numero as bigint) as numero,
    cast(ano as integer) as ano,
    trim(ementa) as ementa,
    cast(data_apresentacao as date) as data_apresentacao,
    coalesce(nullif(trim(status_tramitacao), ''), 'Não informado') as status_tramitacao,
    upper(trim(sigla_orgao_status)) as sigla_orgao_status,
    data_hora_status,
    url_inteiro_teor,
    cast(is_tipo_principal as boolean) as is_tipo_principal,
    silver_processed_at
from {{ source('silver_staging', 'proposicoes') }}
