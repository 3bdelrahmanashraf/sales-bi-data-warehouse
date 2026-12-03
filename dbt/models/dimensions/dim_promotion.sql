{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='promotion_key',
        tags=['dimensions', 'promotion'],
        merge_exclude_columns=['created_at']
    )
}}

with staging as (
    select * from {{ ref('stg_erp_promotions') }}
),

{% if is_incremental() %}
existing as (
    select * from {{ this }}
    where is_current = true
),

changes as (
    select
        s.promotion_id,
        s.promotion_name,
        s.promotion_type,
        s.discount_percent,
        s.discount_amount,
        s.start_date,
        s.end_date,
        s.is_active,
        s.created_at as src_created_at,
        s.updated_at as src_updated_at,
        current_timestamp as valid_from,
        case
            when e.promotion_key is null then 'INSERT'
            when e.promotion_name != s.promotion_name
              or e.promotion_type != s.promotion_type
              or e.discount_percent != s.discount_percent
              or e.discount_amount != s.discount_amount
              or e.start_date != s.start_date
              or e.end_date != s.end_date
              or e.is_active != s.is_active
            then 'UPDATE'
            else 'UNCHANGED'
        end as change_type,
        e.promotion_key as existing_key
    from staging s
    left join existing e on s.promotion_id = e.promotion_id
    where s.updated_at > (select max(updated_at) from {{ this }})
),

to_insert as (
    select
        promotion_id,
        promotion_name,
        promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        src_created_at as created_at,
        src_updated_at as updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by promotion_id) as rn
    from changes
    where change_type in ('INSERT', 'UPDATE')
),

keyed as (
    select
        coalesce(max_key, 0) + rn as promotion_key,
        promotion_id,
        promotion_name,
        promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        created_at,
        updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
    cross join (
        select coalesce(max(promotion_key), 0) as max_key from {{ this }}
    ) mk
)

select
    promotion_key,
    promotion_id,
    promotion_name,
    promotion_type,
    discount_percent,
    discount_amount,
    start_date,
    end_date,
    is_active,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed

union all

select
    e.promotion_key,
    e.promotion_id,
    e.promotion_name,
    e.promotion_type,
    e.discount_percent,
    e.discount_amount,
    e.start_date,
    e.end_date,
    e.is_active,
    e.created_at,
    e.updated_at,
    e.valid_from,
    c.valid_from as valid_to,
    false as is_current
from existing e
join changes c on e.promotion_id = c.promotion_id
where c.change_type = 'UPDATE'

{% else %}
to_insert as (
    select
        promotion_id,
        promotion_name,
        promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        created_at as src_created_at,
        updated_at as src_updated_at,
        current_timestamp as valid_from,
        null::timestamp as valid_to,
        true as is_current,
        row_number() over (order by promotion_id) as rn
    from staging
),

keyed as (
    select
        rn as promotion_key,
        promotion_id,
        promotion_name,
        promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        src_created_at as created_at,
        src_updated_at as updated_at,
        valid_from,
        valid_to,
        is_current
    from to_insert
)

select
    promotion_key,
    promotion_id,
    promotion_name,
    promotion_type,
    discount_percent,
    discount_amount,
    start_date,
    end_date,
    is_active,
    created_at,
    updated_at,
    valid_from,
    valid_to,
    is_current
from keyed
{% endif %}