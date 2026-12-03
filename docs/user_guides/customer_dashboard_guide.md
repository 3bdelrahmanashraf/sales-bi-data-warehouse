# Customer Analytics Dashboard - User Guide

## Overview
Deep customer intelligence dashboard for Marketing, CRM, and Customer Success teams. Focuses on RFM segmentation, cohort retention analysis, lifetime value (LTV), and acquisition channel performance.

**Access**: Metabase → Our Analytics → Dashboards → Customer Analytics Dashboard
**Refresh**: Hourly
**Data Sources**: `analytics.rfm_segmentation`, `analytics.cohort_analysis`, `marts.customer_analytics`

---

## Dashboard Structure

### Global Filter Bar (Persistent)
| Filter | Default | Description |
|--------|---------|-------------|
| Acquisition Year | Last 2 years | Multi-select |
| Acquisition Channel | All | Multi-select |
| Customer Segment | All | Premium, Standard, Basic |
| Customer Tier | All | Platinum, Gold, Silver, Bronze |
| Country | All | Multi-select |
| RFM Segment | All | Champions, Loyal, Potential, New, At Risk, Lost |
| Cohort Month | Last 12 months | Date range |

---

## Tab 1: RFM Segmentation

### KPI Row (Segment Health)
1. **Total Customers** - COUNT DISTINCT customer_key
2. **Champions %** - % WHERE rfm_segment = 'Champions'
3. **At Risk + Lost %** - % WHERE rfm_segment IN ('At Risk', 'Lost')
4. **Avg RFM Score** - AVG rfm_score
5. **Revenue from Champions %** - Σ monetary (Champions) / Σ monetary (All)

### Visualizations
| Chart | Description | Action |
|-------|-------------|--------|
| **RFM Segment Distribution (Treemap)** | Area = Customer Count, Color = Revenue | Click segment → filters all cards |
| **RFM 3D Scatter / Bubble** | X=Recency, Y=Frequency, Size=Monetary, Color=Segment | Hover for customer details |
| **Segment Migration (Sankey)** | Prior Segment → Current Segment flows | Identify segment shifts |
| **RFM Detail Table** | Sortable, filterable, exportable | Row click → Customer 360 |

### RFM Segment Definitions
| Segment | Recency | Frequency | Monetary | Business Meaning |
|---------|---------|-----------|----------|------------------|
| **Champions** | ≤ 30 days | ≥ 5 | ≥ $500 | Best customers, high value, recent |
| **Loyal Customers** | ≤ 60 days | ≥ 3 | ≥ $200 | Consistent, good value |
| **Potential Loyalists** | ≤ 30 days | ≤ 2 | - | Recent, low frequency - nurture |
| **New Customers** | ≤ 30 days | 1 | - | First purchase - onboard |
| **At Risk** | > 90 days | ≥ 3 | - | Was loyal, now inactive - reactivate |
| **Lost** | > 120 days | ≤ 2 | ≤ $100 | Churned - win-back or suppress |

---

## Tab 2: Cohort Retention Analysis

### KPI Row
1. **Avg Month 1 Retention** - AVG retention_pct WHERE period_number = 1
2. **Avg Month 3 Retention** - AVG retention_pct WHERE period_number = 3
3. **Avg Month 6 Retention** - AVG retention_pct WHERE period_number = 6
4. **Cohort Revenue Trend** - Latest cohort LTV vs Prior cohort LTV

### Visualizations
| Chart | Description | Key Insight |
|-------|-------------|-------------|
| **Cohort Retention Heatmap** | Rows=Cohort Month, Cols=Period, Color=Retention % | Identify retention trends over time |
| **Retention Curves** | Lines per cohort over periods | Compare cohort quality |
| **Revenue Accumulation** | Stacked area: Cumulative revenue by period | LTV trajectory by cohort |
| **Cohort Quality Table** | M1/M2/M3 retention, Lifetime sales/profit | Quick cohort health check |

### Reading the Heatmap
- **Green cells** (≥ 40%): Strong retention
- **Yellow cells** (20-40%): Moderate retention
- **Red cells** (< 20%): Weak retention - investigate
- **Row totals**: Cohort lifetime revenue (hover)

---

## Tab 3: Lifetime Value (LTV) Analysis

### KPI Row
1. **Avg LTV (All)** - AVG lifetime_sales
2. **Avg LTV (Champions)** - AVG lifetime_sales WHERE rfm_segment = 'Champions'
3. **LTV:CAC Ratio** - AVG lifetime_profit / AVG CAC (requires marketing data)
4. **Payback Period** - AVG customer_lifespan_days / 30

### Visualizations
| Chart | Description |
|-------|-------------|
| **LTV Distribution (Box Plot)** | By Segment/Tier, colored by Channel |
| **LTV by Acquisition Channel** | Bars = Avg LTV, Line = Customer Count |
| **LTV vs CAC Scatter** | Quadrant: Stars, Invest, Efficient, Cut |
| **LTV Decay Curve** | Avg Cumulative LTV by Months Since Acquisition |

### LTV Tier Classification
| Tier | LTV Range | Strategy |
|------|-----------|----------|
| **Platinum** | ≥ $5,000 | VIP treatment, exclusive offers |
| **Gold** | $2,000 - $5,000 | Loyalty program, early access |
| **Silver** | $500 - $2,000 | Targeted promotions, cross-sell |
| **Bronze** | < $500 | Volume offers, win-back campaigns |

---

## Tab 4: Customer 360 / Drill-Down

### Single Customer View (Parameterized)
Enter a **Customer Key** in the filter bar to unlock:

#### Customer Profile Card
- Demographics: Name, Email, Segment, Tier, Country
- Acquisition: Channel, Date
- Lifetime: Transactions, Quantity, Sales, Profit, AOV, Lifespan
- RFM: Segment, Scores (R/F/M), Recency Days, Last Purchase

#### Purchase Timeline
- Chronological order history with product, store, promotion details
- Sortable by date, amount, category

#### Category Affinity
- Spend breakdown by category/subcategory
- % of total spend per category
- Identify cross-sell opportunities

---

## Tab 5: Acquisition Channel Performance

### KPI Row
1. **Total New Customers (Month)** - COUNT WHERE acquisition_date in current month
2. **Blended CAC** - Marketing Spend / New Customers
3. **Channel Mix %** - Top channel % of new customers
4. **Time to First Purchase** - AVG days from first visit to purchase

### Visualizations
| Chart | Description |
|-------|-------------|
| **Channel Funnel** | Visitors → Leads → MQLs → Customers |
| **Channel Cohort Quality** | Table: Retention 90d, LTV 90d by channel/cohort |
| **Channel Cost Efficiency** | Scatter: X=CAC, Y=90-day LTV, Size=Volume |

---

## How to Use

### 1. Segment Exploration
1. Click a segment in the **Treemap** → filters all visualizations
2. Use **RFM Segment** filter for multi-segment comparison
3. Export **Detail Table** for marketing campaign lists

### 2. Cohort Analysis
1. Adjust **Cohort Months** slider (6-24 months)
2. Hover heatmap cells for detailed metrics
3. Click cohort row in **Quality Table** → customer list

### 3. Customer 360
1. Enter **Customer Key** in filter bar
2. Profile card auto-populates
3. Click **Purchase Timeline** tab for history
4. Use **Category Affinity** for recommendations

### 4. Channel Optimization
1. Review **Channel Cohort Quality** table
2. Identify channels with high retention + high LTV
3. Compare **LTV vs CAC** for budget allocation

---

## Key Metrics Definitions

| Metric | Formula | Business Use |
|--------|---------|--------------|
| **RFM Score** | R_score + F_score + M_score (3-15) | Overall customer health |
| **Retention %** | Active in period / Cohort size | Cohort loyalty |
| **LTV** | Σ lifetime_sales | Customer lifetime value |
| **ARPU** | Revenue / Active users | Revenue per user |
| **Payback Period** | Lifespan / 30 | Months to recover CAC |
| **LTV:CAC** | LTV / CAC | Channel efficiency (target > 3) |

---

## Alerts & Notifications

| Alert | Trigger | Frequency | Channel |
|-------|---------|-----------|---------|
| Churn Spike | At Risk + Lost > 30% | Daily | Slack #customer-success |
| Retention Drop | Month 1 retention < 25% | Weekly Mon | Email VP Marketing |
| LTV Decline | Avg LTV MoM < -10% | Monthly | Dashboard |
| Channel Quality | New cohort 90d retention < 20% | Weekly | Email Acquisition Team |

---

## Data Sources
- **Primary**: `analytics.rfm_segmentation` (customer-level RFM)
- **Secondary**: `analytics.cohort_analysis` (cohort matrix)
- **Reference**: `marts.customer_analytics` (lifetime metrics)
- **Dimensions**: `dim_customer`, `dim_date`

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Sankey diagram not loading | Requires Tableau extension or Metabase 0.48+ |
| Customer 360 empty | Enter valid Customer Key in filter |
| Cohort data missing | Check cohort_analysis table has data |
| LTV seems low | Verify lifetime_sales calculation in dbt |

---

## Version History
| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-03 | Initial release |

---
*For technical issues, contact the Data Team. For segment definitions, see the RFM Methodology doc.*