"""
Advanced Error Handling and Retry Patterns for ETL Pipeline

Provides:
- Exponential backoff with jitter
- Circuit breaker pattern
- Dead letter queue for failed records
- Error classification and routing
- Retry policies with configurable strategies
"""

import time
import random
import threading
import uuid
from abc import ABC, abstractmethod
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Type, Set, Union
import logging

from ..monitoring.logging_config import get_logger
from ..monitoring.metrics import get_metrics

logger = get_logger(__name__)


class ErrorCategory(Enum):
    """Error classification categories."""
    TRANSIENT = 'transient'          # Temporary, likely to succeed on retry
    PERMANENT = 'permanent'          # Will not succeed without intervention
    DATA_QUALITY = 'data_quality'    # Data issue, needs correction
    CONFIGURATION = 'configuration'  # Config issue
    RESOURCE = 'resource'            # Resource exhaustion
    UNKNOWN = 'unknown'              # Unclassified


class ErrorSeverity(Enum):
    """Error severity for routing."""
    LOW = 'low'           # Log only, continue processing
    MEDIUM = 'medium'     # Retry with backoff, then dead letter
    HIGH = 'high'         # Immediate dead letter, alert
    CRITICAL = 'critical' # Stop pipeline, page on-call


@dataclass
class ETLException(Exception):
    """Base ETL exception with classification."""
    message: str
    category: ErrorCategory = ErrorCategory.UNKNOWN
    severity: ErrorSeverity = ErrorSeverity.MEDIUM
    original_error: Optional[Exception] = None
    context: Dict[str, Any] = field(default_factory=dict)
    retryable: bool = True
    timestamp: datetime = field(default_factory=datetime.utcnow)
    error_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def __str__(self) -> str:
        return f"[{self.category.value}/{self.severity.value}] {self.message}"


class TransientError(ETLException):
    """Transient error that may succeed on retry."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.TRANSIENT, severity=ErrorSeverity.MEDIUM, **kwargs)


class PermanentError(ETLException):
    """Permanent error requiring manual intervention."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.PERMANENT, severity=ErrorSeverity.HIGH, retryable=False, **kwargs)


class DataQualityError(ETLException):
    """Data quality validation error."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.DATA_QUALITY, severity=ErrorSeverity.MEDIUM, **kwargs)


class ResourceError(ETLException):
    """Resource exhaustion error."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.RESOURCE, severity=ErrorSeverity.HIGH, **kwargs)


class ConfigurationError(ETLException):
    """Configuration error."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.CONFIGURATION, severity=ErrorSeverity.CRITICAL, retryable=False, **kwargs)


# Error classification rules
ERROR_CLASSIFIERS: Dict[Type[Exception], ErrorCategory] = {
    ConnectionError: ErrorCategory.TRANSIENT,
    TimeoutError: ErrorCategory.TRANSIENT,
    MemoryError: ErrorCategory.RESOURCE,
    PermissionError: ErrorCategory.CONFIGURATION,
    ValueError: ErrorCategory.DATA_QUALITY,
    KeyError: ErrorCategory.DATA_QUALITY,
    TypeError: ErrorCategory.DATA_QUALITY,
}


def classify_error(error: Exception) -> ErrorCategory:
    """Classify an error into a category."""
    for error_type, category in ERROR_CLASSIFIERS.items():
        if isinstance(error, error_type):
            return category
    return ErrorCategory.UNKNOWN


@dataclass
class RetryPolicy:
    """Configuration for retry behavior."""
    max_attempts: int = 3
    base_delay: float = 1.0          # Base delay in seconds
    max_delay: float = 60.0          # Maximum delay cap
    exponential_base: float = 2.0    # Exponential backoff base
    jitter: bool = True              # Add random jitter
    jitter_factor: float = 0.1       # Jitter as fraction of delay
    retryable_categories: Set[ErrorCategory] = field(default_factory=lambda: {
        ErrorCategory.TRANSIENT,
        ErrorCategory.RESOURCE
    })
    retryable_exceptions: Set[Type[Exception]] = field(default_factory=lambda: {
        ConnectionError,
        TimeoutError,
        MemoryError
    })
    non_retryable_exceptions: Set[Type[Exception]] = field(default_factory=lambda: {
        PermissionError,
        ValueError,
        KeyError,
        TypeError
    })

    def should_retry(self, error: Exception, attempt: int) -> bool:
        """Determine if error should be retried."""
        if attempt >= self.max_attempts:
            return False

        # Check if it's an ETLException with retryable flag
        if isinstance(error, ETLException):
            return error.retryable

        # Check non-retryable exceptions first
        for exc_type in self.non_retryable_exceptions:
            if isinstance(error, exc_type):
                return False

        # Check retryable exceptions
        for exc_type in self.retryable_exceptions:
            if isinstance(error, exc_type):
                return True

        # Check category
        category = classify_error(error)
        return category in self.retryable_categories

    def get_delay(self, attempt: int) -> float:
        """Calculate delay for attempt with exponential backoff and jitter."""
        delay = min(self.base_delay * (self.exponential_base ** attempt), self.max_delay)
        if self.jitter:
            jitter_amount = delay * self.jitter_factor
            delay += random.uniform(-jitter_amount, jitter_amount)
        return max(0, delay)


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = 'closed'      # Normal operation
    OPEN = 'open'          # Failing, reject requests
    HALF_OPEN = 'half_open'  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    failure_threshold: int = 5          # Failures to open circuit
    success_threshold: int = 2          # Successes to close circuit
    timeout: float = 60.0               # Seconds before half-open
    excluded_exceptions: Set[Type[Exception]] = field(default_factory=set)


class CircuitBreaker:
    """Circuit breaker for protecting downstream services."""

    def __init__(self, name: str, config: CircuitBreakerConfig = None):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitBreakerState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[datetime] = None
        self._lock = threading.Lock()

    @property
    def state(self) -> CircuitBreakerState:
        with self._lock:
            if self._state == CircuitBreakerState.OPEN:
                # Check if timeout elapsed
                if self._last_failure_time:
                    elapsed = (datetime.utcnow() - self._last_failure_time).total_seconds()
                    if elapsed >= self.config.timeout:
                        self._state = CircuitBreakerState.HALF_OPEN
                        self._success_count = 0
                        logger.info(f"Circuit breaker {self.name} moved to HALF_OPEN")
            return self._state

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with circuit breaker protection."""
        if self.state == CircuitBreakerState.OPEN:
            raise CircuitBreakerOpenError(f"Circuit breaker {self.name} is OPEN")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise

    def _on_success(self) -> None:
        with self._lock:
            self._failure_count = 0
            if self._state == CircuitBreakerState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.config.success_threshold:
                    self._state = CircuitBreakerState.CLOSED
                    logger.info(f"Circuit breaker {self.name} CLOSED")

    def _on_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = datetime.utcnow()
            if self._failure_count >= self.config.failure_threshold:
                self._state = CircuitBreakerState.OPEN
                logger.warning(f"Circuit breaker {self.name} OPENED after {self._failure_count} failures")

    def reset(self) -> None:
        """Manually reset circuit breaker."""
        with self._lock:
            self._state = CircuitBreakerState.CLOSED
            self._failure_count = 0
            self._success_count = 0
            self._last_failure_time = None


class CircuitBreakerOpenError(ETLException):
    """Raised when circuit breaker is open."""
    def __init__(self, message: str):
        super().__init__(message, category=ErrorCategory.TRANSIENT, severity=ErrorSeverity.HIGH)


@dataclass
class DeadLetterRecord:
    """Record in dead letter queue."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    payload: Any = None
    error: str = ''
    error_type: str = ''
    error_category: str = ''
    error_severity: str = ''
    context: Dict[str, Any] = field(default_factory=dict)
    attempt: int = 0
    max_attempts: int = 3
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_attempt_at: Optional[datetime] = None
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    resolution: Optional[str] = None


class DeadLetterQueue:
    """Dead letter queue for failed records."""

    def __init__(
        self,
        name: str,
        max_size: int = 10000,
        retention_days: int = 30,
        storage_path: Optional[str] = None
    ):
        self.name = name
        self.max_size = max_size
        self.retention_days = retention_days
        self.storage_path = storage_path
        self._queue: deque = deque(maxlen=max_size)
        self._lock = threading.Lock()
        self._metrics = get_metrics()

    def add(
        self,
        payload: Any,
        error: Exception,
        context: Dict[str, Any] = None,
        attempt: int = 1,
        max_attempts: int = 3
    ) -> DeadLetterRecord:
        """Add a failed record to the queue."""
        record = DeadLetterRecord(
            payload=payload,
            error=str(error),
            error_type=type(error).__name__,
            error_category=classify_error(error).value if not isinstance(error, ETLException) else error.category.value,
            error_severity=error.severity.value if isinstance(error, ETLException) else ErrorSeverity.MEDIUM.value,
            context=context or {},
            attempt=attempt,
            max_attempts=max_attempts
        )

        with self._lock:
            self._queue.append(record)

        # Log and metric
        logger.warning(f"Added to DLQ {self.name}: {record.error_type} - {record.error}")
        self._metrics.record_error('dead_letter', 'dlq', type(error).__name__)

        return record

    def get(self, count: int = 1) -> List[DeadLetterRecord]:
        """Get records from queue for retry."""
        with self._lock:
            records = []
            for _ in range(min(count, len(self._queue))):
                if self._queue:
                    records.append(self._queue.popleft())
            return records

    def requeue(self, record: DeadLetterRecord, error: Exception = None) -> None:
        """Re-add record with incremented attempt."""
        record.attempt += 1
        record.last_attempt_at = datetime.utcnow()
        if error:
            record.error = str(error)
            record.error_type = type(error).__name__

        with self._lock:
            if len(self._queue) < self.max_size:
                self._queue.append(record)
            else:
                logger.error(f"DLQ {self.name} full, dropping record {record.id}")

    def resolve(self, record_id: str, resolution: str) -> bool:
        """Mark record as resolved."""
        with self._lock:
            for record in self._queue:
                if record.id == record_id:
                    record.resolved = True
                    record.resolved_at = datetime.utcnow()
                    record.resolution = resolution
                    logger.info(f"Resolved DLQ record {record_id}: {resolution}")
                    return True
        return False

    def get_pending(self) -> List[DeadLetterRecord]:
        """Get all pending records."""
        with self._lock:
            return list(self._queue)

    def get_stats(self) -> Dict[str, Any]:
        """Get queue statistics."""
        with self._lock:
            total = len(self._queue)
            by_category = {}
            by_severity = {}
            oldest = None

            for record in self._queue:
                by_category[record.error_category] = by_category.get(record.error_category, 0) + 1
                by_severity[record.error_severity] = by_severity.get(record.error_severity, 0) + 1
                if oldest is None or record.created_at < oldest:
                    oldest = record.created_at

            return {
                'name': self.name,
                'total_pending': total,
                'by_category': by_category,
                'by_severity': by_severity,
                'oldest_record': oldest.isoformat() if oldest else None,
                'max_size': self.max_size,
                'utilization_pct': (total / self.max_size) * 100 if self.max_size > 0 else 0
            }

    def cleanup_old_records(self) -> int:
        """Remove records older than retention period."""
        cutoff = datetime.utcnow() - timedelta(days=self.retention_days)
        removed = 0

        with self._lock:
            original_len = len(self._queue)
            self._queue = deque(
                (r for r in self._queue if r.created_at > cutoff),
                maxlen=self.max_size
            )
            removed = original_len - len(self._queue)

        if removed:
            logger.info(f"Cleaned up {removed} old records from DLQ {self.name}")
        return removed


class RetryExecutor:
    """Execute operations with retry policy and circuit breaker."""

    def __init__(
        self,
        retry_policy: RetryPolicy = None,
        circuit_breaker: CircuitBreaker = None,
        dead_letter_queue: DeadLetterQueue = None
    ):
        self.retry_policy = retry_policy or RetryPolicy()
        self.circuit_breaker = circuit_breaker
        self.dead_letter_queue = dead_letter_queue
        self._metrics = get_metrics()

    def execute(
        self,
        func: Callable,
        *args,
        context: Dict[str, Any] = None,
        payload: Any = None,
        **kwargs
    ) -> Any:
        """Execute function with retry, circuit breaker, and DLQ."""
        last_error = None
        context = context or {}

        for attempt in range(self.retry_policy.max_attempts):
            try:
                if self.circuit_breaker:
                    return self.circuit_breaker.call(func, *args, **kwargs)
                else:
                    return func(*args, **kwargs)

            except Exception as e:
                last_error = e
                self._metrics.record_retry('execution', func.__name__)

                if not self.retry_policy.should_retry(e, attempt):
                    logger.error(f"Non-retryable error on attempt {attempt + 1}: {e}")
                    break

                if attempt < self.retry_policy.max_attempts - 1:
                    delay = self.retry_policy.get_delay(attempt)
                    logger.warning(f"Attempt {attempt + 1} failed: {e}. Retrying in {delay:.2f}s...")
                    time.sleep(delay)
                else:
                    logger.error(f"All {self.retry_policy.max_attempts} attempts failed")

        # All retries exhausted - add to DLQ
        if self.dead_letter_queue and payload is not None:
            self.dead_letter_queue.add(
                payload=payload,
                error=last_error,
                context=context,
                attempt=self.retry_policy.max_attempts,
                max_attempts=self.retry_policy.max_attempts
            )

        raise last_error

    @contextmanager
    def transaction(self, context: Dict[str, Any] = None):
        """Context manager for transactional execution."""
        try:
            yield self
        except Exception as e:
            logger.error(f"Transaction failed: {e}")
            raise


def with_retry(
    retry_policy: RetryPolicy = None,
    circuit_breaker: CircuitBreaker = None,
    dead_letter_queue: DeadLetterQueue = None
):
    """Decorator for adding retry logic to functions."""
    executor = RetryExecutor(retry_policy, circuit_breaker, dead_letter_queue)

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Extract special params
            context = kwargs.pop('_retry_context', {})
            payload = kwargs.pop('_retry_payload', None)
            return executor.execute(func, *args, context=context, payload=payload, **kwargs)
        return wrapper
    return decorator


# Global instances
_default_circuit_breakers: Dict[str, CircuitBreaker] = {}
_default_dead_letter_queues: Dict[str, DeadLetterQueue] = {}


def get_circuit_breaker(name: str, config: CircuitBreakerConfig = None) -> CircuitBreaker:
    """Get or create circuit breaker."""
    if name not in _default_circuit_breakers:
        _default_circuit_breakers[name] = CircuitBreaker(name, config)
    return _default_circuit_breakers[name]


def get_dead_letter_queue(name: str, **kwargs) -> DeadLetterQueue:
    """Get or create dead letter queue."""
    if name not in _default_dead_letter_queues:
        _default_dead_letter_queues[name] = DeadLetterQueue(name, **kwargs)
    return _default_dead_letter_queues[name]


# Pre-configured policies
DEFAULT_RETRY_POLICY = RetryPolicy(
    max_attempts=3,
    base_delay=1.0,
    max_delay=60.0,
    exponential_base=2.0,
    jitter=True
)

AGGRESSIVE_RETRY_POLICY = RetryPolicy(
    max_attempts=5,
    base_delay=0.5,
    max_delay=30.0,
    exponential_base=2.0,
    jitter=True
)

CONSERVATIVE_RETRY_POLICY = RetryPolicy(
    max_attempts=2,
    base_delay=5.0,
    max_delay=120.0,
    exponential_base=3.0,
    jitter=True
)

DEFAULT_CIRCUIT_BREAKER_CONFIG = CircuitBreakerConfig(
    failure_threshold=5,
    success_threshold=2,
    timeout=60.0
)