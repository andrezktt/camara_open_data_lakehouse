{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['sk_tempo'], 'unique': True},
            {'columns': ['data_calendario']},
            {'columns': ['ano_mes']}
        ]
    )
}}

with date_spine as (
    select generate_series(
        date '2015-01-01',
        date '2028-12-31',
        interval '1 day'
    )::date as data_calendario
),

calendar_rows as (
    select
        cast(to_char(data_calendario, 'YYYYMMDD') as integer) as sk_tempo,
        data_calendario,
        extract(year from data_calendario)::integer as ano,
        extract(quarter from data_calendario)::integer as trimestre,
        extract(month from data_calendario)::integer as mes,
        case extract(month from data_calendario)::integer
            when 1 then 'Janeiro'
            when 2 then 'Fevereiro'
            when 3 then 'Março'
            when 4 then 'Abril'
            when 5 then 'Maio'
            when 6 then 'Junho'
            when 7 then 'Julho'
            when 8 then 'Agosto'
            when 9 then 'Setembro'
            when 10 then 'Outubro'
            when 11 then 'Novembro'
            when 12 then 'Dezembro'
        end as nome_mes,
        to_char(data_calendario, 'YYYY-MM') as ano_mes,
        extract(isodow from data_calendario)::integer as dia_semana_num,
        extract(isodow from data_calendario)::integer in (6, 7) as is_fim_de_semana,
        (extract(year from data_calendario)::integer % 2 = 0) as is_ano_eleitoral,
        case
            when data_calendario between date '2015-02-01' and date '2019-01-31' then 55
            when data_calendario between date '2019-02-01' and date '2023-01-31' then 56
            when data_calendario between date '2023-02-01' and date '2027-01-31' then 57
            when data_calendario >= date '2027-02-01' then 58
            else -1
        end as id_legislatura_vigente
    from date_spine
),

sentinel as (
    select
        -1 as sk_tempo,
        cast(null as date) as data_calendario,
        cast(null as integer) as ano,
        cast(null as integer) as trimestre,
        cast(null as integer) as mes,
        'Não informado' as nome_mes,
        'NAO_INFORMADO' as ano_mes,
        cast(null as integer) as dia_semana_num,
        false as is_fim_de_semana,
        false as is_ano_eleitoral,
        -1 as id_legislatura_vigente
)

select * from calendar_rows
union all
select * from sentinel
