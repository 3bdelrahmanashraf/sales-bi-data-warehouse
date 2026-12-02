# Onboarding Guide - Sales BI Data Warehouse

## Welcome!
This guide will help you get up and running with the Sales BI Data Warehouse project.

---

## Quick Start

### Prerequisites
- Python 3.10+
- Docker & Docker Compose
- Git
- PostgreSQL 15+ (or use Docker)

### 1. Clone Repository
```bash
git clone https://github.com/3bdelrahmanashraf/sales-bi-data-warehouse.git
cd sales-bi-data-warehouse
```

### 2. Configure Environment
```bash
cp .env.example .env
# Edit .env with your database credentials
```

### 3. Start Services
```bash
make docker-up
# Wait for services to start (check with: make docker-ps)
```

### 4. Initialize Database
```bash
make init-db
```

### 5. Load Sample Data
```bash
make load-sample-data
```

### 6. Run ETL Pipeline
```bash
# Full refresh (first time)
make run-etl

# Or incremental (daily runs)
make run-etl-incremental
```

### 7. Run dbt Models
```bash
make run-dbt
```

### 8. View Documentation
```bash
make run-dbt-docs
# Open http://localhost:8081
```

---

## Project Structure

```
sales-bi-data-warehouse/
├── config/                 # Configuration files
│   ├── pipeline.yaml       # ETL pipeline config
│   ├── connections.json    # Source system connections
│   ├── pgbouncer.ini       # Connection pooler config
│   └── profiles.yml        # dbt profiles
├── dags/                   # Airflow DAGs
├── docs/                   # Documentation
│   ├── architecture.md     # Architecture decisions
│   ├── data_dictionary.md  # Column definitions
│   ├── etl_design.md       # ETL design document
│   ├── onboarding_guide.md # This file
│   └── runbooks/           # Operational procedures
├── docker/                 # Docker configs
├── great_expectations/     # Data quality tests
├── macros/                 # dbt macros
├── models/                 # dbt models
│   ├── staging/           # Staging models
│   ├── dimensions/        # Dimension models
│   ├── facts/             # Fact models
│   ├── marts/             # Analytical marts
│   └── monitoring/        # Monitoring views
├── scripts/               # Utility scripts
├── src/                   # Python ETL code
│   ├── etl/               # ETL pipeline
│   │   ├── extract/       # Extractors
│   │   ├── transform/     # Transformers
│   │   ├── load/          # Loaders
│   │   └── pipeline.py    # Main orchestrator
├── tests/                 # dbt tests
└── snapshots/             # dbt snapshots (SCD2)
```

---

## Key Concepts

### Data Flow
```
Source Systems → Staging → Warehouse (Star Schema) → Marts → BI Tools
```

### Layer Definitions

| Layer | Schema | Purpose |
|-------|--------|---------|
| Staging | `staging` | Raw data landing zone |
| Warehouse | `warehouse` | Star schema (dims + facts) |
| Marts | `marts` | Pre-aggregated analytics |
| Analytics | `analytics` | ML/statistical outputs |

### Key Tables

| Table | Type | Grain |
|-------|------|-------|
| `dim_date` | Dimension | One row per day |
| `dim_customer` | Dimension (SCD2) | One row per customer version |
| `dim_product` | Dimension | One row per product |
| `dim_store` | Dimension | One row per store |
| `dim_promotion` | Dimension | One row per promotion |
| `fact_sales` | Fact | One row per transaction line |

---

## Development Workflow

### 1. Create Feature Branch
```bash
git checkout -b feature/your-feature-name
```

### 2. Make Changes
- Write code in `src/etl/` or dbt models in `models/`
- Add tests in `tests/`
- Update documentation in `docs/`

### 3. Run Quality Checks
```bash
make lint      # Code formatting (black, isort, flake8)
make test      # Unit + integration tests
make run-dbt   # dbt compile + run + test
```

### 4. Submit PR
```bash
git push origin feature/your-feature-name
# Create PR on GitHub
```

### 5. Code Review
- At least 1 approval required
- All CI checks must pass
- Merge to main after approval

---

## Common Commands

### ETL Pipeline
```bash
# Full refresh
make run-etl

# Incremental (daily)
make run-etl-incremental

# Dry run (no load)
make run-etl-dry-run
```

### dbt
```bash
# Install dependencies
make dbt-deps

# Compile models
make dbt-compile

# Run models
make run-dbt

# Run tests only
make dbt-test

# Generate docs
make run-dbt-docs
```

### Testing
```bash
# All tests
make test

# Unit tests only
make test-unit

# Integration tests
make test-integration
```

### Docker
```bash
# Start services
make docker-up

# Stop services
make docker-down

# View logs
make docker-logs

# Check status
make docker-ps
```

### Database
```bash
# Initialize database
make init-db

# Load sample data
make load-sample-data

# Validate data quality
make validate-data

# Backup
make backup-warehouse
```

### Code Quality
```bash
# Format code
make format

# Check formatting
make lint
```

---

## Common Tasks

### Adding a New Source Table

1. Add to `config/connections.json`
2. Create extractor in `src/etl/extract/`
3. Add staging model in `models/staging/`
4. Add to pipeline config
5. Add tests

### Adding a New Dimension

1. Create model in `models/dimensions/`
2. Add to `dbt_project.yml` if needed
3. Add tests in `tests/`
4. Update documentation

### Adding a New Fact Table

1. Create model in `models/facts/`
2. Configure incremental loading
3. Add partitioning config
3. Add tests
4. Update marts if needed

### Adding a New Mart

1. Create model in `models/marts/`
2. Choose materialization (table/view)
3. Add indexes in `models/marts/indexes.sql`
4. Add tests in `tests/marts.yaml`
5. Update documentation

---

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| `psycopg2.OperationalError` | Check DB connection, verify `.env` |
| `ModuleNotFoundError` | Run `make install` |
| `dbt compilation error` | Check model syntax, run `dbt compile` |
| `Airflow DAG not found` | Restart Airflow webserver/scheduler |
| `pg_dump: not found` | Install postgresql-client |
| `permission denied` | Check file permissions, Docker volumes |

### Getting Help

1. Check runbooks in `docs/runbooks/`
2. Search GitHub Issues
3. Ask in Slack: `#data-warehouse`
4. Contact team leads

---

## Useful Links

| Resource | URL |
|----------|-----|
| Repository | https://github.com/3bdelrahmanashraf/sales-bi-data-warehouse |
| Airflow UI | http://localhost:8080 |
| Metabase | http://localhost:3000 |
| dbt Docs | http://localhost:8081 |
| pgAdmin | http://localhost:5050 |

---

## Team Contacts

| Role | Name | Slack | Email |
|------|------|-------|-------|
| Data Engineer Lead | [Name] | @lead | lead@company.com |
| ETL Developer | [Name] | @etl | etl@company.com |
| BI Developer | [Name] | @bi | bi@company.com |
| Analytics Engineer | [Name] | @analytics | analytics@company.com |
| Visualization Specialist | [Name] | @viz | viz@company.com |

---

## Revision History

| Date | Version | Author | Changes |
|------|---------|--------|---------|
| 2026-12-02 | 1.0 | Data Engineer Lead | Initial version |