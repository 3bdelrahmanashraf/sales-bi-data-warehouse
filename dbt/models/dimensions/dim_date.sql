{{
    config(
        materialized='table',
        tags=['dimensions', 'date']
    )
}}

with staging as (
    select * from {{ ref('stg_dates') }}
)

select
    date_key,
    date_value,
    year,
    month,
    quarter,
    day_of_month,
    day_of_week,
    day_of_week_monday,
    week_of_year,
    days_in_month,
    is_weekend,
    month_name,
    month_name_short,
    season,
    fiscal_year,
    fiscal_month,
    current_timestamp as created_at,
    current_timestamp as updated_at
from staging