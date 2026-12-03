{{
    config(
        materialized='table',
        tags=['marts', 'sales', 'performance'],
        persist_docs={'relation': true, 'columns': true}
    )
}}

with sales as (
    select * from {{ ref('fact_sales') }}
),

customer as (
    select customer_key, customer_id, first_name, last_name, email, segment, tier, country
    from {{ ref('dim_customer') }}
    where is_current = true
),

product as (
    select product_key, product_id, product_name, category, subcategory, brand, unit_cost, unit_price
    from {{ ref('dim_product') }}
    where is_current = true
),

store as (
    select store_key, store_id, store_name, region, city, country, store_type
    from {{ ref('dim_store') }}
    where is_current = true
),

date as (
    select date_key, year, month, quarter, week_of_year, day_of_week_monday
    from {{ ref('dim_date') }}
),

promotion as (
    select promotion_key, promotion_id, promotion_name, promotion_type, discount_percent
    from {{ ref('dim_promotion') }}
    where is_current = true
)

select
    -- Date dimensions
    d.year,
    d.month,
    d.quarter,
    d.week_of_year,
    d.day_of_week_monday as day_of_week,

    -- Store dimensions
    st.region,
    st.store_type,
    st.store_name,

    -- Product dimensions
    p.category,
    p.subcategory,
    p.brand,
    p.product_name,

    -- Customer dimensions
    c.segment,
    c.tier,
    c.country as customer_country,

    -- Promotion dimensions
    promo.promotion_type,
    promo.promotion_name,

    -- Measures
    count(distinct f.transaction_number) as total_transactions,
    sum(f.quantity) as total_quantity,
    sum(f.sales_amount) as total_sales_amount,
    sum(f.cost_amount) as total_cost_amount,
    sum(f.profit_amount) as total_profit_amount,
    round(avg(f.profit_margin_pct), 2) as avg_profit_margin_pct,
    sum(f.discount_amount) as total_discount_amount,

    -- By segment
    sum(case when c.segment = 'Premium' then f.sales_amount else 0 end) as premium_sales,
    sum(case when c.segment = 'Standard' then f.sales_amount else 0 end) as standard_sales,
    sum(case when c.segment = 'Basic' then f.sales_amount else 0 end) as basic_sales,

    -- By category
    sum(case when p.category = 'Electronics' then f.sales_amount else 0 end) as electronics_sales,
    sum(case when p.category = 'Clothing' then f.sales_amount else 0 end) as clothing_sales,
    sum(case when p.category = 'Home & Garden' then f.sales_amount else 0 end) as home_garden_sales,
    sum(case when p.category = 'Sports' then f.sales_amount else 0 end) as sports_sales,
    sum(case when p.category = 'Books' then f.sales_amount else 0 end) as books_sales,

    -- By region
    sum(case when st.region = 'North' then f.sales_amount else 0 end) as north_sales,
    sum(case when st.region = 'South' then f.sales_amount else 0 end) as south_sales,
    sum(case when st.region = 'East' then f.sales_amount else 0 end) as east_sales,
    sum(case when st.region = 'West' then f.sales_amount else 0 end) as west_sales,

    -- Derived
    count(distinct f.customer_key) as unique_customers,
    count(distinct f.product_key) as unique_products,
    round(sum(f.sales_amount) / nullif(count(distinct f.transaction_number), 0), 2) as avg_transaction_value,
    round(sum(f.profit_amount) / nullif(sum(f.sales_amount), 0) * 100, 2) as overall_profit_margin_pct,

    current_timestamp as refreshed_at
from {{ ref('fact_sales') }} f
left join date d on f.date_key = d.date_key
left join customer c on f.customer_key = c.customer_key
left join product p on f.product_key = p.product_key
left join store st on f.store_key = st.store_key
left join promotion promo on f.promotion_key = promo.promotion_key
group by
    d.year, d.month, d.quarter, d.week_of_year, d.day_of_week_monday,
    st.region, st.store_type, st.store_name,
    p.category, p.subcategory, p.brand, p.product_name,
    c.segment, c.tier, c.country,
    promo.promotion_type, promo.promotion_name