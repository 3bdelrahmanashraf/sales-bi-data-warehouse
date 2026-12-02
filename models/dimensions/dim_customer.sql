{{ config(
    materialized='table',
    tags=['dimension'],
    indexes=[
      {'columns': ['customer_id'], 'unique': true},
      {'columns': ['is_current'], 'unique': false},
      {'columns': ['segment'], 'unique': false}
    ]
) }}

/*
    Customer Dimension with SCD Type 2 support
    Uses dbt snapshot for historical tracking
    This model creates the current view; history is in the snapshot
*/

with latest_customer as (
    select
        customer_id,
        first_name,
        last_name,
        email,
        phone,
        address,
        city,
        state,
        country,
        postal_code,
        segment,
        tier,
        acquisition_channel,
        acquisition_date,
        -- Generate surrogate key using row_number
        row_number() over (order by customer_id) as customer_key,
        -- SCD2 metadata
        acquisition_date as valid_from,
        null::date as valid_to,
        true as is_current,
        now() as dbt_updated_at
    from (
        select
            customer_id,
            first_name,
            last_name,
            email,
            phone,
            address,
            city,
            state,
            country,
            postal_code,
            segment,
            tier,
            acquisition_channel,
            acquisition_date,
            row_number() over (partition by customer_id order by updated_at desc) as rn
        from {{ ref('stg_crm_customers') }}
    ) ranked
    where rn = 1
)

-- Add unknown member
select * from latest_customer

union all

select
    'UNKNOWN' as customer_id,
    'Unknown' as first_name,
    'Customer' as last_name,
    'unknown@unknown.com' as email,
    '' as phone,
    '' as address,
    '' as city,
    '' as state,
    '' as country,
    '' as postal_code,
    'Unknown' as segment,
    'Unknown' as tier,
    'Unknown' as acquisition_channel,
    '1900-01-01'::date as acquisition_date,
    -1 as customer_key,
    '1900-01-01'::date as valid_from,
    null::date as valid_to,
    true as is_current,
    now() as dbt_updated_at