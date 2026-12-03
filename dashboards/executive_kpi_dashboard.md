# Executive KPI Dashboard

## Overview
High-level executive summary dashboard showing key business health metrics across Revenue, Sales, Profitability, and Customer dimensions. Designed for C-suite and VP-level consumption.

## Data Sources
- **Primary**: `analytics.kpi_snapshots` (daily granularity)
- **Secondary**: `marts.sales_monthly` (monthly trends)
- **Reference**: `dim_date` for fiscal calendar alignment

---

## KPI Cards (Top Row - 4 Cards)

### 1. Total Revenue (Current Month)
**Metric**: `sum(total_revenue)` from `kpi_snapshots` where `date_key` in current fiscal month
**Comparison**: vs Prior Month (MoM %), vs Prior Year Same Month (YoY %)
**Visualization**: Large number card with sparkline trend (30 days)
**Color**: Green if MoM > 0, Red if MoM < 0

### 2. Gross Profit Margin
**Metric**: `avg(gross_margin_pct)` from `kpi_snapshots` current fiscal month
**Target**: ≥ 35% (configurable threshold)
**Visualization**: Gauge chart (0-50%) with target marker
**Color**: Green ≥ 35%, Yellow 25-35%, Red < 25%

### 3. Total Transactions
**Metric**: `sum(total_transactions)` from `kpi_snapshots` current fiscal month
**Comparison**: vs Prior Month, vs 3-Month Average
**Visualization**: Number card with trend indicator

### 4. Active Customers
**Metric**: `avg(unique_customers)` from `kpi_snapshots` current fiscal month
**Comparison**: vs Prior Month, YoY
**Visualization**: Number card with trend

---

## Trend Charts (Middle Section - 2x2 Grid)

### 5. Revenue Trend (Daily - Last 90 Days)
**Query**:
```sql
SELECT 
    d.date_value,
    k.total_revenue,
    k.total_profit,
    k.gross_margin_pct
FROM analytics.kpi_snapshots k
JOIN dim_date d ON k.date_key = d.date_key
WHERE d.date_value >= CURRENT_DATE - INTERVAL '90 days'
ORDER BY d.date_value
```
**Visualization**: Dual-axis line chart
- Primary Y: Revenue (bars)
- Secondary Y: Profit Margin % (line)
- X: Date (daily)
**Features**: Tooltip with daily values, highlight weekends

### 6. MoM Revenue Growth (Last 12 Months)
**Query**:
```sql
SELECT 
    d.fiscal_year,
    d.fiscal_month,
    SUM(k.total_revenue) as monthly_revenue,
    LAG(SUM(k.total_revenue)) OVER (ORDER BY d.fiscal_year, d.fiscal_month) as prev_month_revenue,
    ROUND((SUM(k.total_revenue) - LAG(SUM(k.total_revenue)) OVER (ORDER BY d.fiscal_year, d.fiscal_month)) 
          / NULLIF(LAG(SUM(k.total_revenue)) OVER (ORDER BY d.fiscal_year, d.fiscal_month), 0) * 100, 1) as mom_growth_pct
FROM analytics.kpi_snapshots k
JOIN dim_date d ON k.date_key = d.date_key
WHERE d.date_value >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY d.fiscal_year, d.fiscal_month
ORDER BY d.fiscal_year, d.fiscal_month
```
**Visualization**: Bar chart with growth % labels on bars
**Color**: Green bars for positive growth, Red for negative

### 7. Profitability Breakdown by Category (Current Month)
**Query**:
```sql
SELECT 
    p.category,
    SUM(f.sales_amount) as revenue,
    SUM(f.profit_amount) as profit,
    ROUND(SUM(f.profit_amount) / NULLIF(SUM(f.sales_amount), 0) * 100, 1) as margin_pct,
    SUM(f.quantity) as units_sold
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.fiscal_year = EXTRACT(YEAR FROM CURRENT_DATE) 
  AND d.fiscal_month = EXTRACT(MONTH FROM CURRENT_DATE)
GROUP BY p.category
ORDER BY revenue DESC
```
**Visualization**: Horizontal bar chart (margin % as bar length, revenue as label)
**Sort**: By revenue descending

### 8. Top 10 Products by Revenue (Current Month)
**Query**:
```sql
SELECT 
    p.product_name,
    p.category,
    SUM(f.sales_amount) as revenue,
    SUM(f.quantity) as units_sold,
    ROUND(SUM(f.profit_amount) / NULLIF(SUM(f.sales_amount), 0) * 100, 1) as margin_pct
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.fiscal_year = EXTRACT(YEAR FROM CURRENT_DATE) 
  AND d.fiscal_month = EXTRACT(MONTH FROM CURRENT_DATE)
GROUP BY p.product_name, p.category
ORDER BY revenue DESC
LIMIT 10
```
**Visualization**: Table with conditional formatting on margin %
**Columns**: Product, Category, Revenue, Units, Margin %

---

## Customer Health Section (Bottom Row)

### 9. Customer Acquisition by Channel (Current Month)
**Query**:
```sql
SELECT 
    c.acquisition_channel,
    COUNT(DISTINCT f.customer_key) as new_customers,
    SUM(f.sales_amount) as revenue_from_new,
    ROUND(AVG(f.sales_amount) / NULLIF(COUNT(DISTINCT f.transaction_number), 0), 2) as avg_first_order_value
FROM fact_sales f
JOIN dim_customer c ON f.customer_key = c.customer_key
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.fiscal_year = EXTRACT(YEAR FROM CURRENT_DATE) 
  AND d.fiscal_month = EXTRACT(MONTH FROM CURRENT_DATE)
  AND DATE_TRUNC('month', f.order_date) = DATE_TRUNC('month', c.acquisition_date)
GROUP BY c.acquisition_channel
ORDER BY new_customers DESC
```
**Visualization**: Pie chart (customers) + Bar chart (revenue)

### 10. Customer Retention Rate (Cohort-based)
**Query**:
```sql
SELECT 
    cr.cohort_month,
    cr.period_number,
    cr.retention_pct,
    cr.cohort_size
FROM analytics.cohort_analysis cr
WHERE cr.cohort_month >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '12 months'
  AND cr.period_number <= 6
ORDER BY cr.cohort_month, cr.period_number
```
**Visualization**: Cohort retention heatmap
- Rows: Cohort month
- Columns: Period number (0, 1, 2, 3, 6)
- Cells: Retention % (color intensity)
- Hover: Cohort size, active customers, revenue per user

---

## Metabase Configuration

### Dashboard Settings
- **Auto-refresh**: Every 1 hour
- **Timezone**: Business timezone (configurable)
- **Parameters**: 
  - `fiscal_year` (default: current)
  - `fiscal_month` (default: current)
  - `comparison_period` (options: 'prior_month', 'prior_year', '3m_avg')

### Card Arrangement (1200px width)
```
Row 1: [Revenue] [Margin] [Transactions] [Active Customers]  (4 cards, 300px each)
Row 2: [Revenue Trend - 90 days]                              (full width, 600px height)
Row 3: [MoM Growth] [Category Margin]                         (2 cards, 50% each)
Row 4: [Top 10 Products Table]                                (full width)
Row 5: [Acquisition Channel] [Retention Heatmap]              (2 cards, 50% each)
```

### Visualization Settings
- **Number Format**: 
  - Revenue: $#,##0 (compact: $1.2M)
  - Margin: #,##0.0%
  - Count: #,##0
- **Colors**: 
  - Primary: #2563EB (Blue 600)
  - Success: #16A34A (Green 600)
  - Warning: #F59E0B (Amber 500)
  - Danger: #DC2626 (Red 600)
  - Neutral: #6B7280 (Gray 500)

---

## Tableau Configuration

### Data Source
```
Connection: PostgreSQL (via PgBouncer)
Schema: analytics, marts
Tables: kpi_snapshots, sales_monthly, cohort_analysis, fact_sales, dim_*
```

### Calculated Fields
```tableau
// Fiscal Year
IF MONTH([date_value]) >= 10 THEN YEAR([date_value]) + 1 ELSE YEAR([date_value]) END

// Fiscal Month
IF MONTH([date_value]) >= 10 THEN MONTH([date_value]) - 9 ELSE MONTH([date_value]) + 3 END

// MoM Growth %
(SUM([total_revenue]) - LOOKUP(SUM([total_revenue]), -1)) / ABS(LOOKUP(SUM([total_revenue]), -1))

// Margin %
SUM([total_profit]) / SUM([total_revenue])

// Compact Revenue Format
IF ABS(SUM([total_revenue])) >= 1000000 THEN "$" + STR(ROUND(SUM([total_revenue])/1000000, 1)) + "M"
ELSEIF ABS(SUM([total_revenue])) >= 1000 THEN "$" + STR(ROUND(SUM([total_revenue])/1000, 1)) + "K"
ELSE "$" + STR(ROUND(SUM([total_revenue]), 0)) END
```

### Dashboard Layout (1280x720 minimum)
- **Container**: Vertical layout container
- **Top**: Horizontal container with 4 KPI worksheets (fixed height 120px)
- **Middle**: Tab container for trend views (Daily, Monthly, Quarterly)
- **Bottom**: Horizontal container with 2 worksheets (Channel, Retention)
- **Filters**: Floating filter pane (Fiscal Year, Fiscal Month, Region, Category)

### Parameter Controls
- `p_fiscal_year`: Integer List (2020-2030)
- `p_fiscal_month`: Integer List (1-12)
- `p_comparison`: String List ('Prior Month', 'Prior Year', '3M Average')

### Actions
- **Filter Action**: Click category bar → filters Top 10 Products table
- **Highlight Action**: Hover cohort row → highlights retention cells
- **URL Action**: Click product name → opens product detail dashboard

---

## SQL Questions Reference (for Metabase Native Queries)

### Q1: Current Month Revenue
```sql
SELECT SUM(total_revenue) as current_month_revenue
FROM analytics.kpi_snapshots k
JOIN dim_date d ON k.date_key = d.date_key
WHERE d.fiscal_year = {{fiscal_year}} AND d.fiscal_month = {{fiscal_month}}
```

### Q2: Prior Month Revenue
```sql
SELECT SUM(total_revenue) as prior_month_revenue
FROM analytics.kpi_snapshots k
JOIN dim_date d ON k.date_key = d.date_key
WHERE (d.fiscal_year = {{fiscal_year}} AND d.fiscal_month = {{fiscal_month}} - 1)
   OR (d.fiscal_month = 1 AND d.fiscal_year = {{fiscal_year}} - 1 AND {{fiscal_month}} = 1)
```

### Q3: Revenue Trend (Parameterized)
```sql
SELECT 
    d.date_value,
    SUM(k.total_revenue) as daily_revenue,
    SUM(k.total_profit) as daily_profit
FROM analytics.kpi_snapshots k
JOIN dim_date d ON k.date_key = d.date_key
WHERE d.date_value >= {{start_date}} AND d.date_value <= {{end_date}}
GROUP BY d.date_value
ORDER BY d.date_value
```

### Q4: Category Margin (Current Period)
```sql
SELECT 
    p.category,
    SUM(f.sales_amount) as revenue,
    ROUND(SUM(f.profit_amount) / NULLIF(SUM(f.sales_amount), 0) * 100, 1) as margin_pct
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
JOIN dim_date d ON f.date_key = d.date_key
WHERE d.fiscal_year = {{fiscal_year}} AND d.fiscal_month = {{fiscal_month}}
GROUP BY p.category
ORDER BY revenue DESC
```

### Q5: Cohort Retention Matrix
```sql
SELECT 
    cohort_month,
    period_number,
    retention_pct,
    cohort_size
FROM analytics.cohort_analysis
WHERE cohort_month >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '12 months'
  AND period_number IN (0, 1, 2, 3, 6)
ORDER BY cohort_month, period_number
```

---

## Alerting Rules (Metabase)

| Alert | Condition | Frequency | Recipients |
|-------|-----------|-----------|------------|
| Revenue Drop | MoM growth < -10% | Daily 9AM | VP Sales, CFO |
| Margin Alert | Gross margin < 25% | Daily 9AM | CFO, VP Ops |
| Transaction Drop | Transactions < 80% of 3M avg | Daily 9AM | VP Sales |
| New Customer Drop | New customers < 70% of prior month | Weekly Monday | VP Marketing |

---

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial dashboard specification |