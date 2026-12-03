# Metabase Troubleshooting Guide

## Quick Reference

| Symptom | Likely Cause | Quick Fix |
|---------|--------------|-----------|
| Dashboard shows "No data" | Filters exclude all data | Clear filters, check date range |
| Numbers don't match source | Warehouse not refreshed | Check Airflow DAG status |
| Slow loading (>10s) | Missing indexes, large data | Enable caching, reduce date range |
| "Table not found" error | Schema sync needed | Admin → Databases → Sync |
| RLS shows wrong data | User in wrong group | Check group membership |
| Subscription not sent | Email config missing | Admin → Email → Test |
| Drill-through broken | Target dashboard unpublished | Publish target dashboard |

---

## Common Issues & Solutions

### 1. Data Issues

#### "No data available" on Dashboard
**Causes:**
- Filter values don't exist in current data range
- Date filter excludes all data
- Table/model has no rows

**Solutions:**
1. Clear all filters → check if data appears
2. Check Fiscal Year/Month filters match available data
3. Verify `analytics.kpi_snapshots` has recent data:
   ```sql
   SELECT MAX(date_key), COUNT(*) FROM analytics.kpi_snapshots;
   ```
4. Check warehouse refresh completed (Airflow UI)

#### Numbers Don't Match ERP/Source System
**Causes:**
- Data warehouse not yet refreshed (daily batch)
- Different calculation logic (dbt vs ERP)
- Timezone differences
- Late-arriving data

**Solutions:**
1. Check last Airflow DAG run: `dw_daily_etl` or `dw_dbt_models`
2. Compare definitions in `/dbt/models/` vs ERP reports
3. Verify timezone: Data warehouse uses UTC, ERP may use local
4. Check for late data: `stg_*` tables may have newer data than marts

#### Missing Data for Recent Periods
**Causes:**
- ETL hasn't run yet (scheduled daily 2 AM)
- Data gap in source system
- dbt model failed

**Solutions:**
1. Check Airflow: `dw_dbt_models` DAG status
2. Check dbt logs for errors
3. Manual trigger: Airflow UI → Trigger DAG
4. Check source system for data gaps

### 2. Performance Issues

#### Dashboard Loads Slowly (>10 seconds)
**Diagnosis:**
1. Open browser DevTools → Network tab
2. Reload dashboard
3. Look for slow requests (>3s): `/api/dataset`, `/api/card/{id}/query`

**Solutions:**
| Cause | Fix |
|-------|-----|
| Large date range | Reduce to last 90 days |
| High-cardinality group by | Limit to top N, use filters first |
| Missing indexes | Ask Data Team to add indexes |
| No caching | Enable query caching (Admin → Database) |
| Complex native SQL | Convert to query builder or create model |

#### Query Times Out (300s default)
**Solutions:**
1. Reduce data volume: Add date filters, limit rows
2. Simplify query: Remove unnecessary joins
3. Create aggregate table in dbt for common patterns
4. Increase timeout (Admin → Settings → Query Timeout) - last resort

#### "Query queue full" Errors
**Causes:**
- Too many concurrent users
- Long-running queries blocking pool

**Solutions:**
1. Increase connection pool: `MB_JDBC_CONNECTION_POOL_MAX=30`
2. Enable query caching
3. Stagger subscription schedules
4. Optimize slow queries

### 3. Visualization Issues

#### Chart Shows Wrong Data
**Causes:**
- Wrong aggregation (SUM vs AVG)
- Filter applied incorrectly
- Pivot table misconfigured

**Solutions:**
1. Click **⋮** → **View Query** → Check SQL
2. Verify aggregation: Click metric → confirm SUM/AVG/COUNT
3. Check filter logic: AND vs OR
4. For pivots: Verify row/column assignments

#### Conditional Formatting Not Working
**Solutions:**
1. Ensure column is numeric (not string)
2. Check rule order (first match wins)
3. Verify value ranges match data
4. Clear browser cache

#### Map/Geo Visualization Empty
**Causes:**
- No geographic field (lat/long or region names)
- Region names don't match Metabase mapping

**Solutions:**
1. Use `region` field with known names (North, South, East, West)
2. Or add lat/long columns to model
3. For custom regions: Admin → Maps → Custom GeoJSON

### 4. Permission Issues

#### User Can't See Dashboard
**Causes:**
- Not in correct group
- Collection permissions too restrictive
- Dashboard in private collection

**Solutions:**
1. Admin → People → Find user → Check Groups
2. Navigate to Collection → ⋮ → Permissions → Verify group has "Can view"
3. Move dashboard to shared collection

#### User Sees All Data (RLS Not Working)
**Causes:**
- User in `analysts` or `executives` group (no filters)
- Data permissions not configured
- Group sync not working (SSO)

**Solutions:**
1. Admin → Permissions → Data → Verify filters on tables
2. Check user's effective groups: Admin → People → User → Groups
3. For SSO: Verify group mapping in Auth settings

#### "Permission denied" on Question Creation
**Causes:**
- User in `viewers` group
- Collection permissions: "Can view" only

**Solutions:**
1. Move user to appropriate group (`analysts`, `marketing`, etc.)
2. Or grant "Can edit" on specific collection

### 5. Subscription & Alert Issues

#### Email Subscriptions Not Sending
**Diagnosis:**
1. Admin → Settings → Email → **Test email**
2. Check logs: `docker-compose logs metabase | grep -i email`

**Solutions:**
| Cause | Fix |
|-------|-----|
| SMTP not configured | Admin → Email → Configure SMTP |
| Test email fails | Verify SMTP host, port, credentials |
| Emails in spam | Check spam folder, whitelist sender |
| Subscription disabled | Dashboard → Subscription → Enable |

#### Alert Not Triggering
**Causes:**
- Alert condition never met
- Alert frequency too low
- Notification channel misconfigured

**Solutions:**
1. Check alert condition manually (run query)
2. Verify frequency: Daily vs Weekly vs Monthly
3. Check Slack/Email integration in Admin → Notifications
4. Test alert: Temporarily set condition to always true

### 6. Database Connection Issues

#### "Could not connect to database"
**Diagnosis:**
```bash
# Check postgres container
docker-compose exec postgres pg_isready -U postgres -d warehouse

# Check network from metabase
docker-compose exec metabase nc -zv postgres 5432

# Check credentials
docker-compose exec metabase env | grep MB_DB
```

**Solutions:**
1. Restart postgres: `docker-compose restart postgres`
2. Verify env vars in docker-compose.yml
3. Check postgres logs: `docker-compose logs postgres`
4. Ensure metabase depends_on postgres with healthcheck

#### Sync Fails or Takes Too Long
**Causes:**
- Too many tables (staging, snapshots)
- Large field value scans
- Network latency

**Solutions:**
1. Hide unnecessary tables: Admin → Databases → Table Metadata → Hide
2. Disable field value scans for large tables
3. Increase sync timeout: `MB_DB_SYNC_TIMEOUT=3600`
4. Schedule sync during off-hours

### 7. Metabase Application Issues

#### Metabase Won't Start
**Diagnosis:**
```bash
docker-compose logs metabase
```

**Common Causes & Fixes:**
| Error | Fix |
|-------|-----|
| "Database already locked" | Another Metabase instance running |
| "Migration failed" | Backup H2, delete, restart |
| "Out of memory" | Increase `JAVA_OPTS=-Xmx2g` |
| "Port 3000 in use" | Change port in docker-compose |

#### Reset Metabase (Development)
```bash
# WARNING: Deletes all users, dashboards, questions
docker-compose down -v metabase
docker-compose up -d metabase
# Re-run setup at http://localhost:3000
```

#### Upgrade Issues
**Post-upgrade checklist:**
1. Health check: `curl http://localhost:3000/api/health`
2. Login works
3. Dashboards load
4. Subscriptions send
5. API keys work
6. SSO works (if configured)

**Rollback:**
```bash
docker-compose down
# Edit docker-compose.yml to previous image tag
docker-compose up -d metabase
```

---

## Diagnostic Queries

### Check Data Freshness
```sql
-- Latest data in key tables
SELECT 'kpi_snapshots' as table, MAX(date_key) as max_date, COUNT(*) as rows
FROM analytics.kpi_snapshots
UNION ALL
SELECT 'sales_performance', MAX(fiscal_year::text || '-' || fiscal_month::text), COUNT(*)
FROM marts.sales_performance
UNION ALL
SELECT 'inventory_mart', MAX(snapshot_date::text), COUNT(*)
FROM marts.inventory_mart;
```

### Check Index Usage
```sql
-- Missing indexes on filter columns
SELECT schemaname, tablename, indexname, idx_scan
FROM pg_stat_user_indexes
WHERE idx_scan = 0
AND schemaname IN ('analytics', 'marts')
ORDER BY schemaname, tablename;
```

### Check Slow Queries (PostgreSQL)
```sql
-- Enable pg_stat_statements first
SELECT query, calls, total_time, mean_time, rows
FROM pg_stat_statements
WHERE mean_time > 1000
ORDER BY mean_time DESC
LIMIT 20;
```

### Metabase Query Log Analysis
```bash
# Find slow queries in Metabase logs
docker-compose logs metabase | grep "duration.*[0-9][0-9][0-9][0-9]" | head -20

# Find failed queries
docker-compose logs metabase | grep -i "error\|exception\|failed" | head -20
```

---

## Escalation Contacts

| Issue Type | Contact | Channel |
|------------|---------|---------|
| Data Quality | Data Engineering | #data-warehouse-support |
| Performance | Data Engineering | #data-warehouse-support |
| Access/Permissions | Data Team Lead | Slack DM |
| Metabase Bugs | Platform Team | #platform-support |
| Urgent Production | On-call Engineer | PagerDuty |
| Feature Request | Data Team | GitHub Issue |

---

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial troubleshooting guide |

---
*Update this guide when new issues are discovered and resolved.*