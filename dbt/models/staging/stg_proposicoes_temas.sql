select
    cast(id_proposicao as bigint) as id_proposicao,
    cast(cod_tema as integer) as cod_tema,
    trim(tema) as tema,
    cast(relevancia as integer) as relevancia,
    silver_processed_at
from {{ source('silver_staging', 'proposicoes_temas') }}
