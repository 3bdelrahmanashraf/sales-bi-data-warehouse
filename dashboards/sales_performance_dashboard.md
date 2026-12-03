# Sales Performance Dashboard

## Overview
Granular sales analysis dashboard for Sales Managers and Regional Directors. Enables drill-down by Product, Store, Region, and Time dimensions with comparative analytics.

## Data Sources
- **Primary**: `marts.sales_performance` (finest granularity: day × store × product × customer segment × promotion)
- **Aggregated**: `marts.sales_weekly`, `marts.sales_monthly`
- **Reference**: All 5 dimensions (customer, product, store, promotion, date)

---

## Filter Bar (Top - Persistent Across All Tabs)

### Global Filters
| Filter | Source | Default | Type |
|--------|--------|---------|------|
| Fiscal Year | dim_date.fiscal_year | Current | Single select |
| Fiscal Quarter | dim_date.fiscal_quarter | Current | Multi-select |
| Fiscal Month | dim_date.fiscal_month | Current | Multi-select |
| Week Range | dim_date.week_of_year | Last 4 weeks | Date range |
| Region | dim_store.region | All | Multi-select |
| Store Type | dim_store.store_type | All | Multi-select |
| Product Category | dim_product.category | All | Multi-select |
| Customer Segment | dim_customer.segment | All | Multi-select |
| Promotion Type | dim_promotion.promotion_type | All | Multi-select |

---

## Tab 1: Product Performance

### KPI Row
1. **Total Revenue** - `SUM(total_sales_amount)`
2. **Total Units** - `SUM(total_quantity)`
3. **Avg Order Value** - `AVG(avg_transaction_value)`
4. **Product Margin %** - `AVG(overall_profit_margin_pct)` weighted by revenue

### Visualizations

#### A. Revenue by Category (Stacked Bar - Time Series)
**Query**:
```sql
SELECT 
    d.fiscal_year,
    d.fiscal_month,
    p.category,
    SUM(sp.total_sales_amount) as revenue
FROM marts.sales_performance sp
JOIN dim_date d ON sp.year = d.fiscal_year AND sp.month = d.fiscal_month
JOIN dim_product p ON sp.category = p.category
WHERE d.fiscal_year = {{fiscal_year}}
GROUP BY d.fiscal_year, d.fiscal_month, p.category
ORDER BY d.fiscal_year, d.fiscal_month, revenue DESC
```
**Viz**: Stacked bar chart, X=Month, Y=Revenue, Stack=Category
**Drill**: Click category → Subcategory breakdown

#### B. Top/Bottom 20 Products (Butterfly Chart)
**Query**:
```sql
(
    SELECT product_name, category, brand, total_sales_amount as revenue, 
           total_quantity as units, overall_profit_margin_pct as margin,
           'Top' as rank_type
    FROM marts.sales_performance
    WHERE fiscal_year = {{fiscal_year}} AND fiscal_month = {{fiscal_month}}
    ORDER BY total_sales_amount DESC
    LIMIT 20
)
UNION ALL
(
    SELECT product_name, category, brand, total_sales_amount as revenue,
           total_quantity as units, overall_profit_margin_pct as margin,
           'Bottom' as rank_type
    FROM marts.sales_performance
    WHERE fiscal_year = {{fiscal_year}} AND fiscal_month = {{fiscal_month}}
      AND total_sales_amount > 0
    ORDER BY total_sales_amount ASC
    LIMIT 20
)
```
**Viz**: Butterfly/Barbell chart - Top 20 right (green), Bottom 20 left (red), Center=0
**Sort**: By revenue magnitude

#### C. Product Performance Matrix (Scatter Plot)
**Query**:
```sql
SELECT 
    product_name,
    category,
    brand,
    SUM(total_sales_amount) as revenue,
    SUM(total_quantity) as units,
    AVG(overall_profit_margin_pct) as avg_margin,
    COUNT(DISTINCT week_of_year) as weeks_active
FROM marts.sales_performance
WHERE fiscal_year = {{fiscal_year}}
GROUP BY product_name, category, brand
HAVING SUM(total_sales_amount) > 1000
```
**Viz**: Scatter plot
- X: Revenue (log scale)
- Y: Profit Margin %
- Size: Units Sold
- Color: Category
- Quadrant lines: Median Revenue, Median Margin
- **Quadrants**: Stars (High Rev, High Margin), Cash Cows (High Rev, Low Margin), Question Marks (Low Rev, High Margin), Dogs (Low Rev, Low Margin)

#### D. Brand Performance Table
**Viz**: Sortable table with conditional formatting
**Columns**: Brand, Category Count, Revenue, Units, Avg Margin, YoY Growth %
**Features**: Expandable rows → show top products per brand

---

## Tab 2: Store & Region Performance

### KPI Row
1. **Total Stores Active** - `COUNT(DISTINCT store_name)`
2. **Revenue per Store** - `AVG(total_sales_amount)` by store
3. **Revenue per Sq Ft** - `SUM(revenue) / SUM(size_sqft)` (join dim_store)
4. **Store Margin %** - `AVG(overall_profit_margin_pct)` weighted by store revenue

### Visualizations

#### A. Region Revenue Map (Choropleth or Bar)
**Query**:
```sql
SELECT 
    st.region,
    st.country,
    st.store_type,
    SUM(sp.total_sales_amount) as revenue,
    SUM(sp.total_quantity) as units,
    COUNT(DISTINCT sp.store_name) as store_count,
    ROUND(SUM(sp.total_sales_amount) / COUNT(DISTINCT sp.store_name), 0) as revenue_per_store,
    AVG(sp.overall_profit_margin_pct) as avg_margin
FROM marts.sales_performance sp
JOIN dim_store st ON sp.region = st.region AND sp.store_type = st.store_type
WHERE fiscal_year = {{fiscal_year}}
GROUP BY st.region, st.country, st.store_type
ORDER BY revenue DESC
```
**Viz**: Horizontal bar chart grouped by Region, colored by Store Type
**Drill**: Click region → Store-level detail

#### B. Store Performance Leaderboard
**Query**:
```sql
SELECT 
    store_name,
    region,
    store_type,
    size_sqft,
    SUM(total_sales_amount) as revenue,
    SUM(total_quantity) as units,
    ROUND(SUM(total_sales_amount) / size_sqft, 2) as revenue_per_sqft,
    AVG(overall_profit_margin_pct) as margin,
    COUNT(DISTINCT week_of_year) as active_weeks,
    -- Rank
    RANK() OVER (ORDER BY SUM(total_sales_amount) DESC) as revenue_rank,
    RANK() OVER (ORDER BY ROUND(SUM(total_sales_amount) / size_sqft, 2) DESC) as efficiency_rank
FROM marts.sales_performance sp
JOIN dim_store st ON sp.store_name = st.store_name
WHERE fiscal_year = {{fiscal_year}}
GROUP BY store_name, region, store_type, size_sqft
ORDER BY revenue DESC
```
**Viz**: Table with dual ranking columns (Revenue Rank, Efficiency Rank)
**Conditional**: Green if efficiency_rank ≤ 10, Red if revenue_rank > 50

#### C. Store Type Comparison (Grouped Bar)
**Query**:
```sql
SELECT 
    st.store_type,
    st.region,
    SUM(sp.total_sales_amount) as revenue,
    COUNT(DISTINCT sp.store_name) as store_count,
    AVG(sp.overall_profit_margin_pct) as avg_margin,
    SUM(sp.total_sales_amount) / COUNT(DISTINCT sp.store_name) as avg_revenue_per_store
FROM marts.sales_performance sp
JOIN dim_store st ON sp.region = st.region AND sp.store_type = st.store_type
WHERE fiscal_year = {{fiscal_year}}
GROUP BY st.store_type, st.region
```
**Viz**: Grouped bar chart - X=Store Type, Group=Region, Y=Revenue per Store
**Secondary**: Line overlay for Margin %

#### D. Weekly Store Trend (Small Multiples)
**Query**: Use `marts.sales_weekly`
```sql
SELECT 
    year, week_of_year, store_name, region,
    total_sales_amount, total_quantity, overall_profit_margin_pct
FROM marts.sales_weekly
WHERE fiscal_year = {{fiscal_year}} AND region IN ({{regions}})
ORDER BY store_name, year, week_of_year
```
**Viz**: Small multiples (one line chart per store)
- X: Week, Y: Revenue
- Reference line: Store average
- Highlight: Weeks with promotions

---

## Tab 3: Time-Based Analysis

### KPI Row
1. **Current Week Revenue** - Latest week from `sales_weekly`
2. **WoW Growth** - Current vs Prior week
3. **Current Month Revenue** - From `sales_monthly`
4. **MoM Growth** - Current vs Prior month
5. **YoY Growth** - Same month prior year

### Visualizations

#### A. Daily Revenue with Moving Averages
**Query**:
```sql
SELECT 
    d.date_value,
    SUM(f.sales_amount) as daily_revenue,
    AVG(SUM(f.sales_amount)) OVER (ORDER BY d.date_value ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) as ma_7,
    AVG(SUM(f.sales_amount)) OVER (ORDER BY d.date_value ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) as ma_30
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.date_value >= CURRENT_DATE - INTERVAL '90 days'
GROUP BY d.date_value
ORDER BY d.date_value
```
**Viz**: Line chart with 3 lines (Daily, MA7, MA30)
**Annotations**: Mark holidays, promotion periods

#### B. Seasonal Decomposition (Monthly)
**Query**:
```sql
SELECT 
    fiscal_year,
    fiscal_month,
    SUM(total_sales_amount) as monthly_revenue,
    LAG(SUM(total_sales_amount)) OVER (PARTITION BY fiscal_month ORDER BY fiscal_year) as prior_year_same_month,
    ROUND((SUM(total_sales_amount) - LAG(SUM(total_sales_amount)) OVER (PARTITION BY fiscal_month ORDER BY fiscal_year))
          / NULLIF(LAG(SUM(total_sales_amount)) OVER (PARTITION BY fiscal_month ORDER BY fiscal_year), 0) * 100, 1) as yoy_growth
FROM marts.sales_monthly
GROUP BY fiscal_year, fiscal_month
ORDER BY fiscal_year, fiscal_month
```
**Viz**: Grouped bar chart - X=Month, Group=Year, Y=Revenue
**Line**: YoY Growth % on secondary axis

#### C. Day of Week / Hour Heatmap
**Query**:
```sql
SELECT 
    d.day_of_week_monday as day_of_week,
    EXTRACT(HOUR FROM f.order_timestamp) as hour_of_day,  -- Requires timestamp in fact
    COUNT(DISTINCT f.transaction_number) as transactions,
    SUM(f.sales_amount) as revenue
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.date_value >= CURRENT_DATE - INTERVAL '90 days'
GROUP BY d.day_of_week_monday, EXTRACT(HOUR FROM f.order_timestamp)
ORDER BY d.day_of_week_monday, hour_of_day
```
**Viz**: Heatmap - X=Hour (0-23), Y=Day of Week (Mon-Sun), Color=Revenue/Transactions
**Note**: Requires `order_timestamp` in fact_sales (add if not present)

#### D. Fiscal Calendar View
**Query**:
```sql
SELECT 
    fiscal_year,
    fiscal_month,
    fiscal_quarter,
    SUM(total_sales_amount) as revenue,
    SUM(total_quantity) as units,
    AVG(overall_profit_margin_pct) as margin
FROM marts.sales_monthly
GROUP BY fiscal_year, fiscal_month, fiscal_quarter
ORDER BY fiscal_year, fiscal_month
```
**Viz**: Calendar heatmap (like GitHub contribution graph)
- Each cell = 1 month
- Color intensity = Revenue
- Tooltip: Revenue, Units, Margin, YoY%

---

## Tab 4: Promotion Effectiveness

### KPI Row
1. **Promo Revenue %** - `SUM(promo_sales) / SUM(total_sales_amount)`
2. **Promo Margin Impact** - `AVG(promo_margin) - AVG(non_promo_margin)`
3. **Active Promotions** - `COUNT(DISTINCT promotion_name)`
4. **Promo ROI** - `SUM(promo_revenue) / SUM(promo_discount_amount)`

### Visualizations

#### A. Promotion Type Performance
**Query**:
```sql
SELECT 
    promo.promotion_type,
    promo.promotion_name,
    SUM(sp.total_sales_amount) as promo_revenue,
    SUM(sp.total_discount_amount) as discount_given,
    ROUND(SUM(sp.total_discount_amount) / NULLIF(SUM(sp.total_sales_amount), 0) * 100, 1) as discount_rate,
    AVG(sp.overall_profit_margin_pct) as promo_margin,
    COUNT(DISTINCT sp.store_name) as stores_running,
    COUNT(DISTINCT sp.week_of_year) as weeks_active
FROM marts.sales_performance sp
JOIN dim_promotion promo ON sp.promotion_type = promo.promotion_type AND sp.promotion_name = promo.promotion_name
WHERE sp.promotion_key != {{unknown_member_key}}
  AND fiscal_year = {{fiscal_year}}
GROUP BY promo.promotion_type, promo.promotion_name
ORDER BY promo_revenue DESC
```
**Viz**: Table with ROI calculation column
**Calculated**: `ROI = promo_revenue / discount_given`

#### B. Promotion Lift Analysis
**Query**:
```sql
WITH promo_periods AS (
    SELECT 
        promotion_name,
        MIN(week_of_year) as start_week,
        MAX(week_of_year) as end_week,
        region
    FROM marts.sales_performance
    WHERE promotion_key != {{unknown_member_key}}
      AND fiscal_year = {{fiscal_year}}
    GROUP BY promotion_name, region
),
baseline AS (
    SELECT 
        p.promotion_name,
        p.region,
        AVG(sp.total_sales_amount) as baseline_revenue
    FROM promo_periods p
    JOIN marts.sales_performance sp 
      ON sp.region = p.region 
     AND sp.week_of_year BETWEEN p.start_week - 4 AND p.start_week - 1
     AND sp.promotion_key = {{unknown_member_key}}
     AND sp.fiscal_year = {{fiscal_year}}
    GROUP BY p.promotion_name, p.region
),
promo_perf AS (
    SELECT 
        p.promotion_name,
        p.region,
        AVG(sp.total_sales_amount) as promo_revenue
    FROM promo_periods p
    JOIN marts.sales_performance sp 
      ON sp.region = p.region 
     AND sp.week_of_year BETWEEN p.start_week AND p.end_week
     AND sp.promotion_name = p.promotion_name
     AND sp.fiscal_year = {{fiscal_year}}
    GROUP BY p.promotion_name, p.region
)
SELECT 
    b.promotion_name,
    b.region,
    b.baseline_revenue,
    p.promo_revenue,
    ROUND((p.promo_revenue - b.baseline_revenue) / NULLIF(b.baseline_revenue, 0) * 100, 1) as lift_pct
FROM baseline b
JOIN promo_perf p ON b.promotion_name = p.promotion_name AND b.region = p.region
```
**Viz**: Bar chart - X=Promotion, Group=Region, Y=Lift %
**Reference**: Line at 0% (no lift)

#### C. Discount Depth vs Margin Trade-off
**Query**:
```sql
SELECT 
    promo.promotion_name,
    promo.discount_percent,
    AVG(sp.overall_profit_margin_pct) as achieved_margin,
    SUM(sp.total_sales_amount) as revenue,
    SUM(sp.total_discount_amount) as total_discount
FROM marts.sales_performance sp
JOIN dim_promotion promo ON sp.promotion_key = promo.promotion_key
WHERE sp.promotion_key != {{unknown_member_key}}
  AND fiscal_year = {{fiscal_year}}
GROUP BY promo.promotion_name, promo.discount_percent
```
**Viz**: Scatter plot - X=Discount %, Y=Achieved Margin, Size=Revenue
**Quadrant**: High Discount/High Margin (efficient), High Discount/Low Margin (inefficient)

---

## Tab 5: Customer Segment Performance

### KPI Row
1. **Premium Revenue %** - `SUM(premium_sales) / SUM(total_sales_amount)`
2. **Segment Margin Gap** - `Premium Margin - Basic Margin`
3. **Cross-segment Penetration** - `% customers buying across segments`
4. **Segment Growth** - MoM by segment

### Visualizations

#### A. Segment Revenue Mix (Stacked Area)
**Query**:
```sql
SELECT 
    d.fiscal_year, d.fiscal_month,
    SUM(sp.premium_sales) as premium,
    SUM(sp.standard_sales) as standard,
    SUM(sp.basic_sales) as basic
FROM marts.sales_performance sp
JOIN dim_date d ON sp.year = d.fiscal_year AND sp.month = d.fiscal_month
WHERE d.fiscal_year >= {{fiscal_year}} - 1
GROUP BY d.fiscal_year, d.fiscal_month
ORDER BY d.fiscal_year, d.fiscal_month
```
**Viz**: Stacked area chart - X=Month, Y=Revenue, Stack=Segment

#### B. Segment Profitability Comparison
**Query** (requires joining back to fact for segment-level margin):
```sql
SELECT 
    c.segment,
    SUM(f.sales_amount) as revenue,
    SUM(f.profit_amount) as profit,
    ROUND(SUM(f.profit_amount) / NULLIF(SUM(f.sales_amount), 0) * 100, 1) as margin,
    COUNT(DISTINCT f.customer_key) as customers,
    ROUND(SUM(f.sales_amount) / COUNT(DISTINCT f.customer_key), 2) as revenue_per_customer
FROM fact_sales f
JOIN dim_customer c ON f.customer_key = c.customer_key
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.fiscal_year = {{fiscal_year}} AND d.fiscal_month = {{fiscal_month}}
GROUP BY c.segment
```
**Viz**: Bullet chart per segment - Target vs Actual margin

#### C. Customer Tier Migration
**Query**: (Requires SCD2 history - use dim_customer valid_from/valid_to)
```sql
SELECT 
    c.tier as current_tier,
    LAG(c.tier) OVER (PARTITION BY c.customer_id ORDER BY c.valid_from) as prior_tier,
    COUNT(*) as customer_count
FROM dim_customer c
WHERE c.valid_to IS NOT NULL  -- Changed tiers
  AND c.valid_from >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY c.tier, prior_tier
```
**Viz**: Sankey diagram - Prior Tier → Current Tier flows

---

## Metabase Configuration

### Dashboard Parameters
```yaml
parameters:
  - name: fiscal_year
    type: number
    default: "{{current_fiscal_year}}"
  - name: fiscal_month
    type: number
    default: "{{current_fiscal_month}}"
  - name: regions
    type: list
    default: ["North", "South", "East", "West"]
  - name: categories
    type: list
    default: ["Electronics", "Clothing", "Home & Garden", "Sports", "Books"]
```

### Card Layout (1400px width)
```
Row 1: Global Filter Bar (full width, 60px)
Row 2: Tab Navigation (full width)
Row 3: KPI Row (4 cards, 350px each)
Row 4: Primary Visualization (full width, 500px)
Row 5: Secondary Visualizations (2 cards, 50% each)
Row 6: Detail Table/Drill-down (full width)
```

### Drill-through Configuration
| Source Card | Target Dashboard | Pass Parameters |
|-------------|------------------|-----------------|
| Category Bar | Product Detail | category, fiscal_year, fiscal_month |
| Region Bar | Store Detail | region, fiscal_year |
| Store Row | Store Detail | store_name, fiscal_year |
| Promotion Row | Promotion Detail | promotion_name, fiscal_year |

---

## Tableau Configuration

### Data Source Joins
```
sales_performance (fact)
  LEFT JOIN dim_date ON year=fiscal_year AND month=fiscal_month
  LEFT JOIN dim_product ON category=category AND subcategory=subcategory AND brand=brand
  LEFT JOIN dim_store ON region=region AND store_type=store_type AND store_name=store_name
  LEFT JOIN dim_customer ON segment=segment AND tier=tier
  LEFT JOIN dim_promotion ON promotion_type=promotion_type AND promotion_name=promotion_name
```

### LOD Expressions (Key Calculations)
```tableau
// Revenue per Store (regardless of viz granularity)
{ FIXED [store_name] : SUM([total_sales_amount]) }

// Revenue per Sq Ft
SUM([total_sales_amount]) / SUM([size_sqft])

// Segment Revenue % of Total
SUM([premium_sales]) / SUM([total_sales_amount])

// Promotion Lift (Table Calc)
(ZN(SUM([promo_revenue])) - LOOKUP(ZN(SUM([promo_revenue])), -4)) / ABS(LOOKUP(ZN(SUM([promo_revenue])), -4))

// YoY Growth (Table Calc)
(SUM([total_sales_amount]) - LOOKUP(SUM([total_sales_amount]), -12)) / ABS(LOOKUP(SUM([total_sales_amount]), -12))

// Store Efficiency Rank
RANK(SUM([total_sales_amount]) / SUM([size_sqft]))

// Product Quadrant Classification
IF SUM([total_sales_amount]) > WINDOW_AVG(SUM([total_sales_amount])) 
   AND AVG([overall_profit_margin_pct]) > WINDOW_AVG(AVG([overall_profit_margin_pct]))
THEN "Stars"
ELSEIF SUM([total_sales_amount]) > WINDOW_AVG(SUM([total_sales_amount])) THEN "Cash Cows"
ELSEIF AVG([overall_profit_margin_pct]) > WINDOW_AVG(AVG([overall_profit_margin_pct])) THEN "Question Marks"
ELSE "Dogs" END
```

### Parameter Controls
- `p_fiscal_year`: Integer (2020-2030)
- `p_fiscal_month`: Integer (1-12)
- `p_region`: String List (All, North, South, East, West)
- `p_category`: String List (All + categories)
- `p_view_mode`: String ('Revenue', 'Units', 'Margin', 'Efficiency')

### Dashboard Actions
- **Filter**: Category click → filters all sheets
- **Highlight**: Region hover → highlights store marks
- **URL**: Product click → opens Product Detail dashboard with `?product={{product_name}}&year={{fiscal_year}}`
- **Set Parameter**: Store click → sets `p_store` parameter for detail view

---

## SQL Questions Reference

### Q1: Product Category Trend (Parameterized)
```sql
SELECT 
    d.fiscal_year, d.fiscal_month,
    p.category,
    SUM(sp.total_sales_amount) as revenue,
    SUM(sp.total_quantity) as units,
    AVG(sp.overall_profit_margin_pct) as margin
FROM marts.sales_performance sp
JOIN dim_date d ON sp.year = d.fiscal_year AND sp.month = d.fiscal_month
JOIN dim_product p ON sp.category = p.category
WHERE d.fiscal_year = {{fiscal_year}}
  AND p.category IN ({{categories}})
GROUP BY d.fiscal_year, d.fiscal_month, p.category
ORDER BY d.fiscal_year, d.fiscal_month, revenue DESC
```

### Q2: Store Efficiency Ranking
```sql
SELECT 
    st.store_name, st.region, st.store_type, st.size_sqft,
    SUM(sp.total_sales_amount) as revenue,
    ROUND(SUM(sp.total_sales_amount) / st.size_sqft, 2) as revenue_per_sqft,
    AVG(sp.overall_profit_margin_pct) as margin,
    RANK() OVER (ORDER BY SUM(sp.total_sales_amount) / st.size_sqft DESC) as efficiency_rank
FROM marts.sales_performance sp
JOIN dim_store st ON sp.store_name = st.store_name
WHERE sp.fiscal_year = {{fiscal_year}}
GROUP BY st.store_name, st.region, st.store_type, st.size_sqft
ORDER BY efficiency_rank
```

### Q3: Promotion ROI
```sql
SELECT 
    p.promotion_name, p.promotion_type, p.discount_percent,
    SUM(sp.total_sales_amount) as promo_revenue,
    SUM(sp.total_discount_amount) as discount_cost,
    ROUND(SUM(sp.total_sales_amount) / NULLIF(SUM(sp.total_discount_amount), 0), 2) as roi,
    AVG(sp.overall_profit_margin_pct) as promo_margin
FROM marts.sales_performance sp
JOIN dim_promotion p ON sp.promotion_key = p.promotion_key
WHERE sp.promotion_key != {{unknown_member_key}}
  AND sp.fiscal_year = {{fiscal_year}}
GROUP BY p.promotion_name, p.promotion_type, p.discount_percent
ORDER BY roi DESC
```

### Q4: Weekly Trend with Promo Overlay
```sql
SELECT 
    sw.year, sw.week_of_year,
    sw.store_name, sw.region,
    sw.total_sales_amount,
    sw.overall_profit_margin_pct,
    CASE WHEN sw.promotion_type IS NOT NULL AND sw.promotion_type != 'None' 
         THEN 1 ELSE 0 END as has_promotion
FROM marts.sales_weekly sw
WHERE sw.fiscal_year = {{fiscal_year}}
  AND sw.region IN ({{regions}})
ORDER BY sw.store_name, sw.year, sw.week_of_year
```

### Q5: Segment Cross-sell Analysis
```sql
WITH customer_segments AS (
    SELECT 
        f.customer_key,
        COUNT(DISTINCT c.segment) as segment_count,
        STRING_AGG(DISTINCT c.segment, ', ') as segments
    FROM fact_sales f
    JOIN dim_customer c ON f.customer_key = c.customer_key
    JOIN dim_date d ON f.date_key = d.date_key
    WHERE d.fiscal_year = {{fiscal_year}}
    GROUP BY f.customer_key
)
SELECT 
    segments,
    COUNT(*) as customer_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) as pct_of_customers
FROM customer_segments
GROUP BY segments
ORDER BY customer_count DESC
```

---

## Alerting Rules

| Alert | Condition | Frequency | Channel |
|-------|-----------|-----------|---------|
| Store Revenue Drop | Any store WoW < -20% | Daily | Slack #sales-ops |
| Category Decline | Category MoM < -15% | Weekly Mon | Email VP Merch |
| Promo Negative ROI | Active promo ROI < 1.0 | Daily | Slack #marketing |
| Segment Shift | Premium % < 25% of revenue | Weekly | Dashboard alert |

---

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial dashboard specification |