# ETL Operations Runbook

## Overview
This runbook covers daily operations, troubleshooting, and maintenance procedures for the Sales BI Data Warehouse ETL pipeline.

---

## Daily Operations

### Morning Checks (08:00-09:00)

#### 1. Pipeline Status Check
```bash
# Check Airflow DAG status
airflow dags list-runs -d daily_etl --limit 5

# Or via UI: http://localhost:8080
```

#### 2. Data Freshness Verification
```sql
-- Check fact_sales freshness
SELECT
    max(date_key) as latest_date,
    max(created_at) as latest_load,
    now() - max(created_at) as load_lag
FROM warehouse.fact_sales;

-- Expected: load_lag < 4 hours
```

#### 3. Row Count Validation
```sql
-- Daily row count check
SELECT
    'fact_sales' as table_name,
    count(*) as row_count,
    max(date_key) as latest_date
FROM warehouse.fact_sales
WHERE date_key >= (SELECT max(date_key) FROM warehouse.fact_sales) - interval '1 day'
UNION ALL
SELECT
    'dim_customer',
    count(*),
    null
FROM warehouse.dim_customer
WHERE is_current = true
UNION ALL
SELECT
    'mart_sales_performance',
    count(*),
    max(date_key)
FROM marts.mart_sales_daily
WHERE date_key >= (SELECT max(date_key) FROM marts.mart_sales_daily) - interval '1 day';
```

#### 4. Data Quality Dashboard
- Open Metabase: http://localhost:3000
- Check "Data Quality" dashboard
- Verify all checks passing (green)

---

## Common Issues & Resolution

### 1. Pipeline Stuck / Not Running

**Symptoms**: DAG shows "running" for >4 hours, no new data

**Diagnosis**:
```bash
# Check task status
airflow tasks states-for-dag-run daily_etl <run_id>

# Check logs
airflow tasks logs daily_etl extract_crm <run_id>
```

**Common Causes & Fixes**:
| Cause | Fix |
|-------|-----|
| Source DB connection timeout | Check VPN/firewall, increase `connect_timeout` |
| Incremental column max value null | Run full refresh: `--incremental false` |
| Disk space full | Clean up temp files, increase disk |
| Memory OOM | Reduce batch size in config |

### 2. Data Quality Failures

**Symptoms**: Great Expectations checkpoint fails

**Diagnosis**:
```bash
# Check validation results
ge checkpoint run staging_checkpoint

# Or query validation results
SELECT * FROM ge_validations
WHERE expectation_suite_name = 'staging_suite'
ORDER BY run_time DESC
LIMIT 10;
```

**Common Failures & Fixes**:
| Expectation Failure | Root Cause | Fix |
|---------------------|------------|-----|
| `expect_column_values_to_not_be_null` on `customer_key` | Missing dimension lookup | Check dimension load, add unknown member |
| `expect_column_values_to_be_unique` on `sales_key` | Duplicate transaction | Check source for duplicates, add dedup |
| `expect_column_values_to_be_between` on `profit_margin_pct` | Negative cost > sales | Validate source data, check cost calculation |

### 3. Slow Query Performance

**Symptoms**: Dashboard loads >10s, timeouts

**Diagnosis**:
```sql
-- Check slow queries
SELECT * FROM monitoring.slow_queries LIMIT 20;

-- Check index usage
SELECT * FROM monitoring.index_usage WHERE usage_category = 'UNUSED';

-- Check cache hit ratio
SELECT * FROM monitoring.cache_hit_ratios;
```

**Optimization Actions**:
| Issue | Action |
|-------|--------|
| Low cache hit ratio (<95%) | Increase `shared_buffers`, check `effective_cache_size` |
| Unused indexes | Drop unused indexes, add missing ones |
| High table bloat (>20% dead tuples) | Run `VACUUM ANALYZE` or `pg_repack` |
| Partition pruning not working | Check partition key in WHERE clause |

### 4. Data Freshness Issues

**Symptoms**: Dashboard shows stale data (>4 hours old)

**Checklist**:
- [ ] Airflow DAG completed successfully?
- [ ] Source system extracted data?
- [ ] Staging tables have recent data?
- [ ] Dimension loads completed?
- [ ] Fact incremental load ran?
- [ ] Marts refreshed?

**Resolution**:
```bash
# Manual re-run for specific date
python -m src.etl.pipeline --config config/pipeline.yaml --incremental --start-date 2026-12-01

# Full refresh if needed
python -m src.etl.pipeline --config config/pipeline.yaml --incremental false
```

---

## Maintenance Procedures

### Weekly (Monday 09:00)

#### 1. Index Maintenance
```sql
-- Rebuild fragmented indexes
REINDEX INDEX CONCURRENTLY idx_fact_sales_date;
REINDEX INDEX CONCURRENTLY idx_fact_sales_customer;

-- Or use pg_repack for zero-downtime
pg_repack -d warehouse -t fact_sales -i idx_fact_sales_date
```

#### 2. Statistics Update
```sql
-- Update table statistics
ANALYZE warehouse.fact_sales;
ANALYZE warehouse.dim_customer;
ANALYZE warehouse.dim_product;
ANALYZE marts.mart_sales_performance;
```

#### 3. Partition Management
```bash
# Create next month's partition (run last day of month)
python scripts/create_partition.py --table fact_sales --next-month

# Archive old partitions (>3 years)
python scripts/archive_partition.py --table fact_sales --older-than 3years
```

#### 4. Backup Verification
```bash
# Test restore from backup
pg_restore --list latest_backup.dump
pg_restore -d warehouse_test -t fact_sales latest_backup.dump
```

---

### Monthly (1st of Month)

#### 1. Full Statistics Rebuild
```sql
VACUUM FULL ANALYZE warehouse.fact_sales;
VACUUM FULL ANALYZE warehouse.dim_customer;
VACUUM FULL ANALYZE marts.mart_sales_performance;
```

#### 2. Partition Archival
```bash
# Archive partitions older than 3 years
python scripts/archive_partition.py --older-than 3years --archive-to s3://backups/warehouse/partitions/
```

#### 3. Statistics & Reporting
```bash
# Generate monthly performance report
python scripts/profile_queries.py --output monthly_report_$(date +%Y%m).json

# Generate data quality report
ge checkpoint run all_checkpoints --output monthly_dq_report.html
```

#### 4. Capacity Planning
```sql
-- Check growth trends
SELECT
    date_trunc('month', created_at) as month,
    count(*) as rows_added,
    pg_size_pretty(pg_total_relation_size('warehouse.fact_sales')) as table_size
FROM warehouse.fact_sales
WHERE created_at >= now() - interval '12 months'
GROUP BY 1
ORDER BY 1;
```

---

## Emergency Procedures

### 1. Complete Pipeline Failure

**Immediate Actions**:
1. Alert team via Slack/email
2. Check Airflow UI for error details
3. Check source system availability
3. Check disk space and memory

**Recovery**:
```bash
# 1. Stop Airflow scheduler
airflow scheduler stop

# 2. Clear stuck tasks
airflow tasks clear daily_etl -t extract_crm -t extract_erp -t load_facts --start-date 2026-12-01 --end-date 2026-12-02

# 4. Restart with full refresh
python -m src.etl.pipeline --config config/pipeline.yaml --incremental false

# 5. Restart Airflow
airflow scheduler start
```

### 2. Data Corruption / Loss

**Immediate Actions**:
1. Stop all ETL processes
2. Assess scope of corruption
3. Notify stakeholders

**Recovery**:
```bash
# 1. Identify last good backup
ls -la backups/

# 2. Restore from backup
pg_restore -d warehouse -c -v backups/backup_20261130_020000.dump

# 3. Re-run ETL from last good date
python -m src.etl.pipeline --config config/pipeline.yaml --incremental --start-date 2026-11-30
```

### 3. Source System Schema Change

**Detection**: Extraction fails with column not found / type mismatch

**Response**:
1. Coordinate with source system team
2. Update extractor SQL in `models/staging/`
3. Update transformer rules if needed
4. Test in staging
5. Deploy fix

---

## Monitoring & Alerting

### Key Metrics to Monitor

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| Pipeline duration | >2 hours | >4 hours | Investigate bottleneck |
| Data freshness | >2 hours | >4 hours | Re-run pipeline |
| Row count variance | >5% | >10% | Investigate source |
| Null rate (keys) | >0.1% | >1% | Fix extraction |
| Duplicate rate | >0.1% | >1% | Fix dedup |
| Query avg time | >500ms | >2s | Optimize query |
| Cache hit ratio | <95% | <90% | Increase buffers |
| Table bloat | >10% | >20% | Vacuum/Repack |
| Unused indexes | >5 | >10 | Drop indexes |

### Alert Channels
- Slack: `#data-warehouse-alerts`
- Email: `data-team@company.com`
- PagerDuty: Critical alerts only

---

## Contact Information

| Role | Name | Slack | Email | Phone |
|------|------|-------|-------|-------|
| Data Engineer Lead | [Name] | @lead | lead@company.com | +1-xxx-xxx-xxxx |
| ETL Developer | [Name] | @etl | etl@company.com | +1-xxx-xxx-xxxx |
| BI Developer | [Name] | @bi | bi@company.com | +1-xxx-xxx-xxxx |
| Analytics Engineer | [Name] | @analytics | analytics@company.com | +1-xxx-xxx-xxxx |
| Visualization Specialist | [Name] | @viz | viz@company.com | +1-xxx-xxx-xxxx |
| On-Call (Rotation) | - | @oncall | oncall@company.com | PagerDuty |

---

## Revision History

| Date | Version | Author | Changes |
|------|---------|--------|---------|
| 2026-12-02 | 1.0 | Data Engineer Lead | Initial version |