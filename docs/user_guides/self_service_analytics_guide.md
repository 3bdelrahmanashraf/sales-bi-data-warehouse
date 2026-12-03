# Self-Service Analytics Guide

## Overview
This guide enables business users to create their own analyses using the governed semantic layer in Metabase. The semantic layer provides pre-defined metrics, dimensions, and calculated fields that ensure consistency across all analyses.

**Access**: Metabase → Our Analytics → **Questions** → **New Question** → Select a Model

---

## Available Models

| Model | Description | Best For |
|-------|-------------|----------|
| **Executive KPIs** | High-level daily KPIs | Executive summaries, trend analysis |
| **Sales Performance** | Granular sales by product/store/region/promo | Sales analysis, territory reviews |
| **Customer Analytics** | Lifetime metrics, segments, acquisition | Marketing campaigns, customer research |
| **RFM Segmentation** | Recency/Frequency/Monetary scores | Retention campaigns, churn prevention |
| **Cohort Analysis** | Acquisition cohort retention/revenue | LTV analysis, cohort quality |
| **Inventory Health** | Stock levels, turnover, reorder optimization | Supply chain, merchandising |
| **Sales Forecast** | Predicted sales with confidence intervals | Planning, budgeting |

---

## Creating a New Analysis

### Step 1: Choose a Model
1. Click **New Question** → **Models**
2. Select a model (e.g., "Sales Performance")
3. Click **Visualize** or **Continue to Visualization**

### Step 2: Select Dimensions (Group By)
- **Dimensions** are categorical fields you group by
- Examples: `Category`, `Region`, `Fiscal Month`, `RFM Segment`
- Drag from left panel to **Group By** area

### Step 3: Select Metrics (Measures)
- **Metrics** are numerical aggregations
- Examples: `Total Revenue`, `Total Units`, `Avg Margin %`, `Inventory Turnover`
- Drag from left panel to **Metrics** area

### Step 4: Add Filters
- Click **Filter** → select dimension → choose operator → set value
- Use **Relative Date** filters for dynamic ranges (e.g., "Last 30 days")
- Save common filters as **Saved Filters** for reuse

### Step 5: Choose Visualization
| Viz Type | Best For |
|----------|----------|
| **Table** | Detailed data, export to CSV |
| **Bar Chart** | Compare categories |
| **Line Chart** | Trends over time |
| **Area Chart** | Stacked trends |
| **Scatter Plot** | Relationships between two metrics |
| **Pie/Donut** | Composition/proportions |
| **Heatmap** | Matrix comparisons |
| **Number/Metric** | Single KPI value |
| **Gauge** | KPI vs target |
| **Funnel** | Conversion steps |
| **Map** | Geographic data |

### Step 6: Customize
- **Settings** (gear icon): Colors, labels, axes, formatting
- **Display**: Row limits, sorting, totals
- **Conditional Formatting**: Rules for tables (green/yellow/red)

### Step 7: Save & Share
1. Click **Save** → Name your question
2. Add to **Collection** (folder) for organization
3. **Share** → Get link or embed code
4. **Subscribe** → Email delivery schedule

---

## Common Analysis Patterns

### 1. Sales Trend by Category
```
Model: Sales Performance
Group By: Fiscal Month, Category
Metrics: Total Revenue
Filter: Fiscal Year = 2026
Viz: Stacked Area Chart
```

### 2. Top Products by Margin
```
Model: Sales Performance
Group By: Product Name, Category
Metrics: Total Revenue, Overall Profit Margin %
Filter: Fiscal Year = 2026, Fiscal Month = Current
Sort: Margin % Desc
Limit: 20
Viz: Table with conditional formatting on Margin
```

### 3. Customer Retention by Channel
```
Model: Cohort Analysis
Group By: Cohort Month, Period Number
Metrics: Retention %, Avg Revenue Per User
Filter: Acquisition Channel = 'Paid Search'
Viz: Heatmap (pivot Period Number as columns)
```

### 4. Inventory Reorder List
```
Model: Inventory Health
Group By: Product Name, Store Name, Region
Metrics: Qty Available, Reorder Point, Days of Supply, Priority Score, Suggested Order Qty
Filter: Stock Status IN ('OUT_OF_STOCK', 'REORDER_NEEDED', 'LOW_STOCK')
Sort: Priority Score Desc
Viz: Table
```

### 5. RFM Segment Migration
```
Model: RFM Segmentation
Group By: Prior Segment, Current Segment
Metrics: Customer Count
Viz: Sankey (requires extension) or Table
```

---

## Using Parameters for Dynamic Analysis

### Dashboard Parameters
Some models support parameters for dynamic filtering:
- `fiscal_year` - Year selector
- `fiscal_month` - Month selector
- `region` - Region filter
- `customer_key` - Single customer drill-through

### Creating Parameterized Questions
1. In question editor, click **Add Parameter**
2. Choose type: Text, Number, Date, Category
3. Use in filters: `Field = {{parameter_name}}`
4. Save → Add to dashboard with parameter widget

---

## Best Practices

### Do's ✅
- Start with a Model (not raw table) for governed metrics
- Use **Saved Filters** for common filter combinations
- Name questions clearly: `[Department] - [Topic] - [Timeframe]`
- Organize in Collections by team: Marketing, Sales, Operations, Finance
- Set **Default Visualization** for each question
- Add **Descriptions** to questions for context

### Don'ts ❌
- Don't use raw SQL unless absolutely necessary
- Don't create duplicate metrics (use model metrics)
- Don't hardcode dates - use relative date filters
- Don't share questions with "Admin" permissions unnecessarily
- Don't modify model definitions - contact Data Team

---

## Formatting Standards

### Number Formats
| Type | Format | Example |
|------|--------|---------|
| Revenue | $#,##0 | $1,234,567 |
| Compact Revenue | $#.0M | $1.2M |
| Margin % | #,##0.0% | 35.2% |
| Count | #,##0 | 1,234 |
| Rate | #,##0.00 | 1.23 |
| Days | #,##0 days | 45 days |

### Color Palette
| Use | Color | Hex |
|-----|-------|-----|
| Primary | Blue | #2563EB |
| Success | Green | #16A34A |
| Warning | Amber | #F59E0B |
| Danger | Red | #DC2626 |
| Neutral | Gray | #6B7280 |
| Segment: Champions | Purple | #8B5CF6 |
| Segment: Loyal | Blue | #2563EB |
| Segment: At Risk | Orange | #FB923C |
| Segment: Lost | Red | #DC2626 |

---

## Permissions & Governance

### Collections Structure
```
📁 Our Analytics
  ├── 📁 Executive (Executives only)
  ├── 📁 Sales (Sales Managers +)
  ├── 📁 Marketing (Marketing +)
  ├── 📁 Operations (Ops +)
  ├── 📁 Finance (Finance +)
  ├── 📁 Shared (All analysts)
  └── 📁 Personal (Your private space)
```

### Permission Levels
| Role | Can View | Can Edit | Can Create | Can Admin |
|------|----------|----------|------------|-----------|
| Executives | Executive, Shared | - | - | - |
| Sales Managers | Sales, Shared | Sales | Sales | - |
| Marketing | Marketing, Shared | Marketing | Marketing | - |
| Operations | Operations, Shared | Operations | Operations | - |
| Analysts | All | All | All | - |
| Admins | All | All | All | Yes |

### Data Governance
- **Row-Level Security**: Applied automatically based on user groups
- **Metric Definitions**: Single source of truth in Models
- **Schema Changes**: Managed by Data Team via dbt → Metabase sync
- **Audit Trail**: All question/dashboard changes logged

---

## Advanced Features

### 1. Custom Expressions
In the notebook editor, click **Custom Expression** for:
- `SumIf([Revenue], [Category] = "Electronics")`
- `Round([Revenue] / [Transactions], 2)`
- `Case([Margin] > 30, "High", "Low")`

### 2. Joins (Limited)
Models support pre-defined joins. For custom joins, contact Data Team.

### 3. Public Links
Share with external stakeholders (no login required):
1. Question → **Sharing** → **Public Link**
2. Set expiration date
3. Optional: Password protection

### 4. Embedding
Embed in internal tools (Confluence, SharePoint, custom apps):
1. Question → **Sharing** → **Embed**
2. Copy iframe code
3. Configure size and parameters

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No data" after filter | Check filter values exist in current data |
| Slow query | Reduce date range, remove high-cardinality dimensions |
| Metric not available | Use Custom Expression or request Data Team to add to Model |
| Permission denied | Verify you're in correct Metabase group |
| Visualization error | Try Table viz first, then convert |

---

## Getting Help

### Resources
- **Data Dictionary**: `/docs/data_dictionary.md`
- **Model Definitions**: `/metabase/models/semantic_layer.yml`
- **Dashboard Specs**: `/dashboards/*.md`

### Contact
- **Data Team Slack**: #data-warehouse-support
- **Office Hours**: Tuesdays 2-3 PM
- **Request Form**: [Internal link for new metrics/dashboards]

---

## Version History
| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-03 | Initial release |

---
*This guide is updated with each semantic layer release. Check the version date above.*