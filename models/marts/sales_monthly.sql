{{ config(
    materialized='view',
    tags=['mart', 'sales', 'monthly']
) }}

/*
    Monthly Sales Performance View
    Aggregated from daily sales mart
    Includes YoY, QoQ, MoM growth calculations
*/

with monthly_sales as (
    select
        dd.year,
        dd.month,
        dd.month_name,
        dd.quarter,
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
        end as profit_margin_pct,
        -- Growth calculations using window functions
        lag(sum(ds.total_sales)) over (
            partition by ds.region, ds.country, dp.category, dc.segment
            order by dd.year, dd.month
        ) as prev_month_sales,
        lag(sum(ds.total_sales), 12) over (
            partition by ds.region, ds.country, dp.category, dc.segment
            order by dd.year, dd.month
        ) as prev_year_sales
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
        dd.month,
        dd.month_name,
        dd.quarter,
        dd.fiscal_year,
        dd.fiscal_quarter,
        ds.region,
        ds.country,
        dp.category,
        dp.subcategory,
        dp.brand,
        dc.segment,
        dpr.promotion_type
),

growth_calculated as (
    select
        *,
        case
            when prev_month_sales is not null and prev_month_sales != 0
            then round(((total_sales - prev_month_sales) / prev_month_sales) * 100, 2)
            else null
        end as mom_growth_pct,
        case
            when prev_year_sales is not null and prev_year_sales != 0
            then round(((total_sales - prev_year_sales) / prev_year_sales) * 100, 2)
            else null
        end as yoy_growth_pct
    from monthly_sales
)

select
    year,
    month,
    month_name,
    quarter,
    fiscal_year,
    fiscal_quarter,
    region,
    country,
    category,
    subcategory,
    brand,
    customer_segment,
    promotion_type,
    total_quantity,
    total_sales,
    total_cost,
    total_profit,
    total_transactions,
    unique_customers,
    avg_order_value,
    profit_margin_pct,
    mom_growth_pct,
    yoy_growth_pct
from growth_calculated
order by year desc, month desc