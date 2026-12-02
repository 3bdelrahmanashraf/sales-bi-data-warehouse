-- Data Warehouse Project - Database Initialization Script
-- This script runs automatically when PostgreSQL container starts

-- Create additional databases
CREATE DATABASE airflow;
CREATE DATABASE metabase;
CREATE DATABASE mlflow;

-- Create users for each service
CREATE USER airflow WITH PASSWORD 'airflow';
CREATE USER metabase WITH PASSWORD 'metabase';
CREATE USER mlflow WITH PASSWORD 'mlflow';

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE airflow TO airflow;
GRANT ALL PRIVILEGES ON DATABASE metabase TO metabase;
GRANT ALL PRIVILEGES ON DATABASE mlflow TO mlflow;

-- Connect to warehouse database and create schemas
\c warehouse;

-- Create schemas for different layers
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE SCHEMA IF NOT EXISTS analytics;

-- Grant usage on schemas
GRANT USAGE ON SCHEMA staging TO postgres;
GRANT USAGE ON SCHEMA warehouse TO postgres;
GRANT USAGE ON SCHEMA marts TO postgres;
GRANT USAGE ON SCHEMA analytics TO postgres;

-- Set search path
ALTER DATABASE warehouse SET search_path = staging, warehouse, marts, analytics, public;

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- Create tablespace for data warehouse (optional)
-- CREATE TABLESPACE dw_space LOCATION '/var/lib/postgresql/tablespaces/dw_space';
-- GRANT CREATE ON TABLESPACE dw_space TO postgres;

-- Performance settings (these are session-level, for reference)
-- ALTER SYSTEM SET shared_buffers = '256MB';
-- ALTER SYSTEM SET effective_cache_size = '1GB';
-- ALTER SYSTEM SET maintenance_work_mem = '64MB';
-- ALTER SYSTEM SET checkpoint_completion_target = 0.9;
-- ALTER SYSTEM SET wal_buffers = '16MB';
-- ALTER SYSTEM SET default_statistics_target = 100;
-- ALTER SYSTEM SET random_page_cost = 1.1;
-- ALTER SYSTEM SET effective_io_concurrency = 200;
-- ALTER SYSTEM SET work_mem = '4MB';
-- ALTER SYSTEM SET min_wal_size = '1GB';
-- ALTER SYSTEM SET max_wal_size = '4GB';