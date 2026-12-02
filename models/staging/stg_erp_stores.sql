{{ config(
    materialized='view',
    tags=['staging', 'erp']
) }}

with source as (
    select * from {{ source('erp', 'stores') }}
),

cleaned as (
    select
        store_id,
        trim(store_name) as store_name,
        trim(region) as region,
        upper(trim(country)) as country,
        trim(state) as state,
        trim(city) as city,
        trim(manager) as manager,
        trim(address) as address,
        trim(phone) as phone,
        open_date,
        size_sqft,
        trim(store_type) as store_type,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned