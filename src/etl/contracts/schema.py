"""
Data Contracts and Schema Validation for ETL Pipeline

Provides:
- Schema definition and validation
- Data contract enforcement
- Schema evolution with compatibility checks
- Automated validation at pipeline boundaries
"""

import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Union, Callable, Type
from collections import defaultdict
import pandas as pd


class DataType(Enum):
    """Supported data types."""
    STRING = 'string'
    INTEGER = 'integer'
    LONG = 'long'
    FLOAT = 'float'
    DOUBLE = 'double'
    DECIMAL = 'decimal'
    BOOLEAN = 'boolean'
    DATE = 'date'
    TIMESTAMP = 'timestamp'
    TIME = 'time'
    BINARY = 'binary'
    ARRAY = 'array'
    MAP = 'map'
    STRUCT = 'struct'


class CompatibilityMode(Enum):
    """Schema evolution compatibility modes."""
    BACKWARD = 'backward'      # New schema can read old data
    FORWARD = 'forward'        # Old schema can read new data
    FULL = 'full'              # Both backward and forward
    NONE = 'none'              # No compatibility required


class ConstraintType(Enum):
    """Data quality constraint types."""
    NOT_NULL = 'not_null'
    UNIQUE = 'unique'
    CHECK = 'check'
    PRIMARY_KEY = 'primary_key'
    FOREIGN_KEY = 'foreign_key'
    RANGE = 'range'
    REGEX = 'regex'
    ENUM = 'enum'
    CUSTOM = 'custom'


@dataclass
class ColumnContract:
    """Contract for a single column."""
    name: str
    data_type: DataType
    nullable: bool = True
    description: str = ''
    constraints: List['ColumnConstraint'] = field(default_factory=list)
    default_value: Any = None
    pii: bool = False  # Personally Identifiable Information
    tags: Dict[str, str] = field(default_factory=dict)

    def validate(self, value: Any, row_context: Dict[str, Any] = None) -> List[str]:
        """Validate a single value against constraints."""
        errors = []

        # Null check
        if value is None or (isinstance(value, str) and value == ''):
            if not self.nullable:
                errors.append(f"Column '{self.name}' is not nullable but got null")
            return errors

        # Type check
        type_errors = self._validate_type(value)
        errors.extend(type_errors)

        # Constraint checks
        for constraint in self.constraints:
            constraint_errors = constraint.validate(value, row_context)
            errors.extend(constraint_errors)

        return errors

    def _validate_type(self, value: Any) -> List[str]:
        """Validate value matches declared data type."""
        errors = []

        type_checks = {
            DataType.STRING: lambda v: isinstance(v, str),
            DataType.INTEGER: lambda v: isinstance(v, int) and not isinstance(v, bool),
            DataType.LONG: lambda v: isinstance(v, int),
            DataType.FLOAT: lambda v: isinstance(v, (int, float)),
            DataType.DOUBLE: lambda v: isinstance(v, (int, float)),
            DataType.DECIMAL: lambda v: isinstance(v, (int, float, str)),
            DataType.BOOLEAN: lambda v: isinstance(v, bool),
            DataType.DATE: lambda v: isinstance(v, (str, datetime)),
            DataType.TIMESTAMP: lambda v: isinstance(v, (str, datetime)),
        }

        check = type_checks.get(self.data_type)
        if check and not check(value):
            errors.append(f"Column '{self.name}': expected {self.data_type.value}, got {type(value).__name__}")

        return errors


@dataclass
class ColumnConstraint:
    """Constraint on a column."""
    constraint_type: ConstraintType
    parameters: Dict[str, Any] = field(default_factory=dict)
    message: str = ''
    severity: str = 'error'  # error, warning

    def validate(self, value: Any, row_context: Dict[str, Any] = None) -> List[str]:
        """Validate value against this constraint."""
        errors = []

        if self.constraint_type == ConstraintType.NOT_NULL:
            if value is None:
                errors.append(self.message or f"Value cannot be null")

        elif self.constraint_type == ConstraintType.UNIQUE:
            # Handled at dataset level
            pass

        elif self.constraint_type == ConstraintType.RANGE:
            min_val = self.parameters.get('min')
            max_val = self.parameters.get('max')
            if min_val is not None and value < min_val:
                errors.append(self.message or f"Value {value} below minimum {min_val}")
            if max_val is not None and value > max_val:
                errors.append(self.message or f"Value {value} above maximum {max_val}")

        elif self.constraint_type == ConstraintType.REGEX:
            pattern = self.parameters.get('pattern')
            if pattern and isinstance(value, str):
                if not re.match(pattern, value):
                    errors.append(self.message or f"Value '{value}' does not match pattern '{pattern}'")

        elif self.constraint_type == ConstraintType.ENUM:
            allowed = self.parameters.get('values', [])
            if value not in allowed:
                errors.append(self.message or f"Value '{value}' not in allowed values: {allowed}")

        elif self.constraint_type == ConstraintType.CHECK:
            expression = self.parameters.get('expression')
            if expression and row_context:
                try:
                    # Safe evaluation context
                    context = {**row_context, 'value': value}
                    result = eval(expression, {"__builtins__": {}}, context)
                    if not result:
                        errors.append(self.message or f"Check constraint failed: {expression}")
                except Exception as e:
                    errors.append(f"Check constraint evaluation error: {e}")

        elif self.constraint_type == ConstraintType.CUSTOM:
            validator = self.parameters.get('validator')
            if validator and callable(validator):
                try:
                    result = validator(value, row_context)
                    if not result:
                        errors.append(self.message or f"Custom validation failed")
                except Exception as e:
                    errors.append(f"Custom validator error: {e}")

        return errors


@dataclass
class TableContract:
    """Contract for a table/schema."""
    name: str
    namespace: str = 'default'
    version: int = 1
    columns: List[ColumnContract] = field(default_factory=list)
    primary_key: List[str] = field(default_factory=list)
    description: str = ''
    compatibility_mode: CompatibilityMode = CompatibilityMode.BACKWARD
    partitioning: Dict[str, Any] = field(default_factory=dict)
    clustering: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    checksum: str = ''

    def __post_init__(self):
        self.checksum = self._compute_checksum()

    def _compute_checksum(self) -> str:
        """Compute checksum for contract versioning."""
        content = f"{self.name}:{self.version}:"
        content += "|".join(f"{c.name}:{c.data_type.value}:{c.nullable}" for c in self.columns)
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def get_column(self, name: str) -> Optional[ColumnContract]:
        """Get column by name."""
        for col in self.columns:
            if col.name == name:
                return col
        return None

    def validate_row(self, row: Dict[str, Any]) -> List[str]:
        """Validate a single row against contract."""
        errors = []

        # Check required columns
        for col in self.columns:
            if col.name not in row:
                if not col.nullable and col.default_value is None:
                    errors.append(f"Missing required column: {col.name}")
                continue

            value = row[col.name]
            col_errors = col.validate(value, row)
            errors.extend([f"{col.name}: {e}" for e in col_errors])

        # Check for extra columns
        defined_columns = {c.name for c in self.columns}
        extra_columns = set(row.keys()) - defined_columns
        if extra_columns:
            errors.append(f"Unexpected columns: {extra_columns}")

        # Primary key uniqueness (handled at dataset level)
        return errors

    def validate_dataframe(self, df: pd.DataFrame, sample_size: int = None) -> Dict[str, Any]:
        """Validate entire DataFrame against contract."""
        if sample_size and len(df) > sample_size:
            df = df.sample(n=sample_size, random_state=42)

        results = {
            'total_rows': len(df),
            'valid_rows': 0,
            'invalid_rows': 0,
            'errors': [],
            'column_stats': {}
        }

        for idx, row in df.iterrows():
            row_dict = row.to_dict()
            errors = self.validate_row(row_dict)
            if errors:
                results['invalid_rows'] += 1
                results['errors'].append({
                    'row_index': idx,
                    'errors': errors
                })
            else:
                results['valid_rows'] += 1

        # Column statistics
        for col in self.columns:
            if col.name in df.columns:
                series = df[col.name]
                results['column_stats'][col.name] = {
                    'null_count': int(series.isnull().sum()),
                    'null_pct': float(series.isnull().mean()),
                    'unique_count': int(series.nunique()),
                    'dtype': str(series.dtype)
                }

                if col.data_type in (DataType.INTEGER, DataType.LONG, DataType.FLOAT, DataType.DOUBLE):
                    results['column_stats'][col.name].update({
                        'min': float(series.min()) if not series.isnull().all() else None,
                        'max': float(series.max()) if not series.isnull().all() else None,
                        'mean': float(series.mean()) if not series.isnull().all() else None,
                        'std': float(series.std()) if not series.isnull().all() else None
                    })

        return results

    def check_compatibility(self, other: 'TableContract') -> Dict[str, Any]:
        """Check compatibility with another contract version."""
        result = {
            'compatible': True,
            'mode': self.compatibility_mode.value,
            'issues': []
        }

        # Column-level checks
        self_cols = {c.name: c for c in self.columns}
        other_cols = {c.name: c for c in other.columns}

        # Check for removed columns
        for name, col in self_cols.items():
            if name not in other_cols:
                if self.compatibility_mode in (CompatibilityMode.BACKWARD, CompatibilityMode.FULL):
                    if not col.nullable and col.default_value is None:
                        result['compatible'] = False
                        result['issues'].append(f"Removed required column: {name}")

        # Check for added columns
        for name, col in other_cols.items():
            if name not in self_cols:
                if self.compatibility_mode in (CompatibilityMode.FORWARD, CompatibilityMode.FULL):
                    if not col.nullable and col.default_value is None:
                        result['compatible'] = False
                        result['issues'].append(f"Added required column without default: {name}")

        # Check type changes
        for name in set(self_cols.keys()) & set(other_cols.keys()):
            if self_cols[name].data_type != other_cols[name].data_type:
                result['issues'].append(f"Type changed for column {name}: {self_cols[name].data_type.value} -> {other_cols[name].data_type.value}")

            if self_cols[name].nullable != other_cols[name].nullable:
                if not other_cols[name].nullable and self_cols[name].nullable:
                    if self.compatibility_mode in (CompatibilityMode.BACKWARD, CompatibilityMode.FULL):
                        result['compatible'] = False
                        result['issues'].append(f"Column {name} became non-nullable")

        return result

    def to_json(self) -> str:
        """Serialize contract to JSON."""
        return json.dumps(asdict(self), indent=2, default=str)

    @classmethod
    def from_json(cls, json_str: str) -> 'TableContract':
        """Deserialize contract from JSON."""
        data = json.loads(json_str)
        columns = [ColumnContract(**c) for c in data.get('columns', [])]
        data['columns'] = columns
        data['data_type'] = DataType(data['data_type']) if isinstance(data.get('data_type'), str) else data.get('data_type')
        return cls(**data)


class ContractRegistry:
    """Registry for managing table contracts."""

    def __init__(self):
        self.contracts: Dict[str, TableContract] = {}  # namespace.table -> contract
        self.version_history: Dict[str, List[TableContract]] = defaultdict(list)

    def register(self, contract: TableContract) -> None:
        """Register a contract."""
        key = f"{contract.namespace}.{contract.name}"
        self.contracts[key] = contract
        self.version_history[key].append(contract)

    def get(self, namespace: str, name: str, version: int = None) -> Optional[TableContract]:
        """Get contract by name and optional version."""
        key = f"{namespace}.{name}"
        if key not in self.contracts:
            return None

        if version is None:
            return self.contracts[key]

        for contract in self.version_history[key]:
            if contract.version == version:
                return contract
        return None

    def get_latest(self, namespace: str, name: str) -> Optional[TableContract]:
        """Get latest version of contract."""
        key = f"{namespace}.{name}"
        return self.contracts.get(key)

    def validate_dataframe(
        self,
        namespace: str,
        table_name: str,
        df: pd.DataFrame,
        version: int = None
    ) -> Dict[str, Any]:
        """Validate DataFrame against registered contract."""
        contract = self.get(namespace, table_name, version)
        if not contract:
            return {
                'valid': False,
                'errors': [f"No contract found for {namespace}.{table_name}"]
            }

        return contract.validate_dataframe(df)

    def check_compatibility(
        self,
        namespace: str,
        name: str,
        new_contract: TableContract
    ) -> Dict[str, Any]:
        """Check compatibility of new contract with existing."""
        existing = self.get_latest(namespace, name)
        if not existing:
            return {'compatible': True, 'issues': ['No existing contract to compare']}

        return existing.check_compatibility(new_contract)

    def list_contracts(self) -> List[Dict[str, Any]]:
        """List all registered contracts."""
        return [
            {
                'namespace': c.namespace,
                'name': c.name,
                'version': c.version,
                'checksum': c.checksum,
                'columns': len(c.columns),
                'updated_at': c.updated_at.isoformat()
            }
            for c in self.contracts.values()
        ]


# Pre-built contract builders
def create_column(
    name: str,
    data_type: Union[DataType, str],
    nullable: bool = True,
    description: str = '',
    constraints: List[ColumnConstraint] = None,
    **kwargs
) -> ColumnContract:
    """Create a column contract."""
    if isinstance(data_type, str):
        data_type = DataType(data_type.lower())
    return ColumnContract(
        name=name,
        data_type=data_type,
        nullable=nullable,
        description=description,
        constraints=constraints or [],
        **kwargs
    )


def not_null(message: str = '') -> ColumnConstraint:
    """Not null constraint."""
    return ColumnConstraint(ConstraintType.NOT_NULL, message=message or "Value cannot be null")


def unique() -> ColumnConstraint:
    """Unique constraint."""
    return ColumnConstraint(ConstraintType.UNIQUE, message="Value must be unique")


def range_check(min_val: Any = None, max_val: Any = None, message: str = '') -> ColumnConstraint:
    """Range constraint."""
    params = {}
    if min_val is not None:
        params['min'] = min_val
    if max_val is not None:
        params['max'] = max_val
    return ColumnConstraint(ConstraintType.RANGE, parameters=params, message=message)


def regex(pattern: str, message: str = '') -> ColumnConstraint:
    """Regex pattern constraint."""
    return ColumnConstraint(ConstraintType.REGEX, parameters={'pattern': pattern}, message=message)


def enum(values: List[Any], message: str = '') -> ColumnConstraint:
    """Enum constraint."""
    return ColumnConstraint(ConstraintType.ENUM, parameters={'values': values}, message=message)


def check(expression: str, message: str = '') -> ColumnConstraint:
    """Check constraint with expression."""
    return ColumnConstraint(ConstraintType.CHECK, parameters={'expression': expression}, message=message)


def custom(validator: Callable, message: str = '') -> ColumnConstraint:
    """Custom validator constraint."""
    return ColumnConstraint(ConstraintType.CUSTOM, parameters={'validator': validator}, message=message)


# Common table contract templates
def create_staging_contract(table_name: str, columns: List[ColumnContract]) -> TableContract:
    """Create staging table contract."""
    return TableContract(
        name=table_name,
        namespace='staging',
        version=1,
        columns=columns,
        description=f'Staging table for {table_name}',
        compatibility_mode=CompatibilityMode.FULL
    )


def create_warehouse_contract(table_name: str, columns: List[ColumnContract], primary_key: List[str]) -> TableContract:
    """Create warehouse dimension/fact table contract."""
    return TableContract(
        name=table_name,
        namespace='warehouse',
        version=1,
        columns=columns,
        primary_key=primary_key,
        description=f'Warehouse table {table_name}',
        compatibility_mode=CompatibilityMode.BACKWARD
    )


def create_mart_contract(table_name: str, columns: List[ColumnContract]) -> TableContract:
    """Create mart table contract."""
    return TableContract(
        name=table_name,
        namespace='marts',
        version=1,
        columns=columns,
        description=f'Mart table {table_name}',
        compatibility_mode=CompatibilityMode.BACKWARD
    )