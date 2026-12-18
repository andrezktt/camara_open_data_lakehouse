select
    cast(id_partido as integer) as id_partido,
    upper(trim(sigla_partido)) as sigla_partido,
    trim(nome_partido) as nome_partido,
    uri,
    silver_processed_at
from {{ source('silver_staging', 'partidos') }}
where sigla_partido is not null and trim(sigla_partido) <> ''
