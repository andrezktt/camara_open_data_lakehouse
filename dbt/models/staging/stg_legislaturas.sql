select
    cast(id_legislatura as integer) as id_legislatura,
    cast(data_inicio as date) as data_inicio,
    cast(data_fim as date) as data_fim,
    uri,
    silver_processed_at
from {{ source('silver_staging', 'legislaturas') }}
