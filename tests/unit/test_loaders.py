"""
Unit tests for ETL Loaders
"""

import sys
import pytest
from datetime import datetime
from pathlib import Path
from typing import List
from unittest.mock import Mock, patch, MagicMock

import pandas as pd
import numpy as np

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from src.etl.load.base_loader import (
    BaseLoader, LoadResult, StagingLoader, DimensionLoader, FactLoader
)


class TestLoadResult:
    """Tests for LoadResult dataclass."""

    def test_load_result_success(self):
        result = LoadResult(
            target_table="warehouse.dim_customer",
            records_loaded=100,
            records_updated=10,
            records_inserted=90,
            records_failed=0,
            batch_id="batch-123",
            started_at=datetime.now(),
            completed_at=datetime.now(),
            success=True
        )
        assert result.success is True
        assert result.records_loaded == 100
        assert result.records_inserted == 90
        assert result.records_updated == 10

    def test_load_result_failure(self):
        result = LoadResult(
            target_table="warehouse.fact_sales",
            records_loaded=0,
            records_updated=0,
            records_inserted=0,
            records_failed=100,
            batch_id="batch-123",
            started_at=datetime.now(),
            completed_at=datetime.now(),
            success=False,
            error_message="Connection timeout"
        )
        assert result.success is False
        assert result.records_failed == 100
        assert result.error_message == "Connection timeout"


class TestBaseLoader:
    """Tests for BaseLoader abstract class."""

    @pytest.fixture
    def target_config(self):
        return {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse',
            'username': 'test_user',
            'password': 'test_pass'
        }

    @pytest.fixture
    def loader(self, target_config):
        # Create a concrete implementation for testing
        class TestLoader(BaseLoader):
            def get_target_table(self, source_table: str) -> str:
                return f"test_schema.{source_table}"

            def get_primary_keys(self, table_name: str) -> List[str]:
                return ['id']

            def get_update_columns(self, table_name: str) -> List[str]:
                return ['name', 'value']

        return TestLoader(target_config)

    def test_initialization(self, loader):
        assert loader.target_config['host'] == 'localhost'
        assert loader.batch_size == 5000
        assert loader.max_retries == 3
        assert loader.quarantine_schema == 'staging'

    def test_new_batch(self, loader):
        old_batch = loader.batch_id
        loader.new_batch()
        assert loader.batch_id != old_batch

    @patch('src.etl.load.base_loader.create_engine')
    def test_get_engine(self, mock_create_engine, loader):
        mock_engine = Mock()
        mock_create_engine.return_value = mock_engine

        engine = loader.get_engine()
        assert engine == mock_engine
        mock_create_engine.assert_called_once()

    def test_load_batch_empty_dataframe(self, loader):
        df = pd.DataFrame()
        result = loader.load_batch(df, "test_table")
        assert result.success is True
        assert result.records_loaded == 0

    def test_load_batch_empty_with_mode(self, loader):
        df = pd.DataFrame()
        result = loader.load_batch(df, "test_table", mode='upsert')
        assert result.success is True


class TestStagingLoader:
    """Tests for StagingLoader."""

    @pytest.fixture
    def target_config(self):
        return {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse',
            'username': 'test_user',
            'password': 'test_pass'
        }

    @pytest.fixture
    def loader(self, target_config):
        return StagingLoader(target_config)

    def test_get_target_table(self, loader):
        table = loader.get_target_table("customers")
        assert table == "staging.customers"

    def test_get_primary_keys(self, loader):
        keys = loader.get_primary_keys("customers")
        assert keys == ['_batch_id', '_loaded_at']

    def test_get_update_columns(self, loader):
        cols = loader.get_update_columns("customers")
        assert cols == []


class TestDimensionLoader:
    """Tests for DimensionLoader."""

    @pytest.fixture
    def target_config(self):
        return {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse',
            'username': 'test_user',
            'password': 'test_pass'
        }

    @pytest.fixture
    def loader(self, target_config):
        return DimensionLoader(target_config)

    def test_get_target_table_customers(self, loader):
        table = loader.get_target_table("stg_crm_customers")
        assert table == "warehouse.dim_customer"

    def test_get_target_table_products(self, loader):
        table = loader.get_target_table("stg_erp_products")
        assert table == "warehouse.dim_product"

    def test_get_target_table_stores(self, loader):
        table = loader.get_target_table("stg_erp_stores")
        assert table == "warehouse.dim_store"

    def test_get_target_table_promotions(self, loader):
        table = loader.get_target_table("stg_erp_promotions")
        assert table == "warehouse.dim_promotion"

    def test_get_target_table_dates(self, loader):
        table = loader.get_target_table("stg_dates")
        assert table == "warehouse.dim_date"

    def test_get_primary_keys(self, loader):
        keys = loader.get_primary_keys("dim_customer")
        expected = ['customer_key', 'product_key', 'store_key', 'promotion_key', 'date_key']
        assert keys == expected

    def test_get_update_columns(self, loader):
        cols = loader.get_update_columns("dim_customer")
        assert cols == []


class TestFactLoader:
    """Tests for FactLoader."""

    @pytest.fixture
    def target_config(self):
        return {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse',
            'username': 'test_user',
            'password': 'test_pass'
        }

    @pytest.fixture
    def loader(self, target_config):
        return FactLoader(target_config)

    def test_get_target_table(self, loader):
        table = loader.get_target_table("sales")
        assert table == "warehouse.fact_sales"

    def test_get_primary_keys(self, loader):
        keys = loader.get_primary_keys("fact_sales")
        assert keys == ['sales_key']

    def test_get_update_columns(self, loader):
        cols = loader.get_update_columns("fact_sales")
        expected = [
            'quantity', 'unit_price', 'discount_amount', 'sales_amount',
            'cost_amount', 'profit_amount', 'profit_margin_pct'
        ]
        assert cols == expected


class TestLoadResultCreation:
    """Tests for LoadResult creation scenarios."""

    def test_load_result_full(self):
        result = LoadResult(
            target_table="warehouse.fact_sales",
            records_loaded=1000,
            records_updated=100,
            records_inserted=900,
            records_failed=0,
            batch_id="batch-001",
            started_at=datetime(2024, 1, 15, 10, 0, 0),
            completed_at=datetime(2024, 1, 15, 10, 5, 30),
            success=True,
            metadata={'load_mode': 'incremental'}
        )
        assert result.records_loaded == 1000
        assert result.records_inserted == 900
        assert result.records_updated == 100
        assert result.metadata['load_mode'] == 'incremental'

    def test_load_result_partial_failure(self):
        result = LoadResult(
            target_table="warehouse.dim_customer",
            records_loaded=1000,
            records_updated=50,
            records_inserted=900,
            records_failed=50,
            batch_id="batch-002",
            started_at=datetime.now(),
            completed_at=datetime.now(),
            success=True,
            metadata={'load_mode': 'upsert'}
        )
        assert result.records_failed == 50
        assert result.success is True  # Partial failure still success if some loaded


if __name__ == '__main__':
    pytest.main([__file__, '-v'])