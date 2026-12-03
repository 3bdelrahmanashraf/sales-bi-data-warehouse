"""
ETL Pipeline Orchestrator - Coordinates extraction, transformation, and loading
"""

import logging
import yaml
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Any, Optional, Iterator
from pathlib import Path

import pandas as pd

from .extract.base_extractor import BaseExtractor
from .extract.crm_extractor import CRMExtractor
from .extract.erp_extractor import ERPExtractor
from .extract.file_extractor import FileExtractor
from .load.base_loader import BaseLoader, StagingLoader, DimensionLoader, FactLoader
from .transform.base_transformer import TransformerPipeline
from .transform.cleaning import create_default_pipeline

logger = logging.getLogger(__name__)


@dataclass
class PipelineState:
    """State tracking for pipeline execution."""
    pipeline_name: str
    run_id: str
    status: str  # running, success, failed, partial
    started_at: datetime
    completed_at: Optional[datetime] = None
    extraction_results: Dict[str, Any] = field(default_factory=dict)
    transformation_results: Dict[str, Any] = field(default_factory=dict)
    load_results: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None


class ETLPipeline:
    """
    Main ETL Pipeline orchestrator.

    Coordinates:
    1. Extraction from source systems (CRM, ERP, Flat Files)
    2. Transformation (Cleaning, Conforming, Enrichment)
    3. Loading to target warehouse (Staging, Dimensions, Facts)
    """

    def __init__(
        self,
        config_path: str,
        incremental: bool = False,
        dry_run: bool = False
    ):
        """
        Initialize the ETL pipeline.

        Args:
            config_path: Path to pipeline configuration YAML
            incremental: Whether to run incremental loads
            dry_run: If True, skip actual database loads
        """
        self.config_path = config_path
        self.incremental = incremental
        self.dry_run = dry_run
        self.config = self._load_config(config_path)

        # Initialize components
        self.extractors: Dict[str, BaseExtractor] = {}
        self.transform_pipeline: Optional[TransformerPipeline] = None
        self.loaders: Dict[str, BaseLoader] = {}

        # Pipeline state
        self.state = PipelineState(
            pipeline_name=self.config.get('pipeline_name', 'unknown'),
            run_id=self.config.get('run_id', f'run_{datetime.now().strftime("%Y%m%d_%H%M%S")}'),
            status='running',
            started_at=datetime.now()
        )

        # Initialize components
        self._init_components()

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load pipeline configuration from YAML file."""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

        with open(path, 'r') as f:
            config = yaml.safe_load(f)

        # Expand environment variables
        config = self._expand_env_vars(config)
        return config

    def _expand_env_vars(self, obj: Any) -> Any:
        """Recursively expand environment variables in config."""
        if isinstance(obj, str):
            # Expand ${VAR} or $VAR patterns
            for key, value in os.environ.items():
                obj = obj.replace(f'${{{key}}}', value).replace(f'${key}', value)
            return obj
        elif isinstance(obj, dict):
            return {k: self._expand_env_vars(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._expand_env_vars(item) for item in obj]
        return obj

    def _init_components(self) -> None:
        """Initialize extractors, transformers, and loaders."""
        # Initialize component containers
        self.extractors = {}
        self.transform_pipeline = None
        self.loaders = {}

        # Initialize extractors
        sources = self.config.get('source_systems', {})
        for name, source_config in sources.items():
            if name == 'crm':
                self.extractors[name] = CRMExtractor(source_config)
            elif name == 'erp':
                self.extractors[name] = ERPExtractor(source_config)
            elif name == 'flat_files':
                self.extractors[name] = FileExtractor(source_config)
            else:
                logger.warning(f"Unknown source system: {name}")

        # Initialize transform pipeline
        transform_config = self.config.get('transform', {})
        self.transform_pipeline = create_default_pipeline(transform_config)

        # Initialize loaders
        target_config = self.config.get('target_warehouse', {})
        self.loaders['staging'] = StagingLoader(target_config)
        self.loaders['dimension'] = DimensionLoader(target_config)
        self.loaders['fact'] = FactLoader(target_config)

        logger.info("Pipeline components initialized")

    def run(self) -> PipelineState:
        """
        Execute the full ETL pipeline.

        Returns:
            Final pipeline state
        """
        logger.info(f"Starting pipeline: {self.state.pipeline_name} (run: {self.state.run_id})")
        self.state.status = 'running'

        try:
            # Phase 1: Extraction
            logger.info("Phase 1: Extraction")
            self._run_extraction()

            # Phase 2: Transformation
            logger.info("Phase 2: Transformation")
            self._run_transformation()

            # Phase 3: Loading (skip if dry_run)
            if not self.dry_run:
                logger.info("Phase 3: Loading")
                self._run_loading()
            else:
                logger.info("Phase 3: Loading (skipped - dry run)")

            self.state.status = 'success'
            logger.info(f"Pipeline completed successfully: {self.state.run_id}")

        except Exception as e:
            logger.error(f"Pipeline failed: {e}")
            self.state.status = 'failed'
            self.state.error_message = str(e)
            raise
        finally:
            self.state.completed_at = datetime.now()
            self._cleanup()

        return self.state

    def _run_extraction(self) -> None:
        """Execute extraction from all source systems."""
        for name, extractor in self.extractors.items():
            logger.info(f"Extracting from {name}...")
            try:
                results = extractor.extract_all(incremental=self.incremental)

                # Store results with combined key
                for table, result in results.items():
                    key = f"{name}.{table}"
                    self.state.extraction_results[key] = result

                    if not result.success:
                        raise RuntimeError(f"Extraction failed for {key}: {result.error_message}")

                logger.info(f"Extraction from {name} completed: {list(results.keys())}")

            except Exception as e:
                logger.error(f"Extraction from {name} failed: {e}")
                raise

    def _run_transformation(self) -> None:
        """Execute transformation on extracted data."""
        transformed_tables = []

        for source_name, extractor in self.extractors.items():
            tables = extractor.get_tables_to_extract()
            for table in tables:
                logger.info(f"Transforming {source_name}.{table}...")

                # Extract all batches for this table
                all_batches = []
                for batch_df in extractor.extract_table(table, incremental=self.incremental):
                    all_batches.append(batch_df)

                if not all_batches:
                    logger.warning(f"No data extracted for {source_name}.{table}")
                    continue

                # Combine batches
                combined_df = pd.concat(all_batches, ignore_index=True)

                # Remove metadata columns before transformation
                meta_cols = ['_loaded_at', '_source_system', '_batch_id']
                transform_cols = [c for c in combined_df.columns if c not in meta_cols]
                transform_df = combined_df[transform_cols].copy()

                # Apply transformation pipeline
                transformed_df = self.transform_pipeline.transform(transform_df)

                # Store transformed data
                key = f"{source_name}.{table}"
                self.state.transformation_results[key] = transformed_df
                self.state.metadata[f'transformed_{key}_records'] = len(transformed_df)
                transformed_tables.append(key)

                logger.info(f"Transformed {key}: {len(transformed_df)} records")

        self.state.metadata['transformed_tables'] = transformed_tables

    def _run_loading(self) -> None:
        """Execute loading to target warehouse."""
        # Load staging tables first
        for source_name, extractor in self.extractors.items():
            tables = extractor.get_tables_to_extract()
            for table in tables:
                key = f"{source_name}.{table}"
                if key not in self.state.transformation_results:
                    continue

                df = self.state.transformation_results[key]
                target_table = self.loaders['staging'].get_target_table(table)

                result = self.loaders['staging'].load_batch(df, target_table, mode='truncate_load')
                self.state.load_results[f'staging.{table}'] = result

        # Load dimension tables
        dim_tables = ['dim_customer', 'dim_product', 'dim_store', 'dim_promotion', 'dim_date']
        for dim_table in dim_tables:
            # Find corresponding transformed data
            # This would map source tables to dimension tables
            pass

        # Load fact tables
        fact_tables = ['fact_sales']
        for fact_table in fact_tables:
            # This would combine dimension keys with fact measures
            pass

        logger.info("Loading phase completed")

    def _cleanup(self) -> None:
        """Clean up connections."""
        for extractor in self.extractors.values():
            extractor.close()
        for loader in self.loaders.values():
            loader.close()

    def get_state(self) -> PipelineState:
        """Get current pipeline state."""
        return self.state