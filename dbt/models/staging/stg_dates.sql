{{
    config(
        materialized='view',
        tags=['staging', 'date']
    )
}}

-- Generate date dimension from start to end date
with bounds as (
    select
        '{{ var("date_dim_start") }}'::date as start_date,
        '{{ var("date_dim_end") }}'::date as end_date
),

date_series as (
    select generate_series(start_date, end_date, interval '1 day')::date as date_value
    from bounds
),

date_enriched as (
    select
        date_value,
        to_char(date_value, 'YYYYMMDD')::int as date_key,
        extract(year from date_value)::int as year,
        extract(month from date_value)::int as month,
        extract(quarter from date_value)::int as quarter,
        extract(day from date_value)::int as day_of_month,
        extract(dow from date_value)::int as day_of_week,  -- 0=Sunday
        case extract(dow from date_value)
            when 0 then 7  -- Sunday = 7
            else extract(dow from date_value)::int
        end as day_of_week_monday,  -- 1=Monday
        extract(week from date_value)::int as week_of_year,
        extract(day from date_value - interval '1 month' + interval '1 month' - interval '1 day')::int as days_in_month,
        case when extract(dow from date_value) in (0, 6) then true else false end as is_weekend,
        to_char(date_value, 'Month') as month_name,
        to_char(date_value, 'Mon') as month_name_short,
        case when extract(month from date_value) in (12, 1, 2) then 'Winter'
             when extract(month from date_value) in (3, 4, 5) then 'Spring'
             when extract(month from date_value) in (6, 7, 8) then 'Summer'
             else 'Fall' end as season,
        -- Fiscal year (assuming Oct-Sep)
        case
            when extract(month from date_value) >= 10
            then extract(year from date_value)::int + 1
            else extract(year from date_value)::int
        end as fiscal_year,
        case
            when extract(month from date_value) >= 10
            then extract(month from date_value)::int - 9
            else extract(month from date_value)::int + 3
        end as fiscal_month
    from date_series
)

select * from date_enriched