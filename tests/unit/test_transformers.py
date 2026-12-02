"""
Unit tests for ETL Transformers
"""

import sys
import pytest
from datetime import datetime, date
from pathlib import Path

import pandas as pd
import numpy as np

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from src.etl.transform.base_transformer import BaseTransformer, TransformerPipeline, TransformRule, TransformResult
from src.etl.transform.cleaning import CleaningTransformer, ConformingTransformer, EnrichmentTransformer, AggregationTransformer, create_default_pipeline


class TestBaseTransformer:
    """Tests for BaseTransformer abstract class."""

    @pytest.fixture
    def concrete_transformer(self):
        """Create a concrete transformer instance for testing."""
        class ConcreteTransformer(BaseTransformer):
            def transform(self, df: pd.DataFrame) -> pd.DataFrame:
                return df
        return ConcreteTransformer(name="test_transformer")

    def test_transformer_creation(self, concrete_transformer):
        """Test base transformer creation."""
        assert concrete_transformer.name == "test_transformer"
        assert concrete_transformer.rules == []

    def test_add_rule(self, concrete_transformer):
        """Test adding rules programmatically."""
        concrete_transformer.add_rule({
            'name': 'test_rule',
            'column': 'email',
            'operation': 'lower',
            'params': {}
        })
        assert len(concrete_transformer.rules) == 1
        assert concrete_transformer.rules[0]['name'] == 'test_rule'

    def test_clear_rules(self, concrete_transformer):
        """Test clearing rules."""
        concrete_transformer.add_rule({'name': 'rule1', 'column': 'col1', 'operation': 'lower', 'params': {}})
        concrete_transformer.clear_rules()
        assert concrete_transformer.rules == []

    def test_load_config_yaml(self, tmp_path):
        """Test loading config from YAML."""
        config_file = tmp_path / "transform_config.yaml"
        config_file.write_text("""
rules:
  - name: "lowercase_email"
    column: "email"
    operation: "lower"
    params: {}
  - name: "strip_name"
    column: "name"
    operation: "strip"
    params: {}
""")
        class ConcreteTransformer(BaseTransformer):
            def transform(self, df: pd.DataFrame) -> pd.DataFrame:
                return df
        transformer = ConcreteTransformer(name="test", config_path=str(config_file))
        assert len(transformer.rules) == 2
        assert transformer.rules[0]['name'] == 'lowercase_email'

    def test_add_rule_programmatically(self):
        class ConcreteTransformer(BaseTransformer):
            def transform(self, df: pd.DataFrame) -> pd.DataFrame:
                return df
        transformer = ConcreteTransformer(name="test")
        rule = TransformRule(
            name="custom_rule",
            column="name",
            operation="custom",
            params={"function": lambda x: x.upper()}
        )
        transformer.add_rule({
            'name': rule.name,
            'column': rule.column,
            'operation': rule.operation,
            'params': rule.params
        })
        assert len(transformer.rules) == 1

    def test_apply_operation_lower(self):
        """Test lower operation."""
        class ConcreteTransformer(BaseTransformer):
            def transform(self, df: pd.DataFrame) -> pd.DataFrame:
                return df
        transformer = ConcreteTransformer(name="test")
        df = pd.DataFrame({'email': ['TEST@EXAMPLE.COM', 'USER@DOMAIN.COM']})
        result = transformer._apply_operation(df, 'email', 'lower', {}, None)
        assert result['email'].iloc[0] == 'test@example.com'
        assert result['email'].iloc[1] == 'user@domain.com'

    def test_apply_operation_upper(self, concrete_transformer):
        df = pd.DataFrame({'name': ['john', 'jane']})
        result = concrete_transformer._apply_operation(df, 'name', 'upper', {}, None)
        assert result['name'].iloc[0] == 'JOHN'

    def test_apply_operation_strip(self, concrete_transformer):
        df = pd.DataFrame({'name': ['  john  ', '  jane  ']})
        result = concrete_transformer._apply_operation(df, 'name', 'strip', {}, None)
        assert result['name'].iloc[0] == 'john'

    def test_apply_operation_fill_null(self, concrete_transformer):
        df = pd.DataFrame({'value': [1, None, 3]})
        result = concrete_transformer._apply_operation(df, 'value', 'fill_null', {'value': 0}, None)
        assert result['value'].iloc[1] == 0

    def test_apply_operation_replace(self, concrete_transformer):
        df = pd.DataFrame({'text': ['hello world', 'hello there']})
        result = concrete_transformer._apply_operation(df, 'text', 'replace', {'pattern': 'world', 'replacement': 'universe'}, None)
        assert result['text'].iloc[0] == 'hello universe'

    def test_apply_operation_map(self, concrete_transformer):
        df = pd.DataFrame({'country': ['usa', 'canada', 'mexico']})
        mapping = {'usa': 'US', 'canada': 'CA', 'mexico': 'MX'}
        result = concrete_transformer._apply_operation(df, 'country', 'map', {'mapping': mapping, 'default': 'XX'}, None)
        assert result['country'].iloc[0] == 'US'
        assert result['country'].iloc[2] == 'MX'

    def test_apply_operation_date_parse(self, concrete_transformer):
        df = pd.DataFrame({'date_str': ['2024-01-15', '2024-12-25']})
        result = concrete_transformer._apply_operation(df, 'date_str', 'date_parse', {'format': '%Y-%m-%d'}, None)
        assert result['date_str'].iloc[0] == pd.Timestamp('2024-01-15')

    def test_apply_operation_custom(self, concrete_transformer):
        df = pd.DataFrame({'value': [1, 2, 3]})
        result = concrete_transformer._apply_operation(df, 'value', 'custom', {'function': lambda x: x * 2}, None)
        assert result['value'].iloc[0] == 2
        assert result['value'].iloc[2] == 6

    def test_validate(self):
        class ConcreteTransformer(BaseTransformer):
            def transform(self, df: pd.DataFrame) -> pd.DataFrame:
                return df
        transformer = ConcreteTransformer(name="test", config={'required_columns': ['id', 'name']})
        df = pd.DataFrame({'id': [1, 2], 'name': ['a', 'b'], 'extra': [1, 2]})
        result = transformer.validate(df)
        assert result['total_records'] == 2
        assert 'id' in result['column_types']
        assert 'name' in result['column_types']
        assert result['duplicate_rows'] == 0
        assert 'missing_required_columns' not in result

    def test_validate_missing_required(self):
        class ConcreteTransformer(BaseTransformer):
            def transform(self, df: pd.DataFrame) -> pd.DataFrame:
                return df
        transformer = ConcreteTransformer(name="test", config={'required_columns': ['id', 'name', 'email']})
        df = pd.DataFrame({'id': [1], 'name': ['test']})
        result = transformer.validate(df)
        assert 'missing_required_columns' in result
        assert 'email' in result['missing_required_columns']


class TestCleaningTransformer:
    """Tests for CleaningTransformer."""

    @pytest.fixture
    def cleaning_transformer(self):
        return CleaningTransformer(config={
            'rules': {
                'strip_strings': True,
                'lowercase_emails': True,
                'standardize_phone': True,
                'handle_nulls': True,
                'deduplicate': True
            }
        })

    def test_strip_string_columns(self, cleaning_transformer):
        df = pd.DataFrame({'name': ['  john  ', '  jane  '], 'city': ['  nyc  ', '  la  ']})
        result = cleaning_transformer._strip_string_columns(df)
        assert result['name'].iloc[0] == 'john'
        assert result['city'].iloc[0] == 'nyc'

    def test_lowercase_email_columns(self, cleaning_transformer):
        df = pd.DataFrame({'email': ['TEST@EXAMPLE.COM', 'USER@DOMAIN.COM']})
        result = cleaning_transformer._lowercase_email_columns(df)
        assert result['email'].iloc[0] == 'test@example.com'

    def test_standardize_phone_columns(self, cleaning_transformer):
        df = pd.DataFrame({'phone': ['1234567890', '15551234567']})
        result = cleaning_transformer._standardize_phone_columns(df)
        assert result['phone'].iloc[0] == '+1-123-456-7890'
        assert result['phone'].iloc[1] == '+1-555-123-4567'

    def test_remove_special_characters(self, cleaning_transformer):
        df = pd.DataFrame({'name': ['john@doe!', 'jane#doe$']})
        result = cleaning_transformer._remove_special_characters(df)
        assert '@' not in result['name'].iloc[0]
        assert '!' not in result['name'].iloc[0]

    def test_handle_null_values_numeric(self, cleaning_transformer):
        df = pd.DataFrame({'value': [1.0, np.nan, 3.0]})
        result = cleaning_transformer._handle_null_values(df)
        assert not result['value'].isna().any()
        assert result['value'].iloc[1] == 2.0  # median

    def test_handle_null_values_string(self, cleaning_transformer):
        df = pd.DataFrame({'name': ['john', None, 'jane']})
        result = cleaning_transformer._handle_null_values(df)
        assert not result['name'].isna().any()
        assert result['name'].iloc[1] == 'Unknown'

    def test_remove_duplicates(self, cleaning_transformer):
        df = pd.DataFrame({'id': [1, 1, 2], 'name': ['a', 'a', 'b']})
        result = cleaning_transformer._remove_duplicates(df)
        assert len(result) == 2

    def test_transform_full_pipeline(self, cleaning_transformer):
        df = pd.DataFrame({
            'name': ['  JOHN  ', '  JANE  '],
            'email': ['TEST@EXAMPLE.COM', 'USER@DOMAIN.COM'],
            'phone': ['1234567890', '15551234567'],
            'value': [1.0, np.nan],
            'duplicate_col': ['a', 'a']
        })
        # Add duplicate row
        df = pd.concat([df, df.iloc[[0]]], ignore_index=True)

        result = cleaning_transformer.transform(df)
        assert len(result) == 2  # deduplicated
        assert result['name'].iloc[0] == 'JOHN'
        assert result['email'].iloc[0] == 'test@example.com'
        assert result['phone'].iloc[0] == '+1-123-456-7890'
        assert not result['value'].isna().any()


class TestConformingTransformer:
    """Tests for ConformingTransformer."""

    @pytest.fixture
    def conforming_transformer(self):
        return ConformingTransformer(config={
            'mappings': {
                'country': {
                    'united states': 'US',
                    'usa': 'US',
                    'canada': 'CA'
                }
            }
        })

    def test_standardize_countries(self, conforming_transformer):
        df = pd.DataFrame({'country': ['United States', 'USA', 'Canada', 'Germany']})
        result = conforming_transformer._standardize_countries(df)
        assert result['country'].iloc[0] == 'US'
        assert result['country'].iloc[1] == 'US'
        assert result['country'].iloc[2] == 'CA'
        assert result['country'].iloc[3] == 'Germany'  # unchanged

    def test_standardize_currencies(self, conforming_transformer):
        df = pd.DataFrame({'currency': ['USD', 'usd', 'EUR', 'eur', 'GBP']})
        result = conforming_transformer._standardize_currencies(df)
        assert result['currency'].iloc[0] == 'USD'
        assert result['currency'].iloc[1] == 'USD'
        assert result['currency'].iloc[2] == 'EUR'
        assert result['currency'].iloc[3] == 'EUR'
        assert result['currency'].iloc[4] == 'GBP'

    def test_standardize_uom(self, conforming_transformer):
        df = pd.DataFrame({'uom': ['EA', 'ea', 'KG', 'kg', 'LB']})
        result = conforming_transformer._standardize_uom(df)
        assert result['uom'].iloc[0] == 'EA'
        assert result['uom'].iloc[1] == 'EA'
        assert result['uom'].iloc[2] == 'KG'
        assert result['uom'].iloc[3] == 'KG'
        assert result['uom'].iloc[4] == 'LB'


class TestEnrichmentTransformer:
    """Tests for EnrichmentTransformer."""

    @pytest.fixture
    def enrichment_transformer(self):
        return EnrichmentTransformer()

    def test_add_date_dimensions(self, enrichment_transformer):
        df = pd.DataFrame({'created_at': pd.to_datetime(['2024-01-15', '2024-06-20'])})
        result = enrichment_transformer._add_date_dimensions(df)
        assert 'created_at_year' in result.columns
        assert 'created_at_month' in result.columns
        assert 'created_at_quarter' in result.columns
        assert 'created_at_day_of_week' in result.columns
        assert 'created_at_is_weekend' in result.columns
        assert result['created_at_year'].iloc[0] == 2024
        assert result['created_at_month'].iloc[0] == 1

    def test_add_derived_metrics(self, enrichment_transformer):
        df = pd.DataFrame({
            'sales_amount': [100.0, 200.0],
            'cost_amount': [60.0, 100.0],
            'quantity': [10, 20]
        })
        result = enrichment_transformer._add_derived_metrics(df)
        assert 'profit_amount' in result.columns
        assert 'profit_margin_pct' in result.columns
        assert 'revenue_per_unit' in result.columns
        assert result['profit_amount'].iloc[0] == 40.0
        assert result['profit_margin_pct'].iloc[0] == 40.0
        assert result['revenue_per_unit'].iloc[0] == 10.0

    def test_add_customer_segments(self, enrichment_transformer):
        df = pd.DataFrame({'customer_id': [1, 2]})
        result = enrichment_transformer._add_customer_segments(df)
        assert 'segment' in result.columns
        assert result['segment'].iloc[0] == 'Unknown'


class TestAggregationTransformer:
    """Tests for AggregationTransformer."""

    @pytest.fixture
    def aggregation_transformer(self):
        return AggregationTransformer(config={
            'aggregations': [
                {
                    'name': 'daily_sales',
                    'group_by': ['date_key'],
                    'metrics': {
                        'total_sales': {'column': 'sales_amount', 'function': 'sum'},
                        'total_qty': {'column': 'quantity', 'function': 'sum'}
                    }
                }
            ]
        })

    def test_transform_aggregation(self, aggregation_transformer):
        df = pd.DataFrame({
            'date_key': [20240101, 20240101, 20240102],
            'sales_amount': [100.0, 200.0, 150.0],
            'quantity': [10, 20, 15]
        })
        result = aggregation_transformer.transform(df)
        assert 'daily_sales' in result
        daily = result['daily_sales']
        assert len(daily) == 2  # Two unique dates
        assert daily['sales_amount_sum'].sum() == 450.0


class TestTransformerPipeline:
    """Tests for TransformerPipeline."""

    def test_pipeline_creation(self):
        pipeline = TransformerPipeline([
            CleaningTransformer(),
            ConformingTransformer(),
            EnrichmentTransformer()
        ])
        assert len(pipeline.transformers) == 3

    def test_pipeline_add(self):
        pipeline = TransformerPipeline([CleaningTransformer()])
        pipeline.add(ConformingTransformer())
        assert len(pipeline.transformers) == 2

    def test_pipeline_transform(self):
        pipeline = TransformerPipeline([
            CleaningTransformer(config={'rules': {'strip_strings': True}}),
            EnrichmentTransformer()
        ])
        df = pd.DataFrame({
            'name': ['  john  '],
            'created_at': pd.to_datetime(['2024-01-15'])
        })
        result = pipeline.transform(df)
        assert 'name' in result.columns
        assert result['name'].iloc[0] == 'john'
        assert 'created_at_year' in result.columns

    def test_pipeline_validate_all(self):
        pipeline = TransformerPipeline([
            CleaningTransformer(),
            ConformingTransformer()
        ])
        df = pd.DataFrame({'id': [1, 2], 'name': ['a', 'b']})
        results = pipeline.validate_all(df)
        assert 'cleaning' in results
        assert 'conforming' in results


class TestCreateDefaultPipeline:
    """Tests for create_default_pipeline function."""

    def test_create_default_pipeline(self):
        pipeline = create_default_pipeline()
        assert isinstance(pipeline, TransformerPipeline)
        assert len(pipeline.transformers) == 3

    def test_create_default_pipeline_with_config(self):
        config = {
            'cleaning': {'rules': {'strip_strings': True}},
            'conforming': {'mappings': {'country': {'usa': 'US'}}},
            'enrichment': {}
        }
        pipeline = create_default_pipeline(config)
        assert isinstance(pipeline, TransformerPipeline)
        assert len(pipeline.transformers) == 3


if __name__ == '__main__':
    pytest.main([__file__, '-v'])