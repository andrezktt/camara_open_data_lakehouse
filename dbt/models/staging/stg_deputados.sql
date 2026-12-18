select
    cast(id_deputado as integer) as id_deputado,
    cast(id_legislatura as integer) as id_legislatura,
    trim(nome_parlamentar) as nome_parlamentar,
    trim(nome_civil) as nome_civil,
    upper(trim(sexo)) as sexo,
    cast(data_nascimento as date) as data_nascimento,
    trim(escolaridade) as escolaridade,
    upper(trim(uf_nascimento)) as uf_nascimento,
    trim(municipio_nascimento) as municipio_nascimento,
    upper(trim(uf_eleicao)) as uf_eleicao,
    coalesce(nullif(upper(trim(sigla_partido)), ''), 'NAO_INFORMADO') as sigla_partido,
    coalesce(nullif(trim(situacao), ''), 'Não informado') as situacao,
    coalesce(nullif(trim(condicao_eleitoral), ''), 'Não informado') as condicao_eleitoral,
    email,
    url_foto,
    cast(has_detalhe_cadastral as boolean) as has_detalhe_cadastral,
    silver_processed_at
from {{ source('silver_staging', 'deputados') }}
