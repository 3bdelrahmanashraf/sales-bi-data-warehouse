{{
    config(
        materialized='table',
        tags=['analytics', 'cohort'],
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
    select date_key, year, month, quarter, week_of_year, day_of_week_monday
    from {{ ref('dim_date') }}
),

-- Customer acquisition cohorts
cohorts as (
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
        date_trunc('month', c.acquisition_date::date) as cohort_month,
        c.customer_id as cohort_id
    from customer c
),

-- Cohort activity
cohort_activity as (
    select
        c.cohort_month,
        date_trunc('month', s.order_date::date) as activity_month,
        count(distinct c.customer_key) as active_customers,
        sum(s.sales_amount) as revenue,
        sum(s.quantity) as total_quantity,
        count(distinct s.transaction_number) as transactions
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

-- Cohort retention
cohort_retention as (
    select
        ca.cohort_month,
        ca.activity_month,
        ca.active_customers,
        cs.cohort_size,
        round(ca.active_customers::numeric / cs.cohort_size * 100, 1) as retention_pct,
        extract(month from ca.activity_month - ca.cohort_month) as period_number,
        ca.revenue,
        ca.total_quantity,
        ca.transactions,
        round(ca.revenue / nullif(ca.active_customers, 0), 2) as avg_revenue_per_user,
        round(ca.transactions::numeric / nullif(ca.active_customers, 0), 2) as avg_transactions_per_user
    from cohort_activity ca
    join cohort_sizes cs on ca.cohort_month = cs.cohort_month
),

-- Cohort lifetime metrics
cohort_lifetime as (
    select
        c.cohort_month,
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
    from cohorts c
    left join sales s on c.customer_key = s.customer_key
    group by c.cohort_month, c.customer_key, c.customer_id, c.first_name, c.last_name,
             c.email, c.segment, c.tier, c.country, c.acquisition_channel, c.acquisition_date
),

-- RFM Analysis within cohorts
rfm as (
    select
        cl.customer_key,
        cl.cohort_month,
        cl.lifetime_transactions,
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
    from cohort_lifetime cl
    left join (
        select * from {{ ref('customer_analytics') }}
    ) r on cl.customer_key = r.customer_key
)

-- Final output: cohort retention with revenue
select
    cr.cohort_month,
    cr.activity_month,
    cr.period_number,
    cr.cohort_size,
    cr.active_customers,
    cr.retention_pct,
    cr.revenue,
    cr.total_quantity,
    cr.transactions,
    cr.avg_revenue_per_user,
    cr.avg_transactions_per_user,
    -- Cohort lifetime aggregates
    sum(rfm.lifetime_sales) over (partition by cr.cohort_month) as cohort_lifetime_sales,
    sum(rfm.lifetime_profit) over (partition by cr.cohort_month) as cohort_lifetime_profit,
    avg(rfm.avg_order_value) over (partition by cr.cohort_month) as avg_order_value,
    avg(rfm.rfm_score) over (partition by cr.cohort_month) as avg_rfm_score,
    count(rfm.customer_key) over (partition by cr.cohort_month) as analyzed_customers,
    current_timestamp as refreshed_at
from cohort_retention cr
left join rfm on cr.cohort_month = rfm.cohort_month
order by cr.cohort_month, cr.activity_month