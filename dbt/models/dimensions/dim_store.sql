{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='store_key',
        tags=['dimensions', 'store'],
        merge_exclude_columns=['created_at']
    )
}}

with staging as (
    select * from {{ ref('stg_erp_stores') }}
),

{% if is_incremental() %}
existing as (
    select * from {{ this }}
    where is_current = true
),

changes as (
    select
        s.store_id,
        s.store_name,
        s.region,
        s.country,
        s.city,
        s.manager,
        s.address,
        s.open_date,
        s.size_sqft,
        s.store_type,
        s.created_at as src_created_at,
        s.updated_at as src_updated_at,
        current_timestamp as valid_from,
        case
            when e.store_key is null then 'INSERT'
            when e.store_name != s.store_name
              or e.region != s.region
              or e.country != s.country
              or e.city != s.city
              or e.manager != s.manager
              or e.address != s.address
              or e.store_type != s.store_type
            then 'UPDATE'
            else 'UNCHANGED'
        end as change_type,
        e.store_key as existing_key,
        e.valid_from as existing_valid_from
    from staging s
    left join existing e on s.store_id = e.store_id
    where s.updated_at > (select max(updated_at) from {{ this }})
),

to_insert as (
    select
        store_id,
        store_name,
        region,
        country,
        city,
        manager,
        address,
        open_date,
        size_sqft,
        store_type,
        src_created_at as created_at,
        src_updated_at as updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by store_id) as rn
    from changes
    where change_type in ('INSERT', 'UPDATE')
),

keyed as (
    select
        coalesce(max_key, 0) + rn as store_key,
        store_id,
        store_name,
        region,
        country,
        city,
        manager,
        address,
        open_date,
        size_sqft,
        store_type,
        created_at,
        updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
    cross join (
        select coalesce(max(store_key), 0) as max_key from {{ this }}
    ) mk
)

select
    store_key,
    store_id,
    store_name,
    region,
    country,
    city,
    manager,
    address,
    open_date,
    size_sqft,
    store_type,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed

union all

select
    e.store_key,
    e.store_id,
    e.store_name,
    e.region,
    e.country,
    e.city,
    e.manager,
    e.address,
    e.open_date,
    e.size_sqft,
    e.store_type,
    e.created_at,
    e.updated_at,
    e.valid_from,
    c.valid_from as valid_to,
    false as is_current
from existing e
join changes c on e.store_id = c.store_id
where c.change_type = 'UPDATE'

{% else %}
to_insert as (
    select
        store_id,
        store_name,
        region,
        country,
        city,
        manager,
        address,
        open_date,
        size_sqft,
        store_type,
        created_at as src_created_at,
        updated_at as src_updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by store_id) as rn
    from staging
),

keyed as (
    select
        rn as store_key,
        store_id,
        store_name,
        region,
        country,
        city,
        manager,
        address,
        open_date,
        size_sqft,
        store_type,
        src_created_at as created_at,
        src_updated_at as updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
)

select
    store_key,
    store_id,
    store_name,
    region,
    country,
    city,
    manager,
    address,
    open_date,
    size_sqft,
    store_type,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed
{% endif %}