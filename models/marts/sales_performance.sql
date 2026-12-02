{{ config(
    materialized='table',
    tags=['mart', 'sales'],
    indexes=[
      {'columns': ['date_key'], 'unique': false},
      {'columns': ['store_key'], 'unique': false},
      {'columns': ['product_key'], 'unique': false},
      {'columns': ['customer_key'], 'unique': false}
    ]
) }}

/*
    Sales Performance Mart
    Daily, Weekly, Monthly sales aggregations
    By: product, store, region, customer_segment, promotion
    Measures: revenue, units, transactions, avg_order_value, profit, margin
    YoY, QoQ, MoM, WoW growth calculations
*/

with daily_sales as (
    select
        fs.date_key,
        fs.store_key,
        fs.product_key,
        fs.customer_key,
        fs.promotion_key,
        sum(fs.quantity) as total_quantity,
        sum(fs.sales_amount) as total_sales,
        sum(fs.cost_amount) as total_cost,
        sum(fs.profit_amount) as total_profit,
        count(distinct fs.transaction_number) as total_transactions,
        count(distinct fs.customer_key) as unique_customers,
        avg(fs.sales_amount) as avg_order_value,
        case
            when sum(fs.sales_amount) != 0
            then round((sum(fs.profit_amount) / sum(fs.sales_amount)) * 100, 2)
            else 0
        end as profit_margin_pct
    from {{ ref('fact_sales') }} fs
    {% if is_incremental() %}
    where fs.date_key > (select max(date_key) from {{ this }})
    {% endif %}
    group by fs.date_key, fs.store_key, fs.product_key, fs.customer_key, fs.promotion_key
),

enriched as (
    select
        ds.*,
        -- Date attributes
        dd.year,
        dd.month,
        dd.month_name,
        dd.quarter,
        dd.fiscal_year,
        dd.fiscal_quarter,
        dd.fiscal_month,
        dd.is_weekend,
        -- Store attributes
        dsto.store_name,
        dsto.region,
        dsto.country,
        dsto.city,
        dsto.store_type,
        -- Product attributes
        dp.product_name,
        dp.category,
        dp.subcategory,
        dp.brand,
        -- Customer attributes
        dc.segment as customer_segment,
        dc.tier as customer_tier,
        -- Promotion attributes
        dpr.promotion_name,
        dpr.promotion_type
    from daily_sales ds
    left join {{ ref('dim_date') }} dd
        on ds.date_key = dd.date_key
    left join {{ ref('dim_store') }} dsto
        on ds.store_key = dsto.store_key
    left join {{ ref('dim_product') }} dp
        on ds.product_key = dp.product_key
    left join {{ ref('dim_customer') }} dc
        on ds.customer_key = dc.customer_key
        and dc.is_current = true
    left join {{ ref('dim_promotion') }} dpr
        on ds.promotion_key = dpr.promotion_key
)

select * from enriched