{{
    config(
        materialized='view',
        tags=['staging', 'flat_files', 'inventory']
    )
}}

with source as (
    select * from {{ source('flat_files', 'inventory_snapshots') }}
),

cleaned as (
    select
        snapshot_date::date as snapshot_date,
        trim(product_id) as product_id,
        trim(store_id) as store_id,
        quantity_on_hand,
        quantity_allocated,
        quantity_available,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned