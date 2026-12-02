"""
CRM Extractor - Extracts data from CRM PostgreSQL database
"""

import logging
from typing import Dict, List, Optional, Any

from .base_extractor import BaseExtractor, ExtractionResult

logger = logging.getLogger(__name__)


class CRMExtractor(BaseExtractor):
    """Extractor for CRM PostgreSQL database."""

    def __init__(self, config: Dict[str, Any], **kwargs):
        super().__init__("crm", config, **kwargs)

    def get_connection_config(self) -> Dict[str, Any]:
        return {
            'type': 'postgresql',
            'host': self.config.get('host'),
            'port': self.config.get('port', 5432),
            'database': self.config.get('database'),
            'username': self.config.get('username'),
            'password': self.config.get('password')
        }

    def get_tables_to_extract(self) -> List[str]:
        return self.config.get('tables', [
            'customers',
            'accounts',
            'contacts',
            'opportunities',
            'activities'
        ])

    def get_incremental_column(self, table_name: str) -> Optional[str]:
        return self.config.get('incremental_column', 'updated_at')

    def get_extract_query(
        self,
        table_name: str,
        incremental: bool = False,
        last_max_value: Optional[Any] = None,
        batch_offset: int = 0,
        batch_limit: Optional[int] = None
    ) -> str:
        """Generate extraction query for CRM tables."""

        columns = {
            'customers': [
                'customer_id', 'first_name', 'last_name', 'email', 'phone',
                'address', 'city', 'state', 'country', 'postal_code',
                'segment', 'tier', 'acquisition_channel', 'acquisition_date',
                'created_at', 'updated_at'
            ],
            'accounts': [
                'account_id', 'account_name', 'account_type', 'industry',
                'website', 'phone', 'address', 'city', 'state', 'country',
                'annual_revenue', 'employee_count', 'owner_id', 'parent_account_id',
                'created_at', 'updated_at'
            ],
            'contacts': [
                'contact_id', 'account_id', 'first_name', 'last_name', 'email',
                'phone', 'title', 'department', 'is_primary', 'created_at', 'updated_at'
            ],
            'opportunities': [
                'opportunity_id', 'account_id', 'contact_id', 'owner_id',
                'stage', 'amount', 'probability', 'close_date', 'lead_source',
                'campaign_id', 'created_at', 'updated_at'
            ],
            'activities': [
                'activity_id', 'opportunity_id', 'contact_id', 'account_id',
                'activity_type', 'subject', 'description', 'due_date',
                'completed_at', 'owner_id', 'created_at', 'updated_at'
            ]
        }

        table_columns = columns.get(table_name, ['*'])
        cols_str = ', '.join(table_columns) if table_columns != ['*'] else '*'

        query = f"SELECT {cols_str} FROM {table_name}"

        if incremental and last_max_value is not None:
            inc_col = self.get_incremental_column(table_name)
            query += f" WHERE {inc_col} > '{last_max_value}'"

        query += f" ORDER BY {self.get_incremental_column(table_name)}"

        if batch_limit:
            query += f" LIMIT {batch_limit} OFFSET {batch_offset}"

        return query


class CRMExtractorFactory:
    """Factory for creating CRM extractor instances."""

    @staticmethod
    def create(config: Dict[str, Any], **kwargs) -> 'CRMExtractor':
        return CRMExtractor(config, **kwargs)