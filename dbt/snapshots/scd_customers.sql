{% snapshot scd_customers %}

{{
    config(
        target_schema='snapshots',
        unique_key='customer_id',
        strategy='check',
        check_cols=[
            'first_name', 'last_name', 'email', 'phone',
            'city', 'state', 'country', 'segment', 'tier',
            'acquisition_channel'
        ],
        invalidate_hard_deletes=True
    )
}}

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
    created_at,
    updated_at
from {{ ref('stg_crm_customers') }}

{% endsnapshot %}