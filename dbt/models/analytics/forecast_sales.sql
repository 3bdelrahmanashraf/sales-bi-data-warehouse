{{
    config(
        materialized='table',
        tags=['analytics', 'forecasting'],
        persist_docs={'relation': true, 'columns': true}
    )
}}

with historical_sales as (
    select
        d.date_key,
        d.date_value,
        d.year,
        d.month,
        d.quarter,
        d.week_of_year,
        sum(f.sales_amount) as total_sales,
        sum(f.quantity) as total_quantity,
        count(distinct f.transaction_number) as transactions,
        count(distinct f.customer_key) as unique_customers
    from {{ ref('fact_sales') }} f
    join {{ ref('dim_date') }} d on f.date_key = d.date_key
    group by d.date_key, d.date_value, d.year, d.month, d.quarter, d.week_of_year
),

-- Simple moving average forecast
moving_avg_forecast as (
    select
        d.date_key,
        d.date_value,
        d.year,
        d.month,
        d.quarter,
        -- 7-day moving average
        avg(total_sales) over (order by d.date_value rows between 6 preceding and current row) as ma_7,
        -- 30-day moving average
        avg(total_sales) over (order by d.date_value rows between 29 preceding and current row) as ma_30,
        -- 7-day exponential moving average
        total_sales * 0.2 + 0.8 * lag(total_sales * 0.2 + 0.8 * lag(total_sales * 0.2 + 0.8 * lag(total_sales * 0.2 + 0.8 * lag(total_sales * 0.2))) over (order by d.date_value)) as ema_7
    from historical_sales
),

-- Seasonal naive forecast (same period last year)
seasonal_naive as (
    select
        d1.date_key,
        d1.date_value,
        d1.year,
        d1.month,
        d1.quarter,
        d1.total_sales as actual_sales,
        d2.total_sales as seasonal_forecast,
        d1.total_sales - d2.total_sales as forecast_error,
        abs(d1.total_sales - d2.total_sales) / nullif(d1.total_sales, 0) * 100 as ape
    from historical_sales d1
    left join historical_sales d2
        on d1.date_value = d2.date_value + interval '1 year'
),

-- Exponential smoothing forecast (simplified)
exp_smoothing as (
    select
        date_key,
        date_value,
        year,
        month,
        quarter,
        total_sales as actual_sales,
        -- Simple exponential smoothing alpha=0.3
        sum(total_sales) over (order by date_key rows between unbounded preceding and current row) * 0.3
            + 0.7 * lag(sum(total_sales) over (order by date_key rows between unbounded preceding and current row) * 0.3) over (order by date_key) as ses_forecast
    from historical_sales
)

-- Final forecast output (last 90 days actual + 30 day forecast)
select
    d.date_key,
    d.date_value,
    d.year,
    d.month,
    d.quarter,
    -- Actual
    hs.total_sales as actual_sales,
    hs.total_quantity as actual_quantity,
    -- Forecasts
    ma.ma_7,
    ma.ma_30,
    sn.seasonal_forecast,
    es.ses_forecast,
    -- Error metrics (for historical period)
    sn.forecast_error,
    sn.ape as absolute_percentage_error,
    -- Metadata
    current_timestamp as generated_at,
    'moving_average_7' as primary_model
from historical_sales hs
left join moving_avg_forecast ma on hs.date_key = ma.date_key
left join seasonal_naive sn on hs.date_key = sn.date_key
left join exp_smoothing es on hs.date_key = es.date_key
order by d.date_key