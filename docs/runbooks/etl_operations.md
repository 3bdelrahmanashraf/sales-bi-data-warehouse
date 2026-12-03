# ETL Operations Runbook

## Overview
This runbook covers standard operating procedures for the Sales BI Data Warehouse ETL pipeline.

## Architecture Overview

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   CRM DB    │     │   ERP DB    │     │  Flat Files │
└──────┬──────┘     └──────┬──────┘     └──────┬──────┘
       │                   │                   │
       └───────────────────┼───────────────────┘
                           ▼
              ┌────────────────────────┐
              │     Airflow DAG        │
              │  sales_bi_etl (daily)  │
              └───────────┬────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        ▼                 ▼                 ▼
┌───────────────┐ ┌───────────────┐ ┌───────────────┐
│  Extraction   │ │ Transformation│ │    Loading    │
│  (CDC, APIs)  │ │  (dbt models) │ │ (Staging/DW)  │
└───────┬───────┘ └───────┬───────┘ └───────┬───────┘
        │                 │                 │
        └─────────────────┼─────────────────┘
                          ▼
              ┌────────────────────────┐
              │   Great Expectations   │
              │   Data Quality Checks  │
              └───────────┬────────────┘
                          │
                          ▼
              ┌────────────────────────┐
              │      Data Marts        │
              │  (Analytics Layer)     │
              └────────────────────────┘
```

## Daily Operations

### Morning Checklist (9:00 AM)

1. **Check Airflow DAG Status**
   ```bash
   # Via Airflow UI: http://localhost:8080
   # Look for: sales_bi_etl DAG
   # Expected: Green (success) for previous day
   ```

2. **Verify Data Freshness**
   ```sql
   -- Check fact table freshness
   SELECT max(order_date) as latest_date,
          current_date - max(order_date) as days_behind
   FROM warehouse.fact_sales;

   -- Check dimension freshness
   SELECT 'dim_customer' as table_name, max(updated_at) as latest_update FROM warehouse.dim_customer
   UNION ALL
   SELECT 'dim_product', max(updated_at) FROM warehouse.dim_product
   UNION ALL
   SELECT 'dim_store', max(updated_at) FROM warehouse.dim_store;
   ```

3. **Check Data Quality Dashboard**
   - Open Great Expectations Data Docs: http://localhost:8081
   - Verify all checkpoints passed
   - Review any warnings

4. **Review Metrics**
   - Prometheus/Grafana: http://localhost:9090
   - Check: `etl_records_loaded_total`, `etl_pipeline_status`, `etl_data_quality_score`

### Evening Checklist (5:00 PM)

1. **Verify Daily Load Completion**
   ```bash
   # Check Airflow for today's run
   # Expected: Running or Success
   ```

2. **Check Backlog**
   ```sql
   -- Check for stuck CDC events
   SELECT count(*) FROM staging.cdc_queue WHERE status = 'pending';
   ```

## Incident Response Procedures

### P1: Pipeline Completely Down

**Symptoms:**
- Airflow DAG shows red (failed)
- No new data in warehouse for >24 hours
- Alert from PagerDuty/Slack

**Immediate Actions:**
1. Check Airflow logs for error
   ```bash
   # Via Airflow UI: Click failed task → View Logs
   # Or CLI:
   airflow tasks logs sales_bi_etl extract_crm 2024-01-15
   ```

2. Identify failure phase
   - Extraction → Source system issue
   - Transformation → dbt model error
   - Loading → Database issue
   - Data Quality → GE checkpoint failure

3. **Source System Issues**
   ```bash
   # Check CRM connectivity
   psql -h crm-host -U crm_user -d crm -c "SELECT 1"

   # Check ERP connectivity
   psql -h erp-host -U erp_user -d erp -c "SELECT 1"

   # Check file system
   ls -la /data/raw/
   ```

4. **Database Issues**
   ```bash
   # Check PostgreSQL
   systemctl status postgresql
   pg_isready -h localhost -p 5432

   # Check locks
   psql -h localhost -U postgres -d warehouse -c "
     SELECT pid, state, query_start, query
     FROM pg_stat_activity
     WHERE state != 'idle' AND query NOT LIKE '%pg_stat_activity%';
   "

   # Check disk space
   df -h /var/lib/postgresql/
   ```

5. **Restart Failed Task**
   ```bash
   # Via Airflow UI: Clear task → Re-run
   # Or CLI:
   airflow tasks clear sales_bi_etl -t extract_crm -d 2024-01-15
   ```

### P2: Data Quality Failure

**Symptoms:**
- Great Expectations checkpoint failed
- Alert: "Data quality check failed"

**Investigation:**
1. Open Great Expectations Data Docs
2. Identify failed expectation
3. Check affected table/column

**Common Issues & Fixes:**

| Issue | Query | Fix |
|-------|-------|-----|
| Null primary key | `SELECT * FROM warehouse.fact_sales WHERE sales_key IS NULL` | Investigate source, reload |
| Duplicate rows | `SELECT sales_key, count(*) FROM warehouse.fact_sales GROUP BY sales_key HAVING count(*) > 1` | Deduplicate, investigate source |
| Value out of range | `SELECT * FROM warehouse.dim_customer WHERE tier NOT IN ('Gold','Silver','Bronze')` | Update invalid values, add constraint |
| Referential integrity | `SELECT f.* FROM warehouse.fact_sales f LEFT JOIN warehouse.dim_customer c ON f.customer_key = c.customer_key WHERE c.customer_key IS NULL` | Fix missing dimension, reload fact |

### P3: Slow Pipeline Performance

**Symptoms:**
- Pipeline takes >4 hours (normal: 1-2 hours)
- Alert: "SLA breach"

**Investigation:**
1. Check which phase is slow
   ```bash
   # Airflow UI: Task duration view
   ```

2. Database performance
   ```sql
   -- Long running queries
   SELECT pid, now() - query_start as duration, query
   FROM pg_stat_activity
   WHERE state = 'active' AND now() - query_start > interval '5 minutes';

   -- Table bloat
   SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size
   FROM pg_tables WHERE schemaname IN ('warehouse', 'staging')
   ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;
   ```

3. **Common Fixes:**
   - Run `ANALYZE` on affected tables
   - Check missing indexes
   - Increase batch size for extraction
   - Check for missing partitions

### P4: CDC Backlog Growing

**Symptoms:**
- Alert: "CDC backlog growing"
- Lag > 1 hour

**Investigation:**
1. Check CDC processor status
   ```bash
   # Check processor logs
   docker logs dw-cdc-processor --tail 100
   ```

2. Check watermark lag
   ```sql
   SELECT * FROM cdc_watermarks ORDER BY updated_at DESC LIMIT 10;
   ```

3. **Common Fixes:**
   - Increase batch size
   - Add more CDC processor instances
   - Check source system load
   - Verify replication slot not stuck (log-based CDC)

## Maintenance Procedures

### Weekly (Monday 2:00 AM)

1. **Database Maintenance**
   ```sql
   -- Vacuum and analyze
   VACUUM ANALYZE warehouse.fact_sales;
   VACUUM ANALYZE warehouse.dim_customer;
   VACUUM ANALYZE warehouse.dim_product;
   -- ... all warehouse tables

   -- Check index usage
   SELECT * FROM pg_stat_user_indexes
   WHERE idx_scan = 0 AND schemaname = 'warehouse';
   ```

2. **Partition Management**
   ```sql
   -- Verify partitions exist for current/next month
   SELECT * FROM pg_partitions WHERE schemaname = 'warehouse';

   -- Drop old partitions (per retention policy)
   -- ALTER TABLE warehouse.fact_sales DETACH PARTITION warehouse.fact_sales_2022_01;
   ```

3. **Index Maintenance**
   ```sql
   -- Reindex fragmented indexes
   REINDEX TABLE warehouse.fact_sales;
   ```

### Monthly (1st of Month 3:00 AM)

1. **Full Vacuum**
   ```sql
   VACUUM FULL warehouse.fact_sales;  -- Requires exclusive lock
   ```

2. **Statistics Refresh**
   ```sql
   ANALYZE warehouse;
   ```

3. **Retention Cleanup**
   ```sql
   -- Drop partitions older than retention
   -- Clean CDC watermarks older than 30 days
   DELETE FROM cdc_watermarks WHERE updated_at < now() - interval '30 days';
   ```

4. **Capacity Planning**
   ```sql
   -- Growth analysis
   SELECT date_trunc('month', order_date) as month,
          count(*) as rows,
          pg_size_pretty(sum(pg_column_size(f.*))) as size
   FROM warehouse.fact_sales f
   GROUP BY 1 ORDER BY 1;
   ```

## Emergency Procedures

### Database Failover

1. **Detect Failure**
   - PagerDuty alert: "Database unreachable"
   - Monitoring shows 0 connections

2. **Initiate Failover**
   ```bash
   # If using Patroni/Repmgr
   patronictl failover --cluster warehouse-cluster

   # Or manual promotion
   # On standby: pg_ctl promote -D /var/lib/postgresql/16/main
   ```

3. **Update Connection Strings**
   - Update Airflow connections
   - Update dbt profiles.yml
   - Update application configs

4. **Verify**
   ```bash
   # Test connections
   psql -h new-primary -U postgres -d warehouse -c "SELECT 1"

   # Run test pipeline
   airflow dags trigger sales_bi_etl
   ```

### Data Corruption Recovery

1. **Assess Scope**
   ```sql
   -- Check specific table
   SELECT count(*) FROM warehouse.fact_sales WHERE sales_key IS NULL;

   -- Check checksums
   SELECT md5(array_agg(t.*)) FROM warehouse.fact_sales t;
   ```

2. **Restore from Backup**
   ```bash
   # Find latest clean backup
   ls -la /backups/warehouse/

   # Restore
   pg_restore -h localhost -U postgres -d warehouse /backups/warehouse/warehouse_20240115_020000.dump
   ```

3. **Replay CDC from Watermark**
   ```bash
   # Reset watermarks to before corruption
   UPDATE cdc_watermarks SET value = '2024-01-15 00:00:00' WHERE source = 'crm';

   # Re-run CDC processor
   docker restart dw-cdc-processor
   ```

### Complete Environment Recovery

1. **Infrastructure**
   ```bash
   # Terraform apply
   cd terraform && terraform apply

   # Or Docker Compose
   docker-compose up -d
   ```

2. **Database**
   ```bash
   # Restore from latest backup
   pg_restore -h localhost -U postgres -d warehouse /backups/latest.dump

   # Run migrations
   dbt run-operation migrate
   ```

3. **Airflow**
   ```bash
   # Initialize DB
   airflow db upgrade

   # Create admin user
   airflow users create --username admin --password admin --firstname Admin --lastname User --role Admin --email admin@company.com

   # Trigger DAGs
   airflow dags trigger sales_bi_etl
   ```

4. **dbt**
   ```bash
   dbt deps
   dbt run --target prod
   dbt test --target prod
   ```

5. **Verify End-to-End**
   ```bash
   # Run full pipeline test
   python scripts/test_e2e.py
   ```

## Monitoring & Alerting Reference

### Key Metrics

| Metric | Normal Range | Alert Threshold |
|--------|--------------|-----------------|
| `etl_pipeline_status` | 1 (running) | < 1 for >10min |
| `etl_records_loaded_total` | >0 daily | 0 for 24h |
| `etl_data_quality_score` | >0.95 | <0.90 |
| `etl_batch_duration_seconds` | <7200s | >10800s |
| `cdc_lag_seconds` | <300s | >3600s |
| `pg_stat_activity_count` | <100 | >200 |
| `disk_usage_percent` | <70% | >85% |

### Alert Contacts

| Severity | Channel | Escalation |
|----------|---------|------------|
| P1 (Critical) | PagerDuty → Slack → Email | Immediate → 15min → 30min |
| P2 (High) | Slack → Email | 15min → 1h |
| P3 (Medium) | Slack | 1h → 4h |
| P4 (Low) | Email (daily digest) | Next business day |

### Runbook Links

- [Full Architecture Doc](../architecture.md)
- [Data Dictionary](../data_dictionary.md)
- [ETL Design](../etl_design.md)
- [dbt Project](../dbt/README.md)
- [Airflow DAGs](../airflow/dags/README.md)
- [Great Expectations](../great_expectations/README.md)

## Version History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2024-01-15 | Data Engineering | Initial version |
| 1.1 | 2024-02-01 | Data Engineering | Added CDC procedures |
| 1.2 | 2024-03-15 | Data Engineering | Updated for dbt 1.7 |