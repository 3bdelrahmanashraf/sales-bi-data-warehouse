{{ config(
    materialized='view',
    tags=['staging', 'flat_files']
) }}

with source as (
    select * from {{ source('flat_files', 'promotion_calendars') }}
),

cleaned as (
    select
        calendar_id,
        trim(promotion_id) as promotion_id,
        trim(promotion_name) as promotion_name,
        trim(promotion_type) as promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        applies_to_all_products,
        _loaded_at,
        _source_system,
        _batch_id,
        _source_file,
        _file_hash
    from source
)

select * from cleaned