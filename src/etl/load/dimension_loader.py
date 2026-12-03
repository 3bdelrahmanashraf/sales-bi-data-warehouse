"""
Dimension Loader - SCD Type 2 implementation for dimension tables
"""

import logging
import hashlib
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Set
from datetime import datetime
from dataclasses import dataclass

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


@dataclass
class DimensionConfig:
    """Configuration for a dimension table."""
    name: str
    natural_key: str
    track_columns: List[str]
    surrogate_key: str
    valid_from_col: str = 'valid_from'
    valid_to_col: str = 'valid_to'
    current_flag_col: str = 'is_current'


class DimensionLoader:
    """Load dimension tables with SCD Type 2 support."""

    # Pre-defined dimension configurations
    DIMENSION_CONFIGS = {
        'dim_customer': DimensionConfig(
            name='dim_customer',
            natural_key='customer_id',
            track_columns=['first_name', 'last_name', 'email', 'phone', 'city', 'state', 'country', 'segment', 'tier', 'acquisition_channel'],
            surrogate_key='customer_key'
        ),
        'dim_product': DimensionConfig(
            name='dim_product',
            natural_key='product_id',
            track_columns=['product_name', 'category', 'subcategory', 'brand', 'unit_cost', 'unit_price', 'is_active'],
            surrogate_key='product_key'
        ),
        'dim_store': DimensionConfig(
            name='dim_store',
            natural_key='store_id',
            track_columns=['store_name', 'region', 'country', 'city', 'manager', 'address', 'store_type'],
            surrogate_key='store_key'
        ),
        'dim_promotion': DimensionConfig(
            name='dim_promotion',
            natural_key='promotion_id',
            track_columns=['promotion_name', 'promotion_type', 'discount_percent', 'discount_amount', 'start_date', 'end_date', 'is_active'],
            surrogate_key='promotion_key'
        )
    }

    def __init__(
        self,
        target_config: Dict[str, Any],
        batch_size: int = 5000
    ):
        """
        Initialize the dimension loader.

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

    def load_dimension(
        self,
        df: pd.DataFrame,
        dimension_name: str,
        incremental: bool = True
    ) -> Dict[str, Any]:
        """
        Load dimension data with SCD Type 2 logic.

        Args:
            df: DataFrame with new/updated dimension data
            dimension_name: Name of dimension (must match DIMENSION_CONFIGS)
            incremental: Whether to do incremental load

        Returns:
            Dictionary with load statistics
        """
        config = self.DIMENSION_CONFIGS.get(dimension_name)
        if not config:
            raise ValueError(f"Unknown dimension: {dimension_name}")

        logger.info(f"Loading dimension {dimension_name} with {len(df)} records")

        started_at = datetime.utcnow()
        records_processed = 0
        records_inserted = 0
        records_updated = 0

        try:
            with self.engine.connect() as conn:
                trans = conn.begin()
                try:
                    # Get existing active records
                    existing_df = self._get_current_records(conn, config)

                    # Compare and determine changes
                    inserts, updates = self._compute_scd2_changes(
                        df, existing_df, config
                    )

                    # Expire changed records
                    if updates:
                        self._expire_records(conn, config, updates)

                    # Insert new records
                    all_inserts = pd.concat([inserts, updates], ignore_index=True) if updates else inserts
                    inserted = self._insert_records(conn, config, all_inserts)
                    records_inserted = inserted
                    records_processed = len(df)

                    trans.commit()
                    logger.info(f"Dimension {dimension_name} loaded: {records_inserted} inserted, {records_updated} updated")

                except Exception as e:
                    trans.rollback()
                    logger.error(f"Dimension load failed for {dimension_name}: {e}")
                    raise

        except Exception as e:
            logger.error(f"Dimension load failed for {dimension_name}: {e}")
            raise

        return {
            'dimension': dimension_name,
            'records_processed': records_processed,
            'records_inserted': records_inserted,
            'records_updated': records_updated,
            'duration_seconds': (datetime.utcnow() - started_at).total_seconds()
        }

    def _get_current_records(
        self,
        conn,
        config: DimensionConfig
    ) -> pd.DataFrame:
        """Get current active records from dimension table."""
        cols = [config.surrogate_key, config.natural_key] + config.track_columns
        cols_str = ', '.join([f'"{c}"' for c in cols])

        query = text(f"""
            SELECT {cols_str}
            FROM warehouse.{config.name}
            WHERE "{config.current_flag_col}" = true
        """)

        result = conn.execute(query)
        return pd.DataFrame(result.fetchall(), columns=result.keys())

    def _compute_scd2_changes(
        self,
        new_df: pd.DataFrame,
        current_df: pd.DataFrame,
        config: DimensionConfig
    ) -> tuple:
        """
        Compare new data with current to find inserts and updates.

        Returns:
            Tuple of (inserts_df, updates_df)
        """
        if current_df.empty:
            # All new records are inserts
            new_df = new_df.copy()
            new_df[config.surrogate_key] = None
            new_df[config.valid_from_col] = datetime.utcnow()
            new_df[config.valid_to_col] = None
            new_df[config.current_flag_col] = True
            return new_df, pd.DataFrame()

        # Merge on natural key
        merged = new_df.merge(
            current_df,
            on=config.natural_key,
            how='outer',
            indicator=True,
            suffixes=('_new', '_old')
        )

        # New records (only in new data)
        inserts = merged[merged['_merge'] == 'left_only'].copy()
        insert_cols = [c for c in new_df.columns]
        inserts = inserts[insert_cols]
        inserts[config.surrogate_key] = None
        inserts[config.valid_from_col] = datetime.utcnow()
        inserts[config.valid_to_col] = None
        inserts[config.current_flag_col] = True

        # Existing records - check for changes
        existing = merged[merged['_merge'] == 'both'].copy()

        if config.track_columns:
            changes = []
            for col in config.track_columns:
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
            unchanged = existing[~combined_mask] if 'combined_mask' in locals() else existing
        else:
            changed = pd.DataFrame()
            unchanged = existing

        # Prepare updates (changed records - will expire old, insert new)
        updates = pd.DataFrame()
        if not changed.empty:
            update_cols = [c for c in new_df.columns]
            for col in config.track_columns:
                new_col = f'{col}_new'
                if new_col in changed.columns:
                    changed[col] = changed[new_col]
            updates = changed[update_cols].copy()
            updates[config.surrogate_key] = None
            updates[config.valid_from_col] = datetime.utcnow()
            updates[config.valid_to_col] = None
            updates[config.current_flag_col] = True

        return inserts, updates

    def _expire_records(
        self,
        conn,
        config: DimensionConfig,
        updates: pd.DataFrame
    ) -> int:
        """Expire old records for changed natural keys."""
        if updates.empty:
            return 0

        nk_values = updates[config.natural_key].tolist()
        placeholders = ', '.join([f':nk_{i}' for i in range(len(nk_values))])

        stmt = text(f"""
            UPDATE warehouse.{config.name}
            SET "{config.valid_to_col}" = :end_date,
                "{config.current_flag_col}" = false
            WHERE "{config.natural_key}" IN ({placeholders})
            AND "{config.current_flag_col}" = true
        """)

        params = {'end_date': datetime.utcnow()}
        for i, val in enumerate(nk_values):
            params[f'nk_{i}'] = val

        result = conn.execute(stmt, params)
        logger.info(f"Expired {result.rowcount} records in {config.name}")
        return result.rowcount

    def _insert_records(
        self,
        conn,
        config: DimensionConfig,
        df: pd.DataFrame
    ) -> int:
        """Insert new records with surrogate key generation."""
        if df.empty:
            return 0

        # Get next surrogate key value
        seq_query = text(f"""
            SELECT COALESCE(MAX("{config.surrogate_key}"), 0) + 1 as next_val
            FROM warehouse.{config.name}
        """)
        result = conn.execute(seq_query)
        next_val = result.scalar() or 1

        # Assign surrogate keys
        df = df.copy()
        df[config.surrogate_key] = range(next_val, next_val + len(df))

        # Insert records
        records = df.to_dict('records')
        columns = list(df.columns)
        cols_str = ', '.join([f'"{c}"' for c in columns])
        placeholders = ', '.join([f':{c}' for c in columns])

        stmt = text(f"INSERT INTO warehouse.{config.name} ({cols_str}) VALUES ({placeholders})")

        total = 0
        for i in range(0, len(records), self.batch_size):
            batch = records[i:i + self.batch_size]
            conn.execute(stmt, batch)
            total += len(batch)

        logger.info(f"Inserted {total} records into {config.name}")
        return total

    def load_date_dimension(
        self,
        df: pd.DataFrame,
        target_table: str = 'dim_date'
    ) -> Dict[str, Any]:
        """Load date dimension - simple upsert (no SCD2)."""
        config = DimensionConfig(
            name=target_table,
            natural_key='date_key',
            track_columns=['date_value', 'year', 'month', 'quarter', 'day_of_month',
                          'day_of_week', 'day_of_week_monday', 'week_of_year',
                          'days_in_month', 'is_weekend', 'month_name', 'month_name_short',
                          'season', 'fiscal_year', 'fiscal_month', 'is_month_start',
                          'is_month_end', 'is_quarter_start', 'is_quarter_end',
                          'is_holiday'],
            surrogate_key='date_key'
        )

        return self.load_dimension(df, target_table, incremental=False)

    def close(self) -> None:
        """Close connections."""
        if self._engine:
            self._engine.dispose()
            self._engine = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()