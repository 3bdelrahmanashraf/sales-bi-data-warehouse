# Metabase Admin Guide

## Overview
Administrative guide for managing the Metabase BI platform for the Sales BI Data Warehouse.

**Access**: Metabase → Admin Settings (gear icon → Admin Settings)
**Default Admin**: admin@example.com / admin (change on first login)

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Metabase (Port 3000)                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │ Application │  │   Query     │  │    Serialization    │  │
│  │   Server    │  │   Engine    │  │    (Dashboards)     │  │
│  └─────────────┘  └─────────────┘  └─────────────────────┘  │
└──────────────────────────┬──────────────────────────────────┘
                           │ JDBC
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                  PostgreSQL (Port 5432)                     │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────────┐  │
│  │ analytics│ │  marts   │ │  public  │ │   metabase     │  │
│  │  schema  │ │  schema  │ │  schema  │ │   (app DB)     │  │
│  └──────────┘ └──────────┘ └──────────┘ └────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## User & Group Management

### Creating Users
1. **Admin Settings** → **People** → **Invite Someone**
2. Enter email, name
3. Assign **Groups** (see below)
4. User receives invitation email

### Groups & Permissions

| Group | Data Access | Collections | Use Case |
|-------|-------------|-------------|----------|
| `executives` | All models, no filters | Executive, Shared | C-suite, VPs |
| `sales_managers` | Sales, Executive (Region filtered) | Sales, Shared | Regional sales leads |
| `marketing` | Customer, RFM, Cohort, Sales (Channel filtered) | Marketing, Shared | Marketing team |
| `operations` | Inventory, Sales (Region filtered) | Operations, Shared | Supply chain, store ops |
| `analysts` | All models, no filters | All | Data analysts |
| `viewers` | Read-only assigned collections | Assigned only | Occasional users |

### SSO Configuration (Production)
1. **Admin Settings** → **Authentication** → **Configure SSO**
2. **SAML** or **OIDC** (Google, Azure AD, Okta)
3. **Attribute Mapping**:
   - Email: `email` or `userPrincipalName`
   - First Name: `givenName`
   - Last Name: `surname`
   - Groups: `groups` or `roles`
4. **Group Sync**: Map IdP groups → Metabase groups
5. **Auto-create Users**: Enable for seamless onboarding

### Service Accounts
For API access (dashboard imports, embeddings):
1. **Admin Settings** → **People** → **Create Service Account**
2. Name: `metabase-api`, `dashboard-importer`
3. Generate API Key → Store securely
4. Assign to `analysts` group for full access

---

## Database Configuration

### Connection Settings
**Admin Settings** → **Databases** → **Sales BI Warehouse**

| Setting | Value | Notes |
|---------|-------|-------|
| Name | Sales BI Warehouse | Display name |
| Type | PostgreSQL | |
| Host | postgres | Docker service name |
| Port | 5432 | |
| Database | warehouse | |
| Username | postgres | |
| Password | ******** | From env vars |
| Schema | public | Search path: analytics,marts,public |

### Advanced JDBC Options
```
?currentSchema=analytics,marts,public
&connectTimeout=30
&socketTimeout=300
&ApplicationName=Metabase
```

### Sync & Scan Schedule
- **Sync Schedule**: Daily 03:00 AM (schema metadata)
- **Scan Schedule**: Daily 04:00 AM (field values for filters)
- **Manual Sync**: Click "Sync database schema now" after dbt runs

### Field-Level Settings
For each key table, configure:

| Table | Field | Visibility | Type | Formatting |
|-------|-------|------------|------|------------|
| kpi_snapshots | total_revenue | Visible | Metric | Currency ($) |
| kpi_snapshots | gross_margin_pct | Visible | Metric | Percent (%) |
| sales_performance | total_sales_amount | Visible | Metric | Currency ($) |
| sales_performance | overall_profit_margin_pct | Visible | Metric | Percent (%) |
| customer_analytics | lifetime_sales | Visible | Metric | Currency ($) |
| rfm_segmentation | rfm_segment | Visible | Dimension | Category |
| inventory_mart | stock_status | Visible | Dimension | Category |
| inventory_mart | days_of_supply | Visible | Metric | Number |

**Hide**: All `stg_*` tables, `scd_*` snapshots, technical keys (`*_key`, `id`)

---

## Collections & Permissions

### Collection Structure
```
📁 Our Analytics (Root)
  ├── 📁 Executive (Executives, Analysts)
  ├── 📁 Sales (Sales Managers, Analysts)
  ├── 📁 Marketing (Marketing, Analysts)
  ├── 📁 Operations (Operations, Analysts)
  ├── 📁 Finance (Finance, Analysts)
  ├── 📁 Shared (All authenticated)
  ├── 📁 Templates (Analysts only - for copying)
  └── 📁 Archive (Admins only)
```

### Setting Collection Permissions
1. Navigate to Collection → **⋮** → **Permissions**
2. **Groups**: Add groups with access level
   - **Can view**: Read access
   - **Can edit**: Create/modify questions/dashboards
   - **Can curate**: Pin items, manage collection
3. **Default for new items**: Set default permission

### Pinning Important Items
1. In Collection → **Curate** → **Pin to top**
2. Pin: Key dashboards, certified questions
3. Use **Official** badge for certified content

---

## Dashboard Management

### Importing Dashboards
Via API (recommended for CI/CD):
```bash
python metabase/import_dashboards.py
```

Via UI:
1. **Admin Settings** → **Databases** → **Serialization**
3. **Import** → Upload JSON file
4. Remap database references if needed

### Dashboard Settings
For each dashboard:
- **Auto-refresh**: 1 hour (Executive), 30 min (Operational)
- **Parameters**: Pre-configure defaults
- **Subscriptions**: Set up email delivery
- **Permissions**: Inherit from collection

### Version Control
- Export dashboards to JSON after changes
- Store in `/metabase/dashboards/` in git
- Tag releases: `v1.0-dashboards-2026-12-03`

---

## Performance Optimization

### Metabase-Level
**Admin Settings** → **Performance**

| Setting | Recommended Value |
|---------|-------------------|
| Query Timeout | 300 seconds |
| Max Query Results | 100,000 rows |
| Cache TTL | 3600 seconds (1 hour) |
| Embedding Cache | Enabled |

**Environment Variables** (docker-compose):
```yaml
metabase:
  environment:
    MB_JDBC_CONNECTION_POOL_MAX: 20
    MB_JDBC_CONNECTION_POOL_MIN: 5
    MB_JETTY_MAX_THREADS: 200
    MB_QUERY_TIMEOUT: 300
```

### Database-Level (Collaborate with Data Engineering)
1. **Materialized Views** for heavy aggregations:
   ```sql
   CREATE MATERIALIZED VIEW mv_daily_sales AS
   SELECT date_key, store_key, product_key, SUM(sales_amount) as revenue
   FROM fact_sales GROUP BY 1,2,3;
   ```

2. **Indexes** on filter columns:
   ```sql
   CREATE INDEX idx_kpi_fiscal ON analytics.kpi_snapshots(fiscal_year, fiscal_month);
   CREATE INDEX idx_sales_filters ON marts.sales_performance(fiscal_year, region, category);
   CREATE INDEX idx_inventory_snapshot ON marts.inventory_mart(snapshot_date, stock_status);
   ```

3. **Partitioning** large tables by date:
   ```sql
   -- fact_sales partitioned by month
   ```

### Monitoring Query Performance
1. **Admin Settings** → **Query Logs**
2. Filter: Duration > 10s, Status = "Failed" or "Timed out"
3. Analyze: Query plan, missing indexes, data volume
4. Action: Optimize query, add index, create aggregate table

---

## Monitoring & Alerting

### Health Checks
| Check | Method | Expected |
|-------|--------|----------|
| API Health | `GET /api/health` | `{"status": "ok"}` |
| Database Sync | Admin → Databases → Last Sync | < 24 hours ago |
| Query Success Rate | Admin → Query Logs | > 99% |
| Active Sessions | Admin → People → Active | Normal range |

### Logs
```bash
# Metabase application logs
docker-compose logs -f metabase

# Filter errors
docker-compose logs metabase | grep -i error

# Filter slow queries
docker-compose logs metabase | grep "duration.*[5-9][0-9][0-9][0-9]"
```

### Key Metrics to Monitor
- **Dashboard Load Time**: Target < 5s (Executive < 3s)
- **Query Queue Depth**: Should stay < 10
- **Cache Hit Rate**: Target > 80%
- **Sync Duration**: Should complete < 10 min
- **Active Users**: Track adoption

---

## Backup & Recovery

### Metabase Application Database
If using PostgreSQL for Metabase (recommended for production):
```bash
# Backup
pg_dump -h localhost -U postgres metabase > metabase_backup_$(date +%Y%m%d).sql

# Restore
psql -h localhost -U postgres metabase < metabase_backup_20261203.sql
```

If using H2 (default, development):
```bash
# Backup (stop Metabase first)
docker-compose stop metabase
docker cp dw-metabase:/metabase-data/metabase.db.mv.db ./backup/
docker-compose start metabase
```

### Dashboard & Question Backup
```bash
# Export all dashboards via API
curl -H "X-Metabase-Session: $TOKEN" \
  http://localhost:3000/api/dashboard > dashboards_backup.json

# Export all questions
curl -H "X-Metabase-Session: $TOKEN" \
  http://localhost:3000/api/card > questions_backup.json
```

### Scheduled Backup (Cron)
```yaml
# In docker-compose or separate cron job
0 2 * * * /scripts/backup_metabase.sh
```

---

## Troubleshooting

### Common Issues

| Issue | Symptoms | Resolution |
|-------|----------|------------|
| "Database connection failed" | Red banner on database page | Check postgres container, credentials, network |
| "Table not found" | Questions show "Table X not found" | Sync database, check search_path |
| Slow dashboard loads | > 10s load time | Enable caching, add indexes, reduce data |
| RLS not working | Users see all data | Verify group membership, data permissions |
| Sync stuck | "Syncing..." for hours | Increase timeout, exclude staging tables |
| OOM errors | Container restarts | Increase JVM heap: `JAVA_OPTS=-Xmx2g` |

### Debugging Steps
1. Check Metabase logs: `docker-compose logs metabase`
2. Check PostgreSQL logs: `docker-compose logs postgres`
3. Verify network: `docker-compose exec metabase ping postgres`
4. Test query manually: `docker-compose exec postgres psql -U postgres -d warehouse -c "SELECT 1"`
5. Check Metabase DB: `docker-compose exec metabase java -jar /metabase.jar migrate`

### Reset Metabase (Development Only)
```bash
# Complete reset
docker-compose down -v metabase
docker-compose up -d metabase
# Re-run initial setup at http://localhost:3000
```

---

## Security

### Data Security
- **Encryption at Rest**: PostgreSQL TLS, Metabase H2/PostgreSQL
- **Encryption in Transit**: HTTPS (configure reverse proxy)
- **Secrets**: Store in env vars, not in code
- **PII**: No PII in Metabase models (use hashed IDs)

### Access Control
- **Principle of Least Privilege**: Groups with minimal required access
- **Regular Audit**: Quarterly review of user access
- **Offboarding**: Disable user immediately on departure
- **Service Accounts**: Separate from human users, rotate keys

### Compliance
- **Audit Logs**: Admin → Audit Logs (enable in settings)
- **Data Retention**: Configure query log retention (90 days default)
- **Export Control**: Restrict CSV download for sensitive data

---

## Maintenance Windows

### Weekly (Monday 02:00-04:00)
- Database sync & scan
- Cache warmup for Monday dashboards
- Log rotation

### Monthly (First Sunday 01:00-05:00)
- Metabase version upgrade (if available)
- PostgreSQL vacuum analyze
- Backup verification
- Performance review

### Quarterly
- User access audit
- Dashboard usage analysis
- Deprecate unused content
- Security review

---

## Upgrade Procedure

### Metabase Version Upgrade
1. **Read Release Notes**: Check breaking changes
2. **Backup**: Full Metabase DB + dashboards JSON
3. **Test**: Deploy to staging, run smoke tests
4. **Schedule**: During maintenance window
5. **Execute**:
   ```bash
   docker-compose pull metabase
   docker-compose up -d metabase
   ```
6. **Verify**: Health check, dashboard loads, subscriptions work
7. **Rollback Plan**: `docker-compose down && docker-compose up -d metabase` (previous image)

---

## Version History
| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-03 | Data Team | Initial admin guide |

---
*This guide should be reviewed and updated quarterly.*