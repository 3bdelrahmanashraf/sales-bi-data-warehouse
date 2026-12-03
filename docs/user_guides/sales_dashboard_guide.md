# Sales Performance Dashboard - User Guide

## Overview
Granular sales analysis dashboard for Sales Managers and Regional Directors. Enables drill-down by Product, Store, Region, and Time dimensions with comparative analytics.

**Access**: Metabase → Our Analytics → Dashboards → Sales Performance Dashboard
**Refresh**: Hourly
**Data Source**: `marts.sales_performance` (finest granularity: day × store × product × segment × promotion)

---

## Dashboard Structure

### Global Filter Bar (Persistent Across All Tabs)
| Filter | Default | Description |
|--------|---------|-------------|
| Fiscal Year | Current | Reporting year |
| Fiscal Quarter | Current | Multi-select quarters |
| Fiscal Month | Current | Multi-select months |
| Week Range | Last 4 weeks | Date range picker |
| Region | All | Multi-select: North, South, East, West |
| Store Type | All | Multi-select |
| Product Category | All | Multi-select |
| Customer Segment | All | Multi-select: Premium, Standard, Basic |
| Promotion Type | All | Multi-select |

---

## Tab 1: Product Performance

### KPI Row
1. **Total Revenue** - Σ total_sales_amount
2. **Total Units** - Σ total_quantity
3. **Avg Order Value** - AVG avg_transaction_value
4. **Product Margin %** - Weighted AVG overall_profit_margin_pct

### Visualizations
| Chart | Description | Drill Action |
|-------|-------------|--------------|
| **Revenue by Category (Stacked Bar)** | Monthly revenue stacked by category | Click category → Subcategory breakdown |
| **Top/Bottom 20 Products (Butterfly)** | Top 20 right (green), Bottom 20 left (red) | Click product → Product detail |
| **Product Performance Matrix (Scatter)** | X=Revenue, Y=Margin, Size=Units, Color=Category | Quadrants: Stars, Cash Cows, Question Marks, Dogs |
| **Brand Performance Table** | Sortable with conditional formatting | Expand row → Top products per brand |

---

## Tab 2: Store & Region Performance

### KPI Row
1. **Total Stores Active** - COUNT DISTINCT store_name
2. **Revenue per Store** - AVG total_sales_amount by store
3. **Revenue per Sq Ft** - Σ revenue / Σ size_sqft
4. **Store Margin %** - Weighted AVG overall_profit_margin_pct

### Visualizations
| Chart | Description | Drill Action |
|-------|-------------|--------------|
| **Region Revenue Map** | Horizontal bar grouped by Region, colored by Store Type | Click region → Store detail |
| **Store Leaderboard** | Table with dual ranking (Revenue Rank, Efficiency Rank) | Click store → Store detail |
| **Store Type Comparison** | Grouped bar: X=Store Type, Group=Region | - |
| **Weekly Store Trend** | Small multiples (one line chart per store) | Highlight promo weeks |

---

## Tab 3: Time-Based Analysis

### KPI Row
1. **Current Week Revenue** - Latest week from sales_weekly
2. **WoW Growth** - Current vs Prior week
3. **Current Month Revenue** - From sales_monthly
4. **MoM Growth** - Current vs Prior month
5. **YoY Growth** - Same month prior year

### Visualizations
| Chart | Description |
|-------|-------------|
| **Daily Revenue with MA** | Daily + 7-day MA + 30-day MA lines |
| **Seasonal Decomposition** | Monthly bars grouped by year, YoY growth line |
| **Day/Hour Heatmap** | X=Hour (0-23), Y=Day of Week, Color=Revenue |
| **Fiscal Calendar View** | GitHub-style calendar heatmap by month |

---

## Tab 4: Promotion Effectiveness

### KPI Row
1. **Promo Revenue %** - Σ promo_sales / Σ total_sales_amount
2. **Promo Margin Impact** - AVG promo_margin - AVG non_promo_margin
3. **Active Promotions** - COUNT DISTINCT promotion_name
4. **Promo ROI** - Σ promo_revenue / Σ promo_discount_amount

### Visualizations
| Chart | Description | Key Insight |
|-------|-------------|-------------|
| **Promotion Type Performance** | Table with ROI calculation | Identify high/low ROI promos |
| **Promotion Lift Analysis** | Bar chart: Lift % by promotion/region | Baseline vs promo period comparison |
| **Discount vs Margin Trade-off** | Scatter: X=Discount %, Y=Achieved Margin | Quadrant analysis for efficiency |

---

## Tab 5: Customer Segment Performance

### KPI Row
1. **Premium Revenue %** - Σ premium_sales / Σ total_sales_amount
2. **Segment Margin Gap** - Premium Margin - Basic Margin
3. **Cross-segment Penetration** - % customers buying across segments
4. **Segment Growth** - MoM by segment

### Visualizations
| Chart | Description |
|-------|-------------|
| **Segment Revenue Mix** | Stacked area: X=Month, Stack=Segment |
| **Segment Profitability** | Bullet chart: Target vs Actual margin |
| **Customer Tier Migration** | Sankey: Prior Tier → Current Tier flows |

---

## How to Use

### 1. Applying Filters
- Click filter dropdown → select values → click **Apply**
- Use **Clear** to reset individual filters
- Use **Reset All** (top right) to clear all filters

### 2. Drill-Through Navigation
| Source | Target | Parameters Passed |
|--------|--------|-------------------|
| Category Bar | Product Detail | category, fiscal_year, fiscal_month |
| Region Bar | Store Detail | region, fiscal_year |
| Store Row | Store Detail | store_name, fiscal_year |
| Promotion Row | Promotion Detail | promotion_name, fiscal_year |

### 3. Exporting Data
- **Table**: Click ⋮ menu → "Download CSV"
- **Chart**: Click ⋮ menu → "Download PNG"
- **Dashboard**: Click subscription icon → "Download PDF"

### 4. Subscription Setup
1. Click **Subscribe** (bell icon)
2. Choose schedule: Daily 7:30 AM
3. Format: PDF
4. Add recipients: Sales team distribution list

---

## Key Metrics Definitions

| Metric | Formula | Business Use |
|--------|---------|--------------|
| **Revenue per Store** | Total Revenue / Active Stores | Store efficiency |
| **Revenue per Sq Ft** | Revenue / Store Size | Space productivity |
| **Promo ROI** | Promo Revenue / Discount Cost | Promotion efficiency |
| **Promo Lift %** | (Promo Period Avg - Baseline Avg) / Baseline Avg | Incremental impact |
| **Segment Margin Gap** | Premium Margin - Basic Margin | Segment profitability diff |

---

## Quadrant Definitions (Product Matrix)

| Quadrant | Revenue | Margin | Strategy |
|----------|---------|--------|----------|
| **Stars** | High | High | Invest, protect, grow |
| **Cash Cows** | High | Low | Optimize, maintain, milk |
| **Question Marks** | Low | High | Nurture, test, invest selectively |
| **Dogs** | Low | Low | Divest, discontinue, minimize |

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Unknown" in promotion filter | Select "All" to include non-promo sales |
| Store heatmap empty | Check Region filter matches store regions |
| YoY growth N/A | Need ≥ 2 years of data for comparison |
| Drill-through not working | Verify target dashboard published and accessible |

---

## Data Sources
- **Primary**: `marts.sales_performance` (day × store × product × segment × promo)
- **Aggregated**: `marts.sales_weekly`, `marts.sales_monthly`
- **Dimensions**: `dim_product`, `dim_store`, `dim_customer`, `dim_promotion`, `dim_date`

---

## Version History
| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-03 | Initial release |

---
*For technical issues, contact the Data Team. For metric definitions, see the Data Dictionary.*