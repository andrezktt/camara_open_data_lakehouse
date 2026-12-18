select
    cast(id_proposicao as bigint) as id_proposicao,
    cast(id_deputado_autor as integer) as id_deputado_autor,
    cast(cod_tipo_autor as integer) as cod_tipo_autor,
    trim(tipo_autor) as tipo_autor,
    trim(nome_autor) as nome_autor,
    coalesce(nullif(upper(trim(sigla_partido_autor)), ''), 'NAO_INFORMADO') as sigla_partido_autor,
    upper(trim(sigla_uf_autor)) as sigla_uf_autor,
    cast(ordem_assinatura as integer) as ordem_assinatura,
    cast(proponente as integer) as proponente,
    cast(is_deputado as boolean) as is_deputado,
    silver_processed_at
from {{ source('silver_staging', 'proposicoes_autores') }}
