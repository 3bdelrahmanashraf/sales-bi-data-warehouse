# Executive KPI Dashboard - User Guide

## Overview
The Executive KPI Dashboard provides a high-level view of business health for C-suite and VP-level stakeholders. It shows key metrics across Revenue, Profitability, Transactions, and Customer dimensions with trend analysis and alerts.

**Access**: Metabase → Our Analytics → Dashboards → Executive KPI Dashboard
**Refresh**: Hourly (auto-refresh enabled)
**Data Freshness**: Daily snapshots from `analytics.kpi_snapshots`

---

## Dashboard Layout

### Top Row: KPI Cards (4 Cards)
| Card | Metric | Comparison | Visual Indicator |
|------|--------|------------|------------------|
| **Total Revenue** | Current month revenue | MoM %, YoY % | Green ↑ / Red ↓ |
| **Gross Profit Margin** | Current month margin % | Target: ≥ 35% | Gauge: Green ≥35%, Yellow 25-35%, Red <25% |
| **Total Transactions** | Current month count | vs Prior Month, vs 3M Avg | Trend indicator |
| **Active Customers** | Current month unique | vs Prior Month, YoY | Trend indicator |

### Middle Section: Trend Charts
| Chart | Description | Time Range | Key Features |
|-------|-------------|------------|--------------|
| **Revenue Trend** | Daily revenue (bars) + profit margin (line) | Last 90 days | Dual-axis, weekend highlights |
| **MoM Growth** | Monthly revenue bars with growth % labels | Last 12 months | Green/Red bars for positive/negative |
| **Category Margin** | Horizontal bars by product category | Current month | Margin % as bar length |
| **Top 10 Products** | Table with conditional formatting | Current month | Sortable, exportable |

### Bottom Row: Customer Health
| Chart | Description | Key Insights |
|-------|-------------|--------------|
| **Acquisition by Channel** | Pie (customers) + Bar (revenue) | Channel effectiveness |
| **Retention Heatmap** | Cohort retention matrix | Color-coded retention % |

---

## How to Use

### 1. Filtering Data
Use the filter bar at the top:
- **Fiscal Year**: Select reporting year (default: current)
- **Fiscal Month**: Select reporting month (default: current)
- **Comparison Period**: Choose comparison baseline
  - `Prior Month` - Month-over-month
  - `Prior Year` - Year-over-year
  - `3M Average` - vs 3-month rolling average

### 2. Drill-Through Actions
| Click On | Navigates To |
|----------|--------------|
| Category bar in "Category Margin" | Filters "Top 10 Products" table |
| Cohort row in "Retention Heatmap" | Highlights retention cells |
| Product name in "Top 10 Products" | Opens Product Detail dashboard (if configured) |

### 3. Reading the Gauge Chart
```
Margin %: 0% ──────── 25% ──────── 35% ──────── 50%
           │            │            │
           Red         Yellow       Green
         < 25%       25-35%      ≥ 35% (Target)
```

### 4. Cohort Retention Heatmap
- **Rows**: Acquisition cohort (newest at top)
- **Columns**: Months since acquisition (0, 1, 2, 3, 6)
- **Cell Color**: Green = High retention, Red = Low retention
- **Cell Text**: Retention % + Active customer count
- **Hover**: Shows cohort size, revenue, ARPU

---

## Key Metrics Definitions

| Metric | Formula | Business Meaning |
|--------|---------|------------------|
| **Total Revenue** | Σ daily revenue | Top-line performance |
| **Gross Margin %** | Σ profit / Σ revenue | Profitability efficiency |
| **Total Transactions** | Σ daily transaction count | Volume indicator |
| **Active Customers** | Avg daily unique customers | Customer base engagement |
| **MoM Growth** | (Current - Prior) / \|Prior\| | Momentum indicator |
| **Retention %** | Active in period / Cohort size | Customer loyalty |

---

## Alerts & Notifications

| Alert | Trigger | Frequency | Recipients |
|-------|---------|-----------|------------|
| Revenue Drop | MoM growth < -10% | Daily 9 AM | VP Sales, CFO |
| Margin Alert | Gross margin < 25% | Daily 9 AM | CFO, VP Ops |
| Transaction Drop | Transactions < 80% of 3M avg | Daily 9 AM | VP Sales |
| New Customer Drop | New customers < 70% of prior month | Weekly Mon | VP Marketing |

### Email Subscriptions
- **Daily Morning Snapshot**: 7:00 AM PDF delivery
- **Format**: PDF + CSV attachment
- **Manage**: Click subscription icon → "Manage subscriptions"

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No data" showing | Check Fiscal Year/Month filters match available data |
| Numbers don't match ERP | Verify data warehouse refresh completed (check Airflow) |
| Dashboard slow to load | Clear browser cache, try incognito mode |
| Gauge shows wrong color | Target threshold is 35% - configurable in Metabase admin |

---

## Data Sources
- **Primary**: `analytics.kpi_snapshots` (daily granularity)
- **Secondary**: `marts.sales_monthly` (monthly trends)
- **Reference**: `dim_date` (fiscal calendar)

---

## Version History
| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-03 | Initial release |

---
*For technical issues, contact the Data Team. For metric definitions, see the Data Dictionary.*