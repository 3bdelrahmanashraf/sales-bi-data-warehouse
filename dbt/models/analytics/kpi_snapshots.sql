{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='kpi_snapshot_key',
        tags=['analytics', 'kpi'],
        merge_exclude_columns=['calculated_at']
    )
}}

with max_date as (
    {% if is_incremental() %}
    select max(order_date)::date as max_dt from {{ ref('fact_sales') }}
    {% else %}
    select null::date as max_dt
    {% endif %}
),
daily_kpis as (
    select
        -- Date dimension
        d.date_key,
        d.year,
        d.month,
        d.quarter,
        d.week_of_year,
        d.day_of_week_monday as day_of_week,

        -- Revenue KPIs
        sum(f.sales_amount) as total_revenue,
        count(distinct f.transaction_number) as total_transactions,
        round(sum(f.sales_amount) / nullif(count(distinct f.transaction_number), 0), 2) as avg_order_value,
        round(sum(f.sales_amount) / nullif(count(distinct f.customer_key), 0), 2) as revenue_per_customer,
        round(sum(f.sales_amount) / nullif(count(distinct f.product_key), 0), 2) as revenue_per_product,

        -- Sales KPIs
        sum(f.quantity) as total_units_sold,
        count(distinct f.transaction_number) as transactions_count,
        round(sum(f.quantity) / nullif(count(distinct f.transaction_number), 0), 2) as avg_items_per_transaction,
        round(sum(f.sales_amount) / nullif(count(distinct f.store_key), 0), 2) as sales_per_store,

        -- Profitability KPIs
        sum(f.profit_amount) as total_profit,
        round(sum(f.profit_amount) / nullif(sum(f.sales_amount), 0) * 100, 2) as gross_margin_pct,
        round(sum(f.profit_amount) / nullif(count(distinct f.transaction_number), 0), 2) as profit_per_transaction,
        round(sum(f.profit_amount) / nullif(count(distinct f.customer_key), 0), 2) as profit_per_customer,

        -- Customer KPIs (requires customer analytics)
        count(distinct f.customer_key) as unique_customers,
        round(count(distinct case when f.promotion_key != -1 then f.customer_key end) * 100.0 / nullif(count(distinct f.customer_key), 0), 2) as promo_customer_pct,

        -- Metadata
        current_timestamp as calculated_at,
        'daily' as granularity,
        md5(concat(d.date_key, '_daily')) as kpi_snapshot_key

    from {{ ref('fact_sales') }} f
    left join {{ ref('dim_date') }} d on f.date_key = d.date_key
    cross join max_date md
    {% if is_incremental() %}
    where f.order_date::date >= md.max_dt - interval '7 days'
    {% endif %}
    group by d.date_key, d.year, d.month, d.quarter, d.week_of_year, d.day_of_week_monday
)

select * from daily_kpis