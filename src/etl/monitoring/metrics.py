"""
Metrics Collection for ETL Pipeline

Provides:
- Prometheus metrics exposition
- Custom ETL metrics (throughput, latency, errors, data quality)
- Histograms for operation durations
- Counters for records processed
- Gauges for pipeline state
"""

import time
import functools
from contextlib import contextmanager
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from collections import defaultdict

try:
    from prometheus_client import (
        Counter, Histogram, Gauge, Summary, Info,
        CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
    )
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False

    # Mock classes for when prometheus_client is not available
    class Counter:
        def __init__(self, *args, **kwargs):
            pass
        def inc(self, *args, **kwargs):
            pass
        def labels(self, *args, **kwargs):
            return self

    class Histogram:
        def __init__(self, *args, **kwargs):
            pass
        def observe(self, *args, **kwargs):
            pass
        def labels(self, *args, **kwargs):
            return self
        def time(self):
            return _TimerContextManager()

    class Gauge:
        def __init__(self, *args, **kwargs):
            pass
        def set(self, *args, **kwargs):
            pass
        def inc(self, *args, **kwargs):
            pass
        def dec(self, *args, **kwargs):
            pass
        def labels(self, *args, **kwargs):
            return self

    class Summary:
        def __init__(self, *args, **kwargs):
            pass
        def observe(self, *args, **kwargs):
            pass
        def labels(self, *args, **kwargs):
            return self

    class Info:
        def __init__(self, *args, **kwargs):
            pass
        def info(self, *args, **kwargs):
            pass

    class CollectorRegistry:
        def __init__(self):
            pass

    def generate_latest(registry=None):
        return b''

    CONTENT_TYPE_LATEST = 'text/plain'

    class _TimerContextManager:
        def __enter__(self):
            self.start = time.time()
            return self
        def __exit__(self, *args):
            pass


@dataclass
class MetricLabels:
    """Standard labels for ETL metrics."""
    pipeline: str = 'unknown'
    phase: str = 'unknown'
    table: str = 'unknown'
    status: str = 'unknown'
    error_type: str = 'none'

    def to_dict(self) -> Dict[str, str]:
        return {
            'pipeline': self.pipeline,
            'phase': self.phase,
            'table': self.table,
            'status': self.status,
            'error_type': self.error_type
        }


class ETLMetrics:
    """Centralized metrics collector for ETL pipeline."""

    def __init__(self, pipeline_name: str, registry: Optional[CollectorRegistry] = None):
        self.pipeline_name = pipeline_name
        self.registry = registry or CollectorRegistry()
        self._lock = Lock()
        self._custom_counters: Dict[str, Counter] = {}
        self._custom_gauges: Dict[str, Gauge] = {}
        self._custom_histograms: Dict[str, Histogram] = {}

        if PROMETHEUS_AVAILABLE:
            self._init_standard_metrics()

    def _init_standard_metrics(self) -> None:
        """Initialize standard ETL metrics."""

        # Pipeline info
        self.pipeline_info = Info(
            'etl_pipeline_info',
            'ETL Pipeline information',
            registry=self.registry
        )
        self.pipeline_info.info({
            'pipeline_name': self.pipeline_name,
            'version': '1.0.0'
        })

        # Record counters
        self.records_extracted = Counter(
            'etl_records_extracted_total',
            'Total records extracted from source',
            ['pipeline', 'source', 'table'],
            registry=self.registry
        )

        self.records_transformed = Counter(
            'etl_records_transformed_total',
            'Total records transformed',
            ['pipeline', 'table', 'status'],
            registry=self.registry
        )

        self.records_loaded = Counter(
            'etl_records_loaded_total',
            'Total records loaded to target',
            ['pipeline', 'target_table', 'mode', 'status'],
            registry=self.registry
        )

        # Batch counters
        self.batches_processed = Counter(
            'etl_batches_processed_total',
            'Total batches processed',
            ['pipeline', 'phase', 'status'],
            registry=self.registry
        )

        # Error counters
        self.errors_total = Counter(
            'etl_errors_total',
            'Total errors encountered',
            ['pipeline', 'phase', 'table', 'error_type'],
            registry=self.registry
        )

        self.retries_total = Counter(
            'etl_retries_total',
            'Total retry attempts',
            ['pipeline', 'phase', 'operation'],
            registry=self.registry
        )

        # Duration histograms
        self.extraction_duration = Histogram(
            'etl_extraction_duration_seconds',
            'Time spent extracting data',
            ['pipeline', 'source', 'table'],
            buckets=[0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300],
            registry=self.registry
        )

        self.transformation_duration = Histogram(
            'etl_transformation_duration_seconds',
            'Time spent transforming data',
            ['pipeline', 'table', 'transformer'],
            buckets=[0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300],
            registry=self.registry
        )

        self.loading_duration = Histogram(
            'etl_loading_duration_seconds',
            'Time spent loading data',
            ['pipeline', 'target_table', 'mode'],
            buckets=[0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300],
            registry=self.registry
        )

        self.batch_duration = Histogram(
            'etl_batch_duration_seconds',
            'Total batch processing time',
            ['pipeline', 'phase'],
            buckets=[1, 5, 10, 30, 60, 120, 300, 600, 1800, 3600],
            registry=self.registry
        )

        # Data quality metrics
        self.data_quality_checks = Counter(
            'etl_data_quality_checks_total',
            'Data quality checks performed',
            ['pipeline', 'table', 'check_type', 'result'],
            registry=self.registry
        )

        self.data_quality_score = Gauge(
            'etl_data_quality_score',
            'Data quality score (0-1)',
            ['pipeline', 'table'],
            registry=self.registry
        )

        self.null_percentage = Gauge(
            'etl_column_null_percentage',
            'Percentage of null values in column',
            ['pipeline', 'table', 'column'],
            registry=self.registry
        )

        # Pipeline state gauges
        self.pipeline_status = Gauge(
            'etl_pipeline_status',
            'Pipeline status (1=running, 0=stopped, -1=error)',
            ['pipeline'],
            registry=self.registry
        )

        self.active_batches = Gauge(
            'etl_active_batches',
            'Number of currently active batches',
            ['pipeline'],
            registry=self.registry
        )

        self.last_run_timestamp = Gauge(
            'etl_last_run_timestamp_seconds',
            'Unix timestamp of last successful run',
            ['pipeline'],
            registry=self.registry
        )

        self.last_run_duration = Gauge(
            'etl_last_run_duration_seconds',
            'Duration of last run in seconds',
            ['pipeline'],
            registry=self.registry
        )

        # Resource usage
        self.memory_usage = Gauge(
            'etl_memory_usage_bytes',
            'Current memory usage in bytes',
            ['pipeline', 'phase'],
            registry=self.registry
        )

        self.disk_usage = Gauge(
            'etl_disk_usage_bytes',
            'Disk usage for temporary files in bytes',
            ['pipeline', 'phase'],
            registry=self.registry
        )

        # Incremental load metrics
        self.incremental_records = Counter(
            'etl_incremental_records_total',
            'Records processed in incremental mode',
            ['pipeline', 'table', 'type'],  # type: new, updated, deleted
            registry=self.registry
        )

        self.partition_refresh = Counter(
            'etl_partition_refresh_total',
            'Partition refresh operations',
            ['pipeline', 'table', 'partition', 'status'],
            registry=self.registry
        )

    def record_extraction(self, source: str, table: str, count: int, duration: float) -> None:
        """Record extraction metrics."""
        labels = {'pipeline': self.pipeline_name, 'source': source, 'table': table}
        self.records_extracted.labels(**labels).inc(count)
        self.extraction_duration.labels(**labels).observe(duration)

    def record_transformation(self, table: str, transformer: str, count: int, duration: float, status: str = 'success') -> None:
        """Record transformation metrics."""
        labels = {'pipeline': self.pipeline_name, 'table': table, 'transformer': transformer, 'status': status}
        self.records_transformed.labels(pipeline=self.pipeline_name, table=table, status=status).inc(count)
        self.transformation_duration.labels(**labels).observe(duration)

    def record_loading(
        self,
        target_table: str,
        mode: str,
        count: int,
        duration: float,
        status: str = 'success'
    ) -> None:
        """Record loading metrics."""
        labels = {'pipeline': self.pipeline_name, 'target_table': target_table, 'mode': mode, 'status': status}
        self.records_loaded.labels(**labels).inc(count)
        self.loading_duration.labels(**labels).observe(duration)

    def record_batch(self, phase: str, status: str = 'success') -> None:
        """Record batch completion."""
        self.batches_processed.labels(
            pipeline=self.pipeline_name,
            phase=phase,
            status=status
        ).inc()

    def record_error(
        self,
        phase: str,
        table: str,
        error_type: str,
        error_message: str = ''
    ) -> None:
        """Record an error."""
        self.errors_total.labels(
            pipeline=self.pipeline_name,
            phase=phase,
            table=table,
            error_type=error_type
        ).inc()

    def record_retry(self, phase: str, operation: str) -> None:
        """Record a retry attempt."""
        self.retries_total.labels(
            pipeline=self.pipeline_name,
            phase=phase,
            operation=operation
        ).inc()

    def record_data_quality_check(
        self,
        table: str,
        check_type: str,
        result: str,  # pass, fail, warning
        score: Optional[float] = None
    ) -> None:
        """Record data quality check result."""
        self.data_quality_checks.labels(
            pipeline=self.pipeline_name,
            table=table,
            check_type=check_type,
            result=result
        ).inc()

        if score is not None:
            self.data_quality_score.labels(
                pipeline=self.pipeline_name,
                table=table
            ).set(score)

    def record_null_percentage(self, table: str, column: str, percentage: float) -> None:
        """Record null percentage for a column."""
        self.null_percentage.labels(
            pipeline=self.pipeline_name,
            table=table,
            column=column
        ).set(percentage)

    def set_pipeline_status(self, status: str) -> None:
        """Set pipeline status."""
        status_map = {'running': 1, 'stopped': 0, 'error': -1, 'completed': 2}
        self.pipeline_status.labels(pipeline=self.pipeline_name).set(status_map.get(status, 0))

    def set_active_batches(self, count: int) -> None:
        """Set active batch count."""
        self.active_batches.labels(pipeline=self.pipeline_name).set(count)

    def record_run_completion(self, duration: float, success: bool) -> None:
        """Record run completion."""
        self.last_run_timestamp.labels(pipeline=self.pipeline_name).set(time.time())
        self.last_run_duration.labels(pipeline=self.pipeline_name).set(duration)
        self.set_pipeline_status('completed' if success else 'error')

    def record_incremental(self, table: str, record_type: str, count: int) -> None:
        """Record incremental load metrics."""
        self.incremental_records.labels(
            pipeline=self.pipeline_name,
            table=table,
            type=record_type
        ).inc(count)

    def record_partition_refresh(self, table: str, partition: str, status: str) -> None:
        """Record partition refresh."""
        self.partition_refresh.labels(
            pipeline=self.pipeline_name,
            table=table,
            partition=partition,
            status=status
        ).inc()

    def record_resource_usage(self, phase: str, memory_bytes: int, disk_bytes: int = 0) -> None:
        """Record resource usage."""
        self.memory_usage.labels(pipeline=self.pipeline_name, phase=phase).set(memory_bytes)
        if disk_bytes:
            self.disk_usage.labels(pipeline=self.pipeline_name, phase=phase).set(disk_bytes)

    @contextmanager
    def timer(self, metric: Histogram, labels: Dict[str, str]):
        """Context manager for timing operations."""
        start = time.time()
        try:
            yield
        finally:
            duration = time.time() - start
            metric.labels(**labels).observe(duration)

    def get_metrics(self) -> bytes:
        """Get metrics in Prometheus format."""
        if PROMETHEUS_AVAILABLE:
            return generate_latest(self.registry)
        return b''

    def create_counter(self, name: str, documentation: str, label_names: list) -> Counter:
        """Create a custom counter."""
        if not PROMETHEUS_AVAILABLE:
            return Counter()
        counter = Counter(name, documentation, label_names, registry=self.registry)
        self._custom_counters[name] = counter
        return counter

    def create_gauge(self, name: str, documentation: str, label_names: list) -> Gauge:
        """Create a custom gauge."""
        if not PROMETHEUS_AVAILABLE:
            return Gauge()
        gauge = Gauge(name, documentation, label_names, registry=self.registry)
        self._custom_gauges[name] = gauge
        return gauge

    def create_histogram(self, name: str, documentation: str, label_names: list, buckets: list = None) -> Histogram:
        """Create a custom histogram."""
        if not PROMETHEUS_AVAILABLE:
            return Histogram()
        histogram = Histogram(name, documentation, label_names, buckets=buckets, registry=self.registry)
        self._custom_histograms[name] = histogram
        return histogram


class MetricsMiddleware:
    """Middleware for automatic metrics collection."""

    def __init__(self, metrics: ETLMetrics):
        self.metrics = metrics

    def wrap_extractor(self, extractor_name: str, source: str, table: str) -> Callable:
        """Wrap extractor with metrics."""
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                start = time.time()
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start
                    count = len(result) if hasattr(result, '__len__') else 1
                    self.metrics.record_extraction(source, table, count, duration)
                    return result
                except Exception as e:
                    self.metrics.record_error('extraction', table, type(e).__name__, str(e))
                    raise
            return decorator
        return decorator

    def wrap_transformer(self, transformer_name: str, table: str) -> Callable:
        """Wrap transformer with metrics."""
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                start = time.time()
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start
                    count = len(result) if hasattr(result, '__len__') else 0
                    self.metrics.record_transformation(table, transformer_name, count, duration)
                    return result
                except Exception as e:
                    self.metrics.record_error('transformation', table, type(e).__name__, str(e))
                    raise
            return decorator
        return decorator

    def wrap_loader(self, target_table: str, mode: str) -> Callable:
        """Wrap loader with metrics."""
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                start = time.time()
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start
                    count = result.records_loaded if hasattr(result, 'records_loaded') else 0
                    status = 'success' if result.success else 'failure'
                    self.metrics.record_loading(target_table, mode, count, duration, status)
                    return result
                except Exception as e:
                    self.metrics.record_error('loading', target_table, type(e).__name__, str(e))
                    raise
            return decorator
        return decorator


# Global metrics instance
_default_metrics: Optional[ETLMetrics] = None


def get_metrics(pipeline_name: str = 'default') -> ETLMetrics:
    """Get or create global metrics instance."""
    global _default_metrics
    if _default_metrics is None:
        _default_metrics = ETLMetrics(pipeline_name)
    return _default_metrics


def init_metrics(pipeline_name: str, registry: Optional[CollectorRegistry] = None) -> ETLMetrics:
    """Initialize global metrics."""
    global _default_metrics
    _default_metrics = ETLMetrics(pipeline_name, registry)
    return _default_metrics