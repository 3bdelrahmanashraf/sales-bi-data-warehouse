{{
    config(
        materialized='table',
        tags=['marts', 'inventory'],
        persist_docs={'relation': true, 'columns': true}
    )
}}

with inventory_snapshots as (
    select * from {{ ref('stg_inventory_snapshots') }}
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
    select date_key, year, month, quarter
    from {{ ref('dim_date') }}
),

sales as (
    select * from {{ ref('fact_sales') }}
),

-- Latest inventory snapshot per product-store
latest_inventory as (
    select distinct on (product_id, store_id)
        snapshot_date,
        product_id,
        store_id,
        quantity_on_hand,
        quantity_allocated,
        quantity_available,
        reorder_point,
        reorder_quantity
    from inventory_snapshots
    order by product_id, store_id, snapshot_date desc
),

-- Sales velocity (last 30 days)
sales_velocity as (
    select
        product_id,
        store_id,
        sum(quantity) as total_sold_30d,
        count(distinct order_date) as days_with_sales,
        round(sum(quantity) / nullif(count(distinct order_date), 0), 2) as avg_daily_sales
    from sales
    where order_date >= current_date - interval '30 days'
    group by product_id, store_id
),

-- Combine all
inventory_enriched as (
    select
        li.snapshot_date,
        li.product_id,
        li.store_id,
        p.product_name,
        p.category,
        p.subcategory,
        p.brand,
        p.unit_cost,
        p.unit_price,
        st.store_name,
        st.region,
        st.store_type,
        li.quantity_on_hand,
        li.quantity_allocated,
        li.quantity_available,
        li.reorder_point,
        li.reorder_quantity,
        sv.total_sold_30d,
        sv.days_with_sales,
        sv.avg_daily_sales,
        -- Stock status
        case
            when li.quantity_available <= 0 then 'OUT_OF_STOCK'
            when li.quantity_available <= li.reorder_point then 'REORDER_NEEDED'
            when li.quantity_available <= li.reorder_point * 1.5 then 'LOW_STOCK'
            else 'IN_STOCK'
        end as stock_status,
        -- Days of supply
        case
            when sv.avg_daily_sales > 0
            then round(li.quantity_available / sv.avg_daily_sales, 1)
            else null
        end as days_of_supply,
        -- Inventory value
        li.quantity_on_hand * p.unit_cost as inventory_value_cost,
        li.quantity_on_hand * p.unit_price as inventory_value_retail,
        -- Turnover (annualized)
        case
            when li.quantity_on_hand > 0 and sv.avg_daily_sales > 0
            then round((sv.avg_daily_sales * 365) / li.quantity_on_hand, 2)
            else null
        end as inventory_turnover,
        d.year,
        d.month,
        d.quarter
    from latest_inventory li
    left join product p on li.product_id = p.product_id
    left join store st on li.store_id = st.store_id
    left join sales_velocity sv on li.product_id = sv.product_id and li.store_id = sv.store_id
    left join date d on li.snapshot_date = d.date_value
)

select * from inventory_enriched