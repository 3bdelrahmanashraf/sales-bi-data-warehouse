{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='customer_key',
        tags=['dimensions', 'customer'],
        merge_exclude_columns=['created_at']
    )
}}

with staging as (
    select * from {{ ref('stg_crm_customers') }}
),

{% if is_incremental() %}
-- Get existing dimension records for SCD2 (incremental runs only)
existing as (
    select * from {{ this }}
    where is_current = true
),

-- Identify new and changed records
changes as (
    select
        s.customer_id,
        s.first_name,
        s.last_name,
        s.email,
        s.phone,
        s.city,
        s.state,
        s.country,
        s.segment,
        s.tier,
        s.acquisition_channel,
        s.acquisition_date,
        s.created_at as src_created_at,
        s.updated_at as src_updated_at,
        current_timestamp as valid_from,
        -- Check if record exists and has changes
        case
            when e.customer_key is null then 'INSERT'
            when e.first_name != s.first_name
              or e.last_name != s.last_name
              or e.email != s.email
              or e.phone != s.phone
              or e.city != s.city
              or e.state != s.state
              or e.country != s.country
              or e.segment != s.segment
              or e.tier != s.tier
              or e.acquisition_channel != s.acquisition_channel
            then 'UPDATE'
            else 'UNCHANGED'
        end as change_type,
        e.customer_key as existing_key,
        e.valid_from as existing_valid_from
    from staging s
    left join existing e on s.customer_id = e.customer_id
    where s.updated_at > (select max(updated_at) from {{ this }})
),

-- Prepare records for insertion
to_insert as (
    select
        customer_id,
        first_name,
        last_name,
        email,
        phone,
        city,
        state,
        country,
        segment,
        tier,
        acquisition_channel,
        acquisition_date,
        src_created_at as created_at,
        src_updated_at as updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by customer_id) as rn
    from changes
    where change_type in ('INSERT', 'UPDATE')
),

-- Generate surrogate keys
keyed as (
    select
        coalesce(max_key, 0) + rn as customer_key,
        customer_id,
        first_name,
        last_name,
        email,
        phone,
        city,
        state,
        country,
        segment,
        tier,
        acquisition_channel,
        acquisition_date,
        created_at,
        updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
    cross join (
        select coalesce(max(customer_key), 0) as max_key from {{ this }}
    ) mk
)

select
    customer_key,
    customer_id,
    first_name,
    last_name,
    email,
    phone,
    city,
    state,
    country,
    segment,
    tier,
    acquisition_channel,
    acquisition_date,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed

union all

-- Expire old records for updated customers
select
    e.customer_key,
    e.customer_id,
    e.first_name,
    e.last_name,
    e.email,
    e.phone,
    e.city,
    e.state,
    e.country,
    e.segment,
    e.tier,
    e.acquisition_channel,
    e.acquisition_date,
    e.created_at,
    e.updated_at,
    e.valid_from,
    c.valid_from as valid_to,
    false as is_current
from existing e
join changes c on e.customer_id = c.customer_id
where c.change_type = 'UPDATE'

{% else %}
-- Initial load: insert all records as new
to_insert as (
    select
        customer_id,
        first_name,
        last_name,
        email,
        phone,
        city,
        state,
        country,
        segment,
        tier,
        acquisition_channel,
        acquisition_date,
        created_at as src_created_at,
        updated_at as src_updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by customer_id) as rn
    from staging
),

keyed as (
    select
        rn as customer_key,
        customer_id,
        first_name,
        last_name,
        email,
        phone,
        city,
        state,
        country,
        segment,
        tier,
        acquisition_channel,
        acquisition_date,
        src_created_at as created_at,
        src_updated_at as updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
)

select
    customer_key,
    customer_id,
    first_name,
    last_name,
    email,
    phone,
    city,
    state,
    country,
    segment,
    tier,
    acquisition_channel,
    acquisition_date,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed
{% endif %}