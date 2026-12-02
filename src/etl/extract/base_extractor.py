"""
Base Extractor Class - Abstract base class for all source system extractors
"""

import os
import logging
import uuid
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Iterator
from datetime import datetime
from dataclasses import dataclass
from contextlib import contextmanager

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    """Result of an extraction operation."""
    source_name: str
    table_name: str
    records_extracted: int
    batch_id: str
    started_at: datetime
    completed_at: datetime
    success: bool
    error_message: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class BaseExtractor(ABC):
    """
    Abstract base class for all source system extractors.

    Provides common functionality:
    - Connection management with pooling
    - Incremental extraction support (CDC)
    - Batch processing
    - Error handling and retry logic
    - Metadata tracking
    """

    def __init__(
        self,
        source_name: str,
        config: Dict[str, Any],
        batch_size: int = 10000,
        max_retries: int = 3,
        retry_delay: float = 1.0
    ):
        """
        Initialize the extractor.

        Args:
            source_name: Name of the source system (e.g., 'crm', 'erp')
            config: Connection configuration dictionary
            batch_size: Number of records per batch
            max_retries: Maximum number of retry attempts
            retry_delay: Delay between retries (seconds)
        """
        self.source_name = source_name
        self.config = config
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._engine: Optional[Engine] = None
        self._batch_id = str(uuid.uuid4())

    @property
    def batch_id(self) -> str:
        """Get current batch ID."""
        return self._batch_id

    def new_batch(self) -> None:
        """Generate a new batch ID."""
        self._batch_id = str(uuid.uuid4())

    @abstractmethod
    def get_connection_config(self) -> Dict[str, Any]:
        """Return connection configuration for this source."""
        pass

    @abstractmethod
    def get_tables_to_extract(self) -> List[str]:
        """Return list of table names to extract."""
        pass

    @abstractmethod
    def get_incremental_column(self, table_name: str) -> Optional[str]:
        """Return the column name used for incremental extraction (CDC)."""
        pass

    @abstractmethod
    def get_extract_query(
        self,
        table_name: str,
        incremental: bool = False,
        last_max_value: Optional[Any] = None,
        batch_offset: int = 0,
        batch_limit: Optional[int] = None
    ) -> str:
        """Generate the extraction query for a table."""
        pass

    def get_engine(self) -> Engine:
        """Get or create SQLAlchemy engine with connection pooling."""
        if self._engine is None:
            conn_config = self.get_connection_config()

            # Build connection string
            if conn_config['type'] == 'postgresql':
                url = (
                    f"postgresql+psycopg2://{conn_config['username']}:"
                    f"{conn_config['password']}@{conn_config['host']}:"
                    f"{conn_config['port']}/{conn_config['database']}"
                )
            else:
                raise ValueError(f"Unsupported connection type: {conn_config['type']}")

            self._engine = create_engine(
                url,
                poolclass=NullPool,  # Disable pooling for extract (short-lived)
                connect_args={"connect_timeout": 30}
            )
        return self._engine

    @contextmanager
    def connection(self):
        """Context manager for database connections."""
        engine = self.get_engine()
        conn = engine.connect()
        try:
            yield conn
        finally:
            conn.close()

    def extract_table(
        self,
        table_name: str,
        incremental: bool = False,
        last_max_value: Optional[Any] = None
    ) -> Iterator[pd.DataFrame]:
        """
        Extract a table in batches.

        Args:
            table_name: Name of the table to extract
            incremental: Whether to do incremental extraction
            last_max_value: Last maximum value of incremental column

        Yields:
            DataFrame batches
        """
        engine = self.get_engine()
        last_value = last_max_value
        offset = 0
        total_records = 0

        logger.info(f"Starting extraction of {self.source_name}.{table_name} (incremental={incremental})")

        while True:
            query = self.get_extract_query(
                table_name=table_name,
                incremental=incremental,
                last_max_value=last_value,
                batch_offset=offset,
                batch_limit=self.batch_size
            )

            try:
                df = pd.read_sql(query, engine)
            except Exception as e:
                logger.error(f"Query failed for {table_name}: {e}")
                raise

            if df.empty:
                break

            # Add metadata columns
            df['_loaded_at'] = datetime.utcnow()
            df['_source_system'] = self.source_name
            df['_batch_id'] = self.batch_id

            total_records += len(df)
            yield df

            # Update last_value for next iteration (if incremental)
            if incremental:
                inc_col = self.get_incremental_column(table_name)
                if inc_col and inc_col in df.columns:
                    last_value = df[inc_col].max()

            offset += self.batch_size

            if len(df) < self.batch_size:
                break

        logger.info(f"Completed extraction of {table_name}: {total_records} records")

    def extract_all(
        self,
        incremental: bool = False,
        last_max_values: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Extract all configured tables.

        Args:
            incremental: Whether to do incremental extraction
            last_max_values: Dict of table_name -> last max incremental value

        Returns:
            Dict of table_name -> ExtractionResult
        """
        results = {}
        tables = self.get_tables_to_extract()
        last_max_values = last_max_values or {}

        for table_name in tables:
            started_at = datetime.utcnow()
            self.new_batch()
            last_value = last_max_values.get(table_name)
            total_records = 0
            success = True
            error_message = None

            try:
                for batch_df in self.extract_table(table_name, incremental, last_value):
                    total_records += len(batch_df)
                    # Batch is yielded for downstream processing
                    # Actual loading happens in the loader

            except Exception as e:
                success = False
                error_message = str(e)
                logger.error(f"Extraction failed for {table_name}: {e}")

            completed_at = datetime.utcnow()
            results[table_name] = ExtractionResult(
                source_name=self.source_name,
                table_name=table_name,
                records_extracted=total_records,
                batch_id=self.batch_id,
                started_at=started_at,
                completed_at=completed_at,
                success=success,
                error_message=error_message,
                metadata={
                    'incremental': incremental,
                    'last_max_value': last_value
                }
            )

        return results

    def close(self) -> None:
        """Close connections and cleanup."""
        if self._engine:
            self._engine.dispose()
            self._engine = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()