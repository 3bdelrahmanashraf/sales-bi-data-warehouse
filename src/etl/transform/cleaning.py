"""
Data Cleaning Transformer - Standard data cleaning operations
"""

import logging
import re
from typing import Dict, List, Optional, Any

import pandas as pd
import numpy as np

from .base_transformer import BaseTransformer, TransformerPipeline

logger = logging.getLogger(__name__)


class CleaningTransformer(BaseTransformer):
    """
    Data cleaning transformer with common cleaning operations.
    """

    def __init__(self, config_path: Optional[str] = None, config: Optional[Dict] = None):
        super().__init__("cleaning", config_path, config)

        # Default cleaning rules
        self.default_rules = {
            'strip_strings': True,
            'lowercase_emails': True,
            'standardize_phone': True,
            'remove_special_chars': True,
            'handle_nulls': True,
            'deduplicate': True
        }

        # Merge with config
        if self.config:
            self.default_rules.update(self.config.get('rules', {}))

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply all cleaning operations."""
        df = df.copy()
        original_count = len(df)

        logger.info(f"Starting cleaning: {len(df)} records")

        # Apply default cleaning rules
        if self.default_rules.get('strip_strings', True):
            df = self._strip_string_columns(df)

        if self.default_rules.get('lowercase_emails', True):
            df = self._lowercase_email_columns(df)

        if self.default_rules.get('standardize_phone', True):
            df = self._standardize_phone_columns(df)

        if self.default_rules.get('remove_special_chars', True):
            df = self._remove_special_characters(df)

        if self.default_rules.get('handle_nulls', True):
            df = self._handle_null_values(df)

        if self.default_rules.get('deduplicate', True):
            df = self._remove_duplicates(df)

        # Apply custom rules from config
        df = self.apply_rules(df)

        final_count = len(df)
        logger.info(f"Cleaning complete: {original_count} -> {final_count} records")

        return df

    def _strip_string_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Strip whitespace from all string columns."""
        str_cols = df.select_dtypes(include=['object', 'string']).columns
        for col in str_cols:
            df[col] = df[col].astype(str).str.strip()
        return df

    def _lowercase_email_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Lowercase email columns."""
        email_cols = [c for c in df.columns if 'email' in c.lower()]
        for col in email_cols:
            df[col] = df[col].astype(str).str.lower().str.strip()
        return df

    def _standardize_phone_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize phone number format."""
        phone_cols = [c for c in df.columns if 'phone' in c.lower() or 'tel' in c.lower()]

        def standardize_phone(phone: str) -> str:
            if pd.isna(phone) or phone == '':
                return ''
            # Remove all non-digits
            digits = re.sub(r'\D', '', str(phone))
            # Format as +1-XXX-XXX-XXXX for US numbers
            if len(digits) == 10:
                return f"+1-{digits[:3]}-{digits[3:6]}-{digits[6:]}"
            elif len(digits) == 11 and digits.startswith('1'):
                return f"+1-{digits[1:4]}-{digits[4:7]}-{digits[7:]}"
            elif len(digits) > 0:
                return f"+{digits}"
            return ''

        for col in df.columns:
            if 'phone' in col.lower() or 'tel' in col.lower():
                df[col] = df[col].apply(standardize_phone)
        return df

    def _remove_special_characters(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove special characters from text columns (keep alphanumeric, spaces, basic punctuation)."""
        text_cols = df.select_dtypes(include=['object', 'string']).columns

        for col in df.columns:
            if df[col].dtype in ['object', 'string']:
                # Skip email, phone, and ID columns
                col_lower = col.lower()
                if any(skip in col_lower for skip in ['email', 'phone', 'tel', '_id', '_key', 'hash']):
                    continue

                # Keep alphanumeric, spaces, basic punctuation (excluding @ and !)
                df[col] = df[col].astype(str).apply(
                    lambda x: re.sub(r'[^\w\s\-\.\,\?\(\)]', '', x) if pd.notna(x) else x
                )
        return df

    def _handle_null_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle null values based on column type."""
        for col in df.columns:
            null_pct = df[col].isnull().mean()

            if null_pct == 0:
                continue

            if null_pct > 0.9:
                # Drop columns with >90% nulls
                logger.warning(f"Dropping column {col}: {null_pct:.1%} null")
                df = df.drop(columns=[col])
                continue

            if df[col].dtype in ['int64', 'float64', 'Int64', 'Float64']:
                # Fill numeric with median
                median_val = df[col].median()
                df[col] = df[col].fillna(median_val)
            elif df[col].dtype in ['object', 'string']:
                # Fill strings with 'Unknown'
                df[col] = df[col].fillna('Unknown')
            elif pd.api.types.is_datetime64_any_dtype(df[col]):
                # Fill dates with min date
                min_date = df[col].min()
                df[col] = df[col].fillna(min_date)

        return df

    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate rows."""
        initial = len(df)
        df = df.drop_duplicates()
        removed = initial - len(df)
        if removed > 0:
            logger.info(f"Removed {removed} duplicate rows")
        return df


class ConformingTransformer(BaseTransformer):
    """
    Data conforming transformer - standardizes values to master data.
    """

    def __init__(self, config_path: Optional[str] = None, config: Optional[Dict] = None):
        super().__init__("conforming", config_path, config)
        self.mappings = self.config.get('mappings', {})

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply conforming rules."""
        df = df.copy()

        # Apply country code standardization
        df = self._standardize_countries(df)

        # Apply currency standardization
        df = self._standardize_currencies(df)

        # Apply unit of measure standardization
        df = self._standardize_uom(df)

        # Apply custom mappings
        for column, mapping in self.mappings.items():
            if column in df.columns:
                df[column] = df[column].map(mapping).fillna(df[column])

        return df

    def _standardize_countries(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize country names to ISO 3166-1 alpha-2 codes."""
        country_cols = [c for c in df.columns if 'country' in c.lower()]

        # Default country map
        default_country_map = {
            'united states': 'US', 'usa': 'US', 'u.s.': 'US', 'united states of america': 'US',
            'canada': 'CA', 'united kingdom': 'GB', 'uk': 'GB', 'great britain': 'GB',
            'germany': 'DE', 'france': 'FR', 'italy': 'IT', 'spain': 'ES',
            'mexico': 'MX', 'brazil': 'BR', 'australia': 'AU', 'japan': 'JP',
            'china': 'CN', 'india': 'IN'
        }

        # Use config mappings if provided, otherwise use defaults
        country_map = self.mappings.get('country', default_country_map)

        for col in df.columns:
            if 'country' in col.lower():
                df[col] = df[col].astype(str).str.lower().map(country_map).fillna(df[col])

        return df

    def _standardize_currencies(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize currency codes to ISO 4217."""
        currency_cols = [c for c in df.columns if 'currency' in c.lower()]

        currency_map = {
            'usd': 'USD', 'us dollars': 'USD', 'dollars': 'USD', '$': 'USD',
            'eur': 'EUR', 'euros': 'EUR', '€': 'EUR',
            'gbp': 'GBP', 'pounds': 'GBP', '£': 'GBP',
            'cad': 'CAD', 'aud': 'AUD', 'jpy': 'JPY', 'cny': 'CNY'
        }

        for col in df.columns:
            if 'currency' in col.lower():
                df[col] = df[col].astype(str).str.lower().map(currency_map).fillna(df[col])

        return df

    def _standardize_uom(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize units of measure."""
        uom_cols = [c for c in df.columns if 'uom' in c.lower() or 'unit' in c.lower()]

        uom_map = {
            'ea': 'EA', 'each': 'EA', 'piece': 'EA', 'pc': 'EA',
            'kg': 'KG', 'kilogram': 'KG', 'kgs': 'KG',
            'lb': 'LB', 'lbs': 'LB', 'pound': 'LB',
            'm': 'M', 'meter': 'M', 'metre': 'M',
            'ft': 'FT', 'feet': 'FT', 'foot': 'FT',
            'l': 'L', 'liter': 'L', 'litre': 'L',
            'ml': 'ML', 'milliliter': 'ML',
            'gal': 'GAL', 'gallon': 'GAL'
        }

        for col in df.columns:
            if any(k in col.lower() for k in ['uom', 'unit', 'measure']):
                df[col] = df[col].astype(str).str.lower().map(uom_map).fillna(df[col])

        return df


class EnrichmentTransformer(BaseTransformer):
    """
    Data enrichment transformer - adds derived columns and external data.
    """

    def __init__(self, config_path: Optional[str] = None, config: Optional[Dict] = None):
        super().__init__("enrichment", config_path, config)

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply enrichment operations."""
        df = df.copy()

        # Add derived date columns
        df = self._add_date_dimensions(df)

        # Add derived numeric columns
        df = self._add_derived_metrics(df)

        # Add customer segmentation
        df = self._add_customer_segments(df)

        return df

    def _add_date_dimensions(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add date-derived columns."""
        date_cols = df.select_dtypes(include=['datetime64']).columns

        for col in date_cols:
            # Use full column name as prefix (only strip _date and _dt suffixes)
            prefix = col.replace('_date', '').replace('_dt', '')
            df[f'{prefix}_year'] = df[col].dt.year
            df[f'{prefix}_month'] = df[col].dt.month
            df[f'{prefix}_quarter'] = df[col].dt.quarter
            df[f'{prefix}_day_of_week'] = df[col].dt.day_of_week  # 0=Monday
            df[f'{prefix}_day_of_month'] = df[col].dt.day
            df[f'{prefix}_week_of_year'] = df[col].dt.isocalendar().week
            df[f'{prefix}_is_weekend'] = df[col].dt.day_of_week >= 5

        return df

    def _add_derived_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add derived numeric metrics."""
        # Profit margin if we have sales and cost
        if 'sales_amount' in df.columns and 'cost_amount' in df.columns:
            df['profit_amount'] = df['sales_amount'] - df['cost_amount']
            df['profit_margin_pct'] = np.where(
                df['sales_amount'] != 0,
                (df['profit_amount'] / df['sales_amount']) * 100,
                0
            )

        # Revenue per unit
        if 'sales_amount' in df.columns and 'quantity' in df.columns:
            df['revenue_per_unit'] = np.where(
                df['quantity'] != 0,
                df['sales_amount'] / df['quantity'],
                0
            )

        return df

    def _add_customer_segments(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add customer segmentation based on available data."""
        if 'customer_id' not in df.columns:
            return df

        # This would typically join with a pre-computed segment table
        # For now, add placeholder
        if 'segment' not in df.columns:
            df['segment'] = 'Unknown'

        return df


class AggregationTransformer(BaseTransformer):
    """
    Aggregation transformer - creates summary tables.
    """

    def __init__(self, config_path: Optional[str] = None, config: Optional[Dict] = None):
        super().__init__("aggregation", config_path, config)
        self.aggregations = self.config.get('aggregations', [])

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply aggregations."""
        results = {}

        for agg_config in self.aggregations:
            name = agg_config.get('name', 'unnamed_agg')
            group_by = agg_config.get('group_by', [])
            metrics = agg_config.get('metrics', {})

            if not group_by or not metrics:
                logger.warning(f"Skipping aggregation {name}: missing group_by or metrics")
                continue

            # Build aggregation dict
            agg_dict = {}
            rename_map = {}
            for metric_name, metric_config in metrics.items():
                col = metric_config.get('column')
                func = metric_config.get('function', 'sum')
                if col in df.columns:
                    agg_dict[col] = func
                    rename_map[col] = f"{col}_{func}"

            if not agg_dict:
                continue

            try:
                result = df.groupby(group_by).agg(agg_dict).reset_index()
                # Rename aggregated columns
                result = result.rename(columns=rename_map)
                results[name] = result
            except Exception as e:
                logger.error(f"Aggregation {name} failed: {e}")

        return results


def create_default_pipeline(config: Optional[Dict] = None) -> TransformerPipeline:
    """Create a default transformation pipeline."""
    return TransformerPipeline([
        CleaningTransformer(config=config.get('cleaning') if config else None),
        ConformingTransformer(config=config.get('conforming') if config else None),
        EnrichmentTransformer(config=config.get('enrichment') if config else None)
    ])