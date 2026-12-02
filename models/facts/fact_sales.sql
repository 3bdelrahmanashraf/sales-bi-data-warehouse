{{ config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key='sales_key',
    partition_by={
        'field': 'date_key',
        'data_type': 'int64',
        'granularity': 'month'
    },
    cluster_by=['customer_key', 'product_key', 'store_key'],
    tags=['fact'],
    indexes=[
      {'columns': ['date_key'], 'unique': false},
      {'columns': ['customer_key'], 'unique': false},
      {'columns': ['product_key'], 'unique': false},
      {'columns': ['store_key'], 'unique': false}
    ]
) }}

/*
    Sales Fact Table
    Grain: One row per sales transaction line item
    Incremental load by date_key (monthly partitioning)
*/

with sales_staging as (
    select
        se.transaction_id as transaction_number,
        se.line_number,
        se.order_date,
        se.quantity,
        se.unit_price,
        se.discount_amount,
        se.sales_amount,
        se.cost_amount,
        se.product_id,
        se.customer_id,
        se.store_id,
        se.promotion_id,
        se._loaded_at,
        se._batch_id
    from {{ ref('stg_sales_exports') }} se
),

-- Join dimensions to get surrogate keys
sales_with_keys as (
    select
        ss.transaction_number,
        ss.line_number,
        ss.order_date,
        ss.quantity,
        ss.unit_price,
        ss.discount_amount,
        ss.sales_amount,
        ss.cost_amount,
        -- Lookup dimension keys
        coalesce(dc.customer_key, -1) as customer_key,
        coalesce(dp.product_key, -1) as product_key,
        coalesce(ds.store_key, -1) as store_key,
        coalesce(dpr.promotion_key, -1) as promotion_key,
        -- Date key from order_date
        cast(to_char(ss.order_date, 'YYYYMMDD') as integer) as date_key,
        -- Calculated fields
        ss.sales_amount - ss.cost_amount as profit_amount,
        case
            when ss.sales_amount != 0
            then round(((ss.sales_amount - ss.cost_amount) / ss.sales_amount) * 100, 2)
            else 0
        end as profit_margin_pct,
        ss._loaded_at,
        ss._batch_id
    from sales_staging ss
    left join {{ ref('dim_customer') }} dc
        on ss.customer_id = dc.customer_id
        and dc.is_current = true
    left join {{ ref('dim_product') }} dp
        on ss.product_id = dp.product_id
    left join {{ ref('dim_store') }} ds
        on ss.store_id = ds.store_id
    left join {{ ref('dim_promotion') }} dpr
        on ss.promotion_id = dpr.promotion_id
),

-- Add surrogate key using row_number
final as (
    select
        row_number() over (order by order_date, transaction_number, line_number) as sales_key,
        date_key,
        customer_key,
        product_key,
        store_key,
        promotion_key,
        transaction_number,
        line_number,
        quantity,
        unit_price,
        discount_amount,
        sales_amount,
        cost_amount,
        profit_amount,
        profit_margin_pct,
        _loaded_at,
        _batch_id,
        now() as dbt_updated_at
    from sales_with_keys
)

select * from final

{% if is_incremental() %}
    where date_key > (select max(date_key) from {{ this }})
{% endif %}