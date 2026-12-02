"""
Change Data Capture (CDC) Support for ETL Pipeline

Provides:
- Multiple CDC sources (trigger-based, log-based, timestamp-based)
- CDC event processing
- Incremental load with watermarks
- Schema evolution handling
- CDC pipeline orchestration
"""

import hashlib
import json
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Callable, Iterator, Union
import logging

from ..monitoring.logging_config import get_logger
from ..monitoring.metrics import get_metrics
from ..errors.handling import RetryPolicy, CircuitBreaker, get_circuit_breaker

logger = get_logger(__name__)


class CDCSourceType(Enum):
    """Types of CDC sources."""
    TIMESTAMP = 'timestamp'           # Timestamp-based (updated_at)
    TRIGGER = 'trigger'               # Database triggers
    LOG_BASED = 'log_based'           # Transaction log (Debezium, etc.)
    SNAPSHOT = 'snapshot'             # Full snapshot comparison
    HYBRID = 'hybrid'                 # Combination


class CDCOperation(Enum):
    """CDC operation types."""
    INSERT = 'I'
    UPDATE = 'U'
    DELETE = 'D'
    TRUNCATE = 'T'
    SCHEMA_CHANGE = 'S'


@dataclass
class CDCEvent:
    """Single CDC event."""
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    source_table: str = ''
    operation: CDCOperation = CDCOperation.INSERT
    timestamp: datetime = field(default_factory=datetime.utcnow)
    before_image: Dict[str, Any] = field(default_factory=dict)  # For UPDATE/DELETE
    after_image: Dict[str, Any] = field(default_factory=dict)   # For INSERT/UPDATE
    primary_key: Dict[str, Any] = field(default_factory=dict)
    schema: Dict[str, str] = field(default_factory=dict)  # column -> type
    metadata: Dict[str, Any] = field(default_factory=dict)
    watermark: Optional[str] = None  # For ordering
    transaction_id: Optional[str] = None
    lsn: Optional[str] = None  # Log Sequence Number

    def get_pk_value(self) -> str:
        """Get primary key as string for deduplication."""
        pk_parts = [f"{k}={v}" for k, v in sorted(self.primary_key.items())]
        return "|".join(pk_parts)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'event_id': self.event_id,
            'source_table': self.source_table,
            'operation': self.operation.value,
            'timestamp': self.timestamp.isoformat(),
            'before_image': self.before_image,
            'after_image': self.after_image,
            'primary_key': self.primary_key,
            'schema': self.schema,
            'metadata': self.metadata,
            'watermark': self.watermark,
            'transaction_id': self.transaction_id,
            'lsn': self.lsn
        }


@dataclass
class Watermark:
    """Watermark for CDC event ordering."""
    source: str
    table: str
    value: str  # Can be timestamp, LSN, sequence number
    event_time: datetime = field(default_factory=datetime.utcnow)
    processed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            'source': self.source,
            'table': self.table,
            'value': self.value,
            'event_time': self.event_time.isoformat(),
            'processed': self.processed
        }


class CDCSource(ABC):
    """Abstract CDC source."""

    def __init__(self, name: str, source_type: CDCSourceType):
        self.name = name
        self.source_type = source_type
        self._watermark: Optional[Watermark] = None
        self._lock = threading.Lock()

    @abstractmethod
    def fetch_changes(
        self,
        since_watermark: Optional[Watermark] = None,
        limit: int = 10000
    ) -> Iterator[CDCEvent]:
        """Fetch CDC events since watermark."""
        pass

    @abstractmethod
    def get_current_watermark(self) -> Watermark:
        """Get current watermark position."""
        pass

    @abstractmethod
    def validate_connection(self) -> bool:
        """Validate source connection."""
        pass

    def update_watermark(self, watermark: Watermark) -> None:
        """Update watermark."""
        with self._lock:
            self._watermark = watermark


class TimestampCDCSource(CDCSource):
    """Timestamp-based CDC source using updated_at column."""

    def __init__(
        self,
        name: str,
        connection_config: Dict[str, Any],
        table: str,
        timestamp_column: str = 'updated_at',
        primary_key: List[str] = None,
        batch_size: int = 10000
    ):
        super().__init__(name, CDCSourceType.TIMESTAMP)
        self.connection_config = connection_config
        self.table = table
        self.timestamp_column = timestamp_column
        self.primary_key = primary_key or ['id']
        self.batch_size = batch_size
        self._engine = None

    def _get_engine(self):
        """Get database engine."""
        if self._engine is None:
            from sqlalchemy import create_engine
            url = (
                f"postgresql+psycopg2://{self.connection_config['username']}:"
                f"{self.connection_config['password']}@{self.connection_config['host']}:"
                f"{self.connection_config['port']}/{self.connection_config['database']}"
            )
            self._engine = create_engine(url)
        return self._engine

    def fetch_changes(
        self,
        since_watermark: Optional[Watermark] = None,
        limit: int = 10000
    ) -> Iterator[CDCEvent]:
        """Fetch changes since last watermark."""
        from sqlalchemy import text

        engine = self._get_engine()

        since_value = since_watermark.value if since_watermark else '1970-01-01'

        query = text(f"""
            SELECT *,
                   {self.timestamp_column} as _cdc_timestamp,
                   CASE
                       WHEN ctid = (SELECT ctid FROM {self.table} t2
                                    WHERE t2.{self.primary_key[0]} = {self.table}.{self.primary_key[0]}
                                    ORDER BY {self.timestamp_column} DESC LIMIT 1)
                       THEN 'I'
                       ELSE 'U'
                   END as _cdc_operation
            FROM {self.table}
            WHERE {self.timestamp_column} > :since_ts
            ORDER BY {self.timestamp_column} ASC
            LIMIT :limit
        """)

        with engine.connect() as conn:
            result = conn.execute(query, {'since_ts': since_value, 'limit': limit})

            for row in result:
                row_dict = dict(row._mapping)
                operation = CDCOperation(row_dict.pop('_cdc_operation', 'U'))
                timestamp = row_dict.pop('_cdc_timestamp')

                pk = {k: row_dict[k] for k in self.primary_key if k in row_dict}

                yield CDCEvent(
                    source_table=self.table,
                    operation=operation,
                    timestamp=timestamp,
                    after_image=row_dict,
                    primary_key=pk,
                    watermark=str(timestamp),
                    metadata={'source_type': 'timestamp', 'cdc_source': self.name}
                )

    def get_current_watermark(self) -> Watermark:
        """Get current max timestamp."""
        from sqlalchemy import text

        engine = self._get_engine()
        query = text(f"SELECT max({self.timestamp_column}) as max_ts FROM {self.table}")

        with engine.connect() as conn:
            result = conn.execute(query).scalar()

        return Watermark(
            source=self.name,
            table=self.table,
            value=str(result) if result else '1970-01-01'
        )

    def validate_connection(self) -> bool:
        try:
            engine = self._get_engine()
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False


class LogBasedCDCSource(CDCSource):
    """Log-based CDC source (e.g., Debezium, pgoutput)."""

    def __init__(
        self,
        name: str,
        connection_config: Dict[str, Any],
        publication: str = 'cdc_publication',
        slot_name: str = 'cdc_slot'
    ):
        super().__init__(name, CDCSourceType.LOG_BASED)
        self.connection_config = connection_config
        self.publication = publication
        self.slot_name = slot_name
        self._conn = None

    def _get_connection(self):
        """Get logical replication connection."""
        import psycopg2
        import psycopg2.extras

        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self.connection_config)
            self._conn.autocommit = True
        return self._conn

    def fetch_changes(
        self,
        since_watermark: Optional[Watermark] = None,
        limit: int = 10000
    ) -> Iterator[CDCEvent]:
        """Fetch changes from logical replication slot."""
        import psycopg2.extras

        conn = self._get_connection()
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Read from replication slot
        cursor.execute(f"SELECT * FROM pg_logical_slot_get_changes('{self.slot_name}', NULL, NULL)")

        count = 0
        for row in cursor:
            if count >= limit:
                break

            # Parse logical replication message
            # This is simplified - real implementation would parse wal2json/pgoutput format
            yield self._parse_replication_message(row)

            count += 1

    def _parse_replication_message(self, row: Dict) -> CDCEvent:
        """Parse logical replication message into CDCEvent."""
        # Simplified - would parse actual replication format
        return CDCEvent(
            source_table=row.get('table', ''),
            operation=CDCOperation(row.get('operation', 'U')),
            timestamp=datetime.utcnow(),
            after_image=row.get('new_values', {}),
            before_image=row.get('old_values', {}),
            primary_key=row.get('pk', {}),
            watermark=row.get('lsn', ''),
            metadata={'source_type': 'log_based'}
        )

    def get_current_watermark(self) -> Watermark:
        """Get current LSN."""
        import psycopg2
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT pg_current_wal_lsn()")
        lsn = cursor.fetchone()[0]
        return Watermark(source=self.name, table='all', value=lsn)

    def validate_connection(self) -> bool:
        try:
            self._get_connection()
            return True
        except Exception:
            return False


class SnapshotCDCSource(CDCSource):
    """Snapshot-based CDC using table comparison."""

    def __init__(
        self,
        name: str,
        connection_config: Dict[str, Any],
        table: str,
        primary_key: List[str],
        hash_columns: List[str] = None
    ):
        super().__init__(name, CDCSourceType.SNAPSHOT)
        self.connection_config = connection_config
        self.table = table
        self.primary_key = primary_key
        self.hash_columns = hash_columns
        self._previous_snapshot: Dict[str, str] = {}  # pk -> hash

    def _get_engine(self):
        from sqlalchemy import create_engine
        url = (
            f"postgresql+psycopg2://{self.connection_config['username']}:"
            f"{self.connection_config['password']}@{self.connection_config['host']}:"
            f"{self.connection_config['port']}/{self.connection_config['database']}"
        )
        return create_engine(url)

    def _compute_row_hash(self, row: Dict) -> str:
        """Compute hash for row comparison."""
        cols = self.hash_columns or [k for k in row.keys() if k not in self.primary_key]
        values = '|'.join(str(row.get(c, '')) for c in sorted(cols))
        return hashlib.sha256(values.encode()).hexdigest()

    def fetch_changes(
        self,
        since_watermark: Optional[Watermark] = None,
        limit: int = 10000
    ) -> Iterator[CDCEvent]:
        """Compare current snapshot with previous."""
        from sqlalchemy import text

        engine = self._get_engine()

        pk_str = ', '.join(self.primary_key)
        hash_cols = self.hash_columns or [f"'{c}'" for c in self.primary_key]

        cols = self.hash_columns or [pk_str.split(', ')[0]]
        hash_expr = ' || '.join([f"coalesce({c}::text, '')" for c in cols])
        query = text(f"""
            SELECT {pk_str},
                   {', '.join(self.hash_columns) if self.hash_columns else '*'},
                   md5({hash_expr}) as row_hash
            FROM {self.table}
            LIMIT :limit
        """)

        current_snapshot = {}

        with engine.connect() as conn:
            result = conn.execute(query, {'limit': limit})
            for row in result:
                row_dict = dict(row._mapping)
                pk = {k: row_dict[k] for k in self.primary_key if k in row_dict}
                pk_str = '|'.join(f"{k}={v}" for k, v in sorted(pk.items()))
                row_hash = row_dict.pop('row_hash', self._compute_row_hash(row_dict))

                current_snapshot[pk_str] = row_hash

                if pk_str not in self._previous_snapshot:
                    # New row
                    yield CDCEvent(
                        source_table=self.table,
                        operation=CDCOperation.INSERT,
                        timestamp=datetime.utcnow(),
                        after_image=row_dict,
                        primary_key=pk,
                        metadata={'source_type': 'snapshot'}
                    )
                elif self._previous_snapshot[pk_str] != row_hash:
                    # Updated row
                    yield CDCEvent(
                        source_table=self.table,
                        operation=CDCOperation.UPDATE,
                        timestamp=datetime.utcnow(),
                        before_image={},  # Would need previous snapshot
                        after_image=row_dict,
                        primary_key=pk,
                        metadata={'source_type': 'snapshot'}
                    )

        # Check for deletes
        for pk_str, old_hash in self._previous_snapshot.items():
            if pk_str not in current_snapshot:
                pk = dict(part.split('=') for part in pk_str.split('|'))
                yield CDCEvent(
                    source_table=self.table,
                    operation=CDCOperation.DELETE,
                    timestamp=datetime.utcnow(),
                    before_image={'row_hash': old_hash},
                    primary_key=pk,
                    metadata={'source_type': 'snapshot'}
                )

        self._previous_snapshot = current_snapshot

    def get_current_watermark(self) -> Watermark:
        return Watermark(
            source=self.name,
            table=self.table,
            value=str(datetime.utcnow())
        )

    def validate_connection(self) -> bool:
        try:
            engine = self._get_engine()
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False


class CDCProcessor:
    """Process CDC events through transformation and loading."""

    def __init__(
        self,
        source: CDCSource,
        transformer: Callable[[CDCEvent], CDCEvent] = None,
        loader: Callable[[List[CDCEvent]], int] = None,
        batch_size: int = 1000,
        watermark_store: Callable[[Watermark], None] = None
    ):
        self.source = source
        self.transformer = transformer or (lambda x: x)
        self.loader = loader
        self.batch_size = batch_size
        self.watermark_store = watermark_store
        self._running = False
        self._metrics = get_metrics()

    def process_batch(self, limit: int = None) -> int:
        """Process a single batch of CDC events."""
        limit = limit or self.batch_size
        events = []

        try:
            for event in self.source.fetch_changes(limit=limit):
                # Transform
                transformed = self.transformer(event)
                events.append(transformed)

                if len(events) >= self.batch_size:
                    break

            if not events:
                return 0

            # Load
            loaded = 0
            if self.loader:
                loaded = self.loader(events)
            else:
                loaded = len(events)

            # Update watermark
            if events:
                last_event = events[-1]
                watermark = Watermark(
                    source=self.source.name,
                    table=last_event.source_table,
                    value=last_event.watermark or str(events[-1].timestamp)
                )
                if self.watermark_store:
                    self.watermark_store(watermark)
                self.source.update_watermark(watermark)

            # Metrics
            self._metrics.record_incremental('cdc_processed', 'events', len(events))

            return loaded

        except Exception as e:
            logger.error(f"CDC batch processing failed: {e}")
            self._metrics.record_error('cdc', 'processor', type(e).__name__, str(e))
            raise

    def run_continuous(self, poll_interval: float = 5.0, max_batches: int = None):
        """Run continuous CDC processing."""
        self._running = True
        batch_count = 0

        logger.info(f"Starting continuous CDC processing for {self.source.name}")

        while self._running:
            try:
                processed = self.process_batch()
                if processed == 0:
                    time.sleep(poll_interval)
                else:
                    logger.debug(f"Processed {processed} CDC events")

                batch_count += 1
                if max_batches and batch_count >= max_batches:
                    break

            except Exception as e:
                logger.error(f"CDC processing error: {e}")
                time.sleep(poll_interval * 2)  # Back off on error

        logger.info(f"CDC processing stopped after {batch_count} batches")

    def stop(self):
        """Stop continuous processing."""
        self._running = False


class CDCPipeline:
    """Complete CDC pipeline with multiple sources."""

    def __init__(self, name: str):
        self.name = name
        self.sources: Dict[str, CDCSource] = {}
        self.processors: Dict[str, CDCProcessor] = {}
        self._watermarks: Dict[str, Watermark] = {}
        self._lock = threading.Lock()
        self._metrics = get_metrics()

    def add_source(
        self,
        name: str,
        source: CDCSource,
        transformer: Callable = None,
        loader: Callable = None,
        batch_size: int = 1000
    ) -> CDCProcessor:
        """Add a CDC source to the pipeline."""
        processor = CDCProcessor(
            source=source,
            transformer=transformer,
            loader=loader,
            batch_size=batch_size,
            watermark_store=self._store_watermark
        )

        with self._lock:
            self.sources[name] = source
            self.processors[name] = processor

        return processor

    def _store_watermark(self, watermark: Watermark) -> None:
        """Store watermark for recovery."""
        with self._lock:
            key = f"{watermark.source}.{watermark.table}"
            self._watermarks[key] = watermark
            logger.debug(f"Stored watermark: {key} = {watermark.value}")

    def get_watermark(self, source_name: str, table: str) -> Optional[Watermark]:
        """Get stored watermark."""
        with self._lock:
            return self._watermarks.get(f"{source_name}.{table}")

    def process_all(self, limit_per_source: int = None) -> Dict[str, int]:
        """Process all sources once."""
        results = {}

        for name, processor in self.processors.items():
            try:
                processed = processor.process_batch(limit=limit_per_source)
                results[name] = processed
                self._metrics.record_incremental('cdc_pipeline', name, processed)
            except Exception as e:
                logger.error(f"Error processing source {name}: {e}")
                results[name] = -1

        return results

    def run_continuous(
        self,
        poll_interval: float = 5.0,
        max_iterations: int = None
    ) -> None:
        """Run all sources continuously."""
        iteration = 0

        while max_iterations is None or iteration < max_iterations:
            results = self.process_all()

            total = sum(v for v in results.values() if v > 0)
            if total > 0:
                logger.info(f"CDC pipeline {self.name} processed {total} events: {results}")

            iteration += 1
            if max_iterations and iteration >= max_iterations:
                break

            time.sleep(poll_interval)

    def get_status(self) -> Dict[str, Any]:
        """Get pipeline status."""
        with self._lock:
            return {
                'name': self.name,
                'sources': list(self.sources.keys()),
                'watermarks': {
                    k: v.to_dict() for k, v in self._watermarks.items()
                },
                'source_health': {
                    name: source.validate_connection()
                    for name, source in self.sources.items()
                }
            }


# CDC event transformers
def create_scd2_transformer(target_table: str, natural_key: str, track_columns: List[str]):
    """Create SCD2 transformer for CDC events."""

    def transform(event: CDCEvent) -> CDCEvent:
        # Add SCD2 metadata
        event.metadata['scd2'] = {
            'target_table': target_table,
            'natural_key': natural_key,
            'track_columns': track_columns,
            'valid_from': event.timestamp.isoformat(),
            'is_current': True
        }

        # For DELETE, mark as not current
        if event.operation == CDCOperation.DELETE:
            event.metadata['scd2']['is_current'] = False
            event.metadata['scd2']['valid_to'] = datetime.utcnow().isoformat()

        return event

    return transform


def create_scd1_transformer(target_table: str, natural_key: str):
    """Create SCD1 (overwrite) transformer for CDC events."""

    def transform(event: CDCEvent) -> CDCEvent:
        event.metadata['scd1'] = {
            'target_table': target_table,
            'natural_key': natural_key
        }
        return event

    return transform


def create_audit_transformer(audit_table: str):
    """Create audit trail transformer for CDC events."""

    def transform(event: CDCEvent) -> CDCEvent:
        # Create audit record
        audit_record = {
            'cdc_event_id': event.event_id,
            'source_table': event.source_table,
            'operation': event.operation.value,
            'timestamp': event.timestamp.isoformat(),
            'primary_key': event.primary_key,
            'before_image': event.before_image,
            'after_image': event.after_image,
            'processed_at': datetime.utcnow().isoformat()
        }

        event.metadata['audit'] = {
            'target_table': audit_table,
            'audit_record': audit_record
        }
        return event

    return transform


# CDC source factory
def create_cdc_source(
    source_type: CDCSourceType,
    name: str,
    config: Dict[str, Any]
) -> CDCSource:
    """Factory for creating CDC sources."""

    if source_type == CDCSourceType.TIMESTAMP:
        return TimestampCDCSource(
            name=name,
            connection_config=config['connection'],
            table=config['table'],
            timestamp_column=config.get('timestamp_column', 'updated_at'),
            primary_key=config.get('primary_key', ['id']),
            batch_size=config.get('batch_size', 10000)
        )

    elif source_type == CDCSourceType.LOG_BASED:
        return LogBasedCDCSource(
            name=name,
            connection_config=config['connection'],
            publication=config.get('publication', 'cdc_publication'),
            slot_name=config.get('slot_name', f'cdc_slot_{name}')
        )

    elif source_type == CDCSourceType.SNAPSHOT:
        return SnapshotCDCSource(
            name=name,
            connection_config=config['connection'],
            table=config['table'],
            primary_key=config.get('primary_key', ['id']),
            hash_columns=config.get('hash_columns')
        )

    else:
        raise ValueError(f"Unsupported CDC source type: {source_type}")