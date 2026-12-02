.PHONY: help install test lint format clean run-etl run-dbt run-airflow docker-up docker-down docs

# Default target
help:
	@echo "Data Warehouse Project - Available Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install          Install Python dependencies"
	@echo "  make docker-up        Start Docker services (PostgreSQL, Airflow, Metabase)"
	@echo "  make docker-down      Stop Docker services"
	@echo ""
	@echo "Development:"
	@echo "  make format           Format code with black and isort"
	@echo "  make lint             Run linters (flake8, black check, isort check)"
	@echo "  make test             Run all tests (unit + integration)"
	@echo "  make test-unit        Run unit tests only"
	@echo "  make test-integration Run integration tests only"
	@echo ""
	@echo "ETL Pipeline:"
	@echo "  make run-etl          Run ETL pipeline"
	@echo "  make run-etl-incremental  Run incremental ETL"
	@echo ""
	@echo "dbt:"
	@echo "  make run-dbt          Run dbt models (compile + test)"
	@echo "  make run-dbt-docs     Generate and serve dbt docs"
	@echo "  make dbt-deps         Install dbt packages"
	@echo ""
	@echo "Airflow:"
	@echo "  make run-airflow      Start Airflow (requires docker-up)"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean            Clean build artifacts and caches"
	@echo "  make docs             Generate documentation"

# Python and tool paths
PYTHON := python
PIP := pip
DBT := dbt

# Directories
SRC_DIR := src
TEST_DIR := tests
CONFIG_DIR := config
DOCKER_DIR := docker

# Install dependencies
install:
	$(PIP) install --upgrade pip
	$(PIP) install -r $(DOCKER_DIR)/requirements.txt
	$(PIP) install -e .[dev,dbt,airflow,viz]

# Docker services
docker-up:
	docker-compose -f $(DOCKER_DIR)/docker-compose.yml up -d

docker-down:
	docker-compose -f $(DOCKER_DIR)/docker-compose.yml down

docker-logs:
	docker-compose -f $(DOCKER_DIR)/docker-compose.yml logs -f

# Code formatting
format:
	black $(SRC_DIR) $(TEST_DIR) scripts/
	isort $(SRC_DIR) $(TEST_DIR) scripts/

# Linting
lint:
	black --check $(SRC_DIR) $(TEST_DIR) scripts/
	isort --check-only $(SRC_DIR) $(TEST_DIR) scripts/
	flake8 $(SRC_DIR) $(TEST_DIR) scripts/

# Testing
test: test-unit test-integration

test-unit:
	$(PYTHON) -m pytest $(TEST_DIR)/unit/ -v --cov=$(SRC_DIR) --cov-report=term-missing

test-integration:
	$(PYTHON) -m pytest $(TEST_DIR)/integration/ -v

test-all:
	$(PYTHON) -m pytest $(TEST_DIR)/ -v --cov=$(SRC_DIR) --cov-report=html

# ETL Pipeline
run-etl:
	$(PYTHON) -m $(SRC_DIR).etl.pipeline --full-refresh

run-etl-incremental:
	$(PYTHON) -m $(SRC_DIR).etl.pipeline --incremental

# dbt commands
run-dbt:
	$(DBT) deps --project-dir $(CONFIG_DIR)
	$(DBT) run --project-dir $(CONFIG_DIR)
	$(DBT) test --project-dir $(CONFIG_DIR)

run-dbt-docs:
	$(DBT) docs generate --project-dir $(CONFIG_DIR)
	$(DBT) docs serve --project-dir $(CONFIG_DIR) --port 8081

dbt-deps:
	$(DBT) deps --project-dir $(CONFIG_DIR)

dbt-compile:
	$(DBT) compile --project-dir $(CONFIG_DIR)

dbt-test:
	$(DBT) test --project-dir $(CONFIG_DIR)

# Airflow
run-airflow:
	@echo "Starting Airflow..."
	docker-compose -f $(DOCKER_DIR)/docker-compose.yml up -d airflow-webserver airflow-scheduler

# Documentation
docs:
	$(DBT) docs generate --project-dir $(CONFIG_DIR)
	@echo "Documentation generated in target/"

# Clean
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type f -name "*.pyo" -delete 2>/dev/null || true
	find . -type f -name "*.pyd" -delete 2>/dev/null || true
	find . -type f -name ".coverage" -delete 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "htmlcov" -exec rm -rf {} + 2>/dev/null || true
	rm -rf target/ 2>/dev/null || true
	rm -rf .dbt/ 2>/dev/null || true

# Database initialization
init-db:
	$(PYTHON) scripts/init_db.py

# Load sample data
load-sample-data:
	$(PYTHON) scripts/load_sample_data.py

# Validate data
validate-data:
	$(PYTHON) scripts/validate_data.py

# Backup warehouse
backup-warehouse:
	$(PYTHON) scripts/backup_warehouse.py

# Check connections
check-connections:
	$(PYTHON) scripts/test_connections.py