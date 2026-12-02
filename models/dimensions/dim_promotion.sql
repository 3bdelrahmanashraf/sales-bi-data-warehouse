{{ config(
    materialized='table',
    tags=['dimension'],
    indexes=[
      {'columns': ['promotion_id'], 'unique': true},
      {'columns': ['start_date', 'end_date'], 'unique': false}
    ]
) }}

/*
    Promotion Dimension
    One row per promotion campaign
*/

with latest_promotion as (
    select
        promotion_id,
        promotion_name,
        promotion_type,
        discount_percent,
        discount_amount,
        start_date,
        end_date,
        is_active,
        applies_to_all_products,
        -- Generate surrogate key
        row_number() over (order by promotion_id) as promotion_key,
        created_at,
        updated_at
    from (
        select
            promotion_id,
            promotion_name,
            promotion_type,
            discount_percent,
            discount_amount,
            start_date,
            end_date,
            is_active,
            applies_to_all_products,
            created_at,
            updated_at,
            row_number() over (partition by promotion_id order by updated_at desc) as rn
        from {{ ref('stg_erp_promotions') }}
    ) ranked
    where rn = 1
)

-- Also include promotions from flat files
select * from latest_promotion

union all

select
    'UNKNOWN' as promotion_id,
    'No Promotion' as promotion_name,
    'None' as promotion_type,
    0.0 as discount_percent,
    0.0 as discount_amount,
    '1900-01-01'::date as start_date,
    '1900-01-01'::date as end_date,
    false as is_active,
    false as applies_to_all_products,
    -1 as promotion_key,
    '1900-01-01'::timestamp as created_at,
    '1900-01-01'::timestamp as updated_at