{% snapshot dim_customer_snapshot %}

{{
    config(
        target_schema='warehouse',
        unique_key='customer_id',
        strategy='check',
        check_cols=[
            'first_name',
            'last_name',
            'email',
            'phone',
            'address',
            'city',
            'state',
            'country',
            'postal_code',
            'segment',
            'tier',
            'acquisition_channel'
        ],
        invalidate_hard_deletes=True,
        target_database=database,
        schema='warehouse'
    )
}}

select
    customer_id,
    first_name,
    last_name,
    email,
    phone,
    address,
    city,
    state,
    country,
    postal_code,
    segment,
    tier,
    acquisition_channel,
    acquisition_date,
    updated_at as dbt_updated_at
from {{ ref('stg_crm_customers') }}

{% endsnapshot %}