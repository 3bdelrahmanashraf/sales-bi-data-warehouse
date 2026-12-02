# Data Warehouse Course Project - Sales and Business Intelligence Data Warehouse

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![SQL](https://img.shields.io/badge/SQL-PostgreSQL%20%7C%20Snowflake-orange.svg)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue.svg)](https://www.docker.com/)

---

## Project Overview

This project implements a **Sales and Business Intelligence Data Warehouse** as part of a Data Warehouse course. The solution follows industry-standard dimensional modeling (Kimball methodology) with a star schema design to enable fast analytical queries and comprehensive business intelligence reporting.

### Business Objectives
- **Sales Performance Analysis**: Track revenue, units sold, and profit margins across products, regions, and time periods
- **Customer Intelligence**: Understand customer behavior, segmentation, and lifetime value
- **Inventory Optimization**: Monitor stock levels, turnover rates, and supply chain efficiency
- **Executive Dashboarding**: Provide C-level KPIs with drill-down capabilities

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         DATA WAREHOUSE ARCHITECTURE                      │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐              │
│  │   SOURCE     │───▶│    ETL       │───▶│   STAGING    │              │
│  │   SYSTEMS    │    │  (Extract,   │    │   AREA       │              │
│  │  (CRM, ERP,  │    │  Transform,  │    │  (Raw Data)  │              │
│  │   Flat Files)│    │   Load)      │    │              │              │
│  └──────────────┘    └──────────────┘    └──────┬───────┘              │
│                                                  │                      │
│                                                  ▼                      │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐              │
│  │  PRESENTATION│◀───│    DATA      │◀───│   DIMENSIONAL│              │
│  │   LAYER      │    │  WAREHOUSE   │    │   MODELING   │              │
│  │ (BI Tools,   │    │  (Star       │    │  (Fact &     │              │
│  │  Dashboards) │    │   Schema)    │    │  Dimension   │              │
│  └──────────────┘    └──────────────┘    │   Tables)    │              │
│                                           └──────────────┘              │
└─────────────────────────────────────────────────────────────────────────┘
```

### Dimensional Model (Star Schema)

```
                    ┌─────────────────┐
                    │  FACT SALES     │
                    │─────────────────│
                    │ sales_key (PK)  │
                    │ date_key (FK)   │◀──────────────────┐
                    │ customer_key(FK)│                  │
                    │ product_key(FK) │                  │
                    │ store_key (FK)  │                  │
                    │ promotion_key(FK)                 │
                    │ quantity        │                  │
                    │ unit_price      │                  │
                    │ discount_amount │                  │
                    │ sales_amount    │                  │
                    │ cost_amount     │                  │
                    │ profit_amount   │                  │
                    └────────┬────────┘                  │
                             │                           │
              ┌──────────────┼──────────────┐           │
              │              │              │           │
              ▼              ▼              ▼           ▼
       ┌───────────┐  ┌─────────────┐ ┌───────────┐ ┌─────────────┐
       │DIM DATE   │  │DIM CUSTOMER │ │DIM PRODUCT│ │DIM STORE    │
       │───────────│  │─────────────│ │───────────│ │─────────────│
       │date_key   │  │customer_key │ │product_key│ │store_key    │
       │full_date  │  │first_name   │ │product_name│ │store_name   │
       │day_name   │  │last_name    │ │category    │ │region       │
       │month      │  │email        │ │subcategory │ │country      │
       │quarter    │  │phone        │ │brand       │ │city         │
       │year       │  │address      │ │unit_cost   │ │manager      │
       │is_weekend │  │city         │ │unit_price  │ │open_date    │
       └───────────┘  │country      │ └───────────┘ └─────────────┘
                      │segment      │
                      └─────────────┘
```

---

## Technology Stack

### Core Technologies
| Category | Tools | Purpose |
|----------|-------|---------|
| **Database** | PostgreSQL 15+, Snowflake | Data warehouse storage |
| **ETL/ELT** | Python (pandas, SQLAlchemy), dbt | Data transformation & modeling |
| **Orchestration** | Apache Airflow | Pipeline scheduling & monitoring |
| **BI/Visualization** | Tableau / Power BI / Metabase | Dashboards & reporting |
| **Version Control** | Git, GitHub | Source control & collaboration |
| **Containerization** | Docker, Docker Compose | Environment consistency |
| **Testing** | pytest, dbt tests | Data quality validation |
| **Documentation** | dbt docs, MkDocs | Auto-generated documentation |

### Python Packages
```txt
# Core Data Processing
pandas>=2.0.0
numpy>=1.24.0
sqlalchemy>=2.0.0
psycopg2-binary>=2.9.0

# ETL & Warehouse
dbt-core>=1.7.0
dbt-postgres>=1.7.0
apache-airflow>=2.8.0

# Data Quality
great-expectations>=0.18.0
pytest>=7.4.0

# Utilities
python-dotenv>=1.0.0
pyyaml>=6.0
tqdm>=4.65.0
```

---

## Project Structure

```
data-warehouse-project/
│
├── .github/
│   ├── workflows/           # CI/CD pipelines
│   └── ISSUE_TEMPLATE/      # Issue templates
│
├── config/
│   ├── dbt_project.yml      # dbt project configuration
│   ├── profiles.yml         # Database connection profiles
│   ├── airflow.cfg          # Airflow configuration
│   └── connections.json     # Source system connections
│
├── data/
│   ├── raw/                 # Raw source data (gitignored)
│   ├── processed/           # Cleaned/transformed data
│   └── warehouse/           # Data warehouse exports
│
├── docs/
│   ├── architecture.md      # Architecture decisions
│   ├── data_dictionary.md   # Column definitions
│   ├── etl_design.md        # ETL process documentation
│   └── runbooks/            # Operational procedures
│
├── scripts/
│   ├── init_db.py           # Database initialization
│   ├── load_sample_data.py  # Sample data loader
│   ├── backup_warehouse.py  # Backup utilities
│   └── validate_data.py     # Data validation scripts
│
├── src/
│   ├── etl/
│   │   ├── extract/
│   │   │   ├── __init__.py
│   │   │   ├── crm_extractor.py
│   │   │   ├── erp_extractor.py
│   │   │   └── file_extractor.py
│   │   ├── transform/
│   │   │   ├── __init__.py
│   │   │   ├── cleaning.py
│   │   │   ├── conforming.py
│   │   │   ├── enrichment.py
│   │   │   └── aggregation.py
│   │   ├── load/
│   │   │   ├── __init__.py
│   │   │   ├── staging_loader.py
│   │   │   ├── dimension_loader.py
│   │   │   └── fact_loader.py
│   │   └── pipeline.py      # Main ETL orchestrator
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── staging/
│   │   │   ├── __init__.py
│   │   │   ├── stg_crm_customers.sql
│   │   │   ├── stg_erp_sales.sql
│   │   │   └── stg_flat_files.sql
│   │   ├── dimensions/
│   │   │   ├── __init__.py
│   │   │   ├── dim_date.sql
│   │   │   ├── dim_customer.sql
│   │   │   ├── dim_product.sql
│   │   │   ├── dim_store.sql
│   │   │   └── dim_promotion.sql
│   │   ├── facts/
│   │   │   ├── __init__.py
│   │   │   └── fact_sales.sql
│   │   └── marts/
│   │       ├── __init__.py
│   │       ├── sales_performance.sql
│   │       ├── customer_analytics.sql
│   │       └── inventory_mart.sql
│   │
│   ├── analytics/
│   │   ├── __init__.py
│   │   ├── kpi_calculations.py
│   │   ├── cohort_analysis.py
│   │   ├── rfm_segmentation.py
│   │   └── forecasting.py
│   │
│   └── visualization/
│       ├── __init__.py
│       ├── dashboard_builder.py
│       ├── chart_templates.py
│       └── export_reports.py
│
├── tests/
│   ├── unit/
│   │   ├── test_extract.py
│   │   ├── test_transform.py
│   │   └── test_load.py
│   ├── integration/
│   │   ├── test_pipeline.py
│   │   └── test_data_quality.py
│   └── dbt/
│       ├── test_dimensions.yml
│       └── test_facts.yml
│
├── dags/                    # Airflow DAGs
│   ├── __init__.py
│   ├── daily_etl.py
│   ├── weekly_aggregation.py
│   └── monthly_refresh.py
│
├── docker/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── requirements.txt
│
├── .env.example             # Environment variables template
├── .gitignore
├── Makefile                 # Common commands
├── pyproject.toml           # Project metadata
├── README.md                # This file
└── LICENSE
```

---

## Getting Started

### Prerequisites
- Python 3.10+
- PostgreSQL 15+ or Snowflake account
- Docker & Docker Compose (optional)
- Git

### Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/data-warehouse-project.git
cd data-warehouse-project

# 2. Set up environment
cp .env.example .env
# Edit .env with your database credentials

# 3. Install dependencies
pip install -r docker/requirements.txt

# 4. Initialize database
python scripts/init_db.py

# 5. Run ETL pipeline
python -m src.etl.pipeline

# 6. Run dbt models
dbt run --project-dir config

# 7. Start Airflow (optional)
docker-compose -f docker/docker-compose.yml up -d
```

### Using Docker

```bash
# Build and start all services
docker-compose -f docker/docker-compose.yml up --build -d

# Access services:
# - Airflow UI: http://localhost:8080
# - PostgreSQL: localhost:5432
# - Metabase: http://localhost:3000
```

---

## Team Roles & Responsibilities

| Role | Primary Focus |
|------|---------------|
| Data Engineer Lead | ETL Pipeline Architecture, Data Modeling |
| ETL Developer | Extract & Transform Layer, Data Quality |
| BI Developer | Data Warehouse Loading, Dimensional Modeling |
| Analytics Engineer | Analytical Models, KPI Calculations |
| Visualization Specialist | Dashboards, Reports, User Experience |

---

## Project Phases

### Phase 1: Foundation
- Environment setup & repository initialization
- Source system analysis & connection setup
- Database schema design (staging, dimensional model)
- Basic ETL framework implementation

### Phase 2: Core Development
- Extract layer for all source systems
- Transform layer with data cleaning & conforming
- Dimension table development (SCD Type 2)
- Fact table development with incremental loads

### Phase 3: Analytics & BI
- Analytical models & KPI calculations
- Data mart creation for business domains
- Dashboard development & visualization
- Performance optimization

### Phase 4: Quality & Delivery
- Data quality framework implementation
- Testing (unit, integration, data quality)
- Documentation & runbooks
- Final presentation & demo

---

## Development Guidelines

### Code Style
- Follow PEP 8 for Python code
- Use type hints for all functions
- Document all public functions with docstrings
- SQL: Use dbt style guide (CTEs, explicit columns, comments)

### Git Workflow
```bash
# Feature branches
git checkout -b feature/short-description

# Commit messages
feat: add customer dimension SCD2 logic
fix: handle null values in sales fact
test: add unit tests for transform cleaning
docs: update data dictionary
```

### Testing Requirements
- Unit tests for all transform functions (>80% coverage)
- Integration tests for full ETL pipeline
- dbt tests for all models (not_null, unique, relationships)
- Data quality tests (Great Expectations)

---

## Documentation

- [Architecture Decision Records](docs/architecture.md)
- [Data Dictionary](docs/data_dictionary.md)
- [ETL Design Document](docs/etl_design.md)
- [Runbooks](docs/runbooks/)

---

## Monitoring & Observability

- **Airflow UI**: Pipeline status, task duration, failure alerts
- **dbt Docs**: Model lineage, data freshness, test results
- **Great Expectations**: Data quality metrics, validation results
- **Custom Logging**: Structured JSON logs for all ETL steps