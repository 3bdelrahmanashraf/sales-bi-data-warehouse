"""
ERP Extractor - Extracts data from ERP PostgreSQL database
"""

import logging
from typing import Dict, List, Optional, Any

from .base_extractor import BaseExtractor, ExtractionResult

logger = logging.getLogger(__name__)


class ERPExtractor(BaseExtractor):
    """Extractor for ERP PostgreSQL database."""

    def __init__(self, config: Dict[str, Any], **kwargs):
        super().__init__("erp", config, **kwargs)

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
            'products',
            'sales_orders',
            'sales_order_lines',
            'inventory',
            'purchase_orders',
            'vendors'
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
        """Generate extraction query for ERP tables."""

        table_columns_map = {
            'products': ['product_id', 'product_name', 'category', 'subcategory',
                         'brand', 'sku', 'unit_cost', 'unit_price', 'weight_kg',
                         'is_active', 'is_discountable', 'tax_class', 'created_at', 'updated_at'],
            'sales_orders': ['order_id', 'customer_id', 'store_id', 'order_date',
                             'status', 'total_amount', 'discount_amount', 'tax_amount',
                             'currency', 'sales_rep_id', 'promotion_id', 'created_at', 'updated_at'],
            'sales_order_lines': ['line_id', 'order_id', 'product_id', 'line_number',
                                  'quantity', 'unit_price', 'discount_amount', 'tax_amount',
                                  'line_total', 'created_at', 'updated_at'],
            'inventory': ['inventory_id', 'product_id', 'store_id', 'quantity_on_hand',
                          'quantity_reserved', 'quantity_available', 'reorder_point',
                          'reorder_quantity', 'last_received_date', 'last_count_date',
                          'created_at', 'updated_at'],
            'purchase_orders': ['po_id', 'vendor_id', 'store_id', 'order_date',
                                'expected_date', 'status', 'total_amount', 'currency',
                                'created_at', 'updated_at'],
            'vendors': ['vendor_id', 'vendor_name', 'contact_name', 'email',
                        'phone', 'address', 'city', 'state', 'country',
                        'payment_terms', 'currency', 'is_active', 'created_at', 'updated_at']
        }

        table_columns = {
            'products': ['product_id', 'product_name', 'category', 'subcategory',
                         'brand', 'sku', 'unit_cost', 'unit_price', 'weight_kg',
                         'is_active', 'is_discountable', 'tax_class', 'created_at', 'updated_at'],
            'sales_orders': ['order_id', 'customer_id', 'store_id', 'order_date',
                             'status', 'total_amount', 'discount_amount', 'tax_amount',
                             'currency', 'sales_rep_id', 'promotion_id', 'created_at', 'updated_at'],
            'sales_order_lines': ['line_id', 'order_id', 'product_id', 'line_number',
                                  'quantity', 'unit_price', 'discount_amount', 'tax_amount',
                                  'line_total', 'created_at', 'updated_at'],
            'inventory': ['inventory_id', 'product_id', 'store_id', 'quantity_on_hand',
                          'quantity_reserved', 'quantity_available', 'reorder_point',
                          'reorder_quantity', 'last_received_date', 'last_count_date',
                          'created_at', 'updated_at'],
            'purchase_orders': ['po_id', 'vendor_id', 'store_id', 'order_date',
                                'expected_date', 'status', 'total_amount', 'currency',
                                'created_at', 'updated_at'],
            'vendors': ['vendor_id', 'vendor_name', 'contact_name', 'email',
                        'phone', 'address', 'city', 'state', 'country',
                        'payment_terms', 'currency', 'is_active', 'created_at', 'updated_at']
        }

        table_columns = table_columns_map.get(table_name, ['*'])
        cols_str = ', '.join(table_columns) if table_columns != ['*'] else '*'

        query = f"SELECT {cols_str} FROM {table_name}"

        if incremental and last_max_value is not None:
            inc_col = self.get_incremental_column(table_name)
            query += f" WHERE {inc_col} > '{last_max_value}'"

        query += f" ORDER BY {self.get_incremental_column(table_name)}"

        if batch_limit:
            query += f" LIMIT {batch_limit} OFFSET {batch_offset}"

        return query


class ERPExtractorFactory:
    """Factory for creating ERP extractor instances."""

    @staticmethod
    def create(config: Dict[str, Any], **kwargs) -> 'ERPExtractor':
        return ERPExtractor(config, **kwargs)