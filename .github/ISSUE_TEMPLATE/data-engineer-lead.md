---
name: Data Engineer Lead
about: Tasks for Data Engineer Lead
title: '[Data Engineer Lead] ETL Architecture & Data Modeling'
labels: 'data-engineer-lead, phase-1, phase-2, architecture, data-modeling'
assignees: ''
---

# Data Engineer Lead

**Role**: Data Engineer Lead  
**Primary Focus**: ETL Pipeline Architecture, Data Modeling, Technical Leadership  

---

## Phase 1: Foundation - Must Complete First

### Task 1.1: Project Infrastructure Setup
- [ ] Initialize Git repository with proper `.gitignore`, `LICENSE`, `README.md`
- [ ] Set up Python virtual environment and `requirements.txt` / `pyproject.toml`
- [ ] Configure `docker/docker-compose.yml` with PostgreSQL, Airflow, Metabase
- [ ] Create `.env.example` with all required environment variables
- [ ] Set up pre-commit hooks (black, flake8, isort, dbt-check)

**Tools**: Git, Docker, Python 3.10+, pre-commit  
**Deliverable**: Running `docker-compose up` starts all services successfully

---

### Task 1.2: Source System Analysis & Connection Setup
- [ ] Document all source systems (CRM, ERP, Flat Files) with connection details
- [ ] Create `config/connections.json` with secure credential references
- [ ] Implement connection test scripts for each source system
- [ ] Document data refresh frequencies and SLA requirements

**Tools**: Python (SQLAlchemy, psycopg2), JSON configuration  
**Deliverable**: `scripts/test_connections.py` - all connections return success

---

### Task 1.3: Database Schema Design
- [ ] Design staging schema (`stg_*`) matching source system structures
- [ ] Design dimensional model (star schema) with:
  - Fact table: `fact_sales`
  - Dimension tables: `dim_date`, `dim_customer`, `dim_product`, `dim_store`, `dim_promotion`
- [ ] Define surrogate keys, natural keys, and SCD Type 2 strategy for dimensions
- [ ] Create ER diagram and document in `docs/architecture.md`
- [ ] Review with team and get approval

**Tools**: dbdiagram.io / Mermaid, PostgreSQL DDL, dbt project structure  
**Deliverable**: `docs/architecture.md` with complete schema diagrams and decisions

---

### Task 1.4: ETL Framework Foundation
- [ ] Create base ETL classes in `src/etl/`:
  - `BaseExtractor`, `BaseTransformer`, `BaseLoader`
  - Configuration-driven pipeline orchestration
  - Logging, error handling, and retry mechanisms
- [ ] Implement pipeline state tracking (success/failed/running)
- [ ] Create `Makefile` with common commands (run, test, lint, docs)

**Tools**: Python (ABC, logging, yaml), Make  
**Deliverable**: `src/etl/pipeline.py` - executable skeleton pipeline

---

## Phase 2: Core Development

### Task 2.1: Dimension Table Development (Lead + Review)
- [ ] Implement `dim_date` with 10+ years of data, fiscal calendar support
- [ ] Implement `dim_customer` with SCD Type 2 (historical tracking)
- [ ] Implement `dim_product` with category hierarchy
- [ ] Implement `dim_store` with geographic hierarchy
- [ ] Implement `dim_promotion` with campaign attributes
- [ ] **Code Review**: Review all dimension models from Issue #3

**Tools**: dbt (models/dimensions/), SQL, Jinja macros  
**Deliverable**: All dimension tables loaded with test data, passing dbt tests

---

### Task 2.2: Fact Table Architecture
- [ ] Design `fact_sales` grain (one row per transaction line item)
- [ ] Implement incremental load strategy (CDC / max date)
- [ ] Handle late-arriving facts and early-arriving dimensions
- [ ] Implement fact table partitioning strategy (by date)
- [ ] **Code Review**: Review fact model from Issue #3

**Tools**: dbt (models/facts/), PostgreSQL partitioning, SQL  
**Deliverable**: `models/facts/fact_sales.sql` with incremental materialization

---

### Task 2.3: Data Quality Framework
- [ ] Set up Great Expectations suite for all staging tables
- [ ] Define expectations: not_null, unique, range, regex, referential integrity
- [ ] Create data quality dashboard (Metabase/Grafana)
- [ ] Implement automated alerts for quality failures
- [ ] Document quality rules in `docs/data_dictionary.md`

**Tools**: Great Expectations, Metabase, Python  
**Deliverable**: `great_expectations/` suite with 50+ expectations, automated CI checks

---

### Task 2.4: CI/CD Pipeline
- [ ] Create GitHub Actions workflows:
  - `lint-and-test.yml`: Code quality, unit tests
  - `dbt-build.yml`: dbt compile, test, docs generate
  - `deploy.yml`: Staging deployment on merge to main
- [ ] Configure branch protection rules
- [ ] Set up automated dependency updates (Dependabot)

**Tools**: GitHub Actions, dbt, pytest  
**Deliverable**: `.github/workflows/` with 3+ workflows passing

---

## Phase 3: Analytics & BI Support

### Task 3.1: Data Mart Development
- [ ] Design and implement analytical data marts:
  - `sales_performance_mart` (daily/weekly/monthly aggregations)
  - `customer_analytics_mart` (RFM, cohort, LTV)
  - `inventory_mart` (stock levels, turnover, aging)
- [ ] Optimize for query performance (indexes, materialized views)
- [ ] **Collaborate**: Work with Issue #4 on mart requirements

**Tools**: dbt (models/marts/), SQL, PostgreSQL  
**Deliverable**: 3+ data marts documented and tested

---

### Task 3.2: Performance Optimization
- [ ] Profile slow queries using `EXPLAIN ANALYZE`
- [ ] Implement partitioning, indexing, clustering strategies
- [ ] Configure connection pooling (PgBouncer)
- [ ] Set up query monitoring and alerting
- [ ] Document optimization decisions in `docs/architecture.md`

**Tools**: PostgreSQL EXPLAIN, pg_stat_statements, PgBouncer  
**Deliverable**: Query performance improved >50% on key dashboards

---

## Phase 4: Quality & Delivery

### Task 4.1: Documentation & Knowledge Transfer
- [ ] Complete all documentation:
  - `docs/architecture.md` - Final architecture
  - `docs/data_dictionary.md` - All columns, types, descriptions
  - `docs/etl_design.md` - ETL flow, scheduling, error handling
  - `docs/runbooks/` - Operational procedures (backup, recovery, scaling)
- [ ] Create onboarding guide for future team members
- [ ] Conduct knowledge transfer session

**Tools**: Markdown, MkDocs, Mermaid diagrams  
**Deliverable**: Complete documentation site deployed

---

### Task 4.2: Final Testing & Validation
- [ ] End-to-end pipeline test with production-scale data
- [ ] Data reconciliation: Source -> Staging -> Warehouse -> Marts
- [ ] Performance benchmark report
- [ ] Security review (credentials, access controls, encryption)
- [ ] Sign-off from all team members

**Tools**: pytest, dbt test, Great Expectations, custom reconciliation scripts  
**Deliverable**: Test report with >95% pass rate, zero critical issues

---

## Definition of Done

- [ ] All Phase 1-4 tasks completed and verified
- [ ] All code reviewed and merged to `main`
- [ ] Documentation complete and published
- [ ] CI/CD pipelines green
- [ ] Data quality score > 95%
- [ ] Performance benchmarks met
- [ ] Knowledge transfer completed

---

## Related Issues

- Depends on: Issue #2 (ETL Developer - Extract Layer)
- Depends on: Issue #3 (BI Developer - Transform & Load)
- Depends on: Issue #4 (Analytics Engineer - Analytics)
- Depends on: Issue #5 (Visualization Specialist - Visualization)