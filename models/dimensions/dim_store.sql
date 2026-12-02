{{ config(
    materialized='table',
    tags=['dimension'],
    indexes=[
      {'columns': ['store_id'], 'unique': true},
      {'columns': ['region'], 'unique': false},
      {'columns': ['country'], 'unique': false}
    ]
) }}

/*
    Store Dimension
    One row per store with geographic hierarchy
*/

with latest_store as (
    select
        store_id,
        store_name,
        region,
        country,
        state,
        city,
        manager,
        address,
        phone,
        open_date,
        size_sqft,
        store_type,
        -- Generate surrogate key
        row_number() over (order by store_id) as store_key,
        created_at,
        updated_at
    from (
        select
            store_id,
            store_name,
            region,
            country,
            state,
            city,
            manager,
            address,
            phone,
            open_date,
            size_sqft,
            store_type,
            created_at,
            updated_at,
            row_number() over (partition by store_id order by updated_at desc) as rn
        from {{ ref('stg_erp_stores') }}
    ) ranked
    where rn = 1
)

-- Add unknown member
select * from latest_store

union all

select
    'UNKNOWN' as store_id,
    'Unknown Store' as store_name,
    'Unknown' as region,
    'UNKNOWN' as country,
    '' as state,
    '' as city,
    '' as manager,
    '' as address,
    '' as phone,
    '1900-01-01'::date as open_date,
    0 as size_sqft,
    'Unknown' as store_type,
    -1 as store_key,
    '1900-01-01'::timestamp as created_at,
    '1900-01-01'::timestamp as updated_at