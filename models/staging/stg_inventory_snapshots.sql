{{ config(
    materialized='view',
    tags=['staging', 'flat_files']
) }}

with source as (
    select * from {{ source('flat_files', 'inventory_snapshots') }}
),

cleaned as (
    select
        snapshot_id,
        trim(product_id) as product_id,
        trim(store_id) as store_id,
        snapshot_date,
        quantity_on_hand,
        quantity_reserved,
        quantity_available,
        _loaded_at,
        _source_system,
        _batch_id,
        _source_file,
        _file_hash
    from source
)

select * from cleaned