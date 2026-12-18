select
    trim(id_votacao) as id_votacao,
    cast(id_deputado as integer) as id_deputado,
    cast(id_legislatura as integer) as id_legislatura,
    trim(nome_deputado) as nome_deputado,
    coalesce(nullif(upper(trim(sigla_partido)), ''), 'NAO_INFORMADO') as sigla_partido,
    upper(trim(sigla_uf)) as sigla_uf,
    data_hora_voto,
    coalesce(nullif(trim(tipo_voto), ''), 'Não informado') as tipo_voto,
    cast(is_voto_efetivo as boolean) as is_voto_efetivo,
    silver_processed_at
from {{ source('silver_staging', 'votacoes_votos') }}
