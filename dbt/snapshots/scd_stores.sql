{% snapshot scd_stores %}

{{
    config(
        target_schema='snapshots',
        unique_key='store_id',
        strategy='check',
        check_cols=[
            'store_name', 'region', 'country', 'city',
            'manager', 'address', 'store_type'
        ],
        invalidate_hard_deletes=True
    )
}}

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
    created_at,
    updated_at
from {{ ref('stg_erp_stores') }}

{% endsnapshot %}