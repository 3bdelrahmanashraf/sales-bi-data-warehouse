{{ config(
    materialized='table',
    tags=['dimension'],
    indexes=[
      {'columns': ['product_id'], 'unique': true},
      {'columns': ['category'], 'unique': false},
      {'columns': ['brand'], 'unique': false}
    ]
) }}

/*
    Product Dimension
    One row per product with category hierarchy
*/

with latest_product as (
    select
        product_id,
        product_name,
        category,
        subcategory,
        brand,
        sku,
        unit_cost,
        unit_price,
        weight_kg,
        is_active,
        is_discountable,
        tax_class,
        -- Generate surrogate key
        row_number() over (order by product_id) as product_key,
        created_at,
        updated_at
    from (
        select
            product_id,
            product_name,
            category,
            subcategory,
            brand,
            sku,
            unit_cost,
            unit_price,
            weight_kg,
            is_active,
            is_discountable,
            tax_class,
            created_at,
            updated_at,
            row_number() over (partition by product_id order by updated_at desc) as rn
        from {{ ref('stg_erp_products') }}
    ) ranked
    where rn = 1
)

-- Add unknown member
select * from latest_product

union all

select
    'UNKNOWN' as product_id,
    'Unknown Product' as product_name,
    'Unknown' as category,
    'Unknown' as subcategory,
    'Unknown' as brand,
    'UNK-SKU' as sku,
    0.00 as unit_cost,
    0.00 as unit_price,
    0.0 as weight_kg,
    false as is_active,
    false as is_discountable,
    'UNKNOWN' as tax_class,
    '1900-01-01'::timestamp as created_at,
    '1900-01-01'::timestamp as updated_at,
    -1 as product_key