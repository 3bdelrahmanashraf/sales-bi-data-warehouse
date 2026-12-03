"""
Base Transformer Class - Abstract base class for all data transformers
"""

import logging
import yaml
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class TransformRule:
    """Configuration for a single transformation rule."""
    name: str
    column: str
    operation: str  # rename, cast, fill_null, replace, map, custom
    params: Dict[str, Any] = field(default_factory=dict)
    condition: Optional[str] = None  # Optional condition for applying rule


@dataclass
class TransformResult:
    """Result of a transformation operation."""
    transformer_name: str
    input_records: int
    output_records: int
    started_at: datetime
    completed_at: datetime
    success: bool
    error_message: Optional[str] = None
    rules_applied: List[str] = None
    metadata: Dict[str, Any] = None


class BaseTransformer(ABC):
    """
    Abstract base class for data transformers.

    Provides:
    - Configuration-driven transformations (YAML)
    - Rule-based transformations
    - Pipeline chaining
    - Error handling and logging
    - Data quality checks
    """

    def __init__(
        self,
        name: str,
        config_path: Optional[str] = None,
        config: Optional[Dict] = None
    ):
        """
        Initialize the transformer.

        Args:
            name: Name of this transformer
            config_path: Path to YAML configuration file
            config: Inline configuration dictionary
        """
        self.name = name
        self.config = config or {}
        self.rules: List[Dict] = []
        self._rules_loaded = False

        if config_path:
            self.load_config(config_path)

    def load_config(self, config_path: str) -> None:
        """Load transformation rules from YAML file."""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

        with open(path, 'r') as f:
            config = yaml.safe_load(f)

        self.config = config
        self.rules = config.get('rules', [])
        self._rules_loaded = True
        logger.info(f"Loaded {len(self.rules)} rules for {self.name}")

    def add_rule(self, rule: Dict[str, Any]) -> None:
        """Add a transformation rule programmatically."""
        self.rules.append(rule)

    def clear_rules(self) -> None:
        """Clear all rules."""
        self.rules = []

    @abstractmethod
    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply transformations to DataFrame."""
        pass

    def apply_rules(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply all configured rules to DataFrame."""
        df = df.copy()

        for rule in self.rules:
            rule_name = rule.get('name', 'unnamed')
            column = rule.get('column')
            operation = rule.get('operation')
            params = rule.get('params', {})
            condition = rule.get('condition')

            # Apply condition filter if specified
            mask = None
            if condition:
                try:
                    mask = df.eval(condition)
                except Exception as e:
                    logger.warning(f"Condition eval failed for {rule.get('name')}: {e}")
                    mask = pd.Series([True] * len(df), index=df.index)

            try:
                df = self._apply_operation(df, column, operation, params, mask)
                logger.debug(f"Applied rule: {rule.get('name')}")
            except Exception as e:
                logger.error(f"Rule {rule.get('name')} failed: {e}")
                raise

        return df

    def _apply_operation(
        self,
        df: pd.DataFrame,
        column: str,
        operation: str,
        params: Dict,
        mask: Optional[pd.Series] = None
    ) -> pd.DataFrame:
        """Apply a single transformation operation."""
        df = df.copy()

        if mask is not None:
            target = df.loc[mask, column]
            indexer = mask
        else:
            target = df[column]
            indexer = slice(None)

        if operation == 'rename':
            new_name = params.get('new_name')
            df = df.rename(columns={column: new_name})

        elif operation == 'cast':
            dtype = params.get('dtype', 'string')
            try:
                df[column] = target.astype(dtype)
            except Exception as e:
                logger.warning(f"Cast failed for {column}: {e}")

        elif operation == 'fill_null':
            value = params.get('value', '')
            df.loc[indexer, column] = target.fillna(value)

        elif operation == 'replace':
            pattern = params.get('pattern')
            replacement = params.get('replacement', '')
            regex = params.get('regex', True)  # Default to True for substring replacement
            df.loc[indexer, column] = target.replace(pattern, replacement, regex=regex)

        elif operation == 'map':
            mapping = params.get('mapping', {})
            default = params.get('default')
            df.loc[indexer, column] = target.map(mapping).fillna(default if default else target)

        elif operation == 'strip':
            df.loc[indexer, column] = target.str.strip()

        elif operation == 'lower':
            df.loc[indexer, column] = target.str.lower()

        elif operation == 'upper':
            df.loc[indexer, column] = target.str.upper()

        elif operation == 'date_parse':
            fmt = params.get('format', '%Y-%m-%d')
            errors = params.get('errors', 'coerce')
            parsed = pd.to_datetime(target, format=fmt, errors=errors)
            df[column] = parsed

        elif operation == 'custom':
            func = params.get('function')
            if callable(func):
                df.loc[indexer, column] = target.apply(func)

        else:
            logger.warning(f"Unknown operation: {operation}")

        return df

    def validate(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Run validation checks on transformed data.

        Returns:
            Dict with validation results
        """
        results = {
            'total_records': len(df),
            'null_counts': df.isnull().sum().to_dict(),
            'duplicate_rows': int(df.duplicated().sum()),
            'column_types': df.dtypes.astype(str).to_dict()
        }

        # Check for required columns
        required = self.config.get('required_columns', [])
        missing = [c for c in required if c not in df.columns]
        if missing:
            results['missing_required_columns'] = missing

        return results


class TransformerPipeline:
    """
    Pipeline for chaining multiple transformers.
    """

    def __init__(self, transformers: List[BaseTransformer]):
        self.transformers = transformers

    def add(self, transformer: BaseTransformer) -> 'TransformerPipeline':
        self.transformers.append(transformer)
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply all transformers in sequence."""
        for transformer in self.transformers:
            logger.info(f"Applying transformer: {transformer.name}")
            df = transformer.transform(df)
            logger.info(f"Completed {transformer.name}: {len(df)} records")
        return df

    def validate_all(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Run validation on all transformers."""
        results = {}
        for transformer in self.transformers:
            results[transformer.name] = transformer.validate(df)
        return results