{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='product_key',
        tags=['dimensions', 'product'],
        merge_exclude_columns=['created_at']
    )
}}

with staging as (
    select * from {{ ref('stg_erp_products') }}
),

{% if is_incremental() %}
existing as (
    select * from {{ this }}
    where is_current = true
),

changes as (
    select
        s.product_id,
        s.product_name,
        s.category,
        s.subcategory,
        s.brand,
        s.sku,
        s.unit_cost,
        s.unit_price,
        s.is_active,
        s.created_at as src_created_at,
        s.updated_at as src_updated_at,
        current_timestamp as valid_from,
        case
            when e.product_key is null then 'INSERT'
            when e.product_name != s.product_name
              or e.category != s.category
              or e.subcategory != s.subcategory
              or e.brand != s.brand
              or e.unit_cost != s.unit_cost
              or e.unit_price != s.unit_price
              or e.is_active != s.is_active
            then 'UPDATE'
            else 'UNCHANGED'
        end as change_type,
        e.product_key as existing_key
    from staging s
    left join existing e on s.product_id = e.product_id
    where s.updated_at > (select max(updated_at) from {{ this }})
),

to_insert as (
    select
        product_id,
        product_name,
        category,
        subcategory,
        brand,
        sku,
        unit_cost,
        unit_price,
        is_active,
        src_created_at as created_at,
        src_updated_at as updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by product_id) as rn
    from changes
    where change_type in ('INSERT', 'UPDATE')
),

keyed as (
    select
        coalesce(max_key, 0) + rn as product_key,
        product_id,
        product_name,
        category,
        subcategory,
        brand,
        sku,
        unit_cost,
        unit_price,
        is_active,
        created_at,
        updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
    cross join (
        select coalesce(max(product_key), 0) as max_key from {{ this }}
    ) mk
)

select
    product_key,
    product_id,
    product_name,
    category,
    subcategory,
    brand,
    sku,
    unit_cost,
    unit_price,
    is_active,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed

union all

select
    e.product_key,
    e.product_id,
    e.product_name,
    e.category,
    e.subcategory,
    e.brand,
    e.sku,
    e.unit_cost,
    e.unit_price,
    e.is_active,
    e.created_at,
    e.updated_at,
    e.valid_from,
    c.valid_from as valid_to,
    false as is_current
from existing e
join changes c on e.product_id = c.product_id
where c.change_type = 'UPDATE'

{% else %}
to_insert as (
    select
        product_id,
        product_name,
        category,
        subcategory,
        brand,
        sku,
        unit_cost,
        unit_price,
        is_active,
        created_at as src_created_at,
        updated_at as src_updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by product_id) as rn
    from staging
),

keyed as (
    select
        rn as product_key,
        product_id,
        product_name,
        category,
        subcategory,
        brand,
        sku,
        unit_cost,
        unit_price,
        is_active,
        src_created_at as created_at,
        src_updated_at as updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
)

select
    product_key,
    product_id,
    product_name,
    category,
    subcategory,
    brand,
    sku,
    unit_cost,
    unit_price,
    is_active,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed
{% endif %}