{% snapshot scd_promotions %}

{{
    config(
        target_schema='snapshots',
        unique_key='promotion_id',
        strategy='check',
        check_cols=[
            'promotion_name', 'promotion_type', 'discount_percent',
            'discount_amount', 'start_date', 'end_date', 'is_active'
        ],
        invalidate_hard_deletes=True
    )
}}

select
    promotion_id,
    promotion_name,
    promotion_type,
    discount_percent,
    discount_amount,
    start_date,
    end_date,
    is_active,
    created_at,
    updated_at
from {{ ref('stg_erp_promotions') }}

{% endsnapshot %}