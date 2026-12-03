{{
    config(
        materialized='view',
        tags=['staging', 'erp', 'products']
    )
}}

with source as (
    select * from {{ source('erp', 'products') }}
),

cleaned as (
    select
        product_id,
        trim(product_name) as product_name,
        trim(category) as category,
        trim(subcategory) as subcategory,
        trim(brand) as brand,
        trim(sku) as sku,
        unit_cost,
        unit_price,
        is_active,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned