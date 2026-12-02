{{ config(
    materialized='table',
    tags=['mart', 'customer'],
    indexes=[
      {'columns': ['customer_key'], 'unique': true},
      {'columns': ['segment'], 'unique': false},
      {'columns': ['rfm_score'], 'unique': false}
    ]
) }}

/*
    Customer Analytics Mart
    RFM Segmentation, Cohort Analysis, LTV Estimation
    Churn Risk Indicators
*/

with customer_base as (
    select
        dc.customer_key,
        dc.customer_id,
        dc.first_name,
        dc.last_name,
        dc.email,
        dc.segment,
        dc.tier,
        dc.acquisition_channel,
        dc.acquisition_date,
        dc.city,
        dc.state,
        dc.country,
        min(dd.full_date) as first_purchase_date,
        max(dd.full_date) as last_purchase_date,
        count(distinct fs.transaction_number) as total_transactions,
        sum(fs.quantity) as total_quantity,
        sum(fs.sales_amount) as total_revenue,
        sum(fs.profit_amount) as total_profit,
        avg(fs.sales_amount) as avg_order_value,
        count(distinct fs.date_key) as active_days
    from {{ ref('dim_customer') }} dc
    left join {{ ref('fact_sales') }} fs
        on dc.customer_key = fs.customer_key
    left join {{ ref('dim_date') }} dd
        on fs.date_key = dd.date_key
    where dc.is_current = true
    group by
        dc.customer_key,
        dc.customer_id,
        dc.first_name,
        dc.last_name,
        dc.email,
        dc.segment,
        dc.tier,
        dc.acquisition_channel,
        dc.acquisition_date,
        dc.city,
        dc.state,
        dc.country
),

rfm_calculated as (
    select
        *,
        -- Recency: days since last purchase
        (current_date - last_purchase_date) as recency_days,
        -- Frequency: total transactions
        total_transactions as frequency,
        -- Monetary: total revenue
        total_revenue as monetary,
        -- RFM Scoring (1-5 quintiles)
        ntile(5) over (order by (current_date - last_purchase_date) desc) as r_score,
        ntile(5) over (order by total_transactions asc) as f_score,
        ntile(5) over (order by total_revenue asc) as m_score
    from customer_base
),

rfm_scored as (
    select
        *,
        concat(r_score, f_score, m_score) as rfm_score,
        case
            when r_score >= 4 and f_score >= 4 and m_score >= 4 then 'Champions'
            when r_score >= 3 and f_score >= 3 and m_score >= 3 then 'Loyal Customers'
            when r_score >= 4 and f_score <= 2 then 'New Customers'
            when r_score <= 2 and f_score >= 3 and m_score >= 3 then 'At Risk'
            when r_score <= 2 and f_score <= 2 and m_score <= 2 then 'Lost'
            when r_score >= 3 and f_score <= 2 and m_score >= 3 then 'Potential Loyalists'
            when r_score <= 2 and f_score >= 3 then 'Can\'t Lose Them'
            when r_score >= 3 and m_score <= 2 then 'Promising'
            when r_score <= 2 and m_score >= 3 then 'Need Attention'
            else 'Other'
        end as rfm_segment,
        -- Recency categories
        case
            when (current_date - last_purchase_date) <= 30 then 'Active (0-30 days)'
            when (current_date - last_purchase_date) <= 90 then 'Recent (31-90 days)'
            when (current_date - last_purchase_date) <= 180 then 'Lapsing (91-180 days)'
            when (current_date - last_purchase_date) <= 365 then 'At Risk (181-365 days)'
            else 'Churned (365+ days)'
        end as recency_category,
        -- Frequency categories
        case
            when total_transactions >= 20 then 'High Frequency (20+)'
            when total_transactions >= 10 then 'Medium Frequency (10-19)'
            when total_transactions >= 5 then 'Low Frequency (5-9)'
            when total_transactions >= 2 then 'Very Low Frequency (2-4)'
            else 'One-time Buyer'
        end as frequency_category,
        -- Monetary categories
        case
            when total_revenue >= 5000 then 'High Value (5000+)'
            when total_revenue >= 1000 then 'Medium Value (1000-4999)'
            when total_revenue >= 500 then 'Low Value (500-999)'
            when total_revenue >= 100 then 'Very Low Value (100-499)'
            else 'Minimal Value (<100)'
        end as monetary_category
    from rfm_calculated
),

cohort_data as (
    select
        customer_key,
        date_trunc('month', acquisition_date)::date as cohort_month,
        date_trunc('month', first_purchase_date)::date as first_purchase_month
    from customer_base
    where acquisition_date is not null
    and first_purchase_date is not null
),

cohort_aggregated as (
    select
        c.cohort_month,
        date_trunc('month', fs.date_key::date)::date as order_month,
        ((extract(year from fs.date_key::date) - extract(year from c.cohort_month)) * 12 +
         extract(month from fs.date_key::date) - extract(month from c.cohort_month)) as period_number,
        count(distinct cb.customer_key) as customers_count,
        sum(fs.sales_amount) as revenue
    from cohort_data c
    join {{ ref('fact_sales') }} fs
        on c.customer_key = fs.customer_key
    join {{ ref('dim_date') }} dd
        on fs.date_key = dd.date_key
    join {{ ref('dim_customer') }} cb
        on c.customer_key = cb.customer_key
    group by c.cohort_month, date_trunc('month', fs.date_key::date)::date
),

cohort_pivoted as (
    select
        cohort_month,
        period_number,
        customers_count,
        revenue,
        round(revenue / nullif(customers_count, 0), 2) as avg_revenue_per_customer,
        round(100.0 * customers_count / first_value(customers_count) over (partition by cohort_month order by period_number), 2) as retention_rate
    from cohort_aggregated
)

select
    r.customer_key,
    r.customer_id,
    r.first_name,
    r.last_name,
    r.email,
    r.segment,
    r.tier,
    r.acquisition_channel,
    r.acquisition_date,
    r.city,
    r.state,
    r.country,
    r.first_purchase_date,
    r.last_purchase_date,
    r.total_transactions,
    r.total_quantity,
    r.total_revenue,
    r.total_profit,
    r.avg_order_value,
    r.active_days,
    r.recency_days,
    r.frequency,
    r.monetary,
    r.r_score,
    r.f_score,
    r.m_score,
    r.rfm_score,
    r.rfm_segment,
    r.recency_category,
    r.frequency_category,
    r.monetary_category,
    -- Cohort info
    ca.cohort_month,
    -- LTV estimation (simplified: revenue * expected future transactions)
    case
        when r.total_transactions > 0
        then round(r.total_revenue * (1 + 1.0 / r.total_transactions) * 12, 2)
        else 0
    end as estimated_ltv,
    -- Churn risk
    case
        when r.recency_days > 365 then 'High'
        when r.recency_days > 180 then 'Medium'
        when r.recency_days > 90 then 'Low'
        else 'Very Low'
    end as churn_risk,
    now() as dbt_updated_at
from rfm_scored r
left join (
    select customer_key, cohort_month
    from cohort_data
) ca on r.customer_key = ca.customer_key