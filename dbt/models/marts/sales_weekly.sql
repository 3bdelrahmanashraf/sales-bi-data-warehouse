{{
    config(
        materialized='table',
        tags=['marts', 'sales', 'weekly'],
        persist_docs={'relation': true, 'columns': true}
    )
}}

with sales as (
    select * from {{ ref('fact_sales') }}
),

date as (
    select date_key, year, month, week_of_year, date_value
    from {{ ref('dim_date') }}
),

customer as (
    select customer_key, segment, tier, country
    from {{ ref('dim_customer') }}
    where is_current = true
),

product as (
    select product_key, category, subcategory, brand
    from {{ ref('dim_product') }}
    where is_current = true
),

store as (
    select store_key, region, store_type
    from {{ ref('dim_store') }}
    where is_current = true
)

select
    d.year,
    d.month,
    d.week_of_year,
    min(d.date_value) as week_start_date,
    max(d.date_value) as week_end_date,

    -- Aggregations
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
from sales f
left join date d on f.date_key = d.date_key
left join customer c on f.customer_key = c.customer_key
left join product p on f.product_key = p.product_key
left join store st on f.store_key = st.store_key
group by d.year, d.month, d.week_of_year
order by d.year, d.month, d.week_of_year