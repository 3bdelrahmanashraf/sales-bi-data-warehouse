{{
    config(
        materialized='view',
        tags=['staging', 'crm', 'accounts']
    )
}}

with source as (
    select * from {{ source('crm', 'accounts') }}
),

cleaned as (
    select
        account_id,
        trim(account_name) as account_name,
        trim(account_type) as account_type,
        trim(industry) as industry,
        annual_revenue,
        employee_count,
        trim(billing_city) as billing_city,
        trim(billing_state) as billing_state,
        upper(trim(billing_country)) as billing_country,
        trim(owner_name) as owner_name,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned