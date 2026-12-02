{{
    config(
        materialized='view',
        tags=['staging', 'erp', 'inventory']
    )
}}

with source as (
    select * from {{ source('erp', 'inventory') }}
),

cleaned as (
    select
        inventory_id,
        product_id,
        store_id,
        quantity_on_hand,
        quantity_allocated,
        quantity_available,
        reorder_point,
        reorder_quantity,
        last_received_date,
        last_count_date,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned