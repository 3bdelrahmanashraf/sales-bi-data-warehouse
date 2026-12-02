{{ config(
    materialized='view',
    tags=['staging', 'crm']
) }}

with source as (
    select * from {{ source('crm', 'customers') }}
),

cleaned as (
    select
        customer_id,
        trim(first_name) as first_name,
        trim(last_name) as last_name,
        lower(trim(email)) as email,
        trim(phone) as phone,
        trim(address) as address,
        trim(city) as city,
        trim(state) as state,
        upper(trim(country)) as country,
        trim(postal_code) as postal_code,
        trim(segment) as segment,
        trim(tier) as tier,
        trim(acquisition_channel) as acquisition_channel,
        acquisition_date,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned