{{ config(
    materialized='view',
    tags=['staging', 'flat_files']
) }}

with source as (
    select * from {{ source('flat_files', 'sales_exports') }}
),

cleaned as (
    select
        trim(transaction_id) as transaction_id,
        line_number,
        order_date,
        trim(customer_id) as customer_id,
        trim(product_id) as product_id,
        trim(store_id) as store_id,
        nullif(trim(promotion_id), '') as promotion_id,
        quantity,
        unit_price,
        discount_amount,
        sales_amount,
        cost_amount,
        _loaded_at,
        _source_system,
        _batch_id,
        _source_file,
        _file_hash
    from source
)

select * from cleaned