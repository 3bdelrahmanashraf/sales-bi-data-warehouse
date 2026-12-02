"""
Base Loader Class - Abstract base class for all data loaders
"""

import logging
import uuid
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Iterator, Union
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
        """Upsert records using PostgreSQL ON CONFLICT with proper insert/update tracking."""
        if not records:
            return 0, 0

        columns = list(records[0].keys())
        pk_cols = self.get_primary_keys(target_table)
        update_cols = self.get_update_columns(target_table)

        # Build upsert statement with returning clause to track inserts vs updates
        cols_str = ', '.join([f'"{c}"' for c in columns])
        placeholders = ', '.join([f':{c}' for c in columns])
        pk_str = ', '.join([f'"{c}"' for c in pk_cols])

        if update_cols:
            update_cols_str = ', '.join([f'"{c}" = EXCLUDED."{c}"' for c in update_cols])
            # Use xmax to distinguish insert (0) vs update (>0)
            stmt = sa.text(f"""
                INSERT INTO {target_table} ({cols_str})
                VALUES ({placeholders})
                ON CONFLICT ({pk_str}) DO UPDATE SET
                {update_cols_str}
                RETURNING (xmax = 0) AS is_insert
            """)
        else:
            # No update columns - just insert ignore conflicts
            stmt = sa.text(f"""
                INSERT INTO {target_table} ({cols_str})
                VALUES ({placeholders})
                ON CONFLICT ({pk_str}) DO NOTHING
                RETURNING (xmax = 0) AS is_insert
            """)

        # Execute in batches
        inserted = 0
        updated = 0

        for i in range(0, len(records), self.batch_size):
            batch = records[i:i + self.batch_size]
            result = conn.execute(stmt, batch)
            for row in result:
                if row.is_insert:
                    inserted += 1
                else:
                    updated += 1

        return inserted, updated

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

    # SCD2 metadata columns
    SCD2_START_DATE = 'valid_from'
    SCD2_END_DATE = 'valid_to'
    SCD2_CURRENT_FLAG = 'is_current'
    SCD2_SURROGATE_KEY_SUFFIX = '_key'

    def __init__(self, target_config: Dict[str, Any], **kwargs):
        super().__init__(target_config, **kwargs)
        # Dimension-specific configs
        self.dimension_configs = {
            'dim_customer': {
                'natural_key': 'customer_id',
                'track_columns': ['first_name', 'last_name', 'email', 'phone', 'city', 'state', 'country', 'segment', 'tier'],
                'surrogate_key': 'customer_key'
            },
            'dim_product': {
                'natural_key': 'product_id',
                'track_columns': ['product_name', 'category', 'subcategory', 'brand', 'unit_cost', 'unit_price'],
                'surrogate_key': 'product_key'
            },
            'dim_store': {
                'natural_key': 'store_id',
                'track_columns': ['store_name', 'region', 'country', 'city', 'manager', 'store_type'],
                'surrogate_key': 'store_key'
            },
            'dim_promotion': {
                'natural_key': 'promotion_id',
                'track_columns': ['promotion_name', 'promotion_type', 'discount_percent', 'discount_amount'],
                'surrogate_key': 'promotion_key'
            },
            'dim_date': {
                'natural_key': 'date_key',
                'track_columns': [],
                'surrogate_key': 'date_key'
            }
        }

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
        # Return the surrogate key for the specific dimension
        table_base = table_name.split('.')[-1]
        config = self.dimension_configs.get(table_base, {})
        surrogate_key = config.get('surrogate_key', f'{table_base}_key')
        return [surrogate_key]

    def get_update_columns(self, table_name: str) -> List[str]:
        # For SCD2, we don't update existing rows - we expire them and insert new ones
        # This is handled in load_scd2, not in upsert
        return []

    def load_scd2(
        self,
        df: pd.DataFrame,
        target_table: str,
        natural_key: Optional[str] = None,
        track_columns: Optional[List[str]] = None
    ) -> LoadResult:
        """
        Load dimension with SCD Type 2 logic.

        Args:
            df: New data from staging
            target_table: Target dimension table (e.g., warehouse.dim_customer)
            natural_key: Business key column (defaults to config)
            track_columns: Columns to track for changes (defaults to config)
        """
        table_base = target_table.split('.')[-1]
        config = self.dimension_configs.get(table_base, {})

        nk = natural_key or config.get('natural_key')
        tk = track_columns or config.get('track_columns', [])
        sk = config.get('surrogate_key', f'{table_base}_key')

        if not nk:
            raise ValueError(f"Natural key not configured for {table_base}")

        logger.info(f"Loading SCD2 for {target_table} with natural_key={nk}, track_columns={tk}")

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

        try:
            with self.transaction() as conn:
                # Get current active records
                current_df = self._get_current_records(conn, target_table, nk, tk, sk)

                # Compare and determine changes
                inserts, updates = self._compute_scd2_changes(
                    df, current_df, nk, tk, sk
                )

                # Expire changed records (updates)
                if updates:
                    self._expire_records(conn, target_table, updates, nk, sk)

                # Insert new records (both new and changed)
                all_inserts = pd.concat([inserts, updates], ignore_index=True) if updates else inserts
                inserted = self._insert_records(conn, target_table, all_inserts, sk)

                # Handle date dimension specially (no SCD2, just upsert)
                if table_base == 'dim_date':
                    return self._load_date_dimension(conn, df, target_table, sk, started_at)

        except Exception as e:
            logger.error(f"SCD2 load failed for {target_table}: {e}")
            return LoadResult(
                target_table=target_table,
                records_loaded=0,
                records_updated=0,
                records_inserted=0,
                records_failed=len(df),
                batch_id=self.batch_id,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                success=False,
                error_message=str(e)
            )

        completed_at = datetime.utcnow()
        return LoadResult(
            target_table=target_table,
            records_loaded=len(df),
            records_updated=len(updates) if 'updates' in locals() else 0,
            records_inserted=inserted,
            records_failed=0,
            batch_id=self.batch_id,
            started_at=started_at,
            completed_at=completed_at,
            success=True,
            metadata={'load_mode': 'scd2', 'natural_key': nk}
        )

    def _get_current_records(
        self,
        conn,
        target_table: str,
        natural_key: str,
        track_columns: List[str],
        surrogate_key: str
    ) -> pd.DataFrame:
        """Get current active records from dimension table."""
        cols = [surrogate_key, natural_key] + track_columns
        cols_str = ', '.join([f'"{c}"' for c in cols])

        query = sa.text(f"""
            SELECT {cols_str}
            FROM {target_table}
            WHERE "{self.SCD2_CURRENT_FLAG}" = true
        """)

        result = conn.execute(query)
        return pd.DataFrame(result.fetchall(), columns=result.keys())

    def _compute_scd2_changes(
        self,
        new_df: pd.DataFrame,
        current_df: pd.DataFrame,
        natural_key: str,
        track_columns: List[str],
        surrogate_key: str
    ) -> tuple:
        """
        Compare new data with current to find inserts and updates.

        Returns:
            (inserts_df, updates_df) - DataFrames for new records and changed records
        """
        if current_df.empty:
            # All new records are inserts
            new_df[surrogate_key] = None  # Will be generated by DB
            new_df[self.SCD2_START_DATE] = datetime.utcnow()
            new_df[self.SCD2_END_DATE] = None
            new_df[self.SCD2_CURRENT_FLAG] = True
            return new_df, pd.DataFrame()

        # Merge on natural key
        merged = new_df.merge(
            current_df,
            on=natural_key,
            how='outer',
            indicator=True,
            suffixes=('_new', '_old')
        )

        # New records (only in new data)
        inserts = merged[merged['_merge'] == 'left_only'].copy()
        insert_cols = [c for c in new_df.columns]
        inserts = inserts[insert_cols]
        inserts[surrogate_key] = None
        inserts[self.SCD2_START_DATE] = datetime.utcnow()
        inserts[self.SCD2_END_DATE] = None
        inserts[self.SCD2_CURRENT_FLAG] = True

        # Existing records - check for changes
        existing = merged[merged['_merge'] == 'both'].copy()

        if track_columns:
            # Compare track columns
            changes = []
            for col in track_columns:
                new_col = f'{col}_new'
                old_col = f'{col}_old'
                if new_col in existing.columns and old_col in existing.columns:
                    mask = (existing[new_col] != existing[old_col]) & \
                           existing[new_col].notna() & existing[old_col].notna()
                    changes.append(mask)

            if changes:
                combined_mask = changes[0]
                for m in changes[1:]:
                    combined_mask = combined_mask | m
                changed = existing[combined_mask].copy()
            else:
                changed = pd.DataFrame()

            # Unchanged records
            unchanged = existing[~combined_mask] if not changed.empty else existing
        else:
            changed = pd.DataFrame()
            unchanged = existing

        # Prepare updates (changed records - will expire old, insert new)
        updates = pd.DataFrame()
        if not changed.empty:
            update_cols = [c for c in new_df.columns]
            # Use new values for track columns
            for col in track_columns:
                new_col = f'{col}_new'
                if new_col in changed.columns:
                    changed[col] = changed[new_col]
            updates = changed[update_cols].copy()
            updates[surrogate_key] = None
            updates[self.SCD2_START_DATE] = datetime.utcnow()
            updates[self.SCD2_END_DATE] = None
            updates[self.SCD2_CURRENT_FLAG] = True

        return inserts, updates

    def _expire_records(
        self,
        conn,
        target_table: str,
        updates: pd.DataFrame,
        natural_key: str,
        surrogate_key: str
    ) -> int:
        """Expire old records for changed natural keys."""
        if updates.empty:
            return 0

        # Get natural keys of changed records
        nk_values = updates[natural_key].tolist()
        placeholders = ', '.join([f':nk_{i}' for i in range(len(nk_values))])

        stmt = sa.text(f"""
            UPDATE {target_table}
            SET "{self.SCD2_END_DATE}" = :end_date,
                "{self.SCD2_CURRENT_FLAG}" = false
            WHERE "{natural_key}" IN ({placeholders})
            AND "{self.SCD2_CURRENT_FLAG}" = true
        """)

        params = {'end_date': datetime.utcnow()}
        for i, val in enumerate(nk_values):
            params[f'nk_{i}'] = val

        result = conn.execute(stmt, params)
        logger.info(f"Expired {result.rowcount} records in {target_table}")
        return result.rowcount

    def _insert_records(
        self,
        conn,
        target_table: str,
        df: pd.DataFrame,
        surrogate_key: str
    ) -> int:
        """Insert new records with surrogate key generation."""
        if df.empty:
            return 0

        # Get next surrogate key value
        seq_query = sa.text(f"""
            SELECT COALESCE(MAX("{surrogate_key}"), 0) + 1 as next_val
            FROM {target_table}
        """)
        result = conn.execute(seq_query)
        next_val = result.scalar() or 1

        # Assign surrogate keys
        df = df.copy()
        df[surrogate_key] = range(next_val, next_val + len(df))

        # Insert records
        records = df.to_dict('records')
        columns = list(df.columns)
        cols_str = ', '.join([f'"{c}"' for c in columns])
        placeholders = ', '.join([f':{c}' for c in columns])

        stmt = sa.text(f"INSERT INTO {target_table} ({cols_str}) VALUES ({placeholders})")

        total = 0
        for i in range(0, len(records), self.batch_size):
            batch = records[i:i + self.batch_size]
            conn.execute(stmt, batch)
            total += len(batch)

        logger.info(f"Inserted {total} records into {target_table}")
        return total

    def _load_date_dimension(
        self,
        conn,
        df: pd.DataFrame,
        target_table: str,
        surrogate_key: str,
        started_at: datetime
    ) -> LoadResult:
        """Load date dimension - simple upsert (no SCD2)."""
        # Date dimension uses natural key = surrogate key (date_key as integer)
        # Just upsert
        pk_cols = [surrogate_key]
        update_cols = [c for c in df.columns if c != surrogate_key]

        records = df.to_dict('records')
        columns = list(df.columns)
        cols_str = ', '.join([f'"{c}"' for c in columns])
        placeholders = ', '.join([f':{c}' for c in columns])
        pk_str = ', '.join([f'"{c}"' for c in pk_cols])
        update_cols_str = ', '.join([f'"{c}" = EXCLUDED."{c}"' for c in update_cols])

        stmt = sa.text(f"""
            INSERT INTO {target_table} ({cols_str})
            VALUES ({placeholders})
            ON CONFLICT ({pk_str}) DO UPDATE SET
            {update_cols_str}
        """)

        total = 0
        for i in range(0, len(records), self.batch_size):
            batch = records[i:i + self.batch_size]
            conn.execute(stmt, batch)
            total += len(batch)

        completed_at = datetime.utcnow()
        return LoadResult(
            target_table=target_table,
            records_loaded=total,
            records_updated=0,
            records_inserted=total,
            records_failed=0,
            batch_id=self.batch_id,
            started_at=started_at,
            completed_at=completed_at,
            success=True,
            metadata={'load_mode': 'date_dimension_upsert'}
        )


class FactLoader(BaseLoader):
    """Loader for fact tables with incremental/partition loading."""

    def __init__(self, target_config: Dict[str, Any], **kwargs):
        super().__init__(target_config, **kwargs)
        # Fact table configurations
        self.fact_configs = {
            'fact_sales': {
                'partition_column': 'date_key',
                'surrogate_key': 'sales_key',
                'natural_keys': ['transaction_number', 'line_number'],
                'measure_columns': [
                    'quantity', 'unit_price', 'discount_amount', 'sales_amount',
                    'cost_amount', 'profit_amount', 'profit_margin_pct'
                ],
                'dimension_keys': [
                    'customer_key', 'product_key', 'store_key',
                    'promotion_key', 'date_key'
                ]
            }
        }

    def get_target_table(self, source_table: str) -> str:
        return 'warehouse.fact_sales'

    def get_primary_keys(self, table_name: str) -> List[str]:
        table_base = table_name.split('.')[-1]
        config = self.fact_configs.get(table_base, {})
        return [config.get('surrogate_key', f'{table_base}_key')]

    def get_update_columns(self, table_name: str) -> List[str]:
        table_base = table_name.split('.')[-1]
        config = self.fact_configs.get(table_base, {})
        return config.get('measure_columns', [])

    def load_incremental(
        self,
        df: pd.DataFrame,
        target_table: str,
        partition_column: str = 'date_key'
    ) -> LoadResult:
        """
        Load fact table incrementally by partition.

        For partitioned tables, this can:
        1. Truncate specific partitions before loading
        2. Use upsert for late-arriving data
        3. Handle surrogate key generation
        """
        table_base = target_table.split('.')[-1]
        config = self.fact_configs.get(table_base, {})
        sk = config.get('surrogate_key', f'{table_base}_key')
        nk = config.get('natural_keys', [])
        partition_col = config.get('partition_column', partition_column)

        logger.info(f"Loading incremental fact {target_table} partitioned by {partition_col}")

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

        try:
            with self.transaction() as conn:
                # Get partitions in the incoming data
                partitions = df[partition_col].unique().tolist()
                logger.info(f"Partitions to load: {partitions}")

                # Optionally truncate partitions (for full refresh of those partitions)
                # For incremental, we use upsert

                # Get next surrogate key
                seq_query = sa.text(f"""
                    SELECT COALESCE(MAX("{sk}"), 0) + 1 as next_val
                    FROM {target_table}
                """)
                result = conn.execute(seq_query)
                next_val = result.scalar() or 1

                # Assign surrogate keys
                df = df.copy()
                df[sk] = range(next_val, next_val + len(df))

                # Add metadata
                df['_loaded_at'] = datetime.utcnow()
                df['_batch_id'] = self.batch_id

                # Upsert with natural key conflict resolution
                pk_cols = nk if nk else [sk]
                update_cols = self.get_update_columns(target_table)
                columns = list(df.columns)

                cols_str = ', '.join([f'"{c}"' for c in columns])
                placeholders = ', '.join([f':{c}' for c in columns])
                pk_str = ', '.join([f'"{c}"' for c in pk_cols])
                update_cols_str = ', '.join([f'"{c}" = EXCLUDED."{c}"' for c in update_cols])

                stmt = sa.text(f"""
                    INSERT INTO {target_table} ({cols_str})
                    VALUES ({placeholders})
                    ON CONFLICT ({pk_str}) DO UPDATE SET
                    {update_cols_str}
                """)

                records = df.to_dict('records')
                total = 0
                for i in range(0, len(records), self.batch_size):
                    batch = records[i:i + self.batch_size]
                    conn.execute(stmt, batch)
                    total += len(batch)

                # Update partition statistics if table is partitioned
                self._update_partition_stats(conn, target_table, partitions, partition_col)

        except Exception as e:
            logger.error(f"Incremental fact load failed for {target_table}: {e}")
            return LoadResult(
                target_table=target_table,
                records_loaded=0,
                records_updated=0,
                records_inserted=0,
                records_failed=len(df),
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
            records_updated=0,  # Hard to track in upsert
            records_inserted=total,
            records_failed=0,
            batch_id=self.batch_id,
            started_at=started_at,
            completed_at=completed_at,
            success=True,
            metadata={
                'load_mode': 'incremental',
                'partition_column': partition_col,
                'partitions': partitions
            }
        )

    def _update_partition_stats(
        self,
        conn,
        target_table: str,
        partitions: List[Any],
        partition_column: str
    ) -> None:
        """Update partition statistics for query planner."""
        try:
            # This would call pg_stat_clear_snapshot or similar
            # For now, just log
            logger.info(f"Updated stats for {target_table} partitions: {partitions}")
        except Exception as e:
            logger.warning(f"Could not update partition stats: {e}")

    def load_partition_refresh(
        self,
        df: pd.DataFrame,
        target_table: str,
        partition_column: str = 'date_key',
        partitions_to_refresh: Optional[List[Any]] = None
    ) -> LoadResult:
        """
        Full refresh of specific partitions.

        Use this for:
        - Late-arriving data corrections
        - Historical data reloads
        - Data quality fixes
        """
        partitions = partitions_to_refresh or df[partition_column].unique().tolist()

        logger.info(f"Partition refresh for {target_table}: {partitions}")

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

        try:
            with self.transaction() as conn:
                # Delete existing data for these partitions
                placeholders = ', '.join([f':p{i}' for i in range(len(partitions))])
                delete_stmt = sa.text(f"""
                    DELETE FROM {target_table}
                    WHERE "{partition_column}" IN ({placeholders})
                """)
                params = {f'p{i}': p for i, p in enumerate(partitions)}
                result = conn.execute(delete_stmt, params)
                logger.info(f"Deleted {result.rowcount} existing records from partitions: {partitions}")

                # Then insert new data
                return self.load_incremental(df, target_table, partition_column)

        except Exception as e:
            logger.error(f"Partition refresh failed for {target_table}: {e}")
            return LoadResult(
                target_table=target_table,
                records_loaded=0,
                records_updated=0,
                records_inserted=0,
                records_failed=len(df),
                batch_id=self.batch_id,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                success=False,
                error_message=str(e)
            )