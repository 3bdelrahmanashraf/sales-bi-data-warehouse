{{
    config(
        materialized='view',
        tags=['staging', 'erp', 'sales']
    )
}}

with source as (
    select * from {{ source('erp', 'sales_orders') }}
),

cleaned as (
    select
        order_id,
        trim(transaction_number) as transaction_number,
        line_number,
        order_date,
        trim(customer_id) as customer_id,
        trim(product_id) as product_id,
        trim(store_id) as store_id,
        trim(promotion_id) as promotion_id,
        quantity,
        unit_price::numeric as unit_price,
        discount_amount::numeric as discount_amount,
        sales_amount::numeric as sales_amount,
        cost_amount::numeric as cost_amount,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned