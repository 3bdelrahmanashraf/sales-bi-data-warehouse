{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='sales_key',
        partition_by={
            'field': 'date_key',
            'data_type': 'int',
            'granularity': 'month'
        },
        tags=['facts', 'sales'],
        merge_exclude_columns=['created_at']
    )
}}

with sales_staging as (
    select * from {{ ref('stg_erp_sales') }}
    {% if is_incremental() %}
    where order_date::date >= (select max(order_date)::date from {{ this }}) - interval '{{ var("incremental_lookback_days") }} days'
    {% endif %}
),

-- Join with dimensions to get surrogate keys
customer_dim as (
    select customer_key, customer_id
    from {{ ref('dim_customer') }}
    where is_current = true
),

product_dim as (
    select product_key, product_id
    from {{ ref('dim_product') }}
    where is_current = true
),

store_dim as (
    select store_key, store_id
    from {{ ref('dim_store') }}
    where is_current = true
),

promotion_dim as (
    select promotion_key, promotion_id
    from {{ ref('dim_promotion') }}
    where is_current = true
),

date_dim as (
    select date_key, date_value
    from {{ ref('dim_date') }}
),

-- Enrich sales with dimension keys
enriched as (
    select
        s.transaction_number,
        s.line_number,
        s.order_date,
        c.customer_key,
        p.product_key,
        st.store_key,
        coalesce(pr.promotion_key, {{ var('unknown_member_key') }}) as promotion_key,
        d.date_key,
        s.quantity::int as quantity,
        s.unit_price,
        s.discount_amount,
        s.sales_amount,
        s.cost_amount,
        (s.sales_amount - s.cost_amount) as profit_amount,
        case
            when s.sales_amount != 0
            then round(((s.sales_amount - s.cost_amount) / s.sales_amount) * 100, 2)
            else 0
        end as profit_margin_pct,
        s.created_at,
        s.updated_at,
        current_timestamp as loaded_at
    from sales_staging s
    left join customer_dim c on s.customer_id = c.customer_id
    left join product_dim p on s.product_id = p.product_id
    left join store_dim st on s.store_id = st.store_id
    left join promotion_dim pr on s.promotion_id = pr.promotion_id
    left join date_dim d on s.order_date::date = d.date_value
),

{% if is_incremental() %}
-- Generate surrogate key for incremental run
keyed as (
    select
        coalesce(max_key, 0) + row_number() over (order by transaction_number, line_number) as sales_key,
        transaction_number,
        line_number,
        order_date,
        customer_key,
        product_key,
        store_key,
        promotion_key,
        date_key,
        quantity,
        unit_price,
        discount_amount,
        sales_amount,
        cost_amount,
        profit_amount,
        profit_margin_pct,
        created_at,
        updated_at,
        loaded_at
    from enriched
    cross join (
        select coalesce(max(sales_key), 0) as max_key from {{ this }}
    ) mk
)

select * from keyed

{% else %}
-- Initial load: generate surrogate keys starting from 1
keyed as (
    select
        row_number() over (order by transaction_number, line_number) as sales_key,
        transaction_number,
        line_number,
        order_date,
        customer_key,
        product_key,
        store_key,
        promotion_key,
        date_key,
        quantity,
        unit_price,
        discount_amount,
        sales_amount,
        cost_amount,
        profit_amount,
        profit_margin_pct,
        created_at,
        updated_at,
        loaded_at
    from enriched
)

select * from keyed
{% endif %}