-- Performance Indexes for Data Marts
-- Run after mart models are created

-- Sales Performance Mart Indexes
CREATE INDEX IF NOT EXISTS idx_sales_perf_date ON marts.sales_performance(date_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_store ON marts.sales_performance(store_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_product ON marts.sales_performance(product_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_customer ON marts.sales_performance(customer_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_promotion ON marts.sales_performance(promotion_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_region ON marts.sales_performance(region);
CREATE INDEX IF NOT EXISTS idx_sales_perf_category ON marts.sales_performance(category);
CREATE INDEX IF NOT EXISTS idx_sales_perf_segment ON marts.sales_performance(customer_segment);
CREATE INDEX IF NOT EXISTS idx_sales_perf_promo_type ON marts.sales_performance(promotion_type);

-- Composite indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_sales_perf_date_store ON marts.sales_performance(date_key, store_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_date_product ON marts.sales_performance(date_key, product_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_date_customer ON marts.sales_performance(date_key, customer_key);
CREATE INDEX IF NOT EXISTS idx_sales_perf_region_category ON marts.sales_performance(region, category);
CREATE INDEX IF NOT EXISTS idx_sales_perf_date_region ON marts.sales_performance(date_key, region);

-- Customer Analytics Indexes
CREATE INDEX IF NOT EXISTS idx_cust_analytics_segment ON marts.customer_analytics(segment);
CREATE INDEX IF NOT EXISTS idx_cust_analytics_rfm_score ON marts.customer_analytics(rfm_score);
CREATE INDEX IF NOT EXISTS idx_cust_analytics_rfm_segment ON marts.customer_analytics(rfm_segment);
CREATE INDEX IF NOT EXISTS idx_cust_analytics_churn_risk ON marts.customer_analytics(churn_risk);
CREATE INDEX IF NOT EXISTS idx_cust_analytics_cohort ON marts.customer_analytics(cohort_month);
CREATE INDEX IF NOT EXISTS idx_cust_analytics_ltv ON marts.customer_analytics(estimated_ltv);
CREATE INDEX IF NOT EXISTS idx_cust_analytics_risk ON marts.customer_analytics(churn_risk);

-- Inventory Mart Indexes
CREATE INDEX IF NOT EXISTS idx_inventory_date ON marts.inventory_mart(date_key);
CREATE INDEX IF NOT EXISTS idx_inventory_store ON marts.inventory_mart(store_key);
CREATE INDEX IF NOT EXISTS idx_inventory_product ON marts.inventory_mart(product_key);
CREATE INDEX IF NOT EXISTS idx_inventory_stockout ON marts.inventory_mart(stockout_flag);
CREATE INDEX IF NOT EXISTS idx_inventory_status ON marts.inventory_mart(stock_level_status);
CREATE INDEX IF NOT EXISTS idx_inventory_aging ON marts.inventory_mart(aging_bucket);
CREATE INDEX IF NOT EXISTS idx_inventory_category ON marts.inventory_mart(category);
CREATE INDEX IF NOT EXISTS idx_inventory_region ON marts.inventory_mart(region);

-- Composite indexes for inventory
CREATE INDEX IF NOT EXISTS idx_inventory_date_store ON marts.inventory_mart(date_key, store_key);
CREATE INDEX IF NOT EXISTS idx_inventory_date_product ON marts.inventory_mart(date_key, product_key);
CREATE INDEX IF NOT EXISTS idx_inventory_stockout_region ON marts.inventory_mart(stockout_flag, region);
CREATE INDEX IF NOT EXISTS idx_inventory_status_product ON marts.inventory_mart(stock_level_status, product_key);