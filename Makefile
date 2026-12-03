# Makefile for Sales BI Data Warehouse Project

.PHONY: help install test lint format dbt-run dbt-test dbt-docs airflow-up airflow-down docker-up docker-down clean

# Default target
help:
	@echo "Sales BI Data Warehouse - Available Commands:"
	@echo ""
	@echo "Setup:"
	@echo "  make install          - Install Python dependencies"
	@echo "  make docker-up        - Start all Docker services"
	@echo "  make docker-down      - Stop all Docker services"
	@echo ""
	@echo "Development:"
	@echo "  make test             - Run all tests"
	@echo "  make lint             - Run linting (flake8, black, isort)"
	@echo "  make format           - Format code with black and isort"
	@echo ""
	@echo "dbt:"
	@echo "  make dbt-run          - Run dbt models"
	@echo "  make dbt-test         - Run dbt tests"
	@echo "  make dbt-docs         - Generate dbt documentation"
	@echo "  make dbt-snapshot     - Run dbt snapshots"
	@echo ""
	@echo "Airflow:"
	@echo "  make airflow-up       - Start Airflow services"
	@echo "  make airflow-down     - Stop Airflow services"
	@echo ""
	@echo "Data Quality:"
	@echo "  make ge-validate      - Run Great Expectations validations"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean            - Clean build artifacts"

# Python environment
VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

# Install dependencies
install: $(VENV)/bin/activate

$(VENV)/bin/activate: requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	$(PIP) install -e .

# Docker commands
docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

docker-logs:
	docker-compose logs -f

docker-ps:
	docker-compose ps

# Airflow
airflow-up:
	docker-compose up -d airflow-webserver airflow-scheduler airflow-triggerer postgres redis

airflow-down:
	docker-compose stop airflow-webserver airflow-scheduler airflow-triggerer

airflow-logs:
	docker-compose logs -f airflow-webserver airflow-scheduler

# dbt commands
dbt-run:
	docker-compose run --rm dbt dbt run

dbt-test:
	docker-compose run --rm dbt dbt test

dbt-docs:
	docker-compose run --rm dbt dbt docs generate

dbt-docs-serve:
	docker-compose run --rm -p 8080:8080 dbt dbt docs serve --port 8080

dbt-snapshot:
	docker-compose run --rm dbt dbt snapshot

dbt-source-freshness:
	docker-compose run --rm dbt dbt source freshness

dbt-deps:
	docker-compose run --rm dbt dbt deps

dbt-debug:
	docker-compose run --rm dbt dbt debug

# Great Expectations
ge-validate:
	docker-compose run --rm great-expectations great_expectations checkpoint run staging_checkpoint
	docker-compose run --rm great-expectations great_expectations checkpoint run warehouse_checkpoint

ge-docs:
	docker-compose run --rm great-expectations great_expectations docs build

# Testing
test: install
	$(PYTHON) -m pytest tests/ -v --tb=short

test-unit: install
	$(PYTHON) -m pytest tests/unit/ -v --tb=short

test-integration: install
	$(PYTHON) -m pytest tests/integration/ -v --tb=short

test-coverage: install
	$(PYTHON) -m pytest tests/ --cov=src --cov-report=html --cov-report=term

# Linting and formatting
lint: install
	$(PYTHON) -m flake8 src/ tests/
	$(PYTHON) -m black --check src/ tests/
	$(PYTHON) -m isort --check-only src/ tests/

format: install
	$(PYTHON) -m black src/ tests/
	$(PYTHON) -m isort src/ tests/

# Database
db-migrate:
	docker-compose run --rm dbt dbt run-operation migrate

db-seed:
	docker-compose run --rm dbt dbt seed

# Cleanup
clean:
	rm -rf $(VENV)
	rm -rf .pytest_cache
	rm -rf .coverage
	rm -rf htmlcov
	rm -rf target
	rm -rf dbt_packages
	rm -rf logs
	docker-compose down -v

# Full pipeline run
pipeline: docker-up
	@echo "Waiting for services to be ready..."
	sleep 30
	@make dbt-deps
	@make dbt-run
	@make dbt-test
	@make dbt-snapshot
	@make dbt-docs

# Development environment
dev: docker-up
	@echo "Development environment started!"
	@echo "  Airflow UI: http://localhost:8080 (admin/admin)"
	@echo "  Metabase: http://localhost:3000"
	@echo "  MLflow: http://localhost:5000"
	@echo "  MinIO Console: http://localhost:9001 (minioadmin/minioadmin)"
	@echo "  PgBouncer: localhost:6432"
	@echo "  PostgreSQL: localhost:5432"

# CI simulation
ci: install lint test dbt-deps dbt-run dbt-test
	@echo "CI pipeline completed successfully!"

# Production deployment
deploy: docker-up
	docker-compose run --rm dbt dbt deps
	docker-compose run --rm dbt dbt run --target prod
	docker-compose run --rm dbt dbt test --target prod
	docker-compose run --rm dbt dbt docs generate --target prod

# Backup
backup:
	docker-compose exec postgres pg_dump -U postgres warehouse > backup/warehouse_$(shell date +%Y%m%d_%H%M%S).sql

restore:
	@read -p "Enter backup file: " file; \
	docker-compose exec -T postgres psql -U postgres warehouse < $$file