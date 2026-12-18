{% snapshot snap_deputado %}

{{
    config(
        target_schema='dbt_snapshots',
        unique_key='id_deputado',
        strategy='check',
        check_cols=[
            'nome_parlamentar',
            'sigla_partido',
            'uf_eleicao',
            'situacao',
            'condicao_eleitoral'
        ],
        invalidate_hard_deletes=True
    )
}}

select
    id_deputado,
    id_legislatura,
    nome_parlamentar,
    nome_civil,
    sexo,
    data_nascimento,
    escolaridade,
    uf_nascimento,
    municipio_nascimento,
    uf_eleicao,
    sigla_partido,
    situacao,
    condicao_eleitoral,
    email,
    url_foto,
    has_detalhe_cadastral
from {{ ref('stg_deputados') }}

{% endsnapshot %}
