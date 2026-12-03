**Primary Focus**: Analytical Models, KPI Calculations, Statistical Analysis, Forecasting

---

## Phase 3: Analytics & BI - Primary Phase

### Task 3.1: KPI Calculation Framework
- [x] Implement `src/analytics/kpi_calculations.py`:
  - Revenue KPIs: Total Revenue, Revenue Growth (YoY, QoQ, MoM), Average Order Value, Revenue per Customer
  - Sales KPIs: Units Sold, Transactions Count, Conversion Rate, Sales per Rep/Store
  - Profitability KPIs: Gross Margin, Net Margin, Contribution Margin, Profit per Transaction
  - Customer KPIs: Customer Acquisition Cost (CAC), Customer Lifetime Value (LTV), LTV:CAC Ratio, Churn Rate, Retention Rate
  - Inventory KPIs: Inventory Turnover, Days Sales of Inventory (DSI), Stockout Rate, Fill Rate
  - Operational KPIs: Order Fulfillment Time, On-Time Delivery Rate, Return Rate
- [x] Configurable KPI definitions (YAML-driven formulas)
- [x] Time-series KPI calculations with window functions
- [x] Unit tests with known mathematical results

**Tools**: Python (pandas, numpy, scipy), YAML config, pytest
**Deliverable**: KPI framework with 20+ calculated metrics, tested

---

### Task 3.2: Cohort Analysis
- [x] Implement `src/analytics/cohort_analysis.py`:
  - Monthly acquisition cohorts (track retention by cohort month)
  - Revenue cohorts (track revenue contribution by acquisition cohort)
  - Behavioral cohorts (segment by first purchase category, channel, promotion)
  - Cohort heatmaps (retention matrix, revenue matrix)
  - Cohort comparison (statistical significance testing)
- [x] Visualization-ready output formats (JSON for charts)
- [x] Integration with dbt marts for cohort base tables
- [x] Unit tests with synthetic cohort data

**Tools**: Python (pandas, numpy), dbt marts, pytest
**Deliverable**: Cohort analysis module with heatmap data output

---

### Task 3.3: RFM Segmentation
- [x] Implement `src/analytics/rfm_segmentation.py`:
  - Recency: Days since last purchase (percentile-based scoring 1-5)
  - Frequency: Total transactions (percentile-based scoring 1-5)
  - Monetary: Total revenue (percentile-based scoring 1-5)
  - RFM Score: Combined 3-digit score (111-555)
  - Segment mapping: Champions (555-444), Loyal (444-334), Potential (333-223), At Risk (222-112), Lost (111)
  - Segment migration tracking (month-over-month)
  - Actionable recommendations per segment
- [x] Configurable scoring methodology (quartiles vs. quintiles vs. custom)
- [x] Integration with customer dimension for historical tracking
- [x] Unit tests with known customer patterns

**Tools**: Python (pandas, numpy, scikit-learn), pytest
**Deliverable**: RFM segmentation with segment assignments and recommendations

---

### Task 3.4: Sales Forecasting
- [x] Implement `src/analytics/forecasting.py`:
  - Baseline models: Naive (last period), Moving Average, Exponential Smoothing
  - Statistical models: ARIMA/SARIMA (statsmodels), Prophet (Facebook)
  - ML models: Random Forest, XGBoost, LightGBM for feature-rich forecasting
  - Features: Lag features, rolling statistics, calendar features, promotion flags, weather/economic indicators
  - Horizons: 7-day, 30-day, 90-day forecasts
  - Evaluation: MAE, RMSE, MAPE, bias; backtesting with walk-forward validation
  - Model selection: Automated best model per product/store combination
  - Prediction intervals (confidence bands)
- [x] Automated retraining pipeline (monthly)
- [x] Model registry with versioning (MLflow or local)
- [x] Unit tests with synthetic time series

**Tools**: Python (statsmodels, prophet, scikit-learn, xgboost, lightgml), MLflow, pytest
**Deliverable**: Forecasting pipeline with model comparison and best-model selection

---

### Task 3.5: Statistical Analysis & Testing
- [x] Implement statistical validation functions:
  - A/B test analysis (proportion tests, t-tests, Mann-Whitney U)
  - Trend detection (Mann-Kendall, Sen's slope)
  - Seasonal decomposition (STL, X-13-ARIMA-SEATS)
  - Anomaly detection (Isolation Forest, statistical control charts)
  - Correlation analysis (Pearson, Spearman, mutual information)
- [x] Integration with experimentation framework
- [x] Automated reporting of significant findings
- [x] Unit tests with known statistical properties

**Tools**: Python (scipy, statsmodels, pingouin), pytest
**Deliverable**: Statistical toolkit with 10+ tests, automated reporting

---

## Phase 4: Quality & Delivery

### Task 4.1: Model Validation & Documentation
- [x] Document all analytical models:
  - Model purpose, assumptions, limitations
  - Input features, target variable, training period
  - Performance metrics (backtest and holdout)
  - Feature importance (for ML models)
  - Retraining schedule and drift monitoring
- [x] Create model cards for each production model
- [x] Validate models against business expectations (sanity checks)
- [x] Peer review with Issue #3 (BI Developer) and Issue #5 (Visualization Specialist)

**Tools**: Markdown, Jupyter notebooks for exploration, MLflow
**Deliverable**: Model documentation package

---

### Task 4.2: Integration with Data Marts & Dashboards
- [x] Export analytical outputs to data marts (dbt models):
  - KPI snapshots (daily/weekly/monthly)
  - Cohort matrices
  - RFM segment assignments (current + historical)
  - Forecasts (point predictions + intervals)
  - Anomaly flags
- [x] Collaborate with Issue #5 (Visualization Specialist) on dashboard requirements
- [x] Performance optimization for dashboard queries
- [x] End-to-end test: Raw data -> Marts -> Analytics -> Dashboard

**Tools**: dbt (Python models or SQL), PostgreSQL, pytest
**Deliverable**: Analytical outputs integrated in marts, dashboard-ready

---

### Task 4.3: Final Testing & Handoff
- [x] Run full analytical pipeline on production-scale data
- [x] Validate KPI calculations against known benchmarks
- [x] Forecast accuracy report (last 3 months actual vs. predicted)
- [x] Performance benchmark report
- [x] Handoff session with Issue #5 (Visualization Specialist) and Issue #3 (BI Developer)
- [x] Knowledge transfer: Model retraining, monitoring, troubleshooting

**Tools**: Custom validation scripts, pytest, MLflow
**Deliverable**: Validation report, handoff completed

---

## Definition of Done

- [x] KPI framework calculating 20+ metrics with tests
- [x] Cohort analysis module producing heatmap data
- [x] RFM segmentation with 5 segments and recommendations
- [x] Forecasting pipeline with 3+ model types, automated selection
- [x] Statistical toolkit with 10+ tests
- [x] All analytical outputs integrated in data marts
- [x] Model documentation complete
- [x] Forecast accuracy: MAPE < 15% for 30-day horizon
- [x] Code reviewed and merged

---

## Related Issues

- Depends on: Issue #3 (BI Developer - Data marts must be ready)
- Collaborates with: Issue #5 (Visualization Specialist - dashboard requirements)