# Customer Analytics Dashboard

## Overview
Deep customer intelligence dashboard for Marketing, CRM, and Customer Success teams. Focuses on RFM segmentation, cohort retention analysis, lifetime value (LTV), and acquisition channel performance.

## Data Sources
- **Primary**: `analytics.rfm_segmentation` (customer-level RFM scores & segments)
- **Secondary**: `analytics.cohort_analysis` (cohort retention matrix)
- **Reference**: `marts.customer_analytics` (customer lifetime metrics)
- **Dimensions**: `dim_customer` (current attributes), `dim_date` (acquisition timing)

---

## Filter Bar (Top - Persistent)

### Global Filters
| Filter | Source | Default | Type |
|--------|--------|---------|------|
| Acquisition Year | dim_customer.acquisition_date | Last 2 years | Multi-select |
| Acquisition Channel | dim_customer.acquisition_channel | All | Multi-select |
| Customer Segment | dim_customer.segment | All | Multi-select |
| Customer Tier | dim_customer.tier | All | Multi-select |
| Country | dim_customer.country | All | Multi-select |
| RFM Segment | rfm_segmentation.rfm_segment | All | Multi-select |
| Cohort Month | cohort_analysis.cohort_month | Last 12 months | Date range |

---

## Tab 1: RFM Segmentation

### KPI Row (Segment Health)
1. **Total Customers** - `COUNT(DISTINCT customer_key)` from `rfm_segmentation`
2. **Champions %** - `% WHERE rfm_segment = 'Champions'`
3. **At Risk + Lost %** - `% WHERE rfm_segment IN ('At Risk', 'Lost')`
4. **Avg RFM Score** - `AVG(rfm_score)`
5. **Revenue from Champions** - `SUM(monetary) WHERE segment = 'Champions' / SUM(monetary)`

### Visualizations

#### A. RFM Segment Distribution (Treemap)
**Query**:
```sql
SELECT 
    rfm_segment,
    COUNT(*) as customer_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) as pct_of_base,
    SUM(monetary) as segment_revenue,
    ROUND(AVG(monetary), 2) as avg_monetary,
    ROUND(AVG(frequency), 1) as avg_frequency,
    ROUND(AVG(recency_days), 1) as avg_recency_days
FROM analytics.rfm_segmentation
WHERE rfm_segment IN ('Champions', 'Loyal Customers', 'Potential Loyalists', 'New Customers', 'At Risk', 'Lost')
GROUP BY rfm_segment
ORDER BY 
    CASE rfm_segment 
        WHEN 'Champions' THEN 1 
        WHEN 'Loyal Customers' THEN 2 
        WHEN 'Potential Loyalists' THEN 3 
        WHEN 'New Customers' THEN 4 
        WHEN 'At Risk' THEN 5 
        WHEN 'Lost' THEN 6 
    END
```
**Viz**: Treemap - Area = Customer Count, Color = Revenue (Green=High, Red=Low)
**Tooltip**: Segment name, Count, % of Base, Total Revenue, Avg Monetary, Avg Frequency, Avg Recency

#### B. RFM 3D Scatter / Bubble Chart
**Query**:
```sql
SELECT 
    customer_key,
    customer_id,
    rfm_segment,
    recency_days,
    frequency,
    monetary,
    r_score, f_score, m_score,
    lifetime_profit,
    avg_order_value,
    acquisition_channel
FROM analytics.rfm_segmentation
```
**Viz**: 3D Scatter / Bubble Chart
- X: Recency (days) - inverted so recent = right
- Y: Frequency - higher = top
- Z/Color: Monetary - size = monetary value
- **Alternative 2D**: X=Recency, Y=Frequency, Size=Monetary, Color=Segment
- **Quadrant Lines**: Median Recency, Median Frequency

#### C. Segment Migration Matrix (Sankey)
**Query**: (Compare current vs prior period RFM)
```sql
WITH current_rfm AS (
    SELECT customer_key, rfm_segment as current_segment
    FROM analytics.rfm_segmentation
),
prior_rfm AS (
    -- Use snapshot from 30 days ago (requires historical RFM table or recalculate)
    SELECT 
        customer_key,
        CASE 
            WHEN recency_days <= 30 AND frequency >= 5 AND monetary >= 500 THEN 'Champions'
            WHEN recency_days <= 60 AND frequency >= 3 AND monetary >= 200 THEN 'Loyal Customers'
            WHEN recency_days <= 30 AND frequency <= 2 THEN 'New Customers'
            WHEN recency_days > 90 AND frequency >= 3 THEN 'At Risk'
            WHEN recency_days > 120 AND frequency <= 2 AND monetary <= 100 THEN 'Lost'
            ELSE 'Potential Loyalists'
        END as prior_segment
    FROM (
        -- Recalculate RFM as of 30 days ago
        SELECT 
            c.customer_key,
            (DATE_SUB(CURRENT_DATE, 30) - MAX(s.order_date)) as recency_days,
            COUNT(DISTINCT s.transaction_number) as frequency,
            SUM(s.sales_amount) as monetary
        FROM fact_sales s
        JOIN dim_customer c ON s.customer_key = c.customer_key
        WHERE s.order_date <= DATE_SUB(CURRENT_DATE, 30)
        GROUP BY c.customer_key
    ) rfm_30d
)
SELECT 
    p.prior_segment,
    c.current_segment,
    COUNT(*) as customer_count
FROM prior_rfm p
JOIN current_rfm c ON p.customer_key = c.customer_key
GROUP BY p.prior_segment, c.current_segment
ORDER BY customer_count DESC
```
**Viz**: Sankey Diagram - Prior Segment (left) → Current Segment (right)
**Flow Width**: Customer Count
**Color**: By Current Segment

#### D. RFM Segment Detail Table
**Viz**: Sortable, filterable table
**Columns**: Customer ID, Name, Email, Segment, Tier, RFM Segment, R/F/M Scores, Recency Days, Frequency, Monetary, LTV, Avg Order Value, Acquisition Channel, Acquisition Date
**Actions**: 
- Row click → Customer 360 detail page
- Export → CSV for marketing campaigns

---

## Tab 2: Cohort Retention Analysis

### KPI Row
1. **Avg Month 1 Retention** - `AVG(retention_pct) WHERE period_number = 1`
2. **Avg Month 3 Retention** - `AVG(retention_pct) WHERE period_number = 3`
3. **Avg Month 6 Retention** - `AVG(retention_pct) WHERE period_number = 6`
4. **Cohort Revenue Trend** - Latest cohort LTV vs Prior cohort LTV

### Visualizations

#### A. Cohort Retention Heatmap (Primary)
**Query**:
```sql
SELECT 
    cr.cohort_month,
    cr.period_number,
    cr.cohort_size,
    cr.active_customers,
    cr.retention_pct,
    cr.revenue,
    cr.avg_revenue_per_user,
    cr.avg_transactions_per_user
FROM analytics.cohort_analysis cr
WHERE cr.cohort_month >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '18 months'
  AND cr.period_number IN (0, 1, 2, 3, 4, 5, 6, 9, 12)
ORDER BY cr.cohort_month, cr.period_number
```
**Viz**: Heatmap Matrix
- Rows: Cohort Month (newest top)
- Columns: Period Number (0, 1, 2, 3, 6, 9, 12)
- Cell Color: Retention % (Green=High, Red=Low)
- Cell Text: Retention % + Active Customers
- **Hover**: Cohort Size, Revenue, Avg Revenue/User, Avg Transactions/User
- **Row Total**: Cohort Lifetime Revenue (from cohort_lifetime_sales)

#### B. Cohort Retention Curves (Line Chart)
**Query**: Same as above
**Viz**: Line Chart - Multiple lines (one per cohort)
- X: Period Number (0-12)
- Y: Retention %
- Color: Cohort Month (gradient by time)
- **Highlight**: Hover cohort → bold line, show tooltip
- **Reference**: Benchmark line at 20%, 40%, 60%

#### C. Cohort Revenue Accumulation (Stacked Area)
**Query**:
```sql
SELECT 
    cr.cohort_month,
    cr.period_number,
    cr.revenue as period_revenue,
    SUM(cr.revenue) OVER (PARTITION BY cr.cohort_month ORDER BY cr.period_number) as cumulative_revenue,
    cr.cohort_size,
    cr.active_customers
FROM analytics.cohort_analysis cr
WHERE cr.cohort_month >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '12 months'
ORDER BY cr.cohort_month, cr.period_number
```
**Viz**: Stacked Area Chart
- X: Period Number
- Y: Cumulative Revenue
- Stack: Cohort Month
- **Alternative**: Side-by-side bar for each period showing period revenue

#### D. Cohort Quality Metrics (Table)
**Query**:
```sql
SELECT 
    cr.cohort_month,
    cr.cohort_size,
    cr.retention_pct as month_1_retention,
    LEAD(cr.retention_pct) OVER (PARTITION BY cr.cohort_month ORDER BY cr.period_number) as month_2_retention,
    LEAD(cr.retention_pct, 2) OVER (PARTITION BY cr.cohort_month ORDER BY cr.period_number) as month_3_retention,
    cl.cohort_lifetime_sales,
    cl.cohort_lifetime_profit,
    cl.avg_order_value,
    cl.avg_rfm_score,
    cl.analyzed_customers
FROM analytics.cohort_analysis cr
JOIN (
    SELECT DISTINCT cohort_month, cohort_lifetime_sales, cohort_lifetime_profit, 
           avg_order_value, avg_rfm_score, analyzed_customers
    FROM analytics.cohort_analysis
) cl ON cr.cohort_month = cl.cohort_month
WHERE cr.period_number = 1
ORDER BY cr.cohort_month DESC
```
**Viz**: Table with conditional formatting
**Columns**: Cohort Month, Size, M1/M2/M3 Retention, Lifetime Sales, Lifetime Profit, Avg Order Value, Avg RFM Score

---

## Tab 3: Lifetime Value (LTV) Analysis

### KPI Row
1. **Avg LTV (All Customers)** - `AVG(lifetime_sales)` from `customer_analytics`
2. **Avg LTV (Champions)** - `AVG(lifetime_sales) WHERE rfm_segment = 'Champions'`
3. **LTV:CAC Ratio** - `AVG(lifetime_profit) / AVG(CAC)` (CAC from marketing data)
4. **Payback Period (months)** - `AVG(customer_lifespan_days) / 30`

### Visualizations

#### A. LTV Distribution by Segment (Box Plot)
**Query**:
```sql
SELECT 
    ca.segment,
    ca.tier,
    ca.lifetime_sales as ltv,
    ca.lifetime_profit,
    ca.avg_order_value,
    ca.customer_lifespan_days,
    ca.acquisition_channel
FROM marts.customer_analytics ca
WHERE ca.lifetime_sales > 0
```
**Viz**: Box Plot / Violin Plot
- X: Customer Segment (Premium, Standard, Basic) or Tier
- Y: Lifetime Sales (LTV)
- Color: Acquisition Channel
- **Outliers**: Show as points

#### B. LTV by Acquisition Channel (Bar + Line)
**Query**:
```sql
SELECT 
    ca.acquisition_channel,
    COUNT(DISTINCT ca.customer_key) as customer_count,
    ROUND(AVG(ca.lifetime_sales), 2) as avg_ltv,
    ROUND(AVG(ca.lifetime_profit), 2) as avg_ltv_profit,
    ROUND(AVG(ca.avg_order_value), 2) as avg_order_value,
    ROUND(AVG(ca.customer_lifespan_days) / 30, 1) as avg_lifespan_months,
    SUM(ca.lifetime_sales) as total_ltv_revenue
FROM marts.customer_analytics ca
GROUP BY ca.acquisition_channel
ORDER BY avg_ltv DESC
```
**Viz**: Combination Chart
- Bars: Avg LTV (primary Y)
- Line: Customer Count (secondary Y)
- **Sort**: By Avg LTV descending

#### C. LTV vs CAC Scatter (Channel Efficiency)
**Query**: (Requires CAC data - join with marketing spend)
```sql
SELECT 
    ca.acquisition_channel,
    COUNT(DISTINCT ca.customer_key) as customers,
    ROUND(AVG(ca.lifetime_sales), 2) as avg_ltv,
    ROUND(AVG(ca.lifetime_profit), 2) as avg_ltv_profit,
    -- CAC would come from marketing_attribution table
    -- marketing_spend / customers as cac
    ROUND(AVG(ca.lifetime_profit) / NULLIF(marketing_spend / COUNT(DISTINCT ca.customer_key), 0), 2) as ltv_cac_ratio
FROM marts.customer_analytics ca
-- LEFT JOIN marketing_attribution ma ON ca.acquisition_channel = ma.channel
GROUP BY ca.acquisition_channel
```
**Viz**: Scatter Plot
- X: CAC (or proxy: 1/Conversion Rate)
- Y: LTV
- Size: Customer Count
- Color: Channel
- **Quadrant**: High LTV/Low CAC (Stars), High LTV/High CAC (Invest), Low LTV/Low CAC (Efficient), Low LTV/High CAC (Cut)

#### D. LTV Decay Curve (Time to Value)
**Query**:
```sql
SELECT 
    ca.customer_key,
    ca.acquisition_date,
    ca.lifetime_sales,
    ca.lifetime_profit,
    ca.first_purchase_date,
    ca.last_purchase_date,
    ca.customer_lifespan_days,
    -- Cumulative revenue by month since acquisition
    -- Requires fact_sales with order_date
    s.months_since_acquisition,
    SUM(s.sales_amount) OVER (PARTITION BY ca.customer_key ORDER BY s.months_since_acquisition) as cumulative_ltv
FROM marts.customer_analytics ca
JOIN (
    SELECT 
        f.customer_key,
        DATE_DIFF('month', c.acquisition_date, f.order_date) as months_since_acquisition,
        f.sales_amount
    FROM fact_sales f
    JOIN dim_customer c ON f.customer_key = c.customer_key
) s ON ca.customer_key = s.customer_key
WHERE ca.acquisition_date >= CURRENT_DATE - INTERVAL '24 months'
```
**Viz**: Line Chart - Average Cumulative LTV by Months Since Acquisition
- X: Months Since Acquisition (0-24)
- Y: Avg Cumulative LTV
- Lines: By Acquisition Channel / Segment
- **Annotation**: Payback period marker

---

## Tab 4: Customer 360 / Drill-Down

### Single Customer View (Parameterized by customer_key)

#### Customer Profile Card
**Query**:
```sql
SELECT 
    ca.customer_key, ca.customer_id, ca.first_name, ca.last_name, ca.email,
    ca.segment, ca.tier, ca.country, ca.acquisition_channel, ca.acquisition_date,
    ca.lifetime_transactions, ca.lifetime_quantity, ca.lifetime_sales, ca.lifetime_profit,
    ca.avg_order_value, ca.customer_lifespan_days,
    r.recency_days, r.frequency, r.monetary,
    r.rfm_segment, r.rfm_score, r.r_score, r.f_score, r.m_score,
    r.last_purchase_date
FROM marts.customer_analytics ca
LEFT JOIN analytics.rfm_segmentation r ON ca.customer_key = r.customer_key
WHERE ca.customer_key = {{customer_key}}
```

#### Purchase Timeline
**Query**:
```sql
SELECT 
    f.order_date,
    f.transaction_number,
    p.product_name, p.category, p.brand,
    f.quantity, f.unit_price, f.sales_amount, f.profit_amount, f.profit_margin_pct,
    st.store_name, st.region,
    promo.promotion_name, promo.discount_percent
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
JOIN dim_store st ON f.store_key = st.store_key
LEFT JOIN dim_promotion promo ON f.promotion_key = promo.promotion_key
WHERE f.customer_key = {{customer_key}}
ORDER BY f.order_date DESC
```

#### Category Affinity
**Query**:
```sql
SELECT 
    p.category, p.subcategory,
    COUNT(DISTINCT f.transaction_number) as transactions,
    SUM(f.quantity) as units,
    SUM(f.sales_amount) as revenue,
    ROUND(SUM(f.sales_amount) / NULLIF(SUM(f.sales_amount) OVER (), 0) * 100, 1) as pct_of_spend
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
WHERE f.customer_key = {{customer_key}}
GROUP BY p.category, p.subcategory
ORDER BY revenue DESC
```

---

## Tab 5: Acquisition Channel Performance

### KPI Row
1. **Total New Customers (Month)** - `COUNT WHERE acquisition_date in current month`
2. **Blended CAC** - `Marketing Spend / New Customers`
3. **Channel Mix %** - Top channel % of new customers
4. **Time to First Purchase** - `AVG(DATEDIFF(acquisition_date, first_visit))`

### Visualizations

#### A. Channel Funnel (Funnel Chart)
**Query**: (Requires marketing funnel data)
```sql
SELECT 
    'Visitors' as stage, SUM(visitors) as count, 1 as stage_order
FROM marketing_funnel WHERE channel = '{{channel}}' AND month = CURRENT_MONTH
UNION ALL
SELECT 'Leads', SUM(leads), 2 FROM marketing_funnel ...
UNION ALL
SELECT 'MQLs', SUM(mqls), 3 FROM marketing_funnel ...
UNION ALL
SELECT 'Customers', COUNT(DISTINCT ca.customer_key), 4
FROM marts.customer_analytics ca
WHERE DATE_TRUNC('month', ca.acquisition_date) = DATE_TRUNC('month', CURRENT_DATE)
```
**Viz**: Funnel Chart - Stage vs Count, Conversion % between stages

#### B. Channel Cohort Quality
**Query**:
```sql
SELECT 
    ca.acquisition_channel,
    DATE_TRUNC('month', ca.acquisition_date) as cohort_month,
    COUNT(DISTINCT ca.customer_key) as cohort_size,
    -- 3-month retention
    AVG(CASE WHEN r.recency_days <= 90 THEN 1 ELSE 0 END) * 100 as retention_90d,
    -- 3-month LTV
    AVG(CASE WHEN DATEDIFF('day', ca.acquisition_date, r.last_purchase_date) <= 90 
             THEN r.monetary ELSE 0 END) as ltv_90d,
    AVG(r.avg_order_value) as avg_order_value
FROM marts.customer_analytics ca
LEFT JOIN analytics.rfm_segmentation r ON ca.customer_key = r.customer_key
WHERE ca.acquisition_date >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY ca.acquisition_channel, DATE_TRUNC('month', ca.acquisition_date)
ORDER BY cohort_month DESC, cohort_size DESC
```
**Viz**: Table with heatmap formatting on Retention and LTV columns

#### C. Channel Cost Efficiency (Requires Spend Data)
**Viz**: Scatter - X: CAC, Y: 90-day LTV, Size: Volume, Color: Channel
**Quadrant Lines**: Median CAC, Median LTV

---

## Metabase Configuration

### Dashboard Parameters
```yaml
parameters:
  - name: customer_key
    type: number
    default: null
  - name: acquisition_year
    type: list
    default: [2024, 2025, 2026]
  - name: rfm_segments
    type: list
    default: ['Champions', 'Loyal Customers', 'Potential Loyalists', 'New Customers', 'At Risk', 'Lost']
  - name: cohort_months
    type: number
    default: 12
```

### Card Layout (1400px)
```
Row 1: Filters + Cohort Month Slider
Row 2: RFM KPIs (5 cards)
Row 3: RFM Treemap (50%) | RFM Scatter (50%)
Row 4: Segment Migration Sankey (full)
Row 5: Cohort Heatmap (full width, 600px)
Row 6: Cohort Curves (50%) | Cohort Revenue (50%)
Row 7: LTV by Channel (50%) | LTV Distribution (50%)
Row 8: Customer 360 (conditional - shows when customer_key set)
```

### Drill-through
- RFM Segment Treemap click → filters all cards to that segment
- Cohort Heatmap cell click → opens Cohort Detail with customer list
- Customer Table row click → sets `customer_key` parameter → shows Customer 360

---

## Tableau Configuration

### Calculated Fields
```tableau
// RFM Segment Order (for sorting)
CASE [rfm_segment]
    WHEN 'Champions' THEN 1
    WHEN 'Loyal Customers' THEN 2
    WHEN 'Potential Loyalists' THEN 3
    WHEN 'New Customers' THEN 4
    WHEN 'At Risk' THEN 5
    WHEN 'Lost' THEN 6
END

// Cohort Period Label
STR([period_number]) + "M"

// Retention Color Ramp
IF [retention_pct] >= 60 THEN "#16A34A"
ELSEIF [retention_pct] >= 40 THEN "#84CC16"
ELSEIF [retention_pct] >= 20 THEN "#F59E0B"
ELSEIF [retention_pct] >= 10 THEN "#FB923C"
ELSE "#DC2626" END

// LTV Tier
IF [lifetime_sales] >= 5000 THEN "Platinum"
ELSEIF [lifetime_sales] >= 2000 THEN "Gold"
ELSEIF [lifetime_sales] >= 500 THEN "Silver"
ELSE "Bronze" END

// Customer Health Score (0-100)
([r_score] * 20) + ([f_score] * 20) + ([m_score] * 20) + 
(CASE WHEN [recency_days] <= 30 THEN 20 ELSE 0 END) +
(CASE WHEN [frequency] >= 10 THEN 20 ELSE 0 END)
```

### Cohort Heatmap Setup
- **Mark Type**: Square
- **Rows**: Cohort Month (Discrete, Descending)
- **Columns**: Period Number (Discrete)
- **Color**: Retention % (Diverging: Red-White-Green, Center=20%)
- **Label**: Retention % + Active Count
- **Tooltip**: All cohort metrics
- **Size**: Fixed (square cells)

### Sankey Diagram (via Extension or Custom SQL)
- Use Tableau Extensions: "Sankey Diagram" or build with Sigmoid curves
- **Source**: Prior Segment, **Target**: Current Segment, **Weight**: Customer Count

---

## SQL Questions Reference

### Q1: Current RFM Distribution
```sql
SELECT 
    rfm_segment,
    COUNT(*) as customers,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) as pct,
    SUM(monetary) as revenue,
    AVG(monetary) as avg_monetary
FROM analytics.rfm_segmentation
GROUP BY rfm_segment
ORDER BY 
    CASE rfm_segment 
        WHEN 'Champions' THEN 1 WHEN 'Loyal Customers' THEN 2 
        WHEN 'Potential Loyalists' THEN 3 WHEN 'New Customers' THEN 4
        WHEN 'At Risk' THEN 5 WHEN 'Lost' THEN 6 END
```

### Q2: Cohort Retention Matrix
```sql
SELECT 
    cohort_month,
    period_number,
    cohort_size,
    active_customers,
    retention_pct,
    revenue,
    avg_revenue_per_user
FROM analytics.cohort_analysis
WHERE cohort_month >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '{{cohort_months}} months'
  AND period_number IN (0, 1, 2, 3, 6, 9, 12)
ORDER BY cohort_month, period_number
```

### Q3: LTV by Segment & Channel
```sql
SELECT 
    ca.segment,
    ca.acquisition_channel,
    COUNT(*) as customers,
    ROUND(AVG(ca.lifetime_sales), 2) as avg_ltv,
    ROUND(AVG(ca.lifetime_profit), 2) as avg_ltv_profit,
    ROUND(AVG(ca.avg_order_value), 2) as avg_aov,
    ROUND(AVG(ca.customer_lifespan_days) / 30, 1) as avg_lifespan_months
FROM marts.customer_analytics ca
GROUP BY ca.segment, ca.acquisition_channel
ORDER BY ca.segment, avg_ltv DESC
```

### Q4: Customer 360 Purchase History
```sql
SELECT 
    f.order_date,
    f.transaction_number,
    p.product_name, p.category, p.brand,
    f.quantity, f.unit_price, f.sales_amount, f.profit_amount,
    st.store_name, st.region,
    promo.promotion_name
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
JOIN dim_store st ON f.store_key = st.store_key
LEFT JOIN dim_promotion promo ON f.promotion_key = promo.promotion_key
WHERE f.customer_key = {{customer_key}}
ORDER BY f.order_date DESC
LIMIT 100
```

### Q5: Segment Migration (Current vs 90 Days Ago)
```sql
WITH current AS (
    SELECT customer_key, rfm_segment FROM analytics.rfm_segmentation
),
prior AS (
    SELECT 
        c.customer_key,
        CASE 
            WHEN (DATE_SUB(CURRENT_DATE, 90) - MAX(s.order_date)) <= 30 
                 AND COUNT(DISTINCT s.transaction_number) >= 5 
                 AND SUM(s.sales_amount) >= 500 THEN 'Champions'
            WHEN (DATE_SUB(CURRENT_DATE, 90) - MAX(s.order_date)) <= 60 
                 AND COUNT(DISTINCT s.transaction_number) >= 3 
                 AND SUM(s.sales_amount) >= 200 THEN 'Loyal Customers'
            WHEN (DATE_SUB(CURRENT_DATE, 90) - MAX(s.order_date)) <= 30 
                 AND COUNT(DISTINCT s.transaction_number) <= 2 THEN 'New Customers'
            WHEN (DATE_SUB(CURRENT_DATE, 90) - MAX(s.order_date)) > 90 
                 AND COUNT(DISTINCT s.transaction_number) >= 3 THEN 'At Risk'
            WHEN (DATE_SUB(CURRENT_DATE, 90) - MAX(s.order_date)) > 120 
                 AND COUNT(DISTINCT s.transaction_number) <= 2 
                 AND SUM(s.sales_amount) <= 100 THEN 'Lost'
            ELSE 'Potential Loyalists'
        END as prior_segment
    FROM fact_sales s
    JOIN dim_customer c ON s.customer_key = c.customer_key
    WHERE s.order_date <= DATE_SUB(CURRENT_DATE, 90)
    GROUP BY c.customer_key
)
SELECT 
    p.prior_segment,
    c.rfm_segment as current_segment,
    COUNT(*) as customer_count
FROM prior p
JOIN current c ON p.customer_key = c.customer_key
GROUP BY p.prior_segment, c.rfm_segment
ORDER BY customer_count DESC
```

---

## Alerting Rules

| Alert | Condition | Frequency | Channel |
|-------|-----------|-----------|---------|
| Churn Spike | At Risk + Lost > 30% of base | Daily | Slack #customer-success |
| Retention Drop | Month 1 retention < 25% for latest cohort | Weekly | Email VP Marketing |
| LTV Decline | Avg LTV MoM < -10% | Monthly | Dashboard |
| Channel Quality | New cohort 90-day retention < 20% | Weekly | Email Acquisition Team |

---

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial dashboard specification |