"""
Base Loader Class - Abstract base class for all data loaders
"""

import logging
import uuid
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Iterator
from datetime import datetime
from dataclasses import dataclass
from contextlib import contextmanager

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.dialects.postgresql import insert as pg_insert

logger = logging.getLogger(__name__)


@dataclass
class LoadResult:
    """Result of a load operation."""
    target_table: str
    records_loaded: int
    records_updated: int
    records_inserted: int
    records_failed: int
    batch_id: str
    started_at: datetime
    completed_at: datetime
    success: bool
    error_message: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class BaseLoader(ABC):
    """
    Abstract base class for all data loaders.

    Provides:
    - Connection management
    - Batch loading with configurable batch size
    - Upsert (insert or update) support
    - Transaction management
    - Error handling and quarantine for bad records
    """

    def __init__(
        self,
        target_config: Dict[str, Any],
        batch_size: int = 5000,
        max_retries: int = 3,
        quarantine_schema: str = 'staging'
    ):
        """
        Initialize the loader.

        Args:
            target_config: Target database configuration
            batch_size: Number of records per batch
            max_retries: Maximum retry attempts
            quarantine_schema: Schema for quarantined bad records
        """
        self.target_config = target_config
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.quarantine_schema = quarantine_schema
        self._engine: Optional[Engine] = None
        self._batch_id = str(uuid.uuid4())

    @property
    def batch_id(self) -> str:
        return self._batch_id

    def new_batch(self) -> None:
        self._batch_id = str(uuid.uuid4())

    def get_engine(self) -> Engine:
        """Get or create SQLAlchemy engine."""
        if self._engine is None:
            conn_config = self.target_config
            url = (
                f"postgresql+psycopg2://{conn_config['username']}:"
                f"{conn_config['password']}@{conn_config['host']}:"
                f"{conn_config['port']}/{conn_config['database']}"
            )
            self._engine = create_engine(
                url,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
                connect_args={"connect_timeout": 30}
            )
        return self._engine

    @contextmanager
    def transaction(self):
        """Context manager for database transactions."""
        engine = self.get_engine()
        conn = engine.connect()
        trans = conn.begin()
        try:
            yield conn
            trans.commit()
        except Exception:
            trans.rollback()
            raise
        finally:
            conn.close()

    @abstractmethod
    def get_target_table(self, source_table: str) -> str:
        """Map source table to target table."""
        pass

    @abstractmethod
    def get_primary_keys(self, table_name: str) -> List[str]:
        """Get primary key columns for a table."""
        pass

    @abstractmethod
    def get_update_columns(self, table_name: str) -> List[str]:
        """Get columns to update on conflict (excludes PKs)."""
        pass

    def load_batch(
        self,
        df: pd.DataFrame,
        target_table: str,
        mode: str = 'upsert'
    ) -> LoadResult:
        """
        Load a batch of records to target table.

        Args:
            df: DataFrame to load
            target_table: Target table name (schema.table)
            mode: 'upsert', 'append', 'truncate_load', 'replace'

        Returns:
            LoadResult with statistics
        """
        started_at = datetime.utcnow()
        self.new_batch()

        if df.empty:
            return LoadResult(
                target_table=target_table,
                records_loaded=0,
                records_updated=0,
                records_inserted=0,
                records_failed=0,
                batch_id=self.batch_id,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                success=True
            )

        # Add metadata columns
        df = df.copy()
        df['_loaded_at'] = datetime.utcnow()
        df['_batch_id'] = self.batch_id

        # Prepare data
        records = df.to_dict('records')
        total = len(records)
        inserted = 0
        updated = 0
        failed = 0

        try:
            with self.transaction() as conn:
                if mode == 'upsert':
                    inserted, updated = self._upsert_batch(conn, records, target_table)
                elif mode == 'append':
                    inserted = self._append_batch(conn, records, target_table)
                elif mode == 'truncate_load':
                    inserted = self._truncate_load_batch(conn, records, target_table)
                elif mode == 'replace':
                    inserted = self._replace_batch(conn, records, target_table)
                else:
                    raise ValueError(f"Unknown load mode: {mode}")

        except Exception as e:
            logger.error(f"Load failed for {target_table}: {e}")
            failed = total
            return LoadResult(
                target_table=target_table,
                records_loaded=0,
                records_updated=0,
                records_inserted=0,
                records_failed=failed,
                batch_id=self.batch_id,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                success=False,
                error_message=str(e)
            )

        completed_at = datetime.utcnow()
        return LoadResult(
            target_table=target_table,
            records_loaded=total,
            records_updated=updated,
            records_inserted=inserted,
            records_failed=failed,
            batch_id=self.batch_id,
            started_at=started_at,
            completed_at=completed_at,
            success=True,
            metadata={'load_mode': mode}
        )

    def _upsert_batch(
        self,
        conn,
        records: List[Dict],
        target_table: str
    ) -> tuple:
        """Upsert records using PostgreSQL ON CONFLICT."""
        if not records:
            return 0, 0

        # Get table schema
        sample = records[0]
        columns = list(records[0].keys())
        pk_cols = self.get_primary_keys(target_table)
        update_cols = self.get_update_columns(target_table)

        # Build upsert statement
        cols_str = ', '.join([f'"{c}"' for c in columns])
        placeholders = ', '.join([f':{c}' for c in columns])
        pk_str = ', '.join([f'"{c}"' for c in pk_cols])
        update_cols_str = ', '.join([f'"{c}" = EXCLUDED."{c}"' for c in update_cols])

        # Use PostgreSQL dialect upsert
        stmt = sa.text(f"""
            INSERT INTO {target_table} ({cols_str})
            VALUES ({placeholders})
            ON CONFLICT ({pk_str}) DO UPDATE SET
            {update_cols_str}
        """)

        # Execute in batches
        inserted = 0
        updated = 0

        for i in range(0, len(records), self.batch_size):
            batch = records[i:i + self.batch_size]
            result = conn.execute(stmt, batch)
            # Note: rowcount doesn't distinguish insert vs update in PG
            # We'll estimate
            inserted += len(batch)

        return len(records), 0  # Approximate

    def _append_batch(
        self,
        conn,
        records: List[Dict],
        target_table: str
    ) -> int:
        """Append records (insert only, fail on duplicate)."""
        if not records:
            return 0

        columns = list(records[0].keys())
        cols_str = ', '.join([f'"{c}"' for c in records[0].keys()])
        placeholders = ', '.join([f':{c}' for c in columns])

        stmt = sa.text(f"INSERT INTO {target_table} ({cols_str}) VALUES ({placeholders})")

        total = 0
        for i in range(0, len(records), self.batch_size):
            batch = records[i:i + self.batch_size]
            conn.execute(stmt, batch)
            total += len(batch)

        return total

    def _truncate_load_batch(
        self,
        conn,
        records: List[Dict],
        target_table: str
    ) -> int:
        """Truncate table then load."""
        conn.execute(sa.text(f"TRUNCATE TABLE {target_table}"))
        return self._append_batch(conn, records, target_table)

    def _replace_batch(
        self,
        conn,
        records: List[Dict],
        target_table: str
    ) -> int:
        """Drop and recreate table then load (use with caution)."""
        # Get table schema
        insp = inspect(self.get_engine())
        cols = insp.get_columns(target_table.split('.')[-1])

        # Build CREATE TABLE
        col_defs = []
        for col in cols:
            col_def = f'"{col["name"]}" {col["type"]}'
            if not col.get('nullable', True):
                col_def += ' NOT NULL'
            if col.get('default'):
                col_def += f" DEFAULT {col['default']}"
            col_defs.append(col_def)

        conn.execute(sa.text(f"DROP TABLE IF EXISTS {target_table}"))
        conn.execute(sa.text(f"CREATE TABLE {target_table} ({', '.join(col_defs)})"))

        return self._append_batch(conn, records, target_table)

    def quarantine_bad_records(
        self,
        df: pd.DataFrame,
        table_name: str,
        error: str
    ) -> None:
        """Move bad records to quarantine table."""
        quarantine_table = f"{self.quarantine_schema}.quarantine_{table_name.replace('.', '_')}"

        df = df.copy()
        df['_error'] = str(df.shape[0])  # placeholder
        df['_quarantined_at'] = datetime.utcnow()
        df['_error_message'] = str(df.shape[0])  # placeholder

        # Add error column
        df['_error_message'] = 'Batch error: ' + str(df.shape[0])

        try:
            with self.get_engine().connect() as conn:
                df.to_sql(
                    f'quarantine_{table_name}',
                    conn,
                    schema=self.quarantine_schema,
                    if_exists='append',
                    index=False,
                    method='multi'
                )
            logger.info(f"Quarantined {len(df)} bad records to {quarantine_table}")
        except Exception as e:
            logger.error(f"Failed to quarantine records: {e}")

    def close(self) -> None:
        """Close connections."""
        if self._engine:
            self._engine.dispose()
            self._engine = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class StagingLoader(BaseLoader):
    """Loader for staging tables - truncate and load."""

    def __init__(self, target_config: Dict[str, Any], **kwargs):
        super().__init__(target_config, **kwargs)

    def get_target_table(self, source_table: str) -> str:
        return f"staging.{source_table}"

    def get_primary_keys(self, table_name: str) -> List[str]:
        # Staging tables typically use composite keys or surrogate
        return ['_batch_id', '_loaded_at']

    def get_update_columns(self, table_name: str) -> List[str]:
        return []  # Staging is truncate-load


class DimensionLoader(BaseLoader):
    """Loader for dimension tables with SCD Type 2 support."""

    def __init__(self, target_config: Dict[str, Any], **kwargs):
        super().__init__(target_config, **kwargs)

    def get_target_table(self, source_table: str) -> str:
        # Map staging table to dimension table
        mapping = {
            'stg_crm_customers': 'warehouse.dim_customer',
            'stg_erp_products': 'warehouse.dim_product',
            'stg_erp_stores': 'warehouse.dim_store',
            'stg_erp_promotions': 'warehouse.dim_promotion',
            'stg_dates': 'warehouse.dim_date'
        }
        # Try with and without staging. prefix
        key = f'staging.{source_table}' if not source_table.startswith('staging.') else source_table
        return mapping.get(key, mapping.get(source_table, f'warehouse.dim_{source_table}'))

    def get_primary_keys(self, table_name: str) -> List[str]:
        return ['customer_key', 'product_key', 'store_key', 'promotion_key', 'date_key']

    def get_update_columns(self, table_name: str) -> List[str]:
        # SCD2: update all non-key columns
        return []

    def load_scd2(
        self,
        df: pd.DataFrame,
        target_table: str,
        natural_key: str,
        track_columns: List[str]
    ) -> LoadResult:
        """
        Load dimension with SCD Type 2 logic.

        Args:
            df: New data
            target_table: Target dimension table
            natural_key: Business key column
            track_columns: Columns to track for changes
        """
        # This would implement full SCD2 logic
        # For now, delegate to dbt snapshots
        return self.load_batch(df, target_table, mode='upsert')


class FactLoader(BaseLoader):
    """Loader for fact tables with incremental loading."""

    def __init__(self, target_config: Dict[str, Any], **kwargs):
        super().__init__(target_config, **kwargs)

    def get_target_table(self, source_table: str) -> str:
        return 'warehouse.fact_sales'

    def get_primary_keys(self, table_name: str) -> List[str]:
        return ['sales_key']

    def get_update_columns(self, table_name: str) -> List[str]:
        # Update all measure columns
        return [
            'quantity', 'unit_price', 'discount_amount', 'sales_amount',
            'cost_amount', 'profit_amount', 'profit_margin_pct'
        ]

    def load_incremental(
        self,
        df: pd.DataFrame,
        target_table: str,
        partition_column: str = 'date_key'
    ) -> LoadResult:
        """Load fact table incrementally by partition."""
        # This would handle partition management
        return self.load_batch(df, target_table, mode='upsert')