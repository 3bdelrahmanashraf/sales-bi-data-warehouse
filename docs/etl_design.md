# ETL Design Document

## Overview
This document describes the ETL (Extract, Transform, Load) pipeline design for the Sales BI Data Warehouse.

---

## Architecture Overview

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   SOURCE    │───▶│   STAGING   │───▶│  WAREHOUSE  │───▶│    MARTS    │
│  SYSTEMS    │    │   (Raw)     │    │ (Star Schema)│   │ (Aggregated)│
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
       │                │                │                │
       ▼                ▼                ▼                ▼
  CRM/ERP/Files    Staging Tables   Dim/Fact Tables   Analytical Marts
```

---

## Phase 1: Extract Layer

### Source Systems

| System | Type | Connection | Frequency | SLA |
|--------|------|------------|-----------|-----|
| CRM | PostgreSQL | Direct | Daily | 2 hours |
| ERP | PostgreSQL | Direct | Daily | 4 hours |
| Flat Files | CSV/Parquet/Excel | File System | Daily/Weekly/Monthly | 1-24 hours |

### Extractors

#### CRMExtractor (`src/etl/extract/crm_extractor.py`)
- **Tables**: customers, accounts, contacts, opportunities, activities
- **Incremental**: CDC via `updated_at` timestamp
- **Batch Size**: 10,000 records
- **Retry Logic**: 3 retries with exponential backoff

#### ERPExtractor (`src/etl/extract/erp_extractor.py`)
- **Tables**: products, sales_orders, sales_order_lines, inventory, purchase_orders, vendors
- **Incremental**: CDC via `updated_at` timestamp
- **Batch Size**: 10,000 records

#### FileExtractor (`src/etl/extract/file_extractor.py`)
- **Formats**: CSV, Parquet, Excel
- **Files**: sales_exports (daily), inventory_snapshots (weekly), promotion_calendars (monthly)
- **Change Detection**: File hash comparison
- **Large File Support**: Chunked processing for 100MB+ files

---

## Phase 2: Transform Layer

### Transformation Pipeline (`src/etl/transform/`)

#### 1. CleaningTransformer (`cleaning.py`)
- String trimming and normalization
- Email lowercase and validation
- Phone standardization (+1-XXX-XXX-XXXX)
- Special character removal
- Null handling (median for numeric, 'Unknown' for strings)
- Deduplication

#### 2. ConformingTransformer (`cleaning.py`)
- Country code standardization (ISO 3166-1 alpha-2)
- Currency code standardization (ISO 4217)
- Unit of measure standardization

#### 3. EnrichmentTransformer (`cleaning.py`)
- Date dimension attributes (year, quarter, fiscal periods)
- Derived metrics (profit margin, revenue per unit)
- Customer segmentation tags

#### 4. AggregationTransformer (`cleaning.py`)
- Configurable group-by aggregations
- Multiple metric calculations per aggregation

---

## Phase 3: Load Layer

### Loaders (`src/etl/load/`)

#### StagingLoader
- **Mode**: Truncate & Load (full refresh) / Upsert (incremental)
- **Target**: `staging.*` tables
- **Metadata**: `_loaded_at`, `_source_system`, `_batch_id`

#### DimensionLoader
- **SCD Type 2**: Via dbt snapshots for `dim_customer`
- **Incremental**: For other dimensions
- **Unknown Members**: Key = -1 for late-arriving facts

#### FactLoader
- **Mode**: Incremental merge by `sales_key`
- **Partitioning**: Monthly by `date_key`
- **Clustering**: `customer_key`, `product_key`, `store_key`

---

## Pipeline Orchestration (`src/etl/pipeline.py`)

### Execution Phases

```python
def run(self):
    # Phase 1: Extract
    self._run_extraction()

    # Phase 2: Transform
    self._run_transformation()

    # Phase 3: Load
    self._run_loading()
```

### Configuration (`config/pipeline.yaml`)
```yaml
pipeline_name: "sales_bi_etl"
batch_size: 5000
max_retries: 3
incremental: true
target_warehouse:
  host: ${DB_HOST}
  port: ${DB_PORT}
  database: ${DB_NAME}
  username: ${DB_USER}
  password: ${DB_PASSWORD}
source_systems:
  crm:
    tables: [customers, accounts, contacts, opportunities, activities]
    incremental_column: updated_at
  erp:
    tables: [products, sales_orders, sales_order_lines, inventory, purchase_orders, vendors]
    incremental_column: updated_at
  flat_files:
    base_path: ${FLAT_FILE_BASE_PATH}
    files: [...]
```

---

## Scheduling (Airflow)

### DAGs (`dags/`)

| DAG | Schedule | Description |
|-----|----------|-------------|
| `daily_etl.py` | 0 2 * * * | Daily ETL pipeline |
| `weekly_aggregation.py` | 0 4 * * 1 | Weekly mart refresh |
| `monthly_refresh.py` | 0 6 1 * * | Monthly full refresh |

---

## Error Handling & Monitoring

### Retry Logic
- Max retries: 3
- Exponential backoff: 1s, 2s, 4s
- Dead letter queue for failed records

### Quarantine
- Bad records isolated in `staging.quarantine_{table}`
- Error message and original payload preserved

### Logging
- Structured JSON logs
- Correlation IDs for traceability
- Metrics: records processed, duration, errors

---

## Data Quality (Great Expectations)

### Expectation Suites
| Suite | Tables | Expectations |
|-------|--------|--------------|
| staging_suite | staging.* | 8 expectations |
| warehouse_suite | warehouse.fact_sales | 12 expectations |
| dimensions_suite | warehouse.dim_* | 16 expectations |
| marts_suite | marts.* | 20 expectations |

### Checkpoints
- `staging_checkpoint`: Runs after staging load
- `warehouse_checkpoint`: Runs after fact/dim load
- `marts_checkpoint`: Runs after mart refresh

---

## Deployment

### Environments
| Environment | Purpose | DB |
|-------------|---------|-----|
| Development | Local dev | Local PostgreSQL |
| Staging | Integration testing | Staging PostgreSQL |
| Production | Live | Production PostgreSQL/Snowflake |

### Deployment Pipeline
1. Code push → GitHub Actions
2. Lint + Unit Tests
3. dbt Compile + Test (test DB)
4. dbt Run (Staging)
5. Deploy to Staging
6. Manual approval
7. Deploy to Production

---

## Rollback Procedures

### dbt Rollback
```bash
# Revert to previous dbt version
dbt run --vars '{target_schema: warehouse_prev}'
```

### Data Rollback
```bash
# Restore from backup
pg_restore -d warehouse backup_file.dump
```

---

## Performance Tuning

### Partitioning
- `fact_sales`: Monthly by `date_key`
- Partitions retained: 3 years online, archive older

### Indexing Strategy
- Fact: Date, Customer, Product, Store keys
- Dimensions: Natural keys + surrogate keys
- Marts: Query-pattern composite indexes

### Connection Pooling
- PgBouncer in transaction mode
- 25 default pool, 200 max client connections

---

## Security

### Credentials
- All credentials via environment variables
- `.env.example` template provided
- No secrets in code or config files

### Access Control
- Role-based access in PostgreSQL
- Read-only for BI tools
- Write access only for ETL service account

### Encryption
- TLS for all connections
- Encrypted backups
- Secrets in vault (production)

---

## Disaster Recovery

### RPO/RTO Targets
| Tier | RPO | RTO |
|------|-----|-----|
| Staging | 24 hours | 4 hours |
| Warehouse | 1 hour | 2 hours |
| Marts | 1 hour | 1 hour |

### Backup Strategy
- Full backup: Daily 02:00
- Schema backup: Daily 01:00
- Incremental: Hourly WAL archiving
- Retention: 30 days full, 90 days incremental

---

## Appendix: Data Flow Diagram

```
CRM (PostgreSQL)          ERP (PostgreSQL)          Flat Files (CSV/Parquet)
      │                         │                         │
      ▼                         ▼                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    EXTRACT LAYER                                 │
│  CRMExtractor    ERPExtractor        FileExtractor              │
│  (CDC: updated_at) (CDC: updated_at)  (File Hash + MTime)       │
└─────────────────────────────────────────────────────────────────┘
      │                         │                         │
      ▼                         ▼                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    STAGING LAYER                                 │
│  staging.stg_crm_customers    staging.stg_erp_products         │
│  staging.stg_erp_stores       staging.stg_erp_promotions       │
│  staging.stg_sales_exports    staging.stg_inventory_snapshots  │
│  staging.stg_promotion_calendars                                 │
└─────────────────────────────────────────────────────────────────┘
      │                         │                         │
      ▼                         ▼                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    TRANSFORM LAYER                               │
│  Cleaning → Conforming → Enrichment → Aggregation              │
└─────────────────────────────────────────────────────────────────┘
      │                         │                         │
      ▼                         ▼                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    WAREHOUSE LAYER                               │
│  DIMENSIONS: dim_date, dim_customer(SCD2), dim_product,        │
│              dim_store, dim_promotion                           │
│  FACT: fact_sales (partitioned, incremental)                    │
└─────────────────────────────────────────────────────────────────┘
      │                         │                         │
      ▼                         ▼                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    MARTS LAYER                                   │
│  sales_performance (daily)  sales_weekly (view)                │
│  sales_monthly (view)       customer_analytics (RFM, Cohort)   │
│  inventory_mart                                                         │
└─────────────────────────────────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                            │
│  Tableau / Power BI / Metabase  →  Dashboards & Reports        │
└─────────────────────────────────────────────────────────────────┘
```