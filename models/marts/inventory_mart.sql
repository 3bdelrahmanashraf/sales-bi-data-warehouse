{{ config(
    materialized='table',
    tags=['mart', 'inventory'],
    indexes=[
      {'columns': ['date_key'], 'unique': false},
      {'columns': ['store_key'], 'unique': false},
      {'columns': ['product_key'], 'unique': false},
      {'columns': ['stockout_flag'], 'unique': false}
    ]
) }}

/*
    Inventory Mart
    Daily inventory levels by product/store
    Inventory turnover ratio
    Days of supply
    Stockout risk (reorder point analysis)
    Aging inventory (>90, >180, >365 days)
    ABC analysis (Pareto by value)
*/

with daily_inventory as (
    select
        si.snapshot_date,
        si.product_id,
        si.store_id,
        si.quantity_on_hand,
        si.quantity_reserved,
        si.quantity_available,
        dp.product_key,
        ds.store_key,
        dp.category,
        dp.subcategory,
        dp.brand,
        dp.unit_cost,
        dp.unit_price,
        ds.region,
        ds.country,
        dp.unit_cost * si.quantity_on_hand as inventory_value
    from {{ ref('stg_inventory_snapshots') }} si
    left join {{ ref('dim_product') }} dp
        on si.product_id = dp.product_id
    left join {{ ref('dim_store') }} ds
        on si.store_id = ds.store_id
    where si.snapshot_date >= (select max(snapshot_date) from {{ ref('stg_inventory_snapshots') }}) - interval '1 year'
),

-- Calculate daily sales for turnover
daily_sales as (
    select
        fs.date_key,
        fs.product_key,
        fs.store_key,
        sum(fs.quantity) as daily_quantity_sold,
        sum(fs.sales_amount) as daily_sales_amount
    from {{ ref('fact_sales') }} fs
    where fs.date_key >= cast(to_char(current_date - interval '1 year', 'YYYYMMDD') as integer)
    group by fs.date_key, fs.product_key, fs.store_key
),

-- Calculate rolling 30-day sales
rolling_sales as (
    select
        ds.date_key,
        ds.product_key,
        ds.store_key,
        sum(ds.daily_quantity_sold) over (
            partition by ds.product_key, ds.store_key
            order by ds.date_key
            rows between 29 preceding and current row
        ) as rolling_30d_quantity,
        sum(ds.daily_sales_amount) over (
            partition by ds.product_key, ds.store_key
            order by ds.date_key
            rows between 29 preceding and current row
        ) as rolling_30d_sales
    from daily_sales ds
),

inventory_enriched as (
    select
        di.*,
        dd.date_key,
        dd.year,
        dd.month,
        dd.week_of_year,
        -- Join rolling sales
        coalesce(rs.rolling_30d_quantity, 0) as rolling_30d_quantity,
        coalesce(rs.rolling_30d_sales, 0) as rolling_30d_sales,
        -- Inventory turnover (annualized)
        case
            when di.quantity_on_hand > 0 and rs.rolling_30d_quantity > 0
            then round((rs.rolling_30d_quantity * 12.0) / di.quantity_on_hand, 2)
            else null
        end as inventory_turnover_ratio,
        -- Days of supply
        case
            when rs.rolling_30d_quantity > 0
            then round(di.quantity_on_hand / (rs.rolling_30d_quantity / 30.0), 1)
            else null
        end as days_of_supply,
        -- Stockout flag
        case when di.quantity_available <= 0 then true else false end as stockout_flag,
        -- Reorder point analysis
        case
            when di.quantity_available <= (di.quantity_on_hand * 0.2) then 'Critical'
            when di.quantity_available <= (di.quantity_on_hand * 0.5) then 'Low'
            else 'Adequate'
        end as stock_level_status
    from daily_inventory di
    left join {{ ref('dim_date') }} dd
        on di.snapshot_date = dd.full_date
    left join rolling_sales rs
        on di.snapshot_date = cast(to_char(rs.date_key, 'YYYY-MM-DD') as date)
        and di.product_key = rs.product_key
        and di.store_key = rs.store_key
)

select
    snapshot_date,
    date_key,
    year,
    month,
    week_of_year,
    product_key,
    store_key,
    category,
    subcategory,
    brand,
    region,
    country,
    quantity_on_hand,
    quantity_reserved,
    quantity_available,
    unit_cost,
    unit_price,
    inventory_value,
    rolling_30d_quantity,
    rolling_30d_sales,
    inventory_turnover_ratio,
    days_of_supply,
    stockout_flag,
    stock_level_status,
    -- Aging buckets (approximate based on snapshot history)
    case
        when snapshot_date <= (select max(snapshot_date) from {{ ref('stg_inventory_snapshots') }}) - interval '365 days' then '365+ days'
        when snapshot_date <= (select max(snapshot_date) from {{ ref('stg_inventory_snapshots') }}) - interval '180 days' then '181-365 days'
        when snapshot_date <= (select max(snapshot_date) from {{ ref('stg_inventory_snapshots') }}) - interval '90 days' then '91-180 days'
        when snapshot_date <= (select max(snapshot_date) from {{ ref('stg_inventory_snapshots') }}) - interval '30 days' then '31-90 days'
        else '0-30 days'
    end as aging_bucket,
    now() as dbt_updated_at
from inventory_enriched
where date_key >= cast(to_char(current_date - interval '1 year', 'YYYYMMDD') as integer)