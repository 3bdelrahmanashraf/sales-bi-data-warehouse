# Inventory Dashboard

## Overview
Operational inventory management dashboard for Supply Chain, Merchandising, and Store Operations teams. Tracks stock levels, turnover, stockout risk, days of supply, and reorder optimization across all products and stores.

## Data Sources
- **Primary**: `marts.inventory_mart` (current snapshot enriched with sales velocity)
- **Reference**: `dim_product`, `dim_store`, `dim_date`, `fact_sales` (for velocity calculations)
- **Staging**: `stg_inventory_snapshots` (historical snapshots for trend analysis)

---

## Filter Bar (Top - Persistent)

### Global Filters
| Filter | Source | Default | Type |
|--------|--------|---------|------|
| Snapshot Date | inventory_mart.snapshot_date | Latest | Single select |
| Region | dim_store.region | All | Multi-select |
| Store Type | dim_store.store_type | All | Multi-select |
| Product Category | dim_product.category | All | Multi-select |
| Product Subcategory | dim_product.subcategory | All | Multi-select |
| Brand | dim_product.brand | All | Multi-select |
| Stock Status | inventory_mart.stock_status | All | Multi-select |
| Date Range (Velocity) | fact_sales.order_date | Last 30 days | Date range |

---

## Tab 1: Inventory Overview

### KPI Row (Inventory Health)
1. **Total Inventory Value (Cost)** - `SUM(inventory_value_cost)`
2. **Total Inventory Value (Retail)** - `SUM(inventory_value_retail)`
3. **Out of Stock Count** - `COUNT WHERE stock_status = 'OUT_OF_STOCK'`
4. **Reorder Needed Count** - `COUNT WHERE stock_status = 'REORDER_NEEDED'`
5. **Avg Days of Supply** - `AVG(days_of_supply) WHERE days_of_supply IS NOT NULL`
6. **Inventory Turnover (Overall)** - `AVG(inventory_turnover) WHERE inventory_turnover IS NOT NULL`

### Visualizations

#### A. Stock Status Distribution (Donut + Bar)
**Query**:
```sql
SELECT 
    stock_status,
    COUNT(*) as sku_count,
    SUM(inventory_value_cost) as value_at_cost,
    SUM(inventory_value_retail) as value_at_retail,
    SUM(quantity_on_hand) as total_units,
    SUM(quantity_available) as available_units
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY stock_status
ORDER BY 
    CASE stock_status 
        WHEN 'OUT_OF_STOCK' THEN 1 
        WHEN 'REORDER_NEEDED' THEN 2 
        WHEN 'LOW_STOCK' THEN 3 
        WHEN 'IN_STOCK' THEN 4 
    END
```
**Viz**: 
- Donut: SKU Count by Status (Red=OOS, Orange=Reorder, Yellow=Low, Green=In Stock)
- Bar: Inventory Value by Status (Cost vs Retail side-by-side)

#### B. Inventory Value by Category (Stacked Bar)
**Query**:
```sql
SELECT 
    category,
    subcategory,
    SUM(inventory_value_cost) as value_at_cost,
    SUM(inventory_value_retail) as value_at_retail,
    SUM(quantity_on_hand) as units_on_hand,
    COUNT(*) as sku_count,
    AVG(inventory_turnover) as avg_turnover
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY category, subcategory
ORDER BY value_at_cost DESC
```
**Viz**: Stacked Bar - X=Category, Stack=Subcategory, Y=Value at Cost
**Hover**: Units, SKU Count, Avg Turnover

#### C. Days of Supply Distribution (Histogram)
**Query**:
```sql
SELECT 
    CASE 
        WHEN days_of_supply IS NULL THEN 'No Velocity'
        WHEN days_of_supply <= 7 THEN '0-7 Days (Critical)'
        WHEN days_of_supply <= 14 THEN '8-14 Days (Low)'
        WHEN days_of_supply <= 30 THEN '15-30 Days (Healthy)'
        WHEN days_of_supply <= 60 THEN '31-60 Days (Comfortable)'
        WHEN days_of_supply <= 90 THEN '61-90 Days (High)'
        ELSE '90+ Days (Overstock)'
    END as dos_bucket,
    COUNT(*) as sku_count,
    SUM(inventory_value_cost) as value_at_cost
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY dos_bucket
ORDER BY 
    CASE dos_bucket
        WHEN 'No Velocity' THEN 0
        WHEN '0-7 Days (Critical)' THEN 1
        WHEN '8-14 Days (Low)' THEN 2
        WHEN '15-30 Days (Healthy)' THEN 3
        WHEN '31-60 Days (Comfortable)' THEN 4
        WHEN '61-90 Days (High)' THEN 5
        ELSE 6 END
```
**Viz**: Histogram / Horizontal Bar - Bucket vs SKU Count, Color by Bucket (Red→Green)

#### D. Top 20 Overstock Items (Table)
**Query**:
```sql
SELECT 
    product_name, category, brand, store_name, region,
    quantity_on_hand, quantity_available,
    days_of_supply, inventory_turnover,
    inventory_value_cost, inventory_value_retail,
    reorder_point, reorder_quantity
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND days_of_supply > 90
  AND inventory_value_cost > 0
ORDER BY inventory_value_cost DESC
LIMIT 20
```
**Viz**: Table with conditional formatting on Days of Supply (Red > 180, Orange 90-180)

---

## Tab 2: Stockout & Reorder Management

### KPI Row (Action Required)
1. **Critical OOS (Revenue Impact)** - `SUM(sales_amount_30d) WHERE stock_status = 'OUT_OF_STOCK'`
2. **Reorder Urgency** - `COUNT WHERE stock_status = 'REORDER_NEEDED'`
3. **Projected Stockouts (7 days)** - `COUNT WHERE days_of_supply <= 7 AND days_of_supply > 0`
4. **Reorder Value** - `SUM(reorder_quantity * unit_cost) WHERE stock_status IN ('REORDER_NEEDED', 'LOW_STOCK')`

### Visualizations

#### A. Store-Level Stockout Heatmap
**Query**:
```sql
SELECT 
    store_name, region, store_type,
    COUNT(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 END) as oos_count,
    COUNT(CASE WHEN stock_status = 'REORDER_NEEDED' THEN 1 END) as reorder_count,
    COUNT(CASE WHEN stock_status = 'LOW_STOCK' THEN 1 END) as low_stock_count,
    COUNT(*) as total_skus,
    ROUND(COUNT(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 END) * 100.0 / COUNT(*), 1) as oos_rate_pct,
    SUM(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN sales_amount_30d ELSE 0 END) as lost_revenue_30d
FROM marts.inventory_mart im
LEFT JOIN (
    SELECT product_id, store_id, SUM(sales_amount) as sales_amount_30d
    FROM fact_sales
    WHERE order_date >= CURRENT_DATE - INTERVAL '30 days'
    GROUP BY product_id, store_id
) sv ON im.product_id = sv.product_id AND im.store_id = sv.store_id
WHERE im.snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY store_name, region, store_type
ORDER BY oos_rate_pct DESC
```
**Viz**: Heatmap Matrix
- Rows: Store (grouped by Region)
- Columns: OOS Count, Reorder Count, Low Stock Count, OOS Rate %, Lost Revenue
- Color: OOS Rate (Green=0%, Red=High)

#### B. Reorder Priority List (Actionable Table)
**Query**:
```sql
SELECT 
    im.product_name, im.category, im.brand,
    im.store_name, im.region,
    im.quantity_available, im.reorder_point, im.reorder_quantity,
    im.days_of_supply, im.avg_daily_sales,
    im.inventory_value_cost,
    sv.total_sold_30d,
    -- Priority Score
    CASE 
        WHEN im.stock_status = 'OUT_OF_STOCK' THEN 100
        WHEN im.stock_status = 'REORDER_NEEDED' THEN 75
        WHEN im.stock_status = 'LOW_STOCK' THEN 50
        ELSE 25
    END + 
    CASE 
        WHEN im.days_of_supply <= 3 THEN 25
        WHEN im.days_of_supply <= 7 THEN 15
        WHEN im.days_of_supply <= 14 THEN 5
        ELSE 0
    END as priority_score,
    -- Suggested Order Qty
    CASE 
        WHEN im.avg_daily_sales > 0 THEN GREATEST(im.reorder_quantity, CEIL(im.avg_daily_sales * 30))
        ELSE im.reorder_quantity
    END as suggested_order_qty,
    im.stock_status
FROM marts.inventory_mart im
LEFT JOIN (
    SELECT product_id, store_id, SUM(quantity) as total_sold_30d
    FROM fact_sales
    WHERE order_date >= CURRENT_DATE - INTERVAL '30 days'
    GROUP BY product_id, store_id
) sv ON im.product_id = sv.product_id AND im.store_id = sv.store_id
WHERE im.snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND im.stock_status IN ('OUT_OF_STOCK', 'REORDER_NEEDED', 'LOW_STOCK')
ORDER BY priority_score DESC, im.inventory_value_cost DESC
```
**Viz**: Sortable Table with Row Actions
- **Columns**: Product, Store, Available, Reorder Pt, Days Supply, Daily Sales, Priority, Suggested Qty, Status
- **Row Click**: Generate PO / Transfer request
- **Export**: CSV for procurement team

#### C. Category Reorder Summary
**Query**:
```sql
SELECT 
    category,
    COUNT(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 END) as oos_skus,
    COUNT(CASE WHEN stock_status = 'REORDER_NEEDED' THEN 1 END) as reorder_skus,
    SUM(CASE WHEN stock_status IN ('REORDER_NEEDED', 'LOW_STOCK') 
         THEN reorder_quantity * unit_cost ELSE 0 END) as reorder_value_cost,
    SUM(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN sales_amount_30d ELSE 0 END) as lost_revenue
FROM marts.inventory_mart im
LEFT JOIN (
    SELECT product_id, store_id, SUM(sales_amount) as sales_amount_30d
    FROM fact_sales
    WHERE order_date >= CURRENT_DATE - INTERVAL '30 days'
    GROUP BY product_id, store_id
) sv ON im.product_id = sv.product_id AND im.store_id = sv.store_id
WHERE im.snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY category
ORDER BY reorder_value_cost DESC
```
**Viz**: Horizontal Bar - Category vs Reorder Value, stacked by Status

#### D. Supplier/Lead Time View (If supplier data available)
**Query**: (Requires supplier dimension)
```sql
-- Placeholder for supplier integration
SELECT 
    s.supplier_name,
    COUNT(DISTINCT im.product_id) as skus,
    COUNT(CASE WHEN im.stock_status IN ('OUT_OF_STOCK', 'REORDER_NEEDED') THEN 1 END) as action_skus,
    AVG(s.lead_time_days) as avg_lead_time,
    SUM(im.reorder_quantity * im.unit_cost) as pending_order_value
FROM marts.inventory_mart im
JOIN dim_product p ON im.product_id = p.product_id
JOIN dim_supplier s ON p.supplier_id = s.supplier_id
WHERE im.snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND im.stock_status IN ('OUT_OF_STOCK', 'REORDER_NEEDED', 'LOW_STOCK')
GROUP BY s.supplier_name
ORDER BY action_skus DESC
```

---

## Tab 3: Turnover & Efficiency

### KPI Row
1. **Overall Inventory Turnover** - `AVG(inventory_turnover) WHERE inventory_turnover IS NOT NULL`
2. **Turnover by Category** - Category with highest/lowest turnover
3. **Dead Stock Value** - `SUM(inventory_value_cost) WHERE inventory_turnover < 1 OR days_of_supply > 180`
4. **Fast Movers %** - `% SKUs with turnover > 6`

### Visualizations

#### A. Turnover by Category (Bar + Benchmark)
**Query**:
```sql
SELECT 
    category,
    AVG(inventory_turnover) as avg_turnover,
    MEDIAN(inventory_turnover) as median_turnover,
    COUNT(*) as sku_count,
    SUM(inventory_value_cost) as total_value,
    SUM(CASE WHEN inventory_turnover >= 6 THEN 1 ELSE 0 END) as fast_movers,
    SUM(CASE WHEN inventory_turnover < 1 THEN 1 ELSE 0 END) as slow_movers
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND inventory_turnover IS NOT NULL
GROUP BY category
ORDER BY avg_turnover DESC
```
**Viz**: Bar Chart with Benchmark Line
- X: Category, Y: Avg Turnover
- Reference Line: Industry Benchmark (e.g., 4x/year)
- Color: Green ≥ 6, Yellow 2-6, Red < 2

#### B. Turnover vs Days of Supply Scatter (Product Efficiency)
**Query**:
```sql
SELECT 
    product_name, category, brand, store_name,
    inventory_turnover, days_of_supply,
    inventory_value_cost, avg_daily_sales,
    quantity_on_hand
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND inventory_turnover IS NOT NULL
  AND days_of_supply IS NOT NULL
```
**Viz**: Scatter Plot
- X: Days of Supply (log scale)
- Y: Inventory Turnover
- Size: Inventory Value
- Color: Category
- **Quadrants**: 
  - High Turnover, Low DOS = Efficient (Stars)
  - High Turnover, High DOS = Stockout Risk
  - Low Turnover, Low DOS = New/Seasonal
  - Low Turnover, High DOS = Dead Stock

#### C. Store Efficiency Ranking
**Query**:
```sql
SELECT 
    store_name, region, store_type,
    COUNT(*) as total_skus,
    AVG(inventory_turnover) as avg_turnover,
    SUM(inventory_value_cost) as total_inventory_value,
    SUM(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 ELSE 0 END) as oos_count,
    ROUND(SUM(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) as oos_rate,
    RANK() OVER (ORDER BY AVG(inventory_turnover) DESC) as turnover_rank,
    RANK() OVER (ORDER BY SUM(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 ELSE 0 END) * 100.0 / COUNT(*)) as oos_rank
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY store_name, region, store_type
ORDER BY avg_turnover DESC
```
**Viz**: Table with Dual Ranking
**Conditional**: Highlight stores with OOS Rate > 5% and Turnover < 2

#### D. Historical Turnover Trend (Monthly)
**Query**: (Requires historical inventory_mart snapshots)
```sql
SELECT 
    DATE_TRUNC('month', snapshot_date) as month,
    AVG(inventory_turnover) as avg_turnover,
    SUM(inventory_value_cost) as total_value,
    COUNT(CASE WHEN stock_status = 'OUT_OF_STOCK' THEN 1 END) as oos_count
FROM marts.inventory_mart
WHERE snapshot_date >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY DATE_TRUNC('month', snapshot_date)
ORDER BY month
```
**Viz**: Line Chart - Month vs Avg Turnover (primary), Total Value (secondary)
**Annotation**: Mark major promotions, season changes

---

## Tab 4: Inventory Aging & Dead Stock

### KPI Row
1. **Dead Stock Value** - `SUM(inventory_value_cost) WHERE days_of_supply > 180 OR inventory_turnover < 0.5`
2. **Aging > 90 Days** - `SUM(inventory_value_cost) WHERE days_of_supply > 90`
3. **Aging > 180 Days** - `SUM(inventory_value_cost) WHERE days_of_supply > 180`
4. **Potential Markdown Recovery** - `SUM(inventory_value_retail * 0.5) WHERE dead_stock`

### Visualizations

#### A. Inventory Aging Waterfall
**Query**:
```sql
SELECT 
    '0-30 Days' as age_bucket,
    SUM(CASE WHEN days_of_supply BETWEEN 0 AND 30 THEN inventory_value_cost ELSE 0 END) as value
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL
SELECT '31-60 Days', SUM(CASE WHEN days_of_supply BETWEEN 31 AND 60 THEN inventory_value_cost ELSE 0 END)
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL
SELECT '61-90 Days', SUM(CASE WHEN days_of_supply BETWEEN 61 AND 90 THEN inventory_value_cost ELSE 0 END)
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL
SELECT '91-180 Days', SUM(CASE WHEN days_of_supply BETWEEN 91 AND 180 THEN inventory_value_cost ELSE 0 END)
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL
SELECT '180+ Days', SUM(CASE WHEN days_of_supply > 180 THEN inventory_value_cost ELSE 0 END)
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL
SELECT 'No Velocity', SUM(CASE WHEN days_of_supply IS NULL THEN inventory_value_cost ELSE 0 END)
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
```
**Viz**: Waterfall Chart - Age Bucket vs Value
**Color**: Green (0-30), Light Green (31-60), Yellow (61-90), Orange (91-180), Red (180+), Gray (No Velocity)

#### B. Dead Stock Detail (Actionable)
**Query**:
```sql
SELECT 
    product_name, category, brand, store_name, region,
    quantity_on_hand, days_of_supply, inventory_turnover,
    inventory_value_cost, inventory_value_retail,
    unit_cost, unit_price,
    (inventory_value_retail - inventory_value_cost) as potential_loss,
    ROUND(inventory_value_retail * 0.5, 2) as markdown_50_recovery,
    ROUND(inventory_value_retail * 0.3, 2) as markdown_70_recovery,
    last_sale_date
FROM (
    SELECT 
        im.*,
        MAX(f.order_date) as last_sale_date
    FROM marts.inventory_mart im
    LEFT JOIN fact_sales f ON im.product_id = f.product_id AND im.store_id = f.store_id
    WHERE im.snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
      AND (im.days_of_supply > 180 OR im.inventory_turnover < 0.5 OR im.days_of_supply IS NULL)
      AND im.quantity_on_hand > 0
    GROUP BY im.product_name, im.category, im.brand, im.store_name, im.region,
             im.quantity_on_hand, im.days_of_supply, im.inventory_turnover,
             im.inventory_value_cost, im.inventory_value_retail,
             im.unit_cost, im.unit_price
) dead
ORDER BY inventory_value_cost DESC
```
**Viz**: Table with Action Buttons
- **Columns**: Product, Store, Qty, Days Supply, Turnover, Cost Value, Retail Value, Last Sale, 50% Markdown, 70% Markdown
- **Actions**: "Mark for Clearance", "Transfer Request", "Return to Vendor"

#### C. Category Aging Profile (Stacked Bar)
**Query**:
```sql
SELECT 
    category,
    SUM(CASE WHEN days_of_supply BETWEEN 0 AND 30 THEN inventory_value_cost ELSE 0 END) as "0-30",
    SUM(CASE WHEN days_of_supply BETWEEN 31 AND 60 THEN inventory_value_cost ELSE 0 END) as "31-60",
    SUM(CASE WHEN days_of_supply BETWEEN 61 AND 90 THEN inventory_value_cost ELSE 0 END) as "61-90",
    SUM(CASE WHEN days_of_supply BETWEEN 91 AND 180 THEN inventory_value_cost ELSE 0 END) as "91-180",
    SUM(CASE WHEN days_of_supply > 180 THEN inventory_value_cost ELSE 0 END) as "180+",
    SUM(CASE WHEN days_of_supply IS NULL THEN inventory_value_cost ELSE 0 END) as "No Velocity"
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY category
```
**Viz**: 100% Stacked Bar - Category vs % of Value in each Age Bucket
**Highlight**: Categories with > 20% in 180+ bucket

---

## Tab 5: Store Transfer Optimization

### KPI Row
1. **Transfer Candidates** - Count of (Store A OOS + Store B Excess)
2. **Transfer Value** - Estimated value of recommended transfers
3. **Inter-store Balancing Score** - % of stores within 20% of regional avg DOS

### Visualizations

#### A. Regional Inventory Balance
**Query**:
```sql
SELECT 
    region,
    category,
    AVG(days_of_supply) as avg_dos,
    STDDEV(days_of_supply) as dos_stddev,
    MIN(days_of_supply) as min_dos,
    MAX(days_of_supply) as max_dos,
    COUNT(DISTINCT store_name) as store_count
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND days_of_supply IS NOT NULL
GROUP BY region, category
HAVING STDDEV(days_of_supply) > 15
ORDER BY dos_stddev DESC
```
**Viz**: Dot Plot - Region/Category vs Avg DOS, with Min-Max range bars
**Highlight**: High stddev = imbalance opportunity

#### B. Transfer Recommendations (Excess → Deficit)
**Query**:
```sql
WITH excess AS (
    SELECT 
        product_id, store_id, store_name, region,
        quantity_available, days_of_supply, inventory_value_cost,
        'EXCESS' as type
    FROM marts.inventory_mart
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
      AND days_of_supply > 60
      AND stock_status = 'IN_STOCK'
),
deficit AS (
    SELECT 
        product_id, store_id, store_name, region,
        quantity_available, days_of_supply, inventory_value_cost,
        'DEFICIT' as type
    FROM marts.inventory_mart
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
      AND days_of_supply BETWEEN 0 AND 14
      AND stock_status IN ('LOW_STOCK', 'REORDER_NEEDED', 'OUT_OF_STOCK')
)
SELECT 
    e.product_id, p.product_name, p.category,
    e.store_name as from_store, e.region as from_region,
    e.quantity_available as excess_qty, e.days_of_supply as from_dos,
    d.store_name as to_store, d.region as to_region,
    d.quantity_available as deficit_qty, d.days_of_supply as to_dos,
    LEAST(e.quantity_available, GREATEST(d.reorder_point - d.quantity_available, 0)) as suggested_transfer_qty,
    e.inventory_value_cost * (LEAST(e.quantity_available, GREATEST(d.reorder_point - d.quantity_available, 0)) / e.quantity_available) as transfer_value
FROM excess e
JOIN deficit d ON e.product_id = d.product_id AND e.region = d.region
JOIN dim_product p ON e.product_id = p.product_id
WHERE e.quantity_available > 0
  AND d.quantity_available < d.reorder_point
ORDER BY transfer_value DESC
LIMIT 50
```
**Viz**: Table with Transfer Action Buttons
- **Columns**: Product, From Store (Excess Qty, DOS), To Store (Deficit Qty, DOS), Suggested Transfer Qty, Transfer Value
- **Action**: "Create Transfer Order"

---

## Metabase Configuration

### Dashboard Parameters
```yaml
parameters:
  - name: snapshot_date
    type: date
    default: "latest"
  - name: regions
    type: list
    default: ["North", "South", "East", "West"]
  - name: categories
    type: list
    default: ["Electronics", "Clothing", "Home & Garden", "Sports", "Books"]
  - name: velocity_window
    type: number
    default: 30
    description: "Days for sales velocity calculation"
```

### Card Layout (1400px)
```
Row 1: Filters + Snapshot Date Selector
Row 2: Overview KPIs (6 cards)
Row 3: Stock Status Donut (30%) | Value by Category (70%)
Row 4: DOS Histogram (50%) | Overstock Table (50%)
Row 5: Store Stockout Heatmap (full)
Row 6: Reorder Priority Table (full)
Row 7: Turnover by Category (50%) | Turnover Scatter (50%)
Row 8: Aging Waterfall (50%) | Dead Stock Table (50%)
Row 9: Transfer Recommendations (full)
```

### Conditional Formatting Rules
| Field | Green | Yellow | Red |
|-------|-------|--------|-----|
| stock_status | IN_STOCK | LOW_STOCK | OUT_OF_STOCK, REORDER_NEEDED |
| days_of_supply | > 30 | 15-30 | < 15 |
| inventory_turnover | > 6 | 2-6 | < 2 |
| oos_rate_pct | 0% | < 2% | > 5% |

---

## Tableau Configuration

### Calculated Fields
```tableau
// Stock Status Order
CASE [stock_status]
    WHEN 'OUT_OF_STOCK' THEN 1
    WHEN 'REORDER_NEEDED' THEN 2
    WHEN 'LOW_STOCK' THEN 3
    WHEN 'IN_STOCK' THEN 4
END

// DOS Bucket
IF ISNULL([days_of_supply]) THEN "No Velocity"
ELSEIF [days_of_supply] <= 7 THEN "0-7 Critical"
ELSEIF [days_of_supply] <= 14 THEN "8-14 Low"
ELSEIF [days_of_supply] <= 30 THEN "15-30 Healthy"
ELSEIF [days_of_supply] <= 60 THEN "31-60 Comfortable"
ELSEIF [days_of_supply] <= 90 THEN "61-90 High"
ELSE "90+ Overstock" END

// Priority Score
CASE [stock_status]
    WHEN 'OUT_OF_STOCK' THEN 100
    WHEN 'REORDER_NEEDED' THEN 75
    WHEN 'LOW_STOCK' THEN 50
    ELSE 25
END +
IF [days_of_supply] <= 3 THEN 25
ELSEIF [days_of_supply] <= 7 THEN 15
ELSEIF [days_of_supply] <= 14 THEN 5
ELSE 0 END

// Dead Stock Flag
IF [days_of_supply] > 180 OR [inventory_turnover] < 0.5 OR ISNULL([days_of_supply]) THEN 1 ELSE 0 END

// Transfer Candidate
IF [stock_status] = 'IN_STOCK' AND [days_of_supply] > 60 THEN "Excess"
ELSEIF [stock_status] IN ('OUT_OF_STOCK', 'REORDER_NEEDED', 'LOW_STOCK') THEN "Deficit"
ELSE "Balanced" END
```

### Store Heatmap Setup
- **Mark Type**: Square
- **Rows**: Store Name (Nested under Region)
- **Columns**: Status Metrics (OOS Count, Reorder Count, Low Stock, OOS Rate, Lost Revenue)
- **Color**: OOS Rate % (Red-Green diverging, Center=0%)
- **Size**: Fixed squares

### Scatter Plot Quadrants (Turnover vs DOS)
- **Reference Lines**: 
  - X (DOS): 30 days (vertical)
  - Y (Turnover): 4x (horizontal)
- **Quadrant Annotations**: Text marks at corners

---

## SQL Questions Reference

### Q1: Current Stock Status Summary
```sql
SELECT 
    stock_status,
    COUNT(*) as sku_count,
    SUM(inventory_value_cost) as value_at_cost,
    SUM(quantity_on_hand) as units_on_hand
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
GROUP BY stock_status
ORDER BY 
    CASE stock_status 
        WHEN 'OUT_OF_STOCK' THEN 1 
        WHEN 'REORDER_NEEDED' THEN 2 
        WHEN 'LOW_STOCK' THEN 3 
        WHEN 'IN_STOCK' THEN 4 END
```

### Q2: Reorder List with Priority
```sql
SELECT 
    im.product_name, im.category, im.store_name, im.region,
    im.quantity_available, im.reorder_point, im.reorder_quantity,
    im.days_of_supply, im.avg_daily_sales, im.inventory_value_cost,
    im.stock_status,
    CASE 
        WHEN im.stock_status = 'OUT_OF_STOCK' THEN 100
        WHEN im.stock_status = 'REORDER_NEEDED' THEN 75
        WHEN im.stock_status = 'LOW_STOCK' THEN 50
        ELSE 25
    END +
    CASE 
        WHEN im.days_of_supply <= 3 THEN 25
        WHEN im.days_of_supply <= 7 THEN 15
        WHEN im.days_of_supply <= 14 THEN 5
        ELSE 0
    END as priority_score
FROM marts.inventory_mart im
WHERE im.snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND im.stock_status IN ('OUT_OF_STOCK', 'REORDER_NEEDED', 'LOW_STOCK')
ORDER BY priority_score DESC, im.inventory_value_cost DESC
```

### Q3: Turnover by Category
```sql
SELECT 
    category,
    AVG(inventory_turnover) as avg_turnover,
    COUNT(*) as sku_count,
    SUM(inventory_value_cost) as total_value,
    SUM(CASE WHEN inventory_turnover >= 6 THEN 1 ELSE 0 END) as fast_movers,
    SUM(CASE WHEN inventory_turnover < 1 THEN 1 ELSE 0 END) as slow_movers
FROM marts.inventory_mart
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
  AND inventory_turnover IS NOT NULL
GROUP BY category
ORDER BY avg_turnover DESC
```

### Q4: Dead Stock Aging
```sql
SELECT 
    '0-30 Days' as bucket, SUM(CASE WHEN days_of_supply BETWEEN 0 AND 30 THEN inventory_value_cost ELSE 0 END) as value
FROM marts.inventory_mart WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL SELECT '31-60', SUM(CASE WHEN days_of_supply BETWEEN 31 AND 60 THEN inventory_value_cost ELSE 0 END) FROM marts.inventory_mart WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL SELECT '61-90', SUM(CASE WHEN days_of_supply BETWEEN 61 AND 90 THEN inventory_value_cost ELSE 0 END) FROM marts.inventory_mart WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL SELECT '91-180', SUM(CASE WHEN days_of_supply BETWEEN 91 AND 180 THEN inventory_value_cost ELSE 0 END) FROM marts.inventory_mart WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL SELECT '180+', SUM(CASE WHEN days_of_supply > 180 THEN inventory_value_cost ELSE 0 END) FROM marts.inventory_mart WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
UNION ALL SELECT 'No Velocity', SUM(CASE WHEN days_of_supply IS NULL THEN inventory_value_cost ELSE 0 END) FROM marts.inventory_mart WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
```

### Q5: Transfer Recommendations (Same Region)
```sql
WITH excess AS (
    SELECT product_id, store_id, store_name, region, quantity_available, days_of_supply, inventory_value_cost
    FROM marts.inventory_mart
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
      AND days_of_supply > 60 AND stock_status = 'IN_STOCK'
),
deficit AS (
    SELECT product_id, store_id, store_name, region, quantity_available, days_of_supply, reorder_point
    FROM marts.inventory_mart
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM marts.inventory_mart)
      AND days_of_supply BETWEEN 0 AND 14 AND stock_status IN ('LOW_STOCK', 'REORDER_NEEDED', 'OUT_OF_STOCK')
)
SELECT 
    e.product_id, p.product_name,
    e.store_name as from_store, e.quantity_available as excess_qty,
    d.store_name as to_store, d.reorder_point - d.quantity_available as needed_qty,
    LEAST(e.quantity_available, d.reorder_point - d.quantity_available) as transfer_qty
FROM excess e
JOIN deficit d ON e.product_id = d.product_id AND e.region = d.region
JOIN dim_product p ON e.product_id = p.product_id
WHERE e.quantity_available > 0 AND d.quantity_available < d.reorder_point
ORDER BY transfer_qty DESC
```

---

## Alerting Rules

| Alert | Condition | Frequency | Channel |
|-------|-----------|-----------|---------|
| Stockout Alert | Any SKU OOS at store | Real-time | Slack #store-ops |
| Reorder Urgent | Reorder needed > 50 SKUs | Daily 8AM | Email Procurement |
| Dead Stock Growth | Dead stock value MoM > +10% | Weekly | Dashboard + Email |
| Turnover Decline | Category turnover < 1x for 2 months | Monthly | Email Merchandising |
| Inter-store Imbalance | Regional DOS stddev > 20 days | Weekly | Slack #supply-chain |

---

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial dashboard specification |