{{
    config(
        materialized='table',
        tags=['marts', 'customer', 'analytics'],
        persist_docs={'relation': true, 'columns': true}
    )
}}

with sales as (
    select * from {{ ref('fact_sales') }}
),

customer as (
    select customer_key, customer_id, first_name, last_name, email, segment, tier, country,
           acquisition_channel, acquisition_date
    from {{ ref('dim_customer') }}
    where is_current = true
),

date as (
    select date_key, year, month, quarter
    from {{ ref('dim_date') }}
),

-- Customer lifetime metrics
customer_lifetime as (
    select
        c.customer_key,
        c.customer_id,
        c.first_name,
        c.last_name,
        c.email,
        c.segment,
        c.tier,
        c.country,
        c.acquisition_channel,
        c.acquisition_date,
        count(distinct s.transaction_number) as lifetime_transactions,
        sum(s.quantity) as lifetime_quantity,
        sum(s.sales_amount) as lifetime_sales,
        sum(s.profit_amount) as lifetime_profit,
        round(avg(s.profit_margin_pct), 2) as avg_profit_margin_pct,
        min(s.order_date) as first_purchase_date,
        max(s.order_date) as last_purchase_date,
        round(sum(s.sales_amount) / nullif(count(distinct s.transaction_number), 0), 2) as avg_order_value,
        (max(s.order_date::date) - min(s.order_date::date)) as customer_lifespan_days
    from customer c
    left join sales s on c.customer_key = s.customer_key
    group by c.customer_key, c.customer_id, c.first_name, c.last_name, c.email,
             c.segment, c.tier, c.country, c.acquisition_channel, c.acquisition_date
),

-- RFM Analysis
rfm as (
    select
        customer_key,
        -- Recency: days since last purchase
        (current_date - max(order_date::date)) as recency_days,
        -- Frequency: total transactions
        count(distinct transaction_number) as frequency,
        -- Monetary: total sales
        sum(sales_amount) as monetary
    from sales
    group by customer_key
),

rfm_scored as (
    select
        r.customer_key,
        r.recency_days,
        r.frequency,
        r.monetary,
        ntile(5) over (order by r.recency_days desc) as r_score,  -- 5 = most recent
        ntile(5) over (order by r.frequency asc) as f_score,      -- 5 = most frequent
        ntile(5) over (order by r.monetary asc) as m_score        -- 5 = highest spend
    from rfm r
),

rfm_segments as (
    select
        customer_key,
        recency_days,
        frequency,
        monetary,
        r_score,
        f_score,
        m_score,
        (r_score + f_score + m_score) as rfm_score,
        case
            when r_score >= 4 and f_score >= 4 and m_score >= 4 then 'Champions'
            when r_score >= 3 and f_score >= 3 and m_score >= 3 then 'Loyal Customers'
            when r_score >= 4 and f_score <= 2 then 'New Customers'
            when r_score <= 2 and f_score >= 3 then 'At Risk'
            when r_score <= 2 and f_score <= 2 and m_score <= 2 then 'Lost'
            else 'Potential Loyalists'
        end as rfm_segment
    from rfm_scored
),

-- Cohort Analysis
cohorts as (
    select
        c.customer_key,
        date_trunc('month', c.acquisition_date::date) as cohort_month,
        c.customer_id,
        c.first_name,
        c.last_name,
        c.segment,
        c.tier,
        c.country
    from customer c
),

cohort_activity as (
    select
        c.cohort_month,
        date_trunc('month', s.order_date::date) as activity_month,
        count(distinct c.customer_key) as active_customers
    from cohorts c
    join sales s on c.customer_key = s.customer_key
    group by c.cohort_month, date_trunc('month', s.order_date::date)
),

cohort_sizes as (
    select
        cohort_month,
        count(distinct customer_key) as cohort_size
    from cohorts
    group by cohort_month
),

cohort_retention as (
    select
        ca.cohort_month,
        ca.activity_month,
        ca.active_customers,
        cs.cohort_size,
        round(ca.active_customers::numeric / cs.cohort_size * 100, 1) as retention_pct,
        extract(month from ca.activity_month - ca.cohort_month) as period_number
    from cohort_activity ca
    join cohort_sizes cs on ca.cohort_month = cs.cohort_month
)

-- Final combined view
select
    cl.customer_key,
    cl.customer_id,
    cl.first_name,
    cl.last_name,
    cl.email,
    cl.segment,
    cl.tier,
    cl.country,
    cl.acquisition_channel,
    cl.acquisition_date,
    cl.lifetime_transactions,
    cl.lifetime_quantity,
    cl.lifetime_sales,
    cl.lifetime_profit,
    cl.avg_profit_margin_pct,
    cl.first_purchase_date,
    cl.last_purchase_date,
    cl.avg_order_value,
    cl.customer_lifespan_days,
    r.recency_days,
    r.frequency,
    r.monetary,
    r.rfm_segment,
    r.rfm_score,
    r.r_score,
    r.f_score,
    r.m_score
from customer_lifetime cl
left join rfm_segments r on cl.customer_key = r.customer_key