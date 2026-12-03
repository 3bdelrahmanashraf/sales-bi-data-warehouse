{{
    config(
        materialized='view',
        tags=['staging', 'erp', 'promotions']
    )
}}

with source as (
    select * from {{ source('erp', 'promotions') }}
),

cleaned as (
    select
        promotion_id,
        trim(promotion_name) as promotion_name,
        trim(promotion_type) as promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned