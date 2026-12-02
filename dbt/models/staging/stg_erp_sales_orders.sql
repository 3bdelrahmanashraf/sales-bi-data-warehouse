{{
    config(
        materialized='view',
        tags=['staging', 'erp', 'sales_orders']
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
        customer_id,
        product_id,
        store_id,
        trim(promotion_id) as promotion_id,
        quantity,
        unit_price,
        discount_amount,
        sales_amount,
        cost_amount,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned