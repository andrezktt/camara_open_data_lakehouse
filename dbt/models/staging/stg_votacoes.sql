select
    trim(id_votacao) as id_votacao,
    cast(data_votacao as date) as data_votacao,
    data_hora_registro,
    coalesce(nullif(upper(trim(sigla_orgao)), ''), 'NI') as sigla_orgao,
    cast(aprovacao as integer) as aprovacao,
    coalesce(cast(votos_sim as integer), 0) as votos_sim,
    coalesce(cast(votos_nao as integer), 0) as votos_nao,
    coalesce(cast(votos_outros as integer), 0) as votos_outros,
    trim(descricao) as descricao,
    cast(id_proposicao_principal as bigint) as id_proposicao_principal,
    silver_processed_at
from {{ source('silver_staging', 'votacoes') }}
