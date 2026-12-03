{{
    config(
        materialized='table',
        tags=['analytics', 'rfm', 'segmentation'],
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

-- Calculate RFM components per customer
customer_rfm as (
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
        -- Recency: days since last purchase
        (select max(order_date) from sales s2 where s2.customer_key = s.customer_key) as last_purchase_date,
        (select max(order_date) from sales s2 where s2.customer_key = s.customer_key) as last_order_date,
        -- Use the maximum date in the warehouse as reference
        (select max(order_date) from sales) as reference_date,
        -- Frequency: total transactions
        count(distinct s.transaction_number) as frequency,
        -- Monetary: total revenue
        sum(s.sales_amount) as monetary,
        -- Profit
        sum(s.profit_amount) as lifetime_profit,
        -- Avg order value
        round(sum(s.sales_amount) / nullif(count(distinct s.transaction_number), 0), 2) as avg_order_value,
        -- First purchase
        min(s.order_date) as first_purchase_date,
        -- Lifetime days
        datediff('day', min(s.order_date), max(s.order_date)) as customer_lifespan_days
    from {{ ref('dim_customer') }} c
    join sales s on c.customer_key = s.customer_key
    group by c.customer_key, c.customer_id, c.first_name, c.last_name, c.email,
             c.segment, c.tier, c.country, c.acquisition_channel, c.acquisition_date
),

-- Calculate RFM components
rfm_components as (
    select
        *,
        -- Recency: days since last purchase
        (reference_date - last_purchase_date) as recency_days,
        -- Frequency: already calculated
        -- Monetary: already calculated
        -- Percentile-based scoring (quintiles)
        ntile(5) over (order by recency_days desc) as recency_score,  -- Lower recency = better score
        ntile(5) over (order by frequency asc) as frequency_score,
        ntile(5) over (order by monetary asc) as monetary_score
    from (
        select *, (select max(order_date) from sales) as reference_date from customer_rfm
    ) sub
),

-- Calculate RFM score and segment
rfm_scored as (
    select
        *,
        (recency_score * 100 + frequency_score * 10 + monetary_score) as rfm_score,
        case
            when recency_score >= 4 and frequency_score >= 4 and monetary_score >= 4 then 'Champions'
            when recency_score >= 3 and frequency_score >= 3 and monetary_score >= 3 then 'Loyal Customers'
            when recency_score >= 4 and frequency_score <= 2 then 'New Customers'
            when recency_score <= 2 and frequency_score >= 3 then 'At Risk'
            when recency_score <= 2 and frequency_score <= 2 and monetary_score <= 2 then 'Lost'
            else 'Potential Loyalists'
        end as rfm_segment,
        current_timestamp as calculated_at
    from rfm_components
)

select
    customer_key,
    customer_id,
    first_name,
    last_name,
    email,
    segment as original_segment,
    tier,
    country,
    acquisition_channel,
    acquisition_date,
    last_purchase_date,
    recency_days,
    frequency,
    monetary,
    lifetime_profit,
    avg_order_value,
    first_purchase_date,
    customer_lifespan_days,
    recency_score,
    frequency_score,
    monetary_score,
    rfm_score,
    rfm_segment,
    calculated_at
from rfm_scored