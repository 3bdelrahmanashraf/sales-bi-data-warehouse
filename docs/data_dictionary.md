# Data Dictionary

## Overview
This document describes all tables, columns, data types, and business definitions in the Sales BI Data Warehouse.

---

## Staging Schema

### stg_crm_customers
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| customer_id | VARCHAR(50) | Natural key from CRM | PK, NOT NULL, UNIQUE | Not null, unique, format: CUST-###### |
| first_name | VARCHAR(100) | Customer first name | NOT NULL | Not null, trimmed |
| last_name | VARCHAR(100) | Customer last name | NOT NULL | Not null, trimmed |
| email | VARCHAR(255) | Customer email | NOT NULL | Not null, valid email format, lowercase |
| phone | VARCHAR(50) | Customer phone | | Standardized format: +1-XXX-XXX-XXXX |
| address | VARCHAR(500) | Street address | | Trimmed |
| city | VARCHAR(100) | City | | Trimmed |
| state | VARCHAR(100) | State/Province | | Trimmed |
| country | VARCHAR(100) | Country code | | ISO 3166-1 alpha-2, uppercase |
| postal_code | VARCHAR(20) | Postal/ZIP code | | Trimmed |
| segment | VARCHAR(50) | Customer segment | | In: Premium, Standard, Basic, Enterprise |
| tier | VARCHAR(20) | Customer tier | | In: Gold, Silver, Bronze, Platinum |
| acquisition_channel | VARCHAR(50) | How customer was acquired | | In: Website, Referral, Social Media, Email Campaign, Direct Sales, Partner |
| acquisition_date | DATE | First purchase date | NOT NULL | Not null |
| created_at | TIMESTAMP | Record creation timestamp | | |
| updated_at | TIMESTAMP | Last update timestamp | | |
| _loaded_at | TIMESTAMP | ETL load timestamp | NOT NULL, DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system identifier | NOT NULL | In: crm |
| _batch_id | UUID | ETL batch identifier | NOT NULL | |

### stg_erp_products
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| product_id | VARCHAR(50) | Natural key from ERP | PK, NOT NULL, UNIQUE | Not null, unique, format: PROD-###### |
| product_name | VARCHAR(255) | Product name | NOT NULL | Not null, trimmed |
| category | VARCHAR(100) | High-level category | NOT NULL | In: Electronics, Clothing, Home & Garden, Sports, Books, Toys, Beauty, Automotive |
| subcategory | VARCHAR(100) | Sub-category | NOT NULL | Trimmed |
| brand | VARCHAR(100) | Brand name | | Trimmed |
| sku | VARCHAR(50) | Stock keeping unit | | Trimmed |
| unit_cost | NUMERIC(12,4) | Standard cost | | >= 0 |
| unit_price | NUMERIC(12,2) | List price | | >= 0 |
| weight_kg | NUMERIC(8,3) | Weight in kg | | >= 0 |
| is_active | BOOLEAN | Active flag | DEFAULT TRUE | |
| is_discountable | BOOLEAN | Discount eligible | DEFAULT TRUE | |
| tax_class | VARCHAR(20) | Tax classification | | In: STANDARD, REDUCED, ZERO, EXEMPT |
| created_at | TIMESTAMP | Record creation | | |
| updated_at | TIMESTAMP | Last update | | |
| _loaded_at | TIMESTAMP | ETL load timestamp | DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system | | In: erp |
| _batch_id | UUID | ETL batch ID | | |

### stg_erp_stores
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| store_id | VARCHAR(50) | Natural key from ERP | PK, NOT NULL, UNIQUE | Not null, unique, format: STORE-#### |
| store_name | VARCHAR(255) | Store name | NOT NULL | Not null, trimmed |
| region | VARCHAR(100) | Sales region | | Trimmed |
| country | VARCHAR(100) | Country code | | ISO 3166-1 alpha-2, uppercase |
| state | VARCHAR(100) | State/Province | | Trimmed |
| city | VARCHAR(100) | City | | Trimmed |
| manager | VARCHAR(200) | Store manager | | Trimmed |
| address | VARCHAR(500) | Street address | | Trimmed |
| phone | VARCHAR(50) | Store phone | | Standardized format |
| open_date | DATE | Opening date | | Not null |
| size_sqft | INTEGER | Size in sq ft | | >= 0 |
| store_type | VARCHAR(50) | Store type | | In: Flagship, Standard, Outlet, Pop-up, Warehouse |
| created_at | TIMESTAMP | Record creation | | |
| updated_at | TIMESTAMP | Last update | | |
| _loaded_at | TIMESTAMP | ETL load timestamp | DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system | | In: erp |
| _batch_id | UUID | ETL batch ID | | |

### stg_erp_promotions
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| promotion_id | VARCHAR(50) | Natural key | PK, NOT NULL, UNIQUE | Not null, unique |
| promotion_name | VARCHAR(255) | Promotion name | NOT NULL | Not null, trimmed |
| promotion_type | VARCHAR(50) | Promotion type | | In: Percentage Discount, Fixed Amount, BOGO, Bundle, Free Shipping, Loyalty Points |
| discount_percent | NUMERIC(5,2) | % discount | | >= 0, <= 100 |
| discount_amount | NUMERIC(12,2) | Fixed discount | | >= 0 |
| start_date | DATE | Promotion start | NOT NULL | Not null |
| end_date | DATE | Promotion end | NOT NULL | Not null, >= start_date |
| is_active | BOOLEAN | Active flag | DEFAULT TRUE | |
| applies_to_all_products | BOOLEAN | Applies to all | DEFAULT FALSE | |
| created_at | TIMESTAMP | Record creation | | |
| updated_at | TIMESTAMP | Last update | | |
| _loaded_at | TIMESTAMP | ETL load timestamp | DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system | | In: erp, flat_files |
| _batch_id | UUID | ETL batch ID | | |

### stg_sales_exports
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| transaction_id | VARCHAR(50) | Transaction number | PK (with line_number) | Not null |
| line_number | INTEGER | Line number | PK (with transaction_id) | >= 1 |
| order_date | DATE | Order date | NOT NULL | Not null |
| customer_id | VARCHAR(50) | Customer reference | FK to dim_customer | Not null |
| product_id | VARCHAR(50) | Product reference | FK to dim_product | Not null |
| store_id | VARCHAR(50) | Store reference | FK to dim_store | Not null |
| promotion_id | VARCHAR(50) | Promotion reference | FK to dim_promotion | Nullable |
| quantity | INTEGER | Units sold | NOT NULL | >= 1 |
| unit_price | NUMERIC(12,2) | Price per unit | NOT NULL | >= 0 |
| discount_amount | NUMERIC(12,2) | Line discount | DEFAULT 0 | >= 0 |
| sales_amount | NUMERIC(14,2) | Line total | NOT NULL | >= 0 |
| cost_amount | NUMERIC(14,2) | Line cost | NOT NULL | >= 0 |
| _loaded_at | TIMESTAMP | ETL load timestamp | DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system | | In: flat_files |
| _batch_id | UUID | ETL batch ID | | |
| _source_file | VARCHAR(255) | Source filename | | |
| _file_hash | VARCHAR(32) | MD5 hash of source file | | |

### stg_inventory_snapshots
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| snapshot_id | SERIAL | Surrogate key | PK | |
| product_id | VARCHAR(50) | Product reference | FK to dim_product | Not null |
| store_id | VARCHAR(50) | Store reference | FK to dim_store | Not null |
| snapshot_date | DATE | Snapshot date | NOT NULL | Not null |
| quantity_on_hand | INTEGER | Total inventory | | >= 0 |
| quantity_reserved | INTEGER | Reserved qty | | >= 0 |
| quantity_available | INTEGER | Available qty | | >= 0 |
| _loaded_at | TIMESTAMP | ETL load timestamp | DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system | | In: flat_files |
| _batch_id | UUID | ETL batch ID | | |
| _source_file | VARCHAR(255) | Source filename | | |
| _file_hash | VARCHAR(32) | MD5 hash | | |

### stg_promotion_calendars
| Column | Type | Description | Constraints | Quality Rules |
|--------|------|-------------|-------------|---------------|
| calendar_id | SERIAL | Surrogate key | PK | |
| promotion_id | VARCHAR(50) | Promotion reference | FK to dim_promotion | Not null |
| promotion_name | VARCHAR(255) | Promotion name | | |
| promotion_type | VARCHAR(50) | Promotion type | | |
| discount_percent | NUMERIC(5,2) | % discount | | >= 0, <= 100 |
| discount_amount | NUMERIC(12,2) | Fixed discount | | >= 0 |
| start_date | DATE | Promotion start | NOT NULL | Not null |
| end_date | DATE | Promotion end | NOT NULL | Not null |
| is_active | BOOLEAN | Active flag | | |
| applies_to_all_products | BOOLEAN | Applies to all | | |
| _loaded_at | TIMESTAMP | ETL load timestamp | DEFAULT NOW() | |
| _source_system | VARCHAR(50) | Source system | | In: flat_files |
| _batch_id | UUID | ETL batch ID | | |
| _source_file | VARCHAR(255) | Source filename | | |
| _file_hash | VARCHAR(32) | MD5 hash | | |

---

## Warehouse Schema (Star Schema)

### dim_date
| Column | Type | Description | Constraints |
|--------|------|-------------|-------------|
| date_key | INTEGER | Surrogate key (YYYYMMDD) | PK, NOT NULL |
| full_date | DATE | Actual date | NOT NULL, UNIQUE |
| day_name | VARCHAR(10) | Monday, Tuesday, etc. | |
| day_of_week | SMALLINT | 1=Monday, 7=Sunday | |
| day_of_month | SMALLINT | 1-31 | |
| day_of_year | SMALLINT | 1-366 | |
| week_of_year | SMALLINT | 1-53 | |
| month | SMALLINT | 1-12 | |
| month_name | VARCHAR(10) | January, February, etc. | |
| quarter | SMALLINT | 1-4 | |
| year | SMALLINT | e.g., 2024 | |
| is_weekend | BOOLEAN | True for Sat/Sun | |
| is_holiday | BOOLEAN | Holiday flag | DEFAULT FALSE |
| fiscal_year | SMALLINT | Fiscal year (Oct-Sep) | |
| fiscal_quarter | SMALLINT | 1-4 fiscal | |
| fiscal_month | SMALLINT | 1-12 fiscal | |
| day_of_fiscal_year | SMALLINT | 1-366 fiscal | |

### dim_customer (SCD Type 2)
| Column | Type | Description | Constraints |
|--------|------|-------------|-------------|
| customer_key | INTEGER | Surrogate key | PK |
| customer_id | VARCHAR(50) | Natural key | NOT NULL, UNIQUE |
| first_name | VARCHAR(100) | First name | |
| last_name | VARCHAR(100) | Last name | |
| email | VARCHAR(255) | Email | |
| phone | VARCHAR(50) | Phone | |
| address | VARCHAR(500) | Address | |
| city | VARCHAR(100) | City | |
| state | VARCHAR(100) | State | |
| country | VARCHAR(100) | Country | |
| postal_code | VARCHAR(20) | Postal code | |
| segment | VARCHAR(50) | Customer segment | |
| tier | VARCHAR(20) | Customer tier | |
| acquisition_channel | VARCHAR(50) | Acquisition channel | |
| acquisition_date | DATE | First purchase date | |
| valid_from | DATE | SCD2 start date | NOT NULL |
| valid_to | DATE | SCD2 end date (NULL = current) | |
| is_current | BOOLEAN | Current version flag | NOT NULL |
| dbt_updated_at | TIMESTAMP | Last update | |

### dim_product
| Column | Type | Description | Constraints |
|--------|------|-------------|-------------|
| product_key | INTEGER | Surrogate key | PK |
| product_id | VARCHAR(50) | Natural key | NOT NULL, UNIQUE |
| product_name | VARCHAR(255) | Product name | NOT NULL |
| category | VARCHAR(100) | Category | |
| subcategory | VARCHAR(100) | Subcategory | |
| brand | VARCHAR(100) | Brand | |
| sku | VARCHAR(50) | SKU | |
| unit_cost | NUMERIC(12,4) | Standard cost | |
| unit_price | NUMERIC(12,2) | List price | |
| weight_kg | NUMERIC(8,3) | Weight | |
| is_active | BOOLEAN | Active flag | DEFAULT TRUE |
| is_discountable | BOOLEAN | Discount eligible | DEFAULT TRUE |
| tax_class | VARCHAR(20) | Tax class | |

### dim_store
| Column | Type | Description | Constraints |
|--------|------|-------------|-------------|
| store_key | INTEGER | Surrogate key | PK |
| store_id | VARCHAR(50) | Natural key | NOT NULL, UNIQUE |
| store_name | VARCHAR(255) | Store name | NOT NULL |
| region | VARCHAR(100) | Region | |
| country | VARCHAR(100) | Country | |
| state | VARCHAR(100) | State | |
| city | VARCHAR(100) | City | |
| manager | VARCHAR(200) | Manager | |
| address | VARCHAR(500) | Address | |
| phone | VARCHAR(50) | Phone | |
| open_date | DATE | Opening date | |
| size_sqft | INTEGER | Size in sq ft | |
| store_type | VARCHAR(50) | Store type | |

### dim_promotion
| Column | Type | Description | Constraints |
|--------|------|-------------|-------------|
| promotion_key | INTEGER | Surrogate key | PK |
| promotion_id | VARCHAR(50) | Natural key | NOT NULL, UNIQUE |
| promotion_name | VARCHAR(255) | Promotion name | NOT NULL |
| promotion_type | VARCHAR(50) | Type | |
| discount_percent | NUMERIC(5,2) | % discount | |
| discount_amount | NUMERIC(12,2) | Fixed discount | |
| start_date | DATE | Start date | NOT NULL |
| end_date | DATE | End date | NOT NULL |
| is_active | BOOLEAN | Active flag | DEFAULT TRUE |
| applies_to_all_products | BOOLEAN | Applies to all | DEFAULT FALSE |

### fact_sales
| Column | Type | Description | Constraints |
|--------|------|-------------|-------------|
| sales_key | BIGSERIAL | Surrogate key | PK |
| date_key | INTEGER | FK to dim_date | FK, NOT NULL |
| customer_key | INTEGER | FK to dim_customer | FK, NOT NULL |
| product_key | INTEGER | FK to dim_product | FK, NOT NULL |
| store_key | INTEGER | FK to dim_store | FK, NOT NULL |
| promotion_key | INTEGER | FK to dim_promotion | FK |
| transaction_number | VARCHAR(50) | Degenerate dim | NOT NULL |
| line_number | INTEGER | Degenerate dim | NOT NULL |
| quantity | INTEGER | Units sold | NOT NULL, >= 1 |
| unit_price | NUMERIC(12,2) | Price per unit | NOT NULL, >= 0 |
| discount_amount | NUMERIC(12,2) | Line discount | DEFAULT 0, >= 0 |
| sales_amount | NUMERIC(14,2) | Line total | NOT NULL, >= 0 |
| cost_amount | NUMERIC(14,2) | Line cost | NOT NULL, >= 0 |
| profit_amount | NUMERIC(14,2) | Gross profit | GENERATED ALWAYS AS (sales_amount - cost_amount) STORED |
| profit_margin_pct | NUMERIC(5,2) | Margin % | GENERATED ALWAYS AS (profit/sales*100) STORED |
| created_at | TIMESTAMP | Audit timestamp | DEFAULT NOW() |
| dbt_updated_at | TIMESTAMP | Last dbt update | |

**Partitioning**: By date_key (monthly)
**Clustering**: customer_key, product_key, store_key

---

## Marts Schema

### mart_sales_daily
| Column | Type | Description |
|--------|------|-------------|
| date_key | INTEGER | Date |
| store_key | INTEGER | Store |
| product_key | INTEGER | Product |
| customer_key | INTEGER | Customer |
| total_sales | NUMERIC(14,2) | Sum of sales_amount |
| total_quantity | INTEGER | Sum of quantity |
| total_transactions | BIGINT | Count of transactions |
| avg_order_value | NUMERIC(12,2) | Average sales_amount |
| total_profit | NUMERIC(14,2) | Sum of profit_amount |

### mart_customer_rfm
| Column | Type | Description |
|--------|------|-------------|
| customer_key | INTEGER | PK, FK to dim_customer |
| customer_id | VARCHAR(50) | Natural key |
| recency_days | INTEGER | Days since last purchase |
| frequency | INTEGER | Total transactions |
| monetary | NUMERIC(14,2) | Total revenue |
| r_score | SMALLINT | Recency score (1-5) |
| f_score | SMALLINT | Frequency score (1-5) |
| m_score | SMALLINT | Monetary score (1-5) |
| rfm_score | VARCHAR(3) | Combined score (111-555) |
| segment | VARCHAR(20) | Champion, Loyal, Potential, At Risk, Lost |
| last_purchase_date | DATE | Most recent purchase |
| first_purchase_date | DATE | First purchase |
| updated_at | TIMESTAMP | Last update |

### mart_customer_cohort
| Column | Type | Description |
|--------|------|-------------|
| cohort_month | DATE | Acquisition month (PK part 1) |
| period_number | INTEGER | Periods since acquisition (PK part 2) |
| customers_count | BIGINT | Customers in cohort |
| revenue | NUMERIC(14,2) | Cohort revenue |
| avg_revenue_per_customer | NUMERIC(12,2) | Average revenue |
| retention_rate | NUMERIC(5,2) | % retained |

### mart_inventory_daily
| Column | Type | Description |
|--------|------|-------------|
| date_key | INTEGER | Date |
| store_key | INTEGER | Store |
| product_key | INTEGER | Product |
| quantity_on_hand | INTEGER | Total inventory |
| quantity_available | INTEGER | Available inventory |
| days_of_supply | NUMERIC(6,2) | Days of supply |
| stockout_flag | BOOLEAN | Stockout indicator |

---

## Analytics Schema

### analytics_kpi_daily
| Column | Type | Description |
|--------|------|-------------|
| date_key | INTEGER | PK, Date |
| total_revenue | NUMERIC(14,2) | Total revenue |
| total_orders | BIGINT | Total transactions |
| total_customers | BIGINT | Unique customers |
| avg_order_value | NUMERIC(12,2) | AOV |
| gross_margin_pct | NUMERIC(5,2) | Gross margin % |
| new_customers | BIGINT | New customers |
| returning_customers | BIGINT | Returning customers |
| churn_rate | NUMERIC(5,2) | Churn % |

### analytics_forecast_sales
| Column | Type | Description |
|--------|------|-------------|
| forecast_id | SERIAL | PK |
| product_key | INTEGER | FK to dim_product |
| store_key | INTEGER | FK to dim_store |
| forecast_date | DATE | Forecast date |
| predicted_quantity | NUMERIC(12,2) | Predicted units |
| predicted_revenue | NUMERIC(14,2) | Predicted revenue |
| lower_bound | NUMERIC(12,2) | Lower confidence |
| upper_bound | NUMERIC(12,2) | Upper confidence |
| model_name | VARCHAR(50) | Model used |
| model_version | VARCHAR(20) | Model version |

### analytics_customer_ltv
| Column | Type | Description |
|--------|------|-------------|
| customer_key | INTEGER | PK, FK to dim_customer |
| customer_id | VARCHAR(50) | Natural key |
| predicted_ltv | NUMERIC(14,2) | Predicted LTV |
| historical_ltv | NUMERIC(14,2) | Historical LTV |
| probability_alive | NUMERIC(5,4) | P(alive) |
| expected_transactions | NUMERIC(8,2) | Expected future transactions |
| model_name | VARCHAR(50) | Model name |
| model_version | VARCHAR(20) | Model version |

### analytics_anomalies
| Column | Type | Description |
|--------|------|-------------|
| anomaly_id | SERIAL | PK |
| detected_at | TIMESTAMP | Detection time |
| metric_name | VARCHAR(100) | Metric |
| entity_type | VARCHAR(50) | Entity type |
| entity_key | VARCHAR(100) | Entity key |
| expected_value | NUMERIC(14,4) | Expected |
| actual_value | NUMERIC(14,4) | Actual |
| deviation_pct | NUMERIC(8,2) | Deviation % |
| severity | VARCHAR(20) | Low, Medium, High, Critical |
| details | JSONB | Additional info |
| acknowledged | BOOLEAN | Acknowledged flag | DEFAULT FALSE |

---

## Data Quality Rules Summary

### Staging Layer
- Row count > 0 for all tables
- Primary keys not null and unique
- Email format validation (95%+ valid)
- Segment/tier values in allowed sets
- Country codes ISO 3166-1 alpha-2

### Warehouse Layer
- All foreign keys not null
- Primary keys unique and not null
- Measures >= 0
- Profit margin between -100% and 100%
- Referential integrity (no orphaned facts)

### Dimensions
- Surrogate keys unique and not null
- Natural keys unique
- SCD2: is_current boolean, valid_from <= valid_to
- Unknown members exist with key = -1

---

## SLA Requirements

| Layer | Refresh Frequency | Max Latency | Data Retention |
|-------|-------------------|-------------|----------------|
| Staging | Daily | 2 hours | 30 days |
| Warehouse | Daily | 4 hours | 7 years |
| Marts | Daily | 1 hour | 7 years |
| Analytics | Hourly | 30 min | 3 years |

---

## Version History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-12-02 | Data Engineer Lead | Initial version |