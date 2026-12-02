---
name: Visualization Specialist
about: Tasks for Visualization Specialist
title: '[Visualization Specialist] Dashboards, Reports, User Experience'
labels: 'visualization, phase-3, phase-4, dashboard, tableau, powerbi, metabase'
assignees: ''
---

# Visualization Specialist

**Role**: Visualization Specialist  
**Primary Focus**: Dashboards, Reports, User Experience, BI Tool Implementation  

---

## Phase 3: Analytics & BI - Primary Phase

### Task 3.1: BI Tool Setup & Configuration
- [ ] Evaluate and select primary BI tool (Tableau, Power BI, or Metabase)
- [ ] Set up BI tool environment:
  - Tableau: Server/Online connection, project structure, permissions
  - Power BI: Workspace, dataset, gateway configuration
  - Metabase: Docker deployment, database connections, collections
- [ ] Configure data source connections to data warehouse (PostgreSQL/Snowflake)
- [ ] Set up row-level security (RLS) for multi-tenant access
- [ ] Configure scheduled refreshes (daily for operational, hourly for real-time)
- [ ] Document setup in `docs/runbooks/bi_setup.md`

**Tools**: Tableau / Power BI / Metabase, PostgreSQL/Snowflake, Docker  
**Deliverable**: BI tool connected to warehouse with scheduled refreshes

---

### Task 3.2: Executive Dashboard (C-Level)
- [ ] Design and build Executive Dashboard with:
  - Top-level KPIs: Revenue, Profit, Margin, Customers, Orders (current period vs. prior)
  - Trend sparklines (12-month rolling)
  - Geographic heatmap (revenue by region/country)
  - Top/Bottom performers (products, stores, sales reps)
  - Alert indicators (threshold breaches, anomalies from analytics)
  - Drill-through to department dashboards
- [ ] Responsive design (desktop, tablet, mobile)
- [ ] Performance: Initial load < 3 seconds
- [ ] Accessibility: WCAG 2.1 AA compliance
- [ ] User testing with stakeholders

**Tools**: Tableau / Power BI / Metabase, CSS/JavaScript (for custom viz)  
**Deliverable**: Published executive dashboard with drill-through

---

### Task 3.3: Sales Performance Dashboard
- [ ] Design and build Sales Dashboard with:
  - Revenue decomposition (by product, channel, region, customer segment)
  - Time-series analysis (daily, weekly, monthly, quarterly) with YoY comparison
  - Sales funnel (leads -> opportunities -> quotes -> closed won)
  - Sales rep leaderboard (quota attainment, pipeline, activity metrics)
  - Product performance (top sellers, declining, new product adoption)
  - Promotion effectiveness (ROI, lift, cannibalization)
  - Filters: Date range, Region, Product Category, Sales Rep, Channel
- [ ] Parameter-driven dynamic titles and annotations
- [ ] Export to PDF/PowerPoint for presentations
- [ ] Subscription/email delivery (daily morning snapshot)

**Tools**: Tableau / Power BI / Metabase, SQL (custom queries)  
**Deliverable**: Sales dashboard with 10+ visualizations, email subscriptions

---

### Task 3.4: Customer Intelligence Dashboard
- [ ] Design and build Customer Dashboard with:
  - Customer 360 view (profile, RFM segment, LTV, purchase history)
  - Cohort retention heatmap (from Issue #4 output)
  - Acquisition channels (cost, volume, quality by channel)
  - Churn risk scoring (from analytics models) with intervention triggers
  - Customer segmentation explorer (filter by segment, compare metrics)
  - Market basket analysis (cross-sell/up-sell opportunities)
- [ ] Integration with CRM for action buttons (create task, send email)
- [ ] Drill-through from executive dashboard

**Tools**: Tableau / Power BI / Metabase, CRM API integration  
**Deliverable**: Customer dashboard with actionable insights

---

### Task 3.5: Inventory & Operations Dashboard
- [ ] Design and build Inventory Dashboard with:
  - Stock levels by product/store (real-time or near-real-time)
  - Inventory turnover trends (by category, store, region)
  - Stockout alerts (current + predicted from forecasting)
  - Aging inventory (buckets: 0-30, 31-90, 91-180, 180+ days)
  - Reorder recommendations (from analytics)
  - Supplier performance (lead time, fill rate, quality)
  - Warehouse utilization (capacity, throughput)
- [ ] Threshold-based alerting (email/Slack)
- [ ] Mobile-friendly for warehouse staff

**Tools**: Tableau / Power BI / Metabase, Alerting (Slack/Email webhooks)  
**Deliverable**: Inventory dashboard with automated alerts

---

### Task 3.6: Self-Service Analytics Layer
- [ ] Create governed self-service semantic layer:
  - Business-friendly field names and descriptions
  - Pre-defined measures and dimensions
  - Calculated fields for common analyses
  - Row-level security by role
- [ ] Documentation for business users (data dictionary, how-to guides)
- [ ] Training session for key business users
- [ ] Feedback mechanism for continuous improvement

**Tools**: Tableau Semantic Layer / Power BI Dataset / Metabase Models  
**Deliverable**: Self-service environment with documentation

---

## Phase 4: Quality & Delivery

### Task 4.1: Dashboard Performance Optimization
- [ ] Profile dashboard load times (all dashboards)
- [ ] Optimize queries:
  - Aggregate tables in data warehouse (collaborate with Issue #3)
  - Extract caching strategy (Tableau Hyper / Power BI Import / Metabase Cache)
  - Filter optimization (context filters, parameter usage)
  - Reduce data volume (incremental refresh, partitioning)
- [ ] Target: All dashboards load < 5 seconds, executive < 3 seconds
- [ ] Load testing with concurrent users (10+ simultaneous)

**Tools**: Tableau Performance Recorder / Power BI Performance Analyzer, SQL profiling  
**Deliverable**: Performance report with before/after metrics

---

### Task 4.2: User Acceptance Testing (UAT)
- [ ] Conduct UAT sessions with:
  - Executives (Executive Dashboard)
  - Sales Managers (Sales Dashboard)
  - Marketing/Customer Success (Customer Dashboard)
  - Operations/Warehouse (Inventory Dashboard)
- [ ] Collect feedback: Usability, accuracy, performance, missing features
- [ ] Prioritize and implement critical fixes
- [ ] Sign-off from each stakeholder group

**Tools**: Feedback forms, screen recording, issue tracker  
**Deliverable**: UAT report with sign-offs

---

### Task 4.3: Documentation & Training
- [ ] Create comprehensive documentation:
  - Dashboard user guides (per dashboard)
  - Data refresh schedules and SLAs
  - Troubleshooting guide (common issues, error messages)
  - Admin guide (permissions, subscriptions, monitoring)
  - Best practices for creating ad-hoc analyses
- [ ] Record training videos (5-10 min each dashboard)
- [ ] Conduct live training sessions (2 sessions per user group)
- [ ] Knowledge transfer to support team

**Tools**: Markdown, Screen recording (Loom/OBS), Confluence/Notion  
**Deliverable**: Complete documentation package and training materials

---

### Task 4.4: Final Delivery & Handoff
- [ ] Package all dashboards for deployment:
  - Tableau: .twbx files, published workbooks
  - Power BI: .pbix files, deployment pipeline
  - Metabase: JSON serialization, collection export
- [ ] Production deployment checklist
- [ ] Monitoring setup (dashboard usage, error rates, performance)
- [ ] Final stakeholder demo
- [ ] Handoff to operations/support team

**Tools**: BI tool deployment features, monitoring (Grafana/Datadog)  
**Deliverable**: Production-ready dashboards with monitoring

---

## Definition of Done

- [ ] BI tool configured and connected to warehouse
- [ ] 4 core dashboards built, tested, documented (Executive, Sales, Customer, Inventory)
- [ ] Self-service semantic layer available
- [ ] All dashboards load < 5 seconds (Executive < 3 seconds)
- [ ] UAT completed with stakeholder sign-off
- [ ] Documentation and training materials complete
- [ ] Production deployment successful with monitoring
- [ ] Code reviewed and merged

---

## Related Issues

- Depends on: Issue #3 (BI Developer - data marts must be ready)
- Collaborates with: Issue #4 (Analytics Engineer - KPI definitions, forecast outputs)