"""
Fact Table Loader - Incremental/Partition loading for fact tables
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union
from contextlib import contextmanager

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


@dataclass
class FactConfig:
    """Configuration for a fact table."""
    name: str
    partition_column: str
    surrogate_key: str
    natural_keys: List[str] = field(default_factory=list)
    measure_columns: List[str] = field(default_factory=list)
    dimension_keys: List[str] = field(default_factory=list)


class FactLoader:
    """Load fact tables with incremental/partition loading."""

    # Fact table configurations
    FACT_CONFIGS = {
        'fact_sales': FactConfig(
            name='fact_sales',
            partition_column='date_key',
            surrogate_key='sales_key',
            natural_keys=['transaction_number', 'line_number'],
            measure_columns=[
                'quantity', 'unit_price', 'discount_amount', 'sales_amount',
                'cost_amount', 'profit_amount', 'profit_margin_pct'
            ],
            dimension_keys=[
                'customer_key', 'product_key', 'store_key',
                'promotion_key', 'date_key'
            ]
        )
    }

    def __init__(
        self,
        target_config: Dict[str, Any],
        batch_size: int = 5000
    ):
        """
        Initialize the fact loader.

        Args:
            target_config: Target database configuration
            batch_size: Number of records per batch
        """
        self.target_config = target_config
        self.batch_size = batch_size
        self._engine: Optional[Engine] = None

    @property
    def engine(self) -> Engine:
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

    def load_incremental(
        self,
        df: pd.DataFrame,
        target_table: str,
        partition_column: str = 'date_key'
    ) -> Dict[str, Any]:
        """
        Load fact table incrementally by partition.

        For partitioned tables, this can:
        1. Truncate specific partitions before loading
        2. Use upsert for late-arriving data
        3. Handle surrogate key generation
        """
        table_base = target_table.split('.')[-1]
        config = self.FACT_CONFIGS.get(table_base, FactConfig(
            name=target_table,
            partition_column=partition_column,
            surrogate_key='id'
        ))

        sk = config.surrogate_key
        nk = config.natural_keys if config.natural_keys else [config.surrogate_key]
        partition_col = config.partition_column

        logger.info(f"Loading incremental fact {target_table} partitioned by {partition_col}")

        started_at = datetime.utcnow()
        self.new_batch()

        if df.empty:
            return self._empty_result(target_table, started_at)

        try:
            with self.engine.connect() as conn:
                trans = conn.begin()
                try:
                    # Get partitions in the incoming data
                    partitions = df[partition_col].unique().tolist()
                    logger.info(f"Partitions to load: {partitions}")

                    # Get next surrogate key
                    seq_query = sa.text(f"""
                        SELECT COALESCE(MAX("{config.surrogate_key}"), 0) + 1 as next_val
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
                    update_cols = config.measure_columns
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

                    # Update partition statistics
                    self._update_partition_stats(conn, target_table, partitions, partition_col)

                    trans.commit()

                    completed_at = datetime.utcnow()
                    return {
                        'target_table': target_table,
                        'records_loaded': total,
                        'records_updated': 0,  # Hard to track in upsert
                        'records_inserted': total,
                        'records_failed': 0,
                        'batch_id': self.batch_id,
                        'started_at': started_at,
                        'completed_at': completed_at,
                        'success': True,
                        'metadata': {
                            'load_mode': 'incremental',
                            'partition_column': partition_col,
                            'partitions': partitions
                        }
                    }

                except Exception as e:
                    trans.rollback()
                    logger.error(f"Incremental fact load failed for {target_table}: {e}")
                    return {
                        'target_table': target_table,
                        'records_loaded': 0,
                        'records_failed': len(df),
                        'batch_id': self.batch_id,
                        'started_at': started_at,
                        'completed_at': datetime.utcnow(),
                        'success': False,
                        'error_message': str(e)
                    }

        except Exception as e:
            logger.error(f"Fact load failed for {target_table}: {e}")
            return {
                'target_table': target_table,
                'records_loaded': 0,
                'records_failed': len(df),
                'batch_id': self.batch_id,
                'started_at': started_at,
                'completed_at': datetime.utcnow(),
                'success': False,
                'error_message': str(e)
            }

    def _empty_result(self, target_table: str, started_at: datetime) -> Dict[str, Any]:
        """Return result for empty DataFrame."""
        return {
            'target_table': target_table,
            'records_loaded': 0,
            'records_updated': 0,
            'records_inserted': 0,
            'records_failed': 0,
            'batch_id': self.batch_id,
            'started_at': started_at,
            'completed_at': datetime.utcnow(),
            'success': True,
            'metadata': {'load_mode': 'incremental'}
        }

    def load_partition_refresh(
        self,
        df: pd.DataFrame,
        target_table: str,
        partition_column: str = 'date_key',
        partitions_to_refresh: Optional[List[Any]] = None
    ) -> Dict[str, Any]:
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
            return self._empty_result(target_table, started_at)

        try:
            with self.engine.connect() as conn:
                trans = conn.begin()
                try:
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
                    trans.rollback()
                    logger.error(f"Partition refresh failed for {target_table}: {e}")
                    return {
                        'target_table': target_table,
                        'records_loaded': 0,
                        'records_failed': len(df),
                        'error_message': str(e)
                    }

        except Exception as e:
            logger.error(f"Partition refresh failed for {target_table}: {e}")
            raise

    def _update_partition_stats(
        self,
        conn,
        target_table: str,
        partitions: List[Any],
        partition_column: str
    ) -> None:
        """Update partition statistics for query planner."""
        try:
            for partition in partitions:
                # Get partition name
                query = sa.text(f"""
                    SELECT c.relname
                    FROM pg_class c
                    JOIN pg_inherits i ON c.oid = i.inhrelid
                    JOIN pg_class p ON p.oid = i.inhparent
                    WHERE p.relname = '{target_table.split('.')[-1]}'
                    AND pg_get_expr(c.relpartbound, c.oid) LIKE '%%{partition}%%'
                """)
                result = conn.execute(query)
                partition_name = result.scalar()

                if partition_name:
                    # Analyze partition
                    conn.execute(sa.text(f"ANALYZE {partition_name};"))
                    logger.debug(f"Updated stats for partition: {partition_name}")
        except Exception as e:
            logger.warning(f"Could not update partition stats: {e}")

    # Batch management
    _batch_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def new_batch(self) -> None:
        """Start a new batch."""
        self._batch_id = str(uuid.uuid4())

    @property
    def batch_id(self) -> str:
        return self._batch_id

    def close(self) -> None:
        """Close connections."""
        if self._engine:
            self._engine.dispose()
            self._engine = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()