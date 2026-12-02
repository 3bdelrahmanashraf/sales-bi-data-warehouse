---
name: BI Developer
about: Tasks for BI Developer
title: '[BI Developer] Data Warehouse Loading & Dimensional Modeling'
labels: 'bi-developer, phase-2, phase-3, load, dimensional-modeling, dbt'
assignees: ''
---

# BI Developer

**Role**: BI Developer  
**Primary Focus**: Data Warehouse Loading, Dimensional Modeling (dbt), Fact & Dimension Tables  

---

## Phase 2: Core Development - Primary Phase

### Task 2.1: Dimension Table Development (dbt Models)
- [ ] Set up dbt project structure in `config/` with `dbt_project.yml`, `profiles.yml`
- [ ] Implement `models/dimensions/dim_date.sql`:
  - 10+ years of dates (2020-2035)
  - Calendar attributes: year, quarter, month, week, day, day_name, month_name
  - Fiscal calendar: fiscal_year, fiscal_quarter, fiscal_month, fiscal_week
  - Flags: is_weekend, is_holiday, is_month_start, is_month_end, is_quarter_start, is_quarter_end
  - Surrogate key: `date_key` (YYYYMMDD format)
- [ ] Implement `models/dimensions/dim_customer.sql` (SCD Type 2):
  - Natural key: `customer_id` (from source)
  - Attributes: first_name, last_name, email, phone, address, city, state, country, postal_code
  - Segments: customer_segment, tier, acquisition_channel, acquisition_date
  - SCD2 columns: `valid_from`, `valid_to`, `is_current`, `dbt_updated_at`
  - Surrogate key: `customer_key`
- [ ] Implement `models/dimensions/dim_product.sql`:
  - Natural key: `product_id`
  - Hierarchy: category -> subcategory -> product
  - Attributes: product_name, brand, sku, unit_cost, unit_price, weight, dimensions
  - Flags: is_active, is_discountable, tax_class
  - Surrogate key: `product_key`
- [ ] Implement `models/dimensions/dim_store.sql`:
  - Natural key: `store_id`
  - Hierarchy: country -> region -> city -> store
  - Attributes: store_name, manager, address, phone, open_date, store_type, size_sqft
  - Surrogate key: `store_key`
- [ ] Implement `models/dimensions/dim_promotion.sql`:
  - Natural key: `promotion_id`
  - Attributes: promotion_name, promotion_type, discount_percent, discount_amount
  - Dates: start_date, end_date
  - Flags: is_active, applies_to_all_products
  - Surrogate key: `promotion_key`
- [ ] All dimensions: dbt tests (unique, not_null on keys, relationships)

**Tools**: dbt (SQL + Jinja), PostgreSQL, Git  
**Deliverable**: 5 dimension models in `models/dimensions/` passing all dbt tests

---

### Task 2.2: Fact Table Development (dbt Models)
- [ ] Implement `models/facts/fact_sales.sql`:
  - Grain: One row per sales transaction line item
  - Foreign keys: `date_key`, `customer_key`, `product_key`, `store_key`, `promotion_key`
  - Measures: `quantity`, `unit_price`, `discount_amount`, `sales_amount`, `cost_amount`, `profit_amount`
  - Calculated: `profit_margin_pct = profit_amount / sales_amount`
  - Degenerate dimensions: `transaction_number`, `line_number`
  - Incremental materialization (merge on transaction_number + line_number)
  - Partition by `date_key` (monthly partitions)
- [ ] Implement late-arriving dimension handling (unknown member surrogate keys = -1)
- [ ] Implement early-arriving fact handling (staging -> fact with dimension lookups)
- [ ] dbt tests: unique (transaction_number + line_number), not_null (keys), relationships (FK -> PK)

**Tools**: dbt (incremental models), PostgreSQL partitioning, SQL  
**Deliverable**: `fact_sales` model with incremental loads, partitioned, tested

---

### Task 2.3: Staging Models (dbt)
- [ ] Implement `models/staging/stg_crm_customers.sql`:
  - Clean CRM customer data (trim, case, null handling)
  - Standardize column names (snake_case)
  - Add metadata: `_loaded_at`, `_source_system`
- [ ] Implement `models/staging/stg_erp_sales.sql`:
  - Clean ERP sales orders and line items
  - Handle ERP-specific codes (status, currency, UOM)
  - Join header + line items
- [ ] Implement `models/staging/stg_flat_files.sql`:
  - Process daily sales exports, inventory snapshots
  - Handle file-specific quirks (encoding, headers)
- [ ] All staging: dbt tests (not_null on business keys, accepted_values on codes)

**Tools**: dbt (staging models), SQL, Jinja macros  
**Deliverable**: 3+ staging models with tests

---

### Task 2.4: Dimension Loading Logic (Python + dbt)
- [ ] Implement `src/etl/load/dimension_loader.py`:
  - SCD Type 2 merge logic (dbt snapshots or custom)
  - Batch processing with configurable batch size
  - Change detection (hashdiff on all attributes)
  - Expire old records, insert new versions
  - Handle unknown/late-arriving members
- [ ] Integrate with dbt snapshots for automated SCD2
- [ ] Unit tests for SCD2 logic (insert, update, no-change, delete)

**Tools**: Python (SQLAlchemy), dbt snapshots, pytest  
**Deliverable**: Automated dimension loading with SCD2 support

---

### Task 2.5: Fact Loading Logic (Python + dbt)
- [ ] Implement `src/etl/load/fact_loader.py`:
  - Incremental load by max `date_key` or `transaction_number`
  - Dimension key lookups (customer, product, store, promotion)
  - Handle missing dimensions (assign unknown member = -1)
  - Batch upsert with conflict resolution
  - Watermark tracking for incremental runs
- [ ] Partition management (create/drop partitions)
- [ ] Unit tests for incremental logic

**Tools**: Python (SQLAlchemy), PostgreSQL partitioning, pytest  
**Deliverable**: Fact loading handling 100K+ rows per run

---

## Phase 3: Analytics & BI Support

### Task 3.1: Data Mart Development (dbt Models)
- [ ] Implement `models/marts/sales_performance.sql`:
  - Daily, Weekly, Monthly sales aggregations
  - By: product, store, region, customer_segment, promotion
  - Measures: revenue, units, transactions, avg_order_value, profit, margin
  - YoY, QoQ, MoM, WoW growth calculations
  - Materialized: table (daily), view (weekly/monthly)
- [ ] Implement `models/marts/customer_analytics.sql`:
  - RFM scoring (Recency, Frequency, Monetary)
  - Cohort analysis (monthly acquisition cohorts)
  - Customer lifetime value (LTV) estimation
  - Churn risk indicators
  - Segmentation: Champions, Loyal, At Risk, Lost, New
- [ ] Implement `models/marts/inventory_mart.sql`:
  - Current stock levels by product/store
  - Inventory turnover ratio
  - Days of supply
  - Stockout risk (reorder point analysis)
  - Aging inventory (>90, >180, >365 days)
  - ABC analysis (Pareto by value)
- [ ] All marts: dbt tests, documentation, performance optimized

**Tools**: dbt (marts models), SQL, PostgreSQL  
**Deliverable**: 3 analytical data marts documented and tested

---

### Task 3.2: dbt Documentation & Testing
- [ ] Add column-level descriptions to all models (schema.yml)
- [ ] Generate and publish dbt docs (`dbt docs generate && dbt docs serve`)
- [ ] Configure dbt tests:
  - Generic: unique, not_null, accepted_values, relationships
  - Custom: data freshness, volume thresholds, referential integrity
  - Singular tests: business rule validations
- [ ] Set up dbt project evaluator (dbt-checkpoint)
- [ ] Configure CI: `dbt build --select +mart` on PR

**Tools**: dbt (docs, tests, packages), dbt-checkpoint, GitHub Actions  
**Deliverable**: Published dbt docs with 100% model coverage, all tests passing

---

### Task 3.3: Performance Optimization (Warehouse Layer)
- [ ] Analyze query plans for mart queries (`EXPLAIN ANALYZE`)
- [ ] Add indexes on foreign keys and filter columns
- [ ] Configure table partitioning (fact_sales by date_key)
- [ ] Implement clustering on high-cardinality dimensions
- [ ] Set up materialized views for expensive aggregations
- [ ] Configure connection pooling (PgBouncer)
- [ ] Target: Mart queries < 2 seconds for dashboard loads

**Tools**: PostgreSQL (EXPLAIN, indexes, partitioning, pg_stat_statements), PgBouncer  
**Deliverable**: Query performance report with <2s dashboard queries

---

## Phase 4: Quality & Delivery

### Task 4.1: Data Reconciliation & Validation
- [ ] Build reconciliation queries:
  - Source -> Staging: Row counts, checksums, null rates
  - Staging -> Dimensions: Key coverage, SCD2 version counts
  - Staging -> Facts: Row counts, measure sums, FK coverage
  - Facts -> Marts: Aggregation accuracy (sum of parts = whole)
- [ ] Automate reconciliation in CI pipeline
- [ ] Alert on variance > 0.1%

**Tools**: SQL, Python, pytest, GitHub Actions  
**Deliverable**: Automated reconciliation with <0.1% variance

---

### Task 4.2: Documentation & Handoff
- [ ] Document all dbt models in `docs/data_dictionary.md`
- [ ] Create dbt model lineage diagrams
- [ ] Document loading schedules, dependencies, troubleshooting
- [ ] Handoff session with Issue #4 (Analytics Engineer) and Issue #5 (Visualization Specialist)

**Tools**: dbt docs, Mermaid, Markdown  
**Deliverable**: Complete warehouse documentation

---

## Definition of Done

- [ ] All 5 dimension tables implemented with SCD2, tested, documented
- [ ] Fact table implemented with incremental loading, partitioned, tested
- [ ] 3+ staging models implemented, tested
- [ ] 3 data marts implemented, optimized, documented
- [ ] dbt docs published with 100% coverage
- [ ] All dbt tests passing in CI
- [ ] Query performance < 2s for mart queries
- [ ] Reconciliation variance < 0.1%
- [ ] Code reviewed and merged

---

## Related Issues

- Blocked by: Issue #2 (ETL Developer - Extract & Transform complete)
- Blocks: Issue #4 (Analytics Engineer - Analytics needs marts)
- Blocks: Issue #5 (Visualization Specialist - Visualization needs marts)