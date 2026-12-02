{{ config(
    materialized='view',
    tags=['mart', 'sales', 'weekly']
) }}

/*
    Weekly Sales Performance View
    Aggregated from daily sales mart
*/

with weekly_sales as (
    select
        dd.year,
        dd.week_of_year,
        dd.fiscal_year,
        dd.fiscal_quarter,
        ds.region,
        ds.country,
        dp.category,
        dp.subcategory,
        dp.brand,
        dc.segment as customer_segment,
        dpr.promotion_type,
        sum(ds.total_quantity) as total_quantity,
        sum(ds.total_sales) as total_sales,
        sum(ds.total_cost) as total_cost,
        sum(ds.total_profit) as total_profit,
        sum(ds.total_transactions) as total_transactions,
        sum(ds.unique_customers) as unique_customers,
        round(avg(ds.avg_order_value), 2) as avg_order_value,
        case
            when sum(ds.total_sales) != 0
            then round((sum(ds.total_profit) / sum(ds.total_sales)) * 100, 2)
            else 0
        end as profit_margin_pct
    from {{ ref('sales_performance') }} ds
    left join {{ ref('dim_date') }} dd
        on ds.date_key = dd.date_key
    left join {{ ref('dim_store') }} dsto
        on ds.store_key = dsto.store_key
    left join {{ ref('dim_product') }} dp
        on ds.product_key = dp.product_key
    left join {{ ref('dim_customer') }} dc
        on ds.customer_key = dc.customer_key
        and dc.is_current = true
    left join {{ ref('dim_promotion') }} dpr
        on ds.promotion_key = dpr.promotion_key
    {% if is_incremental() %}
    where ds.date_key > (select max(date_key) from {{ this }})
    {% endif %}
    group by
        dd.year,
        dd.week_of_year,
        dd.fiscal_year,
        dd.fiscal_quarter,
        ds.region,
        ds.country,
        dp.category,
        dp.subcategory,
        dp.brand,
        dc.segment,
        dpr.promotion_type
)

select * from weekly_sales