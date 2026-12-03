"""
Alerting and Notification System for ETL Pipeline

Provides:
- Multi-channel notifications (Slack, Email, PagerDuty, Webhook)
- Alert rules with severity levels
- Alert deduplication and grouping
- Escalation policies
- Runbook links
"""

import json
import smtplib
import time
import uuid
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from enum import Enum
from typing import Dict, List, Any, Optional, Callable, Set
from threading import Lock
from collections import defaultdict
import requests
import logging

from .logging_config import get_logger

logger = get_logger(__name__)


class AlertSeverity(Enum):
    """Alert severity levels."""
    INFO = 'info'
    WARNING = 'warning'
    CRITICAL = 'critical'
    PAGER = 'pager'  # Requires immediate human response


class AlertStatus(Enum):
    """Alert lifecycle status."""
    FIRING = 'firing'
    ACKNOWLEDGED = 'acknowledged'
    RESOLVED = 'resolved'
    SUPPRESSED = 'suppressed'


@dataclass
class Alert:
    """Alert representation."""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    title: str = ''
    message: str = ''
    severity: AlertSeverity = AlertSeverity.WARNING
    status: AlertStatus = AlertStatus.FIRING
    source: str = ''  # pipeline, component
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    runbook_url: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    resolved_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    fingerprint: str = ''  # For deduplication
    count: int = 1
    starts_at: datetime = field(default_factory=datetime.utcnow)
    ends_at: Optional[datetime] = None

    def __post_init__(self):
        # Generate fingerprint for deduplication
        if not self.fingerprint:
            fp_parts = [self.source, self.title, json.dumps(self.labels, sort_keys=True)]
            self.fingerprint = str(hash('|'.join(fp_parts)))

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'title': self.title,
            'message': self.message,
            'severity': self.severity.value,
            'status': self.status.value,
            'source': self.source,
            'labels': self.labels,
            'annotations': self.annotations,
            'runbook_url': self.runbook_url,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
            'acknowledged_by': self.acknowledged_by,
            'acknowledged_at': self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            'fingerprint': self.fingerprint,
            'count': self.count,
            'starts_at': self.starts_at.isoformat(),
            'ends_at': self.ends_at.isoformat() if self.ends_at else None
        }


class NotificationChannel(ABC):
    """Abstract base for notification channels."""

    @abstractmethod
    def send(self, alert: Alert, config: Dict[str, Any]) -> bool:
        """Send notification for alert. Returns success."""
        pass

    @abstractmethod
    def get_name(self) -> str:
        """Get channel name."""
        pass


class SlackChannel(NotificationChannel):
    """Slack webhook notification channel."""

    def get_name(self) -> str:
        return 'slack'

    def send(self, alert: Alert, config: Dict[str, Any]) -> bool:
        webhook_url = config.get('webhook_url')
        if not webhook_url:
            logger.warning("Slack webhook URL not configured")
            return False

        # Color based on severity
        color_map = {
            AlertSeverity.INFO: '#36a64f',
            AlertSeverity.WARNING: '#ffcc00',
            AlertSeverity.CRITICAL: '#ff0000',
            AlertSeverity.PAGER: '#8B0000'
        }

        fields = [
            {'title': 'Severity', 'value': alert.severity.value.upper(), 'short': True},
            {'title': 'Source', 'value': alert.source, 'short': True},
            {'title': 'Status', 'value': alert.status.value.upper(), 'short': True},
            {'title': 'Fingerprint', 'value': alert.fingerprint, 'short': True}
        ]

        # Add labels as fields
        for key, value in alert.labels.items():
            fields.append({'title': key, 'value': value, 'short': True})

        payload = {
            'attachments': [{
                'color': color_map.get(alert.severity, '#808080'),
                'title': alert.title,
                'text': alert.message,
                'fields': fields,
                'footer': f'Pipeline: {alert.source} | Alert ID: {alert.id}',
                'ts': int(alert.created_at.timestamp()),
                'actions': [{
                    'type': 'button',
                    'text': 'View Runbook',
                    'url': alert.runbook_url or '#',
                    'style': 'primary'
                }] if alert.runbook_url else []
            }]
        }

        try:
            response = requests.post(webhook_url, json=payload, timeout=10)
            response.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Failed to send Slack notification: {e}")
            return False


class EmailChannel(NotificationChannel):
    """Email notification channel."""

    def get_name(self) -> str:
        return 'email'

    def send(self, alert: Alert, config: Dict[str, Any]) -> bool:
        smtp_host = config.get('smtp_host')
        smtp_port = config.get('smtp_port', 587)
        smtp_user = config.get('smtp_user')
        smtp_password = config.get('smtp_password')
        from_email = config.get('from_email')
        to_emails = config.get('to_emails', [])

        if not all([smtp_host, smtp_user, smtp_password, from_email, to_emails]):
            logger.warning("Email configuration incomplete")
            return False

        subject = f"[{alert.severity.value.upper()}] {alert.title}"

        # Build HTML body
        html = f"""
        <html>
        <body>
            <h2>{alert.title}</h2>
            <p><strong>Severity:</strong> {alert.severity.value.upper()}</p>
            <p><strong>Source:</strong> {alert.source}</p>
            <p><strong>Status:</strong> {alert.status.value.upper()}</p>
            <p><strong>Message:</strong> {alert.message}</p>
            <p><strong>Alert ID:</strong> {alert.id}</p>
            <p><strong>Fingerprint:</strong> {alert.fingerprint}</p>
            <p><strong>Created:</strong> {alert.created_at.isoformat()}</p>
        """

        if alert.labels:
            html += "<h3>Labels</h3><ul>"
            for k, v in alert.labels.items():
                html += f"<li><strong>{k}:</strong> {v}</li>"
            html += "</ul>"

        if alert.annotations:
            html += "<h3>Annotations</h3><ul>"
            for k, v in alert.annotations.items():
                html += f"<li><strong>{k}:</strong> {v}</li>"
            html += "</ul>"

        if alert.runbook_url:
            html += f'<p><a href="{alert.runbook_url}">View Runbook</a></p>'

        html += "</body></html>"

        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = from_email
            msg['To'] = ', '.join(to_emails)
            msg.attach(MIMEText(html, 'html'))

            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)

            return True
        except Exception as e:
            logger.error(f"Failed to send email notification: {e}")
            return False


class PagerDutyChannel(NotificationChannel):
    """PagerDuty Events API v2 channel."""

    def get_name(self) -> str:
        return 'pagerduty'

    def send(self, alert: Alert, config: Dict[str, Any]) -> bool:
        integration_key = config.get('integration_key')
        if not integration_key:
            logger.warning("PagerDuty integration key not configured")
            return False

        event_type = 'trigger' if alert.status == AlertStatus.FIRING else 'resolve'

        payload = {
            'routing_key': integration_key,
            'event_action': event_type,
            'dedup_key': alert.fingerprint,
            'payload': {
                'summary': alert.title,
                'source': alert.source,
                'severity': alert.severity.value,
                'component': alert.source,
                'group': 'etl-pipeline',
                'class': alert.labels.get('error_type', 'etl-error'),
                'custom_details': {
                    'message': alert.message,
                    'labels': alert.labels,
                    'annotations': alert.annotations,
                    'runbook_url': alert.runbook_url,
                    'alert_id': alert.id
                }
            }
        }

        try:
            response = requests.post(
                'https://events.pagerduty.com/v2/enqueue',
                json=payload,
                timeout=10
            )
            response.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Failed to send PagerDuty notification: {e}")
            return False


class WebhookChannel(NotificationChannel):
    """Generic webhook notification channel."""

    def get_name(self) -> str:
        return 'webhook'

    def send(self, alert: Alert, config: Dict[str, Any]) -> bool:
        webhook_url = config.get('url')
        headers = config.get('headers', {'Content-Type': 'application/json'})
        timeout = config.get('timeout', 10)

        if not webhook_url:
            logger.warning("Webhook URL not configured")
            return False

        try:
            response = requests.post(
                webhook_url,
                json=alert.to_dict(),
                headers=headers,
                timeout=timeout
            )
            response.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Failed to send webhook notification: {e}")
            return False


class AlertManager:
    """Central alert management with deduplication, grouping, and routing."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.channels: Dict[str, NotificationChannel] = {}
        self.alerts: Dict[str, Alert] = {}  # fingerprint -> Alert
        self.alert_history: List[Alert] = []
        self._lock = Lock()
        self._suppression_rules: List[Callable[[Alert], bool]] = []
        self._notification_rules: Dict[AlertSeverity, List[str]] = {
            AlertSeverity.INFO: ['slack'],
            AlertSeverity.WARNING: ['slack'],
            AlertSeverity.CRITICAL: ['slack', 'email'],
            AlertSeverity.PAGER: ['pagerduty', 'slack', 'email']
        }
        self._init_channels()

    def _init_channels(self) -> None:
        """Initialize notification channels from config."""
        channel_configs = self.config.get('channels', {})

        if channel_configs.get('slack', {}).get('enabled'):
            self.channels['slack'] = SlackChannel()

        if channel_configs.get('email', {}).get('enabled'):
            self.channels['email'] = EmailChannel()

        if channel_configs.get('pagerduty', {}).get('enabled'):
            self.channels['pagerduty'] = PagerDutyChannel()

        if channel_configs.get('webhook', {}).get('enabled'):
            self.channels['webhook'] = WebhookChannel()

    def add_suppression_rule(self, rule: Callable[[Alert], bool]) -> None:
        """Add a suppression rule."""
        self._suppression_rules.append(rule)

    def set_notification_rule(self, severity: AlertSeverity, channels: List[str]) -> None:
        """Set which channels to use for a severity level."""
        self._notification_rules[severity] = channels

    def fire(self, alert: Alert) -> Alert:
        """Fire a new alert or update existing."""
        with self._lock:
            # Check suppression rules
            for rule in self._suppression_rules:
                if rule(alert):
                    logger.info(f"Alert suppressed by rule: {alert.title}")
                    alert.status = AlertStatus.SUPPRESSED
                    return alert

            # Check for existing alert with same fingerprint
            existing = self.alerts.get(alert.fingerprint)
            if existing:
                # Update existing alert
                existing.count += 1
                existing.updated_at = datetime.utcnow()
                existing.message = alert.message  # Update with latest message
                existing.annotations.update(alert.annotations)
                alert = existing
            else:
                # New alert
                self.alerts[alert.fingerprint] = alert
                self.alert_history.append(alert)

            # Send notifications
            self._send_notifications(alert)

            return alert

    def resolve(self, fingerprint: str, resolved_by: str = 'system') -> bool:
        """Resolve an alert."""
        with self._lock:
            alert = self.alerts.get(fingerprint)
            if not alert:
                return False

            alert.status = AlertStatus.RESOLVED
            alert.resolved_at = datetime.utcnow()
            alert.resolved_by = resolved_by
            alert.ends_at = datetime.utcnow()
            alert.updated_at = datetime.utcnow()

            # Send resolution notifications
            self._send_notifications(alert)

            return True

    def acknowledge(self, fingerprint: str, acknowledged_by: str) -> bool:
        """Acknowledge an alert."""
        with self._lock:
            alert = self.alerts.get(fingerprint)
            if not alert:
                return False

            alert.status = AlertStatus.ACKNOWLEDGED
            alert.acknowledged_by = acknowledged_by
            alert.acknowledged_at = datetime.utcnow()
            alert.updated_at = datetime.utcnow()

            return True

    def get_active_alerts(self, severity: Optional[AlertSeverity] = None) -> List[Alert]:
        """Get active (firing) alerts."""
        with self._lock:
            alerts = [a for a in self.alerts.values() if a.status == AlertStatus.FIRING]
            if severity:
                alerts = [a for a in alerts if a.severity == severity]
            return sorted(alerts, key=lambda a: a.created_at, reverse=True)

    def get_alert_history(self, limit: int = 100) -> List[Alert]:
        """Get alert history."""
        with self._lock:
            return self.alert_history[-limit:]

    def _send_notifications(self, alert: Alert) -> None:
        """Send notifications for alert."""
        channels = self._notification_rules.get(alert.severity, ['slack'])

        for channel_name in channels:
            channel = self.channels.get(channel_name)
            if not channel:
                logger.warning(f"Channel not configured: {channel_name}")
                continue

            channel_config = self.config.get('channels', {}).get(channel_name, {})
            try:
                success = channel.send(alert, channel_config)
                if success:
                    logger.debug(f"Sent {channel_name} notification for alert {alert.id}")
                else:
                    logger.warning(f"Failed to send {channel_name} notification for alert {alert.id}")
            except Exception as e:
                logger.error(f"Error sending {channel_name} notification: {e}")

    def cleanup_old_alerts(self, max_age_hours: int = 24) -> int:
        """Remove resolved alerts older than max_age_hours."""
        with self._lock:
            cutoff = datetime.utcnow() - timedelta(hours=max_age_hours)
            removed = 0
            fingerprints_to_remove = []

            for fp, alert in self.alerts.items():
                if alert.status in (AlertStatus.RESOLVED, AlertStatus.SUPPRESSED):
                    if alert.updated_at and alert.updated_at < cutoff:
                        fingerprints_to_remove.append(fp)
                        removed += 1

            for fp in fingerprints_to_remove:
                del self.alerts[fp]

            return removed


# Convenience functions for common alerts
def create_pipeline_failure_alert(
    pipeline_name: str,
    phase: str,
    table: str,
    error: Exception,
    runbook_url: Optional[str] = None
) -> Alert:
    """Create alert for pipeline failure."""
    return Alert(
        title=f"Pipeline {pipeline_name} failed in {phase}",
        message=f"Failed processing {table}: {type(error).__name__}: {str(error)}",
        severity=AlertSeverity.CRITICAL,
        source=pipeline_name,
        labels={
            'phase': phase,
            'table': table,
            'error_type': type(error).__name__
        },
        annotations={
            'error_message': str(error),
            'error_traceback': str(type(error).__name__)
        },
        runbook_url=runbook_url or f"https://runbooks.company.com/pipeline-failure"
    )


def create_data_quality_alert(
    pipeline_name: str,
    table: str,
    check_type: str,
    details: str,
    severity: AlertSeverity = AlertSeverity.WARNING,
    runbook_url: Optional[str] = None
) -> Alert:
    """Create alert for data quality issue."""
    return Alert(
        title=f"Data quality check failed: {check_type} on {table}",
        message=details,
        severity=severity,
        source=pipeline_name,
        labels={
            'table': table,
            'check_type': check_type
        },
        annotations={
            'details': details
        },
        runbook_url=runbook_url or f"https://runbooks.company.com/data-quality"
    )


def create_sla_breach_alert(
    pipeline_name: str,
    phase: str,
    expected_duration: float,
    actual_duration: float,
    runbook_url: Optional[str] = None
) -> Alert:
    """Create alert for SLA breach."""
    return Alert(
        title=f"SLA breach: {pipeline_name} {phase} exceeded expected duration",
        message=f"Phase {phase} took {actual_duration:.1f}s (expected: {expected_duration:.1f}s)",
        severity=AlertSeverity.WARNING,
        source=pipeline_name,
        labels={
            'phase': phase,
            'sla_breach': 'true'
        },
        annotations={
            'expected_duration_seconds': str(expected_duration),
            'actual_duration_seconds': str(actual_duration)
        },
        runbook_url=runbook_url or f"https://runbooks.company.com/sla-breach"
    )


def create_backlog_alert(
    pipeline_name: str,
    table: str,
    backlog_size: int,
    threshold: int,
    runbook_url: Optional[str] = None
) -> Alert:
    """Create alert for processing backlog."""
    return Alert(
        title=f"Processing backlog growing: {table}",
        message=f"Backlog size {backlog_size} exceeds threshold {threshold}",
        severity=AlertSeverity.WARNING,
        source=pipeline_name,
        labels={
            'table': table,
            'backlog': 'true'
        },
        annotations={
            'backlog_size': str(backlog_size),
            'threshold': str(threshold)
        },
        runbook_url=runbook_url or f"https://runbooks.company.com/backlog"
    )


# Global alert manager
_default_alert_manager: Optional['AlertManager'] = None


def get_alert_manager(config: Dict[str, Any] = None) -> 'AlertManager':
    """Get or create global alert manager."""
    global _default_alert_manager
    if _default_alert_manager is None:
        if config is None:
            config = {}
        _default_alert_manager = AlertManager(config)
    return _default_alert_manager


def init_alert_manager(config: Dict[str, Any]) -> 'AlertManager':
    """Initialize global alert manager."""
    global _default_alert_manager
    _default_alert_manager = AlertManager(config)
    return _default_alert_manager