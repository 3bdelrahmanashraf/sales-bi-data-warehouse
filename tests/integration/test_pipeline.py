"""
Integration tests for ETL Pipeline
"""

import sys
import pytest
from datetime import datetime, date, timedelta
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

import pandas as pd
import numpy as np

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from src.etl.pipeline import ETLPipeline, PipelineState


class TestPipelineState:
    """Tests for PipelineState dataclass."""

    def test_pipeline_state_creation(self):
        state = PipelineState(
            pipeline_name="test_pipeline",
            run_id="run_123",
            status="running",
            started_at=datetime.now()
        )
        assert state.pipeline_name == "test_pipeline"
        assert state.run_id == "run_123"
        assert state.status == "running"
        assert state.extraction_results == {}
        assert state.load_results == {}

    def test_pipeline_state_completed(self):
        state = PipelineState(
            pipeline_name="test_pipeline",
            run_id="run_123",
            status="success",
            started_at=datetime.now(),
            completed_at=datetime.now()
        )
        assert state.status == "success"
        assert state.completed_at is not None


class TestETLPipeline:
    """Integration tests for ETLPipeline."""

    @pytest.fixture
    def pipeline_config(self):
        return {
            'pipeline_name': 'sales_bi_etl',
            'run_id': 'test_run_001',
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
                    'tables': ['customers', 'accounts'],
                    'incremental_column': 'updated_at'
                },
                'erp': {
                    'host': 'localhost',
                    'port': 5432,
                    'database': 'erp_test',
                    'username': 'erp_user',
                    'password': 'erp_pass',
                    'tables': ['products', 'sales_orders'],
                    'incremental_column': 'updated_at'
                },
                'flat_files': {
                    'base_path': './data/raw',
                    'files': [
                        {
                            'name': 'sales_exports',
                            'pattern': 'sales_*.csv',
                            'format': 'csv'
                        }
                    ]
                }
            },
            'transform': {
                'cleaning': {'rules': {'strip_strings': True}},
                'conforming': {'mappings': {'country': {'usa': 'US'}}},
                'enrichment': {'add_date_dimensions': True}
            }
        }

    @pytest.fixture
    def pipeline(self, pipeline_config):
        """Create a pipeline instance for testing."""
        # We'll mock the actual database connections
        with patch('src.etl.pipeline.CRMExtractor') as mock_crm, \
             patch('src.etl.pipeline.ERPExtractor') as mock_erp, \
             patch('src.etl.pipeline.FileExtractor') as mock_file, \
             patch('src.etl.pipeline.create_default_pipeline') as mock_pipeline, \
             patch('src.etl.pipeline.StagingLoader') as mock_staging, \
             patch('src.etl.pipeline.DimensionLoader') as mock_dim, \
             patch('src.etl.pipeline.FactLoader') as mock_fact:

            pipeline = ETLPipeline.__new__(ETLPipeline)
            pipeline.config = pipeline_config
            pipeline.incremental = False
            pipeline.dry_run = True
            pipeline.state = PipelineState(
                pipeline_name="test",
                run_id="test_001",
                status="running",
                started_at=datetime.now()
            )
            # Initialize components manually since we're using __new__
            pipeline._init_components()
            return pipeline

    def test_pipeline_initialization(self, pipeline_config):
        """Test pipeline initialization with config."""
        with patch('src.etl.pipeline.CRMExtractor'), \
             patch('src.etl.pipeline.ERPExtractor'), \
             patch('src.etl.pipeline.FileExtractor'), \
             patch('src.etl.pipeline.create_default_pipeline'), \
             patch('src.etl.pipeline.StagingLoader'), \
             patch('src.etl.pipeline.DimensionLoader'), \
             patch('src.etl.pipeline.FactLoader'):

            # Create a minimal config file for testing
            import tempfile
            import yaml
            with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
                yaml.dump(pipeline_config, f)
                config_path = f.name

            pipeline = ETLPipeline(config_path, dry_run=True)

            assert pipeline.config['pipeline_name'] == 'sales_bi_etl'
            assert pipeline.incremental is False
            assert pipeline.dry_run is True
            assert pipeline.state.status == 'running'

    def test_init_components(self, pipeline):
        """Test component initialization."""
        # This would test the _init_components method
        # For now, verify the structure
        assert hasattr(pipeline, 'extractors')
        assert hasattr(pipeline, 'transform_pipeline')
        assert hasattr(pipeline, 'loaders')

    def test_run_extraction_phase(self, pipeline):
        """Test extraction phase execution."""
        # Mock extractors
        mock_crm = Mock()
        mock_crm.get_tables_to_extract.return_value = ['customers']
        mock_crm.extract_all.return_value = {
            'customers': Mock(
                success=True,
                records_extracted=100,
                table_name='customers'
            )
        }

        pipeline.extractors = {'crm': mock_crm}

        pipeline._run_extraction()

        assert 'crm.customers' in pipeline.state.extraction_results

    def test_run_transformation_phase(self, pipeline):
        """Test transformation phase execution."""
        # Mock data
        mock_df = pd.DataFrame({
            'customer_id': [1, 2],
            'first_name': ['John', 'Jane'],
            'email': ['TEST@EXAMPLE.COM', 'USER@DOMAIN.COM']
        })

        pipeline.transform_pipeline = Mock()
        pipeline.transform_pipeline.transform.return_value = pd.DataFrame({
            'customer_id': [1, 2],
            'first_name': ['John', 'Jane'],
            'email': ['test@example.com', 'user@domain.com'],
            'created_at_year': [2024, 2024]
        })

        # Mock extractors to return test data
        mock_extractor = Mock()
        mock_extractor.get_tables_to_extract.return_value = ['customers']
        mock_extractor.extract_table.return_value = iter([pd.DataFrame({
            'customer_id': [1, 2],
            'first_name': ['John', 'Jane'],
            'email': ['TEST@EXAMPLE.COM', 'USER@DOMAIN.COM'],
            '_loaded_at': [datetime.now(), datetime.now()],
            '_source_system': ['crm', 'crm'],
            '_batch_id': ['batch-1', 'batch-1']
        })])

        pipeline.extractors = {'crm': mock_extractor}

        pipeline._run_transformation()

        assert 'transformed_tables' in pipeline.state.metadata

    def test_dry_run_skips_loading(self, pipeline):
        """Test that dry_run skips the loading phase."""
        pipeline.dry_run = True
        pipeline._run_loading = Mock()

        pipeline.run()

        pipeline._run_loading.assert_not_called()

    def test_pipeline_cleanup(self, pipeline):
        """Test pipeline cleanup."""
        mock_extractor = Mock()
        mock_loader = Mock()

        pipeline.extractors = {'crm': mock_extractor}
        pipeline.loaders = {'staging': mock_loader}

        pipeline._cleanup()

        mock_extractor.close.assert_called_once()
        mock_loader.close.assert_called_once()


class TestPipelineErrorHandling:
    """Tests for pipeline error handling."""

    def test_extraction_failure_stops_pipeline(self):
        """Test that extraction failure stops pipeline."""
        pipeline = ETLPipeline.__new__(ETLPipeline)
        pipeline.state = PipelineState(
            pipeline_name="test",
            run_id="test",
            status="running",
            started_at=datetime.now()
        )
        pipeline.incremental = False
        pipeline.dry_run = False
        pipeline.config = {}

        mock_extractor = Mock()
        mock_extractor.get_tables_to_extract.return_value = ['customers']
        mock_extractor.extract_all.return_value = {
            'customers': Mock(success=False, error_message="Connection failed")
        }

        pipeline.extractors = {'crm': mock_extractor}

        with pytest.raises(RuntimeError, match="Extraction failed"):
            pipeline._run_extraction()

    def test_transformation_failure_stops_pipeline(self):
        """Test that transformation failure stops pipeline."""
        pipeline = ETLPipeline.__new__(ETLPipeline)
        pipeline.state = PipelineState(
            pipeline_name="test",
            run_id="test",
            status="running",
            started_at=datetime.now()
        )
        pipeline.incremental = False
        pipeline.dry_run = False
        pipeline.config = {}

        pipeline.transform_pipeline = Mock()
        pipeline.transform_pipeline.transform.side_effect = Exception("Transform failed")

        mock_extractor = Mock()
        mock_extractor.get_tables_to_extract.return_value = ['customers']
        mock_extractor.extract_table.return_value = iter([pd.DataFrame({'id': [1]})])

        pipeline.extractors = {'crm': mock_extractor}

        with pytest.raises(Exception, match="Transform failed"):
            pipeline._run_transformation()


class TestPipelineConfig:
    """Tests for pipeline configuration loading."""

    def test_load_config_from_yaml(self, tmp_path):
        config_file = tmp_path / "pipeline.yaml"
        config_file.write_text("""
pipeline_name: test_pipeline
target_warehouse:
  host: localhost
  port: 5432
  database: warehouse
  username: user
  password: pass
source_systems:
  crm:
    host: localhost
    database: crm
    tables:
      - customers
    incremental_column: updated_at
""")

        import yaml
        with open(tmp_path / "pipeline.yaml") as f:
            config = yaml.safe_load(f)

        assert config['pipeline_name'] == 'test_pipeline'
        assert config['target_warehouse']['host'] == 'localhost'
        assert 'crm' in config['source_systems']
        assert 'customers' in config['source_systems']['crm']['tables']

    def test_config_with_env_vars(self, tmp_path):
        config_file = tmp_path / "pipeline.yaml"
        config_file.write_text("""
target_warehouse:
  host: "${DB_HOST}"
  port: ${DB_PORT}
  database: "${DB_NAME}"
  username: "${DB_USER}"
  password: "${DB_PASSWORD}"
source_systems:
  crm:
    host: "${CRM_HOST}"
    password: "${CRM_PASSWORD}"
""")

        import os
        os.environ['DB_HOST'] = 'localhost'
        os.environ['DB_PORT'] = '5432'
        os.environ['DB_NAME'] = 'warehouse'
        os.environ['DB_USER'] = 'user'
        os.environ['DB_PASSWORD'] = 'pass'
        os.environ['CRM_HOST'] = 'crm-host'
        os.environ['CRM_PASSWORD'] = 'crm-pass'

        import yaml
        with open(tmp_path / "pipeline.yaml") as f:
            config = yaml.safe_load(f)

        assert config['target_warehouse']['host'] == '${DB_HOST}'  # Not expanded by yaml
        # The pipeline should expand these later


if __name__ == '__main__':
    pytest.main([__file__, '-v'])