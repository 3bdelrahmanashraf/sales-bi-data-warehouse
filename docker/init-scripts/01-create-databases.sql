-- Create additional databases
CREATE DATABASE crm;
CREATE DATABASE erp;
CREATE DATABASE airflow;
CREATE DATABASE mlflow;
CREATE DATABASE metabase;

-- Create users for each database
CREATE USER crm_user WITH PASSWORD 'crm_pass';
CREATE USER erp_user WITH PASSWORD 'erp_pass';
CREATE USER airflow_user WITH PASSWORD 'airflow_pass';

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE crm TO crm_user;
GRANT ALL PRIVILEGES ON DATABASE erp TO erp_user;
GRANT ALL PRIVILEGES ON DATABASE airflow TO airflow_user;
GRANT ALL PRIVILEGES ON DATABASE warehouse TO postgres;
GRANT ALL PRIVILEGES ON DATABASE mlflow TO postgres;
GRANT ALL PRIVILEGES ON DATABASE metabase TO postgres;

-- Create schemas in warehouse
\c warehouse;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE SCHEMA IF NOT EXISTS snapshots;
CREATE SCHEMA IF NOT EXISTS seeds;

-- Grant schema permissions
GRANT USAGE ON SCHEMA staging TO postgres;
GRANT USAGE ON SCHEMA warehouse TO postgres;
GRANT USAGE ON SCHEMA marts TO postgres;
GRANT USAGE ON SCHEMA snapshots TO postgres;
GRANT USAGE ON SCHEMA seeds TO postgres;

GRANT CREATE ON SCHEMA staging TO postgres;
GRANT CREATE ON SCHEMA warehouse TO postgres;
GRANT CREATE ON SCHEMA marts TO postgres;
GRANT CREATE ON SCHEMA snapshots TO postgres;
GRANT CREATE ON SCHEMA seeds TO postgres;

-- Set search path
ALTER DATABASE warehouse SET search_path = staging, warehouse, marts, snapshots, seeds, public;