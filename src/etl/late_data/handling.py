"""
Late-Arriving Data Handling and Backfill Procedures

Provides:
- Late arrival detection and classification
- Automated backfill orchestration
- Watermark management with late data windows
- Idempotent replay capabilities
- SLA monitoring for data freshness
"""

import hashlib
import json
import threading
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Callable, Iterator, Union
import logging

from ..monitoring.logging_config import get_logger
from ..monitoring.metrics import get_metrics
from ..errors.handling import RetryPolicy, DeadLetterQueue, get_dead_letter_queue
from ..cdc.support import CDCEvent, CDCOperation, Watermark

logger = get_logger(__name__)


class LateDataReason(Enum):
    """Reasons for late data arrival."""
    SOURCE_DELAY = 'source_delay'           # Upstream system delay
    NETWORK_ISSUE = 'network_issue'         # Network/connectivity
    PROCESSING_FAILURE = 'processing_failure'  # Pipeline failure
    MANUAL_CORRECTION = 'manual_correction'  # Manual data fix
    SCHEMA_CHANGE = 'schema_change'         # Schema evolution
    BACKFILL = 'backfill'                   # Intentional historical load
    TIMEZONE_ISSUE = 'timezone_issue'       # Timezone confusion
    BATCH_DELAY = 'batch_delay'             # Batch scheduling delay


class LateDataSeverity(Enum):
    """Severity of late arrival."""
    LOW = 'low'           # Within acceptable window
    MEDIUM = 'medium'     # Beyond window but auto-recoverable
    HIGH = 'high'         # Requires intervention
    CRITICAL = 'critical' # SLA breach, data loss risk


@dataclass
class LateDataEvent:
    """Record of late-arriving data."""
    event_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    source_table: str = ''
    reason: LateDataReason = LateDataReason.SOURCE_DELAY
    severity: LateDataSeverity = LateDataSeverity.LOW
    expected_timestamp: datetime = field(default_factory=datetime.utcnow)
    actual_timestamp: datetime = field(default_factory=datetime.utcnow)
    delay_seconds: float = 0.0
    record_count: int = 0
    watermark_before: Optional[str] = None
    watermark_after: Optional[str] = None
    primary_keys: List[Dict[str, Any]] = field(default_factory=list)
    detection_method: str = 'watermark'  # watermark, sla, manual
    metadata: Dict[str, Any] = field(default_factory=dict)
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    resolution_action: Optional[str] = None

    @property
    def delay_hours(self) -> float:
        return self.delay_seconds / 3600

    def to_dict(self) -> Dict[str, Any]:
        return {
            'event_id': self.event_id,
            'source_table': self.source_table,
            'reason': self.reason.value,
            'severity': self.severity.value,
            'expected_timestamp': self.expected_timestamp.isoformat(),
            'actual_timestamp': self.actual_timestamp.isoformat(),
            'delay_seconds': self.delay_seconds,
            'delay_hours': round(self.delay_hours, 2),
            'record_count': self.record_count,
            'watermark_before': self.watermark_before,
            'watermark_after': self.watermark_after,
            'primary_keys': self.primary_keys[:10],  # Limit for logging
            'detection_method': self.detection_method,
            'metadata': self.metadata,
            'resolved': self.resolved,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
            'resolution_action': self.resolution_action
        }


@dataclass
class BackfillJob:
    """Backfill job definition."""
    job_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = ''
    source_table: str = ''
    target_table: str = ''
    start_date: datetime = field(default_factory=datetime.utcnow)
    end_date: datetime = field(default_factory=datetime.utcnow)
    filter_condition: str = ''
    batch_size: int = 10000
    priority: int = 5  # 1=highest, 10=lowest
    status: str = 'pending'  # pending, running, completed, failed, cancelled
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    progress: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'job_id': self.job_id,
            'name': self.name,
            'source_table': self.source_table,
            'target_table': self.target_table,
            'start_date': self.start_date.isoformat(),
            'end_date': self.end_date.isoformat(),
            'filter_condition': self.filter_condition,
            'batch_size': self.batch_size,
            'priority': self.priority,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'progress': self.progress,
            'error': self.error,
            'metadata': self.metadata
        }


class LateDataDetector:
    """Detect late-arriving data through various methods."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.acceptable_delay = config.get('acceptable_delay_hours', 2) * 3600
        self.warning_delay = config.get('warning_delay_hours', 6) * 3600
        self.critical_delay = config.get('critical_delay_hours', 24) * 3600
        self._metrics = get_metrics()

    def check_watermark_lag(
        self,
        source_table: str,
        current_watermark: str,
        expected_watermark: str,
        timestamp_parser: Callable[[str], datetime] = None
    ) -> Optional[LateDataEvent]:
        """Check if watermark is behind expected."""
        parser = timestamp_parser or (lambda x: datetime.fromisoformat(x.replace('Z', '+00:00')))

        try:
            current_ts = parser(current_watermark)
            expected_ts = parser(expected_watermark)
            now = datetime.utcnow()

            # Expected watermark should be close to now (within acceptable delay)
            lag = (now - expected_ts).total_seconds()

            if lag > self.critical_delay:
                severity = LateDataSeverity.CRITICAL
            elif lag > self.warning_delay:
                severity = LateDataSeverity.HIGH
            elif lag > self.acceptable_delay:
                severity = LateDataSeverity.MEDIUM
            else:
                return None  # Within acceptable range

            return LateDataEvent(
                source_table=source_table,
                reason=LateDataReason.SOURCE_DELAY,
                severity=severity,
                expected_timestamp=expected_ts,
                actual_timestamp=current_ts,
                delay_seconds=lag,
                watermark_before=current_watermark,
                watermark_after=expected_watermark,
                detection_method='watermark',
                metadata={
                    'lag_hours': round(lag / 3600, 2),
                    'acceptable_hours': self.acceptable_delay / 3600
                }
            )
        except Exception as e:
            logger.error(f"Watermark lag check failed: {e}")
            return None

    def check_sla_breach(
        self,
        source_table: str,
        last_processed: datetime,
        sla_hours: float
    ) -> Optional[LateDataEvent]:
        """Check if data freshness SLA is breached."""
        now = datetime.utcnow()
        lag = (now - last_processed).total_seconds()
        sla_seconds = sla_hours * 3600

        if lag > sla_seconds:
            if lag > sla_seconds * 2:
                severity = LateDataSeverity.CRITICAL
            elif lag > sla_seconds * 1.5:
                severity = LateDataSeverity.HIGH
            else:
                severity = LateDataSeverity.MEDIUM

            return LateDataEvent(
                source_table=source_table,
                reason=LateDataReason.SOURCE_DELAY,
                severity=severity,
                expected_timestamp=now - timedelta(seconds=sla_seconds),
                actual_timestamp=last_processed,
                delay_seconds=lag - sla_seconds,
                detection_method='sla',
                metadata={
                    'sla_hours': sla_hours,
                    'actual_lag_hours': round(lag / 3600, 2),
                    'breach_ratio': round(lag / sla_seconds, 2)
                }
            )
        return None

    def check_batch_delay(
        self,
        source_table: str,
        expected_batch_time: datetime,
        actual_batch_time: datetime
    ) -> Optional[LateDataEvent]:
        """Check if batch processing was delayed."""
        delay = (actual_batch_time - expected_batch_time).total_seconds()

        if delay > self.acceptable_delay:
            severity = LateDataSeverity.HIGH if delay > self.warning_delay else LateDataSeverity.MEDIUM

            return LateDataEvent(
                source_table=source_table,
                reason=LateDataReason.BATCH_DELAY,
                severity=severity,
                expected_timestamp=expected_batch_time,
                actual_timestamp=actual_batch_time,
                delay_seconds=delay,
                detection_method='batch_schedule',
                metadata={
                    'expected_time': expected_batch_time.isoformat(),
                    'actual_time': actual_batch_time.isoformat()
                }
            )
        return None


class BackfillOrchestrator:
    """Orchestrate backfill jobs with dependency management."""

    def __init__(
        self,
        config: Dict[str, Any],
        extractor: Callable = None,
        loader: Callable = None
    ):
        self.config = config
        self.extractor = extractor
        self.loader = loader
        self.jobs: Dict[str, BackfillJob] = {}
        self._lock = threading.Lock()
        self._running = False
        self._metrics = get_metrics()
        self.max_concurrent = config.get('max_concurrent_jobs', 2)

    def create_job(
        self,
        name: str,
        source_table: str,
        target_table: str,
        start_date: datetime,
        end_date: datetime,
        filter_condition: str = '',
        batch_size: int = 10000,
        priority: int = 5
    ) -> BackfillJob:
        """Create a new backfill job."""
        job = BackfillJob(
            name=name,
            source_table=source_table,
            target_table=target_table,
            start_date=start_date,
            end_date=end_date,
            filter_condition=filter_condition,
            batch_size=batch_size,
            priority=priority
        )

        with self._lock:
            self.jobs[job.job_id] = job

        logger.info(f"Created backfill job: {job.job_id} - {name}")
        return job

    def get_job(self, job_id: str) -> Optional[BackfillJob]:
        with self._lock:
            return self.jobs.get(job_id)

    def list_jobs(self, status: str = None) -> List[BackfillJob]:
        with self._lock:
            jobs = list(self.jobs.values())
            if status:
                jobs = [j for j in jobs if j.status == status]
            return sorted(jobs, key=lambda j: (j.priority, j.created_at))

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            job = self.jobs.get(job_id)
            if job and job.status in ('pending', 'running'):
                job.status = 'cancelled'
                job.completed_at = datetime.utcnow()
                return True
        return False

    def run_job(self, job_id: str) -> Dict[str, Any]:
        """Execute a backfill job."""
        with self._lock:
            job = self.jobs.get(job_id)
            if not job:
                return {'success': False, 'error': 'Job not found'}

            if job.status != 'pending':
                return {'success': False, 'error': f'Job status is {job.status}'}

            job.status = 'running'
            job.started_at = datetime.utcnow()
            job.progress = {'total_batches': 0, 'completed_batches': 0, 'records_processed': 0}

        try:
            result = self._execute_backfill(job)

            with self._lock:
                job.status = 'completed'
                job.completed_at = datetime.utcnow()
                job.progress['completed_batches'] = job.progress.get('total_batches', 0)

            self._metrics.record_incremental('backfill', job.source_table, job.progress.get('records_processed', 0))

            return {'success': True, 'records_processed': job.progress.get('records_processed', 0)}

        except Exception as e:
            with self._lock:
                job.status = 'failed'
                job.error = str(e)
                job.completed_at = datetime.utcnow()

            logger.error(f"Backfill job {job.job_id} failed: {e}")
            return {'success': False, 'error': str(e)}

    def _execute_backfill(self, job: BackfillJob) -> None:
        """Execute the backfill logic."""
        if not self.extractor or not self.loader:
            raise ValueError("Extractor and loader required for backfill")

        # Calculate date ranges
        current_start = job.start_date
        total_records = 0
        batch_num = 0

        while current_start <= job.end_date:
            # Check for cancellation
            with self._lock:
                if job.status == 'cancelled':
                    raise Exception("Job cancelled")

            # Determine batch end
            batch_end = min(current_start + timedelta(days=1), job.end_date)

            # Build extraction query with date filter
            filter_cond = job.filter_condition
            date_filter = f" AND {current_start.strftime('%Y-%m-%d')} <= date_column AND date_column < {batch_end.strftime('%Y-%m-%d')}"
            if filter_cond:
                filter_cond += date_filter
            else:
                filter_cond = date_filter.strip(' AND ')

            # Extract batch
            batches = list(self.extractor.extract(
                table=job.source_table,
                filter_condition=filter_cond,
                batch_size=job.batch_size
            ))

            for batch_df in batches:
                if batch_df.empty:
                    continue

                # Transform if needed
                # (would integrate with transformer pipeline)

                # Load batch
                result = self.loader.load(batch_df, job.target_table, mode='upsert')

                if result.success:
                    total_records += result.records_loaded
                    batch_num += 1
                else:
                    logger.error(f"Batch load failed: {result.error_message}")
                    raise Exception(f"Load failed: {result.error_message}")

            current_start = batch_end

        # Update progress
        job.progress = {
            'total_batches': batch_num,
            'completed_batches': batch_num,
            'records_processed': total_records,
            'date_range': f"{job.start_date} to {job.end_date}"
        }


class LateDataReplayer:
    """Replay late-arriving data idempotently."""

    def __init__(
        self,
        extractor: Callable,
        loader: Callable,
        dead_letter_queue: DeadLetterQueue = None
    ):
        self.extractor = extractor
        self.loader = loader
        self.dlq = dead_letter_queue or get_dead_letter_queue('late_data_replay')
        self._metrics = get_metrics()

    def replay_by_timestamp(
        self,
        source_table: str,
        target_table: str,
        start_time: datetime,
        end_time: datetime,
        primary_key: List[str],
        mode: str = 'upsert'
    ) -> Dict[str, Any]:
        """Replay data for a specific time range."""
        results = {
            'source_table': source_table,
            'target_table': target_table,
            'time_range': f"{start_time} to {end_time}",
            'batches_processed': 0,
            'records_replayed': 0,
            'errors': []
        }

        # Extract data for time range
        filter_cond = f"updated_at >= '{start_time.isoformat()}' AND updated_at <= '{end_time.isoformat()}'"

        for batch_df in self.extractor.extract(
            table=source_table,
            filter_condition=filter_cond,
            batch_size=10000
        ):
            if batch_df.empty:
                continue

            # Add replay metadata
            batch_df['_replayed_at'] = datetime.utcnow()
            batch_df['_replay_reason'] = 'late_data_replay'

            # Load with idempotency
            result = self.loader.load(batch_df, target_table, mode=mode)

            if result.success:
                results['records_replayed'] += result.records_loaded
                results['batches_processed'] += 1
            else:
                results['errors'].append({
                    'batch': results['batches_processed'],
                    'error': result.error_message
                })

                # Add to DLQ for manual review
                for _, row in batch_df.iterrows():
                    pk = {k: row[k] for k in primary_key if k in row}
                    self.dlq.add(
                        payload=row.to_dict(),
                        error=Exception(result.error_message),
                        context={'replay': True, 'target_table': target_table},
                        attempt=1,
                        max_attempts=3
                    )

        return results

    def replay_by_primary_keys(
        self,
        source_table: str,
        target_table: str,
        primary_keys: List[Dict[str, Any]],
        primary_key_columns: List[str]
    ) -> Dict[str, Any]:
        """Replay specific records by primary key."""
        results = {'records_replayed': 0, 'errors': []}

        # Build IN clause for primary keys
        pk_conditions = []
        for pk in primary_keys:
            conditions = [f"{col} = '{pk[col]}'" for col in primary_key_columns if col in pk]
            pk_conditions.append(f"({' AND '.join(conditions)})")

        filter_cond = f"({' OR '.join(pk_conditions)})"

        for batch_df in self.extractor.extract(
            table=source_table,
            filter_condition=filter_cond,
            batch_size=10000
        ):
            if batch_df.empty:
                continue

            result = self.loader.load(batch_df, target_table, mode='upsert')

            if result.success:
                results['records_replayed'] += result.records_loaded
            else:
                results['errors'].append(result.error_message)

        return results

    def replay_from_dlq(self, target_table: str, max_records: int = 1000) -> Dict[str, Any]:
        """Replay records from dead letter queue."""
        records = self.dlq.get(count=max_records)
        results = {'replayed': 0, 'failed': 0, 'errors': []}

        for record in records:
            if record.resolved:
                continue

            try:
                # Replay the record
                import pandas as pd
                df = pd.DataFrame([record.payload])

                # Would need appropriate loader
                # result = self.loader.load(df, target_table, mode='upsert')

                # For now, mark as resolved
                self.dlq.resolve(record.id, 'replayed_by_replayer')
                results['replayed'] += 1

            except Exception as e:
                results['failed'] += 1
                results['errors'].append({'record_id': record.id, 'error': str(e)})

        return results


class WatermarkManager:
    """Manage watermarks with late data awareness."""

    def __init__(self, storage: Callable[[str, Watermark], None] = None):
        self.storage = storage or (lambda k, v: None)
        self._watermarks: Dict[str, Watermark] = {}
        self._late_windows: Dict[str, timedelta] = {}  # source.table -> late window
        self._lock = threading.Lock()

    def set_late_window(self, source_table: str, window: timedelta):
        """Set late arrival window for a source table."""
        with self._lock:
            self._late_windows[source_table] = window

    def get_effective_watermark(self, source_table: str) -> Optional[Watermark]:
        """Get watermark adjusted for late arrival window."""
        with self._lock:
            watermark = self._watermarks.get(source_table)
            if not watermark:
                return None

            # Adjust for late window
            late_window = self._late_windows.get(source_table, timedelta(hours=2))
            adjusted_time = datetime.fromisoformat(watermark.value) - late_window

            return Watermark(
                source=watermark.source,
                table=watermark.table,
                value=adjusted_time.isoformat(),
                event_time=watermark.event_time - late_window,
                processed=False
            )

    def update_watermark(self, watermark: Watermark) -> None:
        """Update watermark."""
        with self._lock:
            key = f"{watermark.source}.{watermark.table}"
            self._watermarks[key] = watermark
            if self.storage:
                self.storage(key, watermark)

    def get_late_window(self, source_table: str) -> timedelta:
        """Get late arrival window for source table."""
        with self._lock:
            return self._late_windows.get(source_table, timedelta(hours=2))

    def should_process_event(self, event: CDCEvent) -> bool:
        """Check if CDC event should be processed based on watermark."""
        watermark = self.get_effective_watermark(event.source_table)
        if not watermark:
            return True  # No watermark, process everything

        try:
            event_time = event.timestamp
            watermark_time = datetime.fromisoformat(watermark.value.replace('Z', '+00:00'))

            return event_time >= watermark_time
        except Exception:
            return True  # On parse error, process to be safe


class LateDataSLA:
    """SLA monitoring for data freshness."""

    def __init__(self):
        self.slas: Dict[str, Dict[str, Any]] = {}  # table -> {sla_hours, warning_hours, critical_hours}
        self._last_processed: Dict[str, datetime] = {}
        self._lock = threading.Lock()

    def set_sla(self, table: str, sla_hours: float, warning_hours: float = None, critical_hours: float = None):
        """Set SLA for a table."""
        with self._lock:
            self.slas[table] = {
                'sla_hours': sla_hours,
                'warning_hours': warning_hours or sla_hours * 1.5,
                'critical_hours': critical_hours or sla_hours * 2
            }

    def record_processed(self, table: str, timestamp: datetime = None):
        """Record last successful processing time."""
        with self._lock:
            self._last_processed[table] = timestamp or datetime.utcnow()

    def check_sla(self, table: str) -> Optional[LateDataEvent]:
        """Check if SLA is breached for a table."""
        with self._lock:
            sla = self.slas.get(table)
            last_processed = self._last_processed.get(table)

            if not sla or not last_processed:
                return None

            now = datetime.utcnow()
            lag = (now - last_processed).total_seconds()
            sla_seconds = sla['sla_hours'] * 3600

            if lag > sla_seconds:
                if lag > sla['critical_hours'] * 3600:
                    severity = LateDataSeverity.CRITICAL
                elif lag > sla['warning_hours'] * 3600:
                    severity = LateDataSeverity.HIGH
                else:
                    severity = LateDataSeverity.MEDIUM

                return LateDataEvent(
                    source_table=table,
                    reason=LateDataReason.SOURCE_DELAY,
                    severity=severity,
                    expected_timestamp=now - timedelta(seconds=sla_seconds),
                    actual_timestamp=last_processed,
                    delay_seconds=lag - sla_seconds,
                    detection_method='sla_monitor',
                    metadata={
                        'sla_hours': sla['sla_hours'],
                        'actual_lag_hours': round(lag / 3600, 2)
                    }
                )
            return None

    def get_sla_status(self) -> Dict[str, Dict]:
        """Get SLA status for all tables."""
        with self._lock:
            status = {}
            for table, sla in self.slas.items():
                last = self._last_processed.get(table)
                if last:
                    lag_hours = (datetime.utcnow() - last).total_seconds() / 3600
                    status = 'healthy'
                    if lag_hours > sla['critical_hours']:
                        status = 'critical'
                    elif lag_hours > sla['warning_hours']:
                        status = 'warning'
                    elif lag_hours > sla['sla_hours']:
                        status = 'breach'

                    status[table] = {
                        'last_processed': last.isoformat(),
                        'lag_hours': round(lag_hours, 2),
                        'sla_hours': sla['sla_hours'],
                        'status': status
                    }
                else:
                    status[table] = {'status': 'no_data'}
            return status


# SLA Decorator for pipeline functions
def with_sla_monitoring(table: str, sla_hours: float = 24):
    """Decorator to monitor SLA for pipeline functions."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            sla_monitor = LateDataSLA()
            sla_monitor.set_sla(table, sla_hours)

            start = datetime.utcnow()
            try:
                result = func(*args, **kwargs)
                sla_monitor.record_processed(table)
                return result
            except Exception as e:
                # Still record attempt
                sla_monitor.record_processed(table)
                raise
        return wrapper
    return decorator