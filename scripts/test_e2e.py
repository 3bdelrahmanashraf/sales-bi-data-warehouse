#!/usr/bin/env python3
"""
End-to-End Test for ETL Pipeline

Tests the complete extract -> transform -> load pipeline.
"""

import logging
import sys
import os
import tempfile
from datetime import datetime, timedelta
from typing import Dict, Any, List

import pandas as pd
import pytest

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from etl.extract.crm_extractor import CRMExtractor
from etl.extract.erp_extractor import ERPExtractor
from etl.extract.file_extractor import FileExtractor
from etl.transform.cleaning import CleaningTransformer, ConformingTransformer, EnrichmentTransformer, AggregationTransformer, create_default_pipeline
from etl.load.base_loader import StagingLoader, FactLoader
from etl.load.dimension_loader import DimensionLoader, DimensionConfig
from etl.pipeline import ETLPipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MockDatabase:
    """Mock database for testing."""

    def __init__(self):
        self.tables = {}

    def execute(self, query: str, params: dict = None):
        """Mock execute."""
        logger.debug(f"Mock execute: {query}")

    def fetchall(self):
        return []

    def fetchone(self):
        return None

    def scalar(self):
        return 0


class TestETLIntegration:
    """Integration tests for ETL pipeline."""

    def setup_method(self):
        """Set up test fixtures."""
        self.mock_db = MockDatabase()

        # Sample CRM data
        self.crm_customers = pd.DataFrame({
            'customer_id': ['CUST-000001', 'CUST-000002', 'CUST-000003'],
            'first_name': ['John', 'Jane', 'Bob'],
            'last_name': ['Smith', 'Doe', 'Johnson'],
            'email': ['JOHN@EXAMPLE.COM', 'JANE@EXAMPLE.COM', 'BOB@EXAMPLE.COM'],
            'phone': ['1234567890', '15551234567', '15559876543'],
            'city': ['New York', 'Los Angeles', 'Chicago'],
            'state': ['NY', 'CA', 'IL'],
            'country': ['US', 'US', 'US'],
            'segment': ['Premium', 'Standard', 'Basic'],
            'tier': ['Gold', 'Silver', 'Bronze'],
            'acquisition_channel': ['Website', 'Referral', 'Social'],
            'acquisition_date': pd.date_range('2023-01-01', periods=3),
            'created_at': pd.date_range('2023-01-01', periods=3),
            'updated_at': pd.date_range('2023-01-01', periods=3)
        })

        # Sample ERP data
        self.erp_products = pd.DataFrame({
            'product_id': ['PROD-000001', 'PROD-000002', 'PROD-000003'],
            'product_name': ['Product 1', 'Product 2', 'Product 3'],
            'category': ['Electronics', 'Clothing', 'Home'],
            'subcategory': ['Phones', 'Men', 'Furniture'],
            'brand': ['BrandA', 'BrandB', 'BrandC'],
            'sku': ['SKU-000001', 'SKU-000002', 'SKU-000003'],
            'unit_cost': [100.0, 50.0, 200.0],
            'unit_price': [200.0, 100.0, 400.0],
            'is_active': [True, True, True],
            'created_at': pd.date_range('2023-01-01', periods=3),
            'updated_at': pd.date_range('2023-01-01', periods=3)
        })

        self.erp_sales = pd.DataFrame({
            'order_id': ['ORD-000001', 'ORD-000002', 'ORD-000003'],
            'transaction_number': ['TXN-00000001', 'TXN-00000002', 'TXN-00000003'],
            'line_number': [1, 1, 2],
            'order_date': pd.date_range('2024-01-01', periods=3),
            'customer_id': ['CUST-000001', 'CUST-000002', 'CUST-000001'],
            'product_id': ['PROD-000001', 'PROD-000002', 'PROD-000001'],
            'store_id': ['STORE-0001', 'STORE-0001', 'STORE-0002'],
            'promotion_id': ['PROMO-0001', '', 'PROMO-0001'],
            'quantity': [2, 1, 3],
            'unit_price': [200.0, 100.0, 200.0],
            'discount_amount': [10.0, 0.0, 20.0],
            'sales_amount': [390.0, 100.0, 580.0],
            'cost_amount': [200.0, 50.0, 300.0],
            'created_at': pd.date_range('2024-01-01', periods=3),
            'updated_at': pd.date_range('2024-01-01', periods=3)
        })

    def test_crm_extractor_mock(self):
        """Test CRM extractor with mock data."""
        config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'crm_test',
            'username': 'test',
            'password': 'test',
            'tables': ['customers', 'accounts', 'contacts'],
            'incremental_column': 'updated_at'
        }

        extractor = CRMExtractor(config)
        assert extractor.source_name == "crm"
        assert extractor.get_tables_to_extract() == ['customers', 'accounts', 'contacts']

        # Test query generation
        query = extractor.get_extract_query('customers')
        assert 'customer_id' in query
        assert 'first_name' in query
        assert 'email' in query
        assert 'FROM customers' in query

        # Test incremental query
        inc_query = extractor.get_extract_query('customers', incremental=True, last_max_value='2024-01-01')
        assert "WHERE updated_at > '2024-01-01'" in inc_query

        logger.info("CRM extractor mock test passed")

    def test_erp_extractor_mock(self):
        """Test ERP extractor with mock data."""
        config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'erp_test',
            'username': 'test',
            'password': 'test',
            'tables': ['products', 'sales_orders', 'inventory'],
            'incremental_column': 'updated_at'
        }

        extractor = ERPExtractor(config)
        assert extractor.source_name == "erp"
        assert 'products' in extractor.get_tables_to_extract()
        assert 'sales_orders' in extractor.get_tables_to_extract()

        # Test query generation
        query = extractor.get_extract_query('products')
        assert 'product_id' in query
        assert 'product_name' in query
        assert 'FROM products' in query

        logger.info("ERP extractor mock test passed")

    def test_file_extractor_mock(self):
        """Test file extractor with mock data."""
        import tempfile
        import os

        # Create temp CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("transaction_number,line_number,order_date,customer_id,product_id,store_id,promotion_id,quantity,unit_price,discount_amount,sales_amount,cost_amount\n")
            f.write("TXN-00000001,1,2024-01-01,CUST-000001,PROD-000001,STORE-0001,PROMO-0001,2,200.0,10.0,390.0,200.0\n")
            f.write("TXN-00000002,1,2024-01-02,CUST-000002,PROD-000002,STORE-0001,,1,100.0,0.0,100.0,50.0\n")
            temp_path = f.name

        try:
            config = {
                'base_path': os.path.dirname(temp_path),
                'files': [
                    {
                        'name': 'sales_exports',
                        'pattern': os.path.basename(temp_path),
                        'format': 'csv',
                        'delimiter': ',',
                        'encoding': 'utf-8',
                        'has_header': True,
                        'refresh_frequency': 'daily',
                        'sla_hours': 1
                    }
                ]
            }

            # Create concrete implementation for testing
            class TestFileExtractor(FileExtractor):
                def get_extract_query(self, table_name: str, incremental: bool = False,
                                      last_max_value=None, batch_offset: int = 0, batch_limit=None):
                    return "SELECT 1"

            extractor = TestFileExtractor(config)
            assert extractor.source_name == "flat_files"
            assert 'sales_exports' in extractor.get_tables_to_extract()

            # Test file reading
            spec = extractor.get_file_spec('sales_exports')
            assert spec is not None
            assert spec.format == 'csv'

            df = extractor.read_file(temp_path, spec)
            assert len(df) == 2
            assert list(df.columns) == ['transaction_number', 'line_number', 'order_date', 'customer_id',
                                         'product_id', 'store_id', 'promotion_id', 'quantity', 'unit_price',
                                         'discount_amount', 'sales_amount', 'cost_amount']

            logger.info("File extractor mock test passed")
        finally:
            os.unlink(temp_path)

    def test_cleaning_transformer(self):
        """Test cleaning transformer."""
        transformer = CleaningTransformer(config={
            'rules': {
                'strip_strings': True,
                'lowercase_emails': True,
                'standardize_phone': True,
                'handle_nulls': True,
                'deduplicate': True
            }
        })

        # Test with messy data
        df = pd.DataFrame({
            'name': ['  JOHN  ', '  JANE  '],
            'email': ['TEST@EXAMPLE.COM', 'USER@DOMAIN.COM'],
            'phone': ['1234567890', '15551234567'],
            'value': [1.0, None],
            'duplicate_col': ['a', 'a']
        })

        # Add duplicate row
        df = pd.concat([df, df.iloc[[0]]], ignore_index=True)

        result = transformer.transform(df)

        assert len(result) == 2  # deduplicated
        assert result['name'].iloc[0] == 'JOHN'
        assert result['email'].iloc[0] == 'test@example.com'
        assert result['phone'].iloc[0] == '+1-123-456-7890'
        assert not result['value'].isna().any()

        logger.info("Cleaning transformer test passed")

    def test_conforming_transformer(self):
        """Test conforming transformer."""
        transformer = ConformingTransformer(config={
            'mappings': {
                'country': {
                    'united states': 'US',
                    'usa': 'US',
                    'canada': 'CA'
                }
            }
        })

        df = pd.DataFrame({
            'country': ['United States', 'USA', 'Canada', 'Germany']
        })

        result = transformer._standardize_countries(df)
        assert result['country'].iloc[0] == 'US'
        assert result['country'].iloc[1] == 'US'
        assert result['country'].iloc[2] == 'CA'
        assert result['country'].iloc[3] == 'Germany'  # unchanged

        logger.info("Conforming transformer test passed")

    def test_enrichment_transformer(self):
        """Test enrichment transformer."""
        transformer = EnrichmentTransformer()

        df = pd.DataFrame({
            'created_at': pd.to_datetime(['2024-01-15', '2024-06-20']),
            'sales_amount': [100.0, 200.0],
            'cost_amount': [60.0, 100.0],
            'quantity': [10, 20]
        })

        result = transformer.transform(df)

        assert 'created_at_year' in result.columns
        assert 'created_at_month' in result.columns
        assert 'created_at_quarter' in result.columns
        assert 'created_at_day_of_week' in result.columns
        assert 'created_at_is_weekend' in result.columns
        assert 'profit_amount' in result.columns
        assert 'profit_margin_pct' in result.columns
        assert 'revenue_per_unit' in result.columns

        assert result['profit_amount'].iloc[0] == 40.0
        assert result['profit_margin_pct'].iloc[0] == 40.0
        assert result['revenue_per_unit'].iloc[0] == 10.0

        logger.info("Enrichment transformer test passed")

    def test_aggregation_transformer(self):
        """Test aggregation transformer."""
        transformer = AggregationTransformer(config={
            'aggregations': [
                {
                    'name': 'daily_sales',
                    'group_by': ['date_key'],
                    'metrics': {
                        'total_sales': {'column': 'sales_amount', 'function': 'sum'},
                        'total_qty': {'column': 'quantity', 'function': 'sum'}
                    }
                }
            ]
        })

        df = pd.DataFrame({
            'date_key': [20240101, 20240101, 20240102],
            'sales_amount': [100.0, 200.0, 150.0],
            'quantity': [10, 20, 15]
        })

        result = transformer.transform(df)

        assert 'daily_sales' in result
        daily = result['daily_sales']
        assert len(daily) == 2  # Two unique dates
        assert daily['sales_amount_sum'].sum() == 450.0

        logger.info("Aggregation transformer test passed")

    def test_transformer_pipeline(self):
        """Test full transformer pipeline."""
        pipeline = create_default_pipeline()

        df = pd.DataFrame({
            'name': ['  JOHN  '],
            'email': ['TEST@EXAMPLE.COM'],
            'phone': ['1234567890'],
            'created_at': pd.to_datetime(['2024-01-15'])
        })

        result = pipeline.transform(df)

        assert result['name'].iloc[0] == 'JOHN'
        assert result['email'].iloc[0] == 'test@example.com'
        assert result['phone'].iloc[0] == '+1-123-456-7890'
        assert 'created_at_year' in result.columns
        assert 'created_at_month' in result.columns

        logger.info("Transformer pipeline test passed")

    def test_staging_loader_mock(self):
        """Test staging loader with mock database."""
        target_config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse_test',
            'username': 'test_user',
            'password': 'test_pass'
        }

        # This would require a real database, so we just test instantiation
        loader = StagingLoader(target_config)
        assert loader.batch_size == 5000
        assert loader.get_target_table('customers') == 'staging.customers'
        assert loader.get_primary_keys('customers') == ['_batch_id', '_loaded_at']
        assert loader.get_update_columns('customers') == []

        logger.info("Staging loader mock test passed")

    def test_dimension_loader_mock(self):
        """Test dimension loader with mock."""
        target_config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse_test',
            'username': 'test_user',
            'password': 'test_pass'
        }

        loader = DimensionLoader(target_config)
        # Test SCD2 config (class attribute)
        config = DimensionLoader.DIMENSION_CONFIGS['dim_customer']
        assert config.natural_key == 'customer_id'
        assert config.surrogate_key == 'customer_key'
        assert 'email' in config.track_columns
        assert 'segment' in config.track_columns

        logger.info("Dimension loader mock test passed")

    def test_fact_loader_mock(self):
        """Test fact loader with mock."""
        target_config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'warehouse_test',
            'username': 'test_user',
            'password': 'test_pass'
        }

        loader = FactLoader(target_config)
        assert loader.get_target_table('sales') == 'warehouse.fact_sales'
        assert loader.get_primary_keys('fact_sales') == ['sales_key']
        assert 'quantity' in loader.get_update_columns('fact_sales')
        assert 'sales_amount' in loader.get_update_columns('fact_sales')

        logger.info("Fact loader mock test passed")

    def test_pipeline_integration(self):
        """Test full pipeline integration with mocks."""
        # This test would require a real database
        # For now, we test the pipeline structure
        from etl.pipeline import ETLPipeline
        import tempfile
        import yaml

        # Create a minimal config
        config = {
            'pipeline_name': 'test_pipeline',
            'run_id': 'test_001',
            'target_warehouse': {
                'host': 'localhost',
                'port': 5432,
                'database': 'warehouse_test',
                'username': 'test_user',
                'password': 'test_pass'
            },
            'source_systems': {
                'crm': {
                    'host': 'localhost',
                    'port': 5432,
                    'database': 'crm_test',
                    'username': 'crm_user',
                    'password': 'crm_pass',
                    'tables': ['customers'],
                    'incremental_column': 'updated_at'
                }
            },
            'transform': {
                'cleaning': {'rules': {'strip_strings': True}},
                'conforming': {'mappings': {'country': {'usa': 'US'}}},
                'enrichment': {'add_date_dimensions': True}
            }
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(config, f)
            config_path = f.name

        try:
            # Test pipeline instantiation
            pipeline = ETLPipeline(config_path, dry_run=True)
            assert pipeline.config['pipeline_name'] == 'test_pipeline'
            assert pipeline.incremental is False
            assert pipeline.dry_run is True
            assert 'crm' in pipeline.extractors

            logger.info("Pipeline integration test passed")
        finally:
            import os
            os.unlink(config_path)

    def test_pipeline_dry_run(self):
        """Test pipeline dry run execution."""
        from etl.pipeline import ETLPipeline
        import tempfile
        import yaml

        config = {
            'pipeline_name': 'test_pipeline',
            'run_id': 'test_001',
            'target_warehouse': {
                'host': 'localhost',
                'port': 5432,
                'database': 'warehouse_test',
                'username': 'test_user',
                'password': 'test_pass'
            },
            'source_systems': {},
            'transform': {
                'cleaning': {'rules': {'strip_strings': True}},
                'conforming': {},
                'enrichment': {}
            }
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(config, f)
            config_path = f.name

        try:
            pipeline = ETLPipeline(config_path, dry_run=True)
            state = pipeline.run()

            assert state.status == 'success'
            assert state.pipeline_name == 'test_pipeline'

            logger.info("Pipeline dry run test passed")
        finally:
            import os
            os.unlink(config_path)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])