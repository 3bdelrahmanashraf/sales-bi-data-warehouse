{% snapshot scd_products %}

{{
    config(
        target_schema='snapshots',
        unique_key='product_id',
        strategy='check',
        check_cols=[
            'product_name', 'category', 'subcategory', 'brand',
            'unit_cost', 'unit_price', 'is_active'
        ],
        invalidate_hard_deletes=True
    )
}}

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
    created_at,
    updated_at
from {{ ref('stg_erp_products') }}

{% endsnapshot %}