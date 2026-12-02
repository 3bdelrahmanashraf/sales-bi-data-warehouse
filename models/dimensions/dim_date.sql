{{ config(
    materialized='table',
    tags=['dimension'],
    indexes=[
      {'columns': ['year', 'month'], 'unique': false},
      {'columns': ['fiscal_year', 'fiscal_quarter'], 'unique': false}
    ]
) }}

/*
    Date Dimension with fiscal calendar support
    Generates dates from var('start_date') to var('end_date')
    Fiscal year starts in October (month 10)
*/

{% set start_date = var('start_date', '2020-01-01') %}
{% set end_date = var('end_date', '2035-12-31') %}
{% set fiscal_start_month = var('fiscal_year_start_month', 10) %}

with date_spine as (
    {{ dbt_utils.date_spine(
        datepart="day",
        start_date="cast('{{ start_date }}' as date)",
        end_date="cast('{{ end_date }}' as date)"
    ) }}
),

date_calculations as (
    select
        date_day as full_date,
        -- Surrogate key in YYYYMMDD format
        cast(to_char(date_day, 'YYYYMMDD') as integer) as date_key,

        -- Calendar attributes
        to_char(date_day, 'Day') as day_name,
        extract(dow from date_day)::int + 1 as day_of_week,  -- 1=Sunday, 7=Saturday
        extract(day from date_day)::int as day_of_month,
        extract(doy from date_day)::int as day_of_year,
        extract(week from date_day)::int as week_of_year,
        extract(month from date_day)::int as month,
        to_char(date_day, 'Month') as month_name,
        extract(quarter from date_day)::int as quarter,
        extract(year from date_day)::int as year,

        -- Weekend flag (Saturday=6, Sunday=0 in PostgreSQL)
        case when extract(dow from date_day) in (0, 6) then true else false end as is_weekend,

        -- Holiday flag (placeholder - would join to holiday table)
        false as is_holiday,

        -- Fiscal calendar (starts in October)
        case
            when extract(month from date_day) >= {{ fiscal_start_month }}
            then extract(year from date_day)::int + 1
            else extract(year from date_day)::int
        end as fiscal_year,

        -- Fiscal quarter (Q1 = Oct-Dec)
        case
            when extract(month from date_day) in (10, 11, 12) then 1
            when extract(month from date_day) in (1, 2, 3) then 2
            when extract(month from date_day) in (4, 5, 6) then 3
            when extract(month from date_day) in (7, 8, 9) then 4
        end as fiscal_quarter,

        -- Fiscal month (1=October, 12=September)
        case
            when extract(month from date_day) >= {{ fiscal_start_month }}
            then extract(month from date_day)::int - {{ fiscal_start_month }} + 1
            else extract(month from date_day)::int + 12 - {{ fiscal_start_month }} + 1
        end as fiscal_month,

        -- Day of fiscal year
        case
            when extract(month from date_day) >= {{ fiscal_start_month }}
            then extract(doy from date_day)::int - extract(doy from make_date(extract(year from date_day)::int, {{ fiscal_start_month }}, 1))::int + 1
            else extract(doy from date_day)::int + extract(doy from make_date(extract(year from date_day)::int, 12, 31))::int - extract(doy from make_date(extract(year from date_day)::int, {{ fiscal_start_month }}, 1))::int + 1
        end as day_of_fiscal_year
    from date_spine
)

select
    date_key,
    full_date,
    trim(day_name) as day_name,
    day_of_week,
    day_of_month,
    day_of_year,
    week_of_year,
    month,
    trim(month_name) as month_name,
    quarter,
    year,
    is_weekend,
    is_holiday,
    fiscal_year,
    fiscal_quarter,
    fiscal_month,
    day_of_fiscal_year
from date_calculations
order by full_date