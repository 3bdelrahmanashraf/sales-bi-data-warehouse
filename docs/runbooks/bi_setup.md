# BI Tool Setup & Configuration Runbook

## Overview
This runbook documents the setup and configuration of Metabase as the primary BI tool for the Sales BI Data Warehouse project.

## Prerequisites
- Docker and Docker Compose installed
- Data warehouse (PostgreSQL) running and accessible
- dbt models built and materialized in the warehouse
- Network access between Metabase and PostgreSQL

## Architecture
```
┌─────────────┐     ┌─────────────┐     ┌─────────────────┐
│   Metabase  │────▶│ PostgreSQL  │◀───│   dbt Models    │
│  (Port 3000)│     │  (Port 5432)│     │  (analytics,    │
│             │     │             │     │   marts schemas)│
└─────────────┘     └─────────────┘     └─────────────────┘
```

## Quick Start

### 1. Start the Stack
```bash
cd docker
docker-compose up -d postgres metabase
```

### 2. Verify Services
```bash
# Check PostgreSQL
docker-compose exec postgres pg_isready -U postgres -d warehouse

# Check Metabase (wait 60-90s for initialization)
curl -s http://localhost:3000/api/health
```

### 3. Access Metabase
- URL: http://localhost:3000
- Initial setup: Create admin user on first visit

## Metabase Configuration

### Database Connection
1. Navigate to **Admin Settings** → **Databases** → **Add Database**
2. Configure:
   ```
   Display Name: Sales BI Warehouse
   Database Type: PostgreSQL
   Host: postgres (or host.docker.internal from host)
   Port: 5432
   Database Name: warehouse
   Username: postgres
   Password: postgres
   Schema: public (will access analytics, marts via search_path)
   ```
3. **Advanced Options**:
   - **Additional JDBC connection string options**: `?currentSchema=analytics,marts,public`
   - **Enable SSH tunnel**: No (local network)
   - **Require SSL**: No (local development)

4. Click **Save** - Metabase will sync schemas and tables

### Schema Visibility
After sync, configure table visibility:
1. **Admin Settings** → **Databases** → **Sales BI Warehouse** → **Table Metadata**
2. **Hide** staging tables (`stg_*`) and snapshots (`scd_*`)
3. **Show** and **Favorite**:
   - `analytics.kpi_snapshots`
   - `analytics.rfm_segmentation`
   - `analytics.cohort_analysis`
   - `analytics.forecast_sales`
   - `marts.sales_performance`
   - `marts.sales_weekly`
   - `marts.sales_monthly`
   - `marts.customer_analytics`
   - `marts.inventory_mart`
   - All `dim_*` tables

### Field Configuration (Semantic Layer)
For each key table, configure:

#### `analytics.kpi_snapshots`
| Field | Display Name | Type | Description |
|-------|--------------|------|-------------|
| date_key | Date Key | PK | Foreign key to dim_date |
| total_revenue | Total Revenue | Currency | Daily total revenue |
| total_profit | Total Profit | Currency | Daily total profit |
| gross_margin_pct | Gross Margin % | Percent | Profit margin percentage |
| total_transactions | Total Transactions | Number | Count of transactions |
| unique_customers | Unique Customers | Number | Distinct customer count |

#### `analytics.rfm_segmentation`
| Field | Display Name | Type | Description |
|-------|--------------|------|-------------|
| customer_key | Customer Key | PK | Foreign key to dim_customer |
| rfm_segment | RFM Segment | Category | Champions, Loyal, At Risk, etc. |
| rfm_score | RFM Score | Number | Combined RFM score (3-15) |
| r_score | Recency Score | Number | 1-5 recency score |
| f_score | Frequency Score | Number | 1-5 frequency score |
| m_score | Monetary Score | Number | 1-5 monetary score |
| recency_days | Recency (Days) | Number | Days since last purchase |
| frequency | Frequency | Number | Total transactions |
| monetary | Monetary Value | Currency | Lifetime spend |
| lifetime_profit | Lifetime Profit | Currency | Lifetime profit |

#### `analytics.cohort_analysis`
| Field | Display Name | Type | Description |
|-------|--------------|------|-------------|
| cohort_month | Cohort Month | Month | Acquisition cohort |
| period_number | Period Number | Number | Months since acquisition |
| cohort_size | Cohort Size | Number | Customers in cohort |
| active_customers | Active Customers | Number | Active in this period |
| retention_pct | Retention % | Percent | Retention rate |
| revenue | Period Revenue | Currency | Revenue in period |
| avg_revenue_per_user | ARPU | Currency | Avg revenue per user |

#### `marts.inventory_mart`
| Field | Display Name | Type | Description |
|-------|--------------|------|-------------|
| snapshot_date | Snapshot Date | Date | Inventory snapshot date |
| stock_status | Stock Status | Category | OUT_OF_STOCK, REORDER_NEEDED, LOW_STOCK, IN_STOCK |
| days_of_supply | Days of Supply | Number | Days until stockout |
| inventory_turnover | Inventory Turnover | Number | Annual turnover rate |
| inventory_value_cost | Inventory Value (Cost) | Currency | Value at cost |
| inventory_value_retail | Inventory Value (Retail) | Currency | Value at retail |
| priority_score | Reorder Priority | Number | Calculated priority score |

### Metabase Models (Saved Questions as Models)
Create these models for self-service:

1. **Executive KPIs** - Based on `kpi_snapshots` with fiscal period filters
2. **Sales Performance** - Based on `sales_performance` with all dimension joins
3. **Customer 360** - Based on `customer_analytics` + `rfm_segmentation`
4. **Inventory Health** - Based on `inventory_mart` with velocity calculations

## Dashboard Deployment

### Option 1: Manual Creation (Recommended for customization)
Follow the dashboard specifications in `/dashboards/`:
- `executive_kpi_dashboard.md`
- `sales_performance_dashboard.md`
- `customer_analytics_dashboard.md`
- `inventory_dashboard.md`

### Option 2: Import from JSON (Faster setup)
Import the pre-built dashboard JSON files from `/metabase/dashboards/`:
```bash
# Via Metabase API
curl -X POST http://localhost:3000/api/dashboard \
  -H "X-Metabase-Session: <session_token>" \
  -H "Content-Type: application/json" \
  -d @metabase/dashboards/executive_kpi_dashboard.json
```

### Option 3: Serialization (Metabase 0.46+)
```bash
# Export from source Metabase
metabase export-dashboard --dashboard-id 1 --output executive_kpi.json

# Import to target Metabase
metabase import-dashboard --input executive_kpi.json
```

## Row-Level Security (RLS)

### Implementation
1. **Admin Settings** → **Permissions** → **Create Permission Group**
2. **Groups**: `Executives`, `Sales Managers`, `Marketing`, `Operations`, `Analysts`
3. **Data Permissions** per group:

| Group | Tables | Filters |
|-------|--------|---------|
| Executives | All marts, analytics | None |
| Sales Managers | sales_performance, sales_weekly, sales_monthly, dim_* | Region = User's Region |
| Marketing | customer_analytics, rfm_segmentation, cohort_analysis | Acquisition Channel |
| Operations | inventory_mart, dim_store, dim_product | Store/Region |
| Analysts | All | None |

### User Sync (LDAP/SAML)
For production:
1. **Admin Settings** → **Authentication** → **Configure SSO**
2. Map SAML groups to Metabase permission groups
3. Enable **Auto-create users on first login**

## Scheduled Refreshes

### Dashboard Subscriptions
For each dashboard, configure email subscriptions:

| Dashboard | Schedule | Recipients | Format |
|-----------|----------|------------|--------|
| Executive KPI | Daily 7:00 AM | C-Suite, VPs | PDF + CSV |
| Sales Performance | Daily 7:30 AM | Sales Managers | PDF |
| Customer Analytics | Weekly Monday 8:00 AM | Marketing, CS | PDF |
| Inventory | Daily 6:30 AM | Supply Chain, Store Ops | PDF + CSV |

### Cache Configuration
**Admin Settings** → **Databases** → **Sales BI Warehouse** → **Caching**:
- **Cache TTL**: 3600 seconds (1 hour)
- **Cache Key**: Include user attributes for RLS

## Performance Optimization

### Metabase-Level
1. **Enable Query Caching**: Admin → Databases → Caching
2. **Set Appropriate Timeouts**: Admin → Settings → Query Timeout (300s)
3. **Configure Connection Pool**: 
   ```yaml
   # In metabase env
   MB_JDBC_CONNECTION_POOL_MAX: 20
   MB_JDBC_CONNECTION_POOL_MIN: 5
   ```

### Database-Level
1. **Materialized Views** for heavy aggregations (collaborate with Issue #3)
2. **Indexes** on filter columns:
   ```sql
   CREATE INDEX idx_kpi_snapshots_fiscal ON analytics.kpi_snapshots(fiscal_year, fiscal_month);
   CREATE INDEX idx_sales_perf_filters ON marts.sales_performance(fiscal_year, region, category);
   CREATE INDEX idx_inventory_snapshot ON marts.inventory_mart(snapshot_date, stock_status);
   ```
3. **Partitioning** on large fact tables by date

## Monitoring & Maintenance

### Health Checks
- **Metabase**: `GET /api/health` → should return `{"status": "ok"}`
- **Database Sync**: Admin → Databases → Last Sync Time
- **Query Performance**: Admin → Query Logs → Slow Queries

### Logs
```bash
# Metabase logs
docker-compose logs -f metabase

# Check for errors
docker-compose logs metabase | grep -i error
```

### Backup
```bash
# Metabase application database (H2/PostgreSQL)
docker-compose exec metabase cp /metabase-data/metabase.db.mv.db /backup/

# Or if using PostgreSQL for Metabase:
pg_dump -h localhost -U postgres metabase > metabase_backup.sql
```

## Troubleshooting

### Common Issues

| Issue | Cause | Resolution |
|-------|-------|------------|
| "Database connection failed" | Network/credentials | Verify postgres container healthy, check credentials |
| "Table not found" | Schema search path | Set `currentSchema=analytics,marts,public` in JDBC options |
| Slow dashboard loads | Missing indexes | Add indexes on filter columns, enable caching |
| RLS not working | Permissions misconfigured | Verify user in correct group, check data permissions |
| Sync stuck | Large schema | Increase sync timeout, exclude staging tables |

### Reset Metabase
```bash
# Stop and remove data
docker-compose down -v metabase
docker-compose up -d metabase
# Re-run initial setup
```

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial setup runbook |

---
*This runbook should be updated as the BI environment evolves.*