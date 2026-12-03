"""
Structured Logging Configuration for ETL Pipeline

Provides:
- JSON structured logging
- Correlation IDs for request tracing
- Context enrichment (pipeline, batch, table)
- Multiple output formats (console, file, syslog)
"""

import logging
import logging.config
import json
import sys
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from contextvars import ContextVar
from pathlib import Path
from pythonjsonlogger import jsonlogger

# Context variables for correlation
correlation_id_var: ContextVar[Optional[str]] = ContextVar('correlation_id', default=None)
pipeline_name_var: ContextVar[Optional[str]] = ContextVar('pipeline_name', default=None)
batch_id_var: ContextVar[Optional[str]] = ContextVar('batch_id', default=None)
table_name_var: ContextVar[Optional[str]] = ContextVar('table_name', default=None)
phase_var: ContextVar[Optional[str]] = ContextVar('phase', default=None)


class ETLContextFilter(logging.Filter):
    """Add ETL context to log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get() or 'N/A'
        record.pipeline_name = pipeline_name_var.get() or 'N/A'
        record.batch_id = batch_id_var.get() or 'N/A'
        record.table_name = table_name_var.get() or 'N/A'
        record.phase = phase_var.get() or 'N/A'
        return True


class ETLJsonFormatter(jsonlogger.JsonFormatter):
    """Custom JSON formatter for ETL logs."""

    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]) -> None:
        super().add_fields(log_record, record, message_dict)

        # Standard fields
        log_record['timestamp'] = datetime.utcnow().isoformat() + 'Z'
        log_record['level'] = record.levelname
        log_record['logger'] = record.name
        log_record['message'] = record.getMessage()

        # ETL context fields
        log_record['correlation_id'] = getattr(record, 'correlation_id', 'N/A')
        log_record['pipeline_name'] = getattr(record, 'pipeline_name', 'N/A')
        log_record['batch_id'] = getattr(record, 'batch_id', 'N/A')
        log_record['table_name'] = getattr(record, 'table_name', 'N/A')
        log_record['phase'] = getattr(record, 'phase', 'N/A')

        # Exception info
        if record.exc_info:
            log_record['exception'] = self.formatException(record.exc_info)

        # Extra fields from record
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'created', 'filename', 'funcName',
                          'levelname', 'levelno', 'lineno', 'module', 'msecs',
                          'message', 'msg', 'name', 'pathname', 'process',
                          'processName', 'relativeCreated', 'thread', 'threadName',
                          'exc_info', 'exc_text', 'stack_info', 'correlation_id',
                          'pipeline_name', 'batch_id', 'table_name', 'phase']:
                log_record[key] = value


def get_logging_config(
    log_level: str = 'INFO',
    log_file: Optional[str] = None,
    json_format: bool = True,
    console_output: bool = True
) -> Dict[str, Any]:
    """Generate logging configuration dictionary."""

    formatters = {
        'json': {
            '()': ETLJsonFormatter,
            'fmt': '%(timestamp)s %(level)s %(logger)s %(message)s'
        },
        'console': {
            'format': '%(asctime)s | %(levelname)-8s | %(correlation_id)s | %(pipeline_name)s | %(phase)s | %(table_name)s | %(batch_id)s | %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S'
        }
    }

    handlers = {}

    if console_output:
        handlers['console'] = {
            'class': 'logging.StreamHandler',
            'level': log_level,
            'formatter': 'console' if not json_format else 'json',
            'stream': 'ext://sys.stdout',
            'filters': ['etl_context']
        }

    if log_file:
        handlers['file'] = {
            'class': 'logging.handlers.RotatingFileHandler',
            'level': log_level,
            'formatter': 'json',
            'filename': log_file,
            'maxBytes': 10485760,  # 10MB
            'backupCount': 10,
            'filters': ['etl_context']
        }

        # Separate error file
        handlers['error_file'] = {
            'class': 'logging.handlers.RotatingFileHandler',
            'level': 'ERROR',
            'formatter': 'json',
            'filename': str(Path(log_file).with_suffix('.error.log')),
            'maxBytes': 10485760,
            'backupCount': 10,
            'filters': ['etl_context']
        }

    return {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': formatters,
        'filters': {
            'etl_context': {
                '()': ETLContextFilter
            }
        },
        'handlers': handlers,
        'root': {
            'level': log_level,
            'handlers': list(handlers.keys())
        },
        'loggers': {
            'src.etl': {
                'level': log_level,
                'handlers': list(handlers.keys()),
                'propagate': False
            },
            'sqlalchemy.engine': {
                'level': 'WARNING',
                'handlers': list(handlers.keys()),
                'propagate': False
            },
            'airflow': {
                'level': 'INFO',
                'handlers': list(handlers.keys()),
                'propagate': False
            }
        }
    }


def setup_logging(
    log_level: str = 'INFO',
    log_dir: Optional[str] = None,
    json_format: bool = True,
    console_output: bool = True
) -> None:
    """Setup logging for the ETL pipeline."""

    log_file = None
    if log_dir:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        log_file = str(Path(log_dir) / f'etl_{datetime.utcnow().strftime("%Y%m%d")}.log')

    config = get_logging_config(
        log_level=log_level,
        log_file=log_file,
        json_format=json_format,
        console_output=console_output
    )

    logging.config.dictConfig(config)


class ETLLogger:
    """Enhanced logger with ETL context management."""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)

    def _log(self, level: int, message: str, **kwargs) -> None:
        """Log with extra fields."""
        self.logger.log(level, message, extra=kwargs)

    def debug(self, message: str, **kwargs) -> None:
        self._log(logging.DEBUG, message, **kwargs)

    def info(self, message: str, **kwargs) -> None:
        self._log(logging.INFO, message, **kwargs)

    def warning(self, message: str, **kwargs) -> None:
        self._log(logging.WARNING, message, **kwargs)

    def error(self, message: str, **kwargs) -> None:
        self._log(logging.ERROR, message, **kwargs)

    def critical(self, message: str, **kwargs) -> None:
        self._log(logging.CRITICAL, message, **kwargs)

    def exception(self, message: str, **kwargs) -> None:
        self._log(logging.ERROR, message, exc_info=True, **kwargs)


class ETLContextManager:
    """Context manager for ETL logging context."""

    def __init__(
        self,
        correlation_id: Optional[str] = None,
        pipeline_name: Optional[str] = None,
        batch_id: Optional[str] = None,
        table_name: Optional[str] = None,
        phase: Optional[str] = None
    ):
        self.tokens = []
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self.pipeline_name = pipeline_name
        self.batch_id = batch_id
        self.table_name = table_name
        self.phase = phase

    def __enter__(self):
        self.tokens.append(correlation_id_var.set(self.correlation_id))
        if self.pipeline_name:
            self.tokens.append(pipeline_name_var.set(self.pipeline_name))
        if self.batch_id:
            self.tokens.append(batch_id_var.set(self.batch_id))
        if self.table_name:
            self.tokens.append(table_name_var.set(self.table_name))
        if self.phase:
            self.tokens.append(phase_var.set(self.phase))
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for token in reversed(self.tokens):
            if token is not None:
                try:
                    if token is correlation_id_var.get():
                        correlation_id_var.reset(token)
                    elif token is pipeline_name_var.get():
                        pipeline_name_var.reset(token)
                    elif token is batch_id_var.get():
                        batch_id_var.reset(token)
                    elif token is table_name_var.get():
                        table_name_var.reset(token)
                    elif token is phase_var.get():
                        phase_var.reset(token)
                except ValueError:
                    pass

    def update(self, **kwargs) -> None:
        """Update context values."""
        if 'batch_id' in kwargs:
            self.batch_id = kwargs['batch_id']
            batch_id_var.set(self.batch_id)
        if 'table_name' in kwargs:
            self.table_name = kwargs['table_name']
            table_name_var.set(self.table_name)
        if 'phase' in kwargs:
            self.phase = kwargs['phase']
            phase_var.set(self.phase)


def get_logger(name: str) -> ETLLogger:
    """Get an ETL-enhanced logger."""
    return ETLLogger(name)


# Convenience functions
def set_correlation_id(correlation_id: str) -> None:
    """Set correlation ID for current context."""
    correlation_id_var.set(correlation_id)


def get_correlation_id() -> Optional[str]:
    """Get current correlation ID."""
    return correlation_id_var.get()


def set_pipeline_context(
    pipeline_name: str,
    batch_id: Optional[str] = None,
    table_name: Optional[str] = None,
    phase: Optional[str] = None
) -> ETLContextManager:
    """Set pipeline context and return context manager."""
    return ETLContextManager(
        pipeline_name=pipeline_name,
        batch_id=batch_id,
        table_name=table_name,
        phase=phase
    )