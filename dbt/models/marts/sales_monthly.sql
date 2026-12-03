{{
    config(
        materialized='table',
        tags=['marts', 'sales', 'monthly'],
        persist_docs={'relation': true, 'columns': true}
    )
}}

with sales as (
    select * from {{ ref('fact_sales') }}
),

date as (
    select date_key, date_value, year, month, quarter
    from {{ ref('dim_date') }}
),

customer as (
    select customer_key, segment, tier, country, acquisition_channel, acquisition_date
    from {{ ref('dim_customer') }}
    where is_current = true
),

product as (
    select product_key, category, subcategory, brand, unit_cost, unit_price
    from {{ ref('dim_product') }}
    where is_current = true
),

store as (
    select store_key, region, store_type, store_name
    from {{ ref('dim_store') }}
    where is_current = true
),

promotion as (
    select promotion_key, promotion_type, promotion_name
    from {{ ref('dim_promotion') }}
    where is_current = true
)

select
    d.year,
    d.month,
    d.quarter,
    date_trunc('month', min(d.date_value)::date) as month_start_date,

    -- Core metrics
    count(distinct f.transaction_number) as total_transactions,
    sum(f.quantity) as total_quantity,
    sum(f.sales_amount) as total_sales_amount,
    sum(f.cost_amount) as total_cost_amount,
    sum(f.profit_amount) as total_profit_amount,
    round(avg(f.profit_margin_pct), 2) as avg_profit_margin_pct,
    sum(f.discount_amount) as total_discount_amount,

    -- Customer metrics
    count(distinct f.customer_key) as unique_customers,
    count(distinct case when c.acquisition_channel = 'Website' then f.customer_key end) as web_customers,
    count(distinct case when c.acquisition_channel = 'Referral' then f.customer_key end) as referral_customers,
    count(distinct case when c.acquisition_channel = 'Social' then f.customer_key end) as social_customers,
    count(distinct case when c.acquisition_channel = 'Email' then f.customer_key end) as email_customers,

    -- New vs returning customers
    count(distinct case when date_trunc('month', f.order_date::date) = date_trunc('month', c.acquisition_date::date) then f.customer_key end) as new_customers,
    count(distinct case when date_trunc('month', f.order_date::date) > date_trunc('month', c.acquisition_date::date) then f.customer_key end) as returning_customers,

    -- Product metrics
    count(distinct f.product_key) as unique_products,
    count(distinct case when p.category = 'Electronics' then f.product_key end) as electronics_products,
    count(distinct case when p.category = 'Clothing' then f.product_key end) as clothing_products,

    -- Store metrics
    count(distinct f.store_key) as active_stores,

    -- Promotion metrics
    count(distinct case when f.promotion_key != {{ var('unknown_member_key') }} then f.promotion_key end) as active_promotions,
    sum(case when f.promotion_key != {{ var('unknown_member_key') }} then f.discount_amount else 0 end) as promo_discount_amount,
    round(sum(case when f.promotion_key != {{ var('unknown_member_key') }} then f.sales_amount else 0 end) / nullif(sum(f.sales_amount), 0) * 100, 2) as promo_sales_pct,

    -- Derived
    round(sum(f.sales_amount) / nullif(count(distinct f.transaction_number), 0), 2) as avg_transaction_value,
    round(sum(f.quantity) / nullif(count(distinct f.transaction_number), 0), 2) as avg_items_per_transaction,
    round(sum(f.profit_amount) / nullif(sum(f.sales_amount), 0) * 100, 2) as overall_profit_margin_pct,

    -- MoM growth (requires previous month)
    lag(sum(f.sales_amount)) over (order by d.year, d.month) as prev_month_sales,

    current_timestamp as refreshed_at
from sales f
left join date d on f.date_key = d.date_key
left join customer c on f.customer_key = c.customer_key
left join product p on f.product_key = p.product_key
left join store st on f.store_key = st.store_key
left join promotion promo on f.promotion_key = promo.promotion_key
group by d.year, d.month, d.quarter
order by d.year, d.month