# Inventory Dashboard - User Guide

## Overview
Operational inventory management dashboard for Supply Chain, Merchandising, and Store Operations teams. Tracks stock levels, turnover, stockout risk, days of supply, and reorder optimization across all products and stores.

**Access**: Metabase → Our Analytics → Dashboards → Inventory Dashboard
**Refresh**: Hourly (real-time capable with snapshot updates)
**Data Source**: `marts.inventory_mart` (current snapshot enriched with sales velocity)

---

## Dashboard Structure

### Global Filter Bar (Persistent)
| Filter | Default | Description |
|--------|---------|-------------|
| Snapshot Date | Latest | Single select from available snapshots |
| Region | All | Multi-select: North, South, East, West |
| Store Type | All | Multi-select |
| Product Category | All | Multi-select |
| Product Subcategory | All | Multi-select |
| Brand | All | Multi-select |
| Stock Status | All | OUT_OF_STOCK, REORDER_NEEDED, LOW_STOCK, IN_STOCK |
| Velocity Window | 30 days | Days for sales velocity calculation |

---

## Tab 1: Inventory Overview

### KPI Row (Inventory Health)
1. **Total Inventory Value (Cost)** - Σ inventory_value_cost
2. **Total Inventory Value (Retail)** - Σ inventory_value_retail
3. **Out of Stock Count** - COUNT WHERE stock_status = 'OUT_OF_STOCK'
4. **Reorder Needed Count** - COUNT WHERE stock_status = 'REORDER_NEEDED'
5. **Avg Days of Supply** - AVG days_of_supply (where not null)
6. **Inventory Turnover (Overall)** - AVG inventory_turnover (where not null)

### Visualizations
| Chart | Description | Action |
|-------|-------------|--------|
| **Stock Status Distribution** | Donut (SKU count) + Bar (Value at Cost/Retail) | Click status → filters reorder list |
| **Inventory Value by Category** | Stacked bar: X=Category, Stack=Subcategory | Hover for units, SKU count, turnover |
| **Days of Supply Histogram** | Buckets: Critical(0-7), Low(8-14), Healthy(15-30), Comfortable(31-60), High(61-90), Overstock(90+), No Velocity | Identify aging inventory |
| **Top 20 Overstock Items** | Table: DOS > 90 days, sorted by cost value | Conditional formatting on DOS |

---

## Tab 2: Stockout & Reorder Management

### KPI Row (Action Required)
1. **Critical OOS (Revenue Impact)** - Σ sales_amount_30d WHERE stock_status = 'OUT_OF_STOCK'
2. **Reorder Urgency** - COUNT WHERE stock_status = 'REORDER_NEEDED'
3. **Projected Stockouts (7 days)** - COUNT WHERE days_of_supply ≤ 7 AND > 0
4. **Reorder Value** - Σ (reorder_quantity × unit_cost) WHERE status IN ('REORDER_NEEDED', 'LOW_STOCK')

### Visualizations
| Chart | Description | Action |
|-------|-------------|--------|
| **Store Stockout Heatmap** | Rows=Store (by Region), Cols=OOS/Reorder/Low/OOS Rate/Lost Revenue | Click store → store detail |
| **Reorder Priority List** | Sortable table with Priority Score, Suggested Qty | Row click → Generate PO/Transfer |
| **Category Reorder Summary** | Horizontal bar: Category vs Reorder Value | Identify high-value categories |
| **Supplier/Lead Time View** | If supplier data available: Lead time, pending orders | Supplier coordination |

### Priority Score Calculation
```
Base Score by Status:
  OUT_OF_STOCK    = 100
  REORDER_NEEDED  = 75
  LOW_STOCK       = 50
  IN_STOCK        = 25

Urgency Bonus:
  DOS ≤ 3 days    = +25
  DOS 4-7 days    = +15
  DOS 8-14 days   = +5
  DOS > 14 days   = +0

Total Priority = Base + Bonus (max 125)
```

### Suggested Order Quantity
```
IF avg_daily_sales > 0:
    GREATEST(reorder_quantity, CEIL(avg_daily_sales × 30))
ELSE:
    reorder_quantity
```

---

## Tab 3: Turnover & Efficiency

### KPI Row
1. **Overall Inventory Turnover** - AVG inventory_turnover
2. **Turnover by Category** - Highest/Lowest turnover category
3. **Dead Stock Value** - Σ cost WHERE turnover < 1 OR DOS > 180
4. **Fast Movers %** - % SKUs with turnover > 6

### Visualizations
| Chart | Description | Quadrants |
|-------|-------------|-----------|
| **Turnover by Category** | Bar + benchmark line (4x/year) | Green ≥6, Yellow 2-6, Red <2 |
| **Turnover vs DOS Scatter** | X=DOS (log), Y=Turnover, Size=Value, Color=Category | Stars, Stockout Risk, New/Seasonal, Dead Stock |
| **Store Efficiency Ranking** | Table with dual ranking (Turnover Rank, OOS Rank) | Highlight OOS >5% & Turnover <2 |
| **Historical Turnover Trend** | Monthly line: Turnover + Total Value | Annotation for promotions/seasonality |

### Scatter Plot Quadrants
| Quadrant | Turnover | DOS | Interpretation | Action |
|----------|----------|-----|----------------|--------|
| **Stars** | High | Low | Efficient, well-managed | Maintain |
| **Stockout Risk** | High | High | Selling fast but low stock | Expedite reorder |
| **New/Seasonal** | Low | Low | New items or seasonal | Monitor |
| **Dead Stock** | Low | High | Not selling, excess stock | Markdown/Transfer |

---

## Tab 4: Inventory Aging & Dead Stock

### KPI Row
1. **Dead Stock Value** - Σ cost WHERE DOS > 180 OR turnover < 0.5
2. **Aging > 90 Days** - Σ cost WHERE DOS > 90
3. **Aging > 180 Days** - Σ cost WHERE DOS > 180
4. **Potential Markdown Recovery** - Σ (retail × 0.5) WHERE dead_stock

### Visualizations
| Chart | Description |
|-------|-------------|
| **Aging Waterfall** | Buckets: 0-30, 31-60, 61-90, 91-180, 180+, No Velocity |
| **Dead Stock Detail** | Table: Product, Store, Qty, DOS, Turnover, Cost, Retail, Last Sale, 50%/70% Markdown |
| **Category Aging Profile** | 100% stacked bar: % of value in each age bucket |

### Dead Stock Actions
| Action | When to Use |
|--------|-------------|
| **Mark for Clearance** | DOS > 180, turnover < 0.5, no recent sales |
| **Transfer Request** | Excess in one store, deficit in another (same region) |
| **Return to Vendor** | Within return window, vendor agreement exists |

### Markdown Recovery Estimates
- **50% Markdown**: Retail × 0.5 (typical clearance)
- **70% Markdown**: Retail × 0.3 (deep clearance)

---

## Tab 5: Store Transfer Optimization

### KPI Row
1. **Transfer Candidates** - Count of (Store A OOS + Store B Excess) pairs
2. **Transfer Value** - Estimated value of recommended transfers
3. **Inter-store Balancing Score** - % stores within 20% of regional avg DOS

### Visualizations
| Chart | Description | Action |
|-------|-------------|--------|
| **Regional Inventory Balance** | Dot plot: Region/Category vs Avg DOS with Min-Max range | High stddev = imbalance opportunity |
| **Transfer Recommendations** | Table: Excess Store → Deficit Store, Suggested Qty, Value | "Create Transfer Order" button |

### Transfer Logic
1. **Excess**: DOS > 60 days, IN_STOCK
2. **Deficit**: DOS 0-14 days, status IN (LOW_STOCK, REORDER_NEEDED, OUT_OF_STOCK)
3. **Same Region Only**: Transfers within region
4. **Suggested Qty**: MIN(excess_qty, reorder_point - deficit_qty)

---

## How to Use

### 1. Daily Operations (Store Ops)
1. Open **Tab 2: Stockout & Reorder** at 6:30 AM
2. Review **Reorder Priority List** - top items need immediate action
3. Click **Generate PO** for high-priority items
4. Check **Store Heatmap** for regional issues

### 2. Weekly Review (Supply Chain)
1. **Tab 3: Turnover** - identify categories with declining turnover
2. **Tab 4: Aging** - review dead stock for markdown decisions
3. **Tab 5: Transfers** - execute recommended transfers
4. Export **Reorder List** for procurement team

### 3. Monthly Planning (Merchandising)
1. **Tab 1: Overview** - category value distribution
2. **Tab 3: Turnover** - benchmark vs industry (4x/year)
3. **Tab 4: Aging** - seasonal transition planning
4. Adjust reorder points based on velocity trends

### 4. Alert Response
| Alert | Response |
|-------|----------|
| **Stockout Alert** (Real-time) | Immediate: Check Reorder Priority List, expedite PO |
| **Reorder Urgent** (Daily 8 AM) | Review top 50 items, confirm POs placed |
| **Dead Stock Growth** (Weekly) | Review Tab 4, approve markdowns/transfers |
| **Turnover Decline** (Monthly) | Category review with merchandising |
| **Inter-store Imbalance** (Weekly) | Execute Tab 5 transfers |

---

## Key Metrics Definitions

| Metric | Formula | Target | Business Use |
|--------|---------|--------|--------------|
| **Days of Supply** | Qty Available / Avg Daily Sales | 15-60 days | Stockout risk |
| **Inventory Turnover** | Annual COGS / Avg Inventory | > 4x/year | Efficiency |
| **Stockout Rate** | OOS SKUs / Total SKUs | < 2% | Service level |
| **Reorder Priority** | Status base + DOS urgency | > 75 = urgent | Action priority |
| **Dead Stock %** | Dead Stock Value / Total Value | < 5% | Capital efficiency |
| **Markdown Recovery** | Retail × markdown % | 30-50% | Loss mitigation |

---

## Conditional Formatting Rules

| Field | Green | Yellow | Red |
|-------|-------|--------|-----|
| stock_status | IN_STOCK | LOW_STOCK | OUT_OF_STOCK, REORDER_NEEDED |
| days_of_supply | > 30 | 15-30 | < 15 |
| inventory_turnover | > 6 | 2-6 | < 2 |
| oos_rate_pct | 0% | < 2% | > 5% |
| priority_score | < 50 | 50-75 | > 75 |

---

## Data Sources
- **Primary**: `marts.inventory_mart` (current snapshot + velocity)
- **Reference**: `dim_product`, `dim_store`, `dim_date`
- **Velocity**: `fact_sales` (last N days for daily sales calc)
- **History**: `stg_inventory_snapshots` (for trend analysis)

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No Velocity" for many SKUs | New products or no sales in velocity window - increase window |
| DOS = NULL | No sales history - check fact_sales for recent data |
| Transfer recommendations empty | No excess/deficit pairs in same region |
| Turnover seems wrong | Verify COGS calculation in inventory_mart dbt model |
| Snapshot date old | Check Airflow inventory snapshot DAG |

---

## Version History
| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-03 | Initial release |

---
*For technical issues, contact the Data Team. For inventory policies, see the Supply Chain Operations Manual.*