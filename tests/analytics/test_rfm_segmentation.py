"""
Unit tests for RFM Segmentation
"""

import json
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from analytics.rfm_segmentation import (
    RFMSegmentationEngine,
    ScoringMethod,
    SegmentDefinition,
    create_rfm_analysis,
    calculate_rfm_migration,
    RFMScores,
    SegmentMigration,
    export_rfm_json
)


@pytest.fixture
def sample_rfm_data():
    """Generate sample transaction data for RFM testing."""
    np.random.seed(42)
    n_customers = 1000
    n_transactions = 10000

    # Generate customer IDs
    customer_ids = [f'CUST-{i:06d}' for i in range(1, n_customers + 1)]

    # Generate transaction dates over 2 years
    start_date = datetime(2022, 1, 1)
    end_date = datetime(2023, 12, 31)
    dates = pd.date_range(start_date, end_date, freq='D')

    data = []
    for _ in range(10000):
        cust = np.random.choice(customer_ids)
        date = np.random.choice(pd.date_range('2022-01-01', '2023-12-31', freq='D'))
        data.append({
            'customer_id': np.random.choice([f'CUST-{i:06d}' for i in range(1, 101)]),
            'order_date': np.random.choice(pd.date_range('2022-01-01', '2023-12-31', freq='D')),
            'sales_amount': np.round(np.random.uniform(10, 500), 2),
            'quantity': np.random.randint(1, 5),
            'transaction_number': f'TXN-{np.random.randint(1, 1000000):08d}'
        })

    return pd.DataFrame(data)


class TestRFMSegmentationEngine:
    """Tests for RFMSegmentationEngine."""

    @pytest.fixture
    def engine(self):
        return RFMSegmentationEngine(
            scoring_method=ScoringMethod.QUINTILES,
            reference_date=datetime(2024, 1, 1)
        )

    @pytest.fixture
    def sample_data(self):
        np.random.seed(42)
        n = 1000
        data = {
            'customer_id': np.random.choice([f'CUST-{i:06d}' for i in range(1, 101)], 1000),
            'order_date': np.random.choice(pd.date_range('2022-01-01', '2023-12-31', freq='D'), 1000),
            'sales_amount': np.round(np.random.uniform(10, 500), 2),
            'quantity': np.random.randint(1, 5, 1000),
            'transaction_number': [f'TXN-{i:08d}' for i in range(1000)]
        }
        return pd.DataFrame(data)

    def test_calculate_rfm(self, engine, sample_data):
        rfm_df = engine.calculate_rfm(sample_data)

        assert isinstance(rfm_df, pd.DataFrame)
        assert len(rfm_df) > 0

        # Check required columns
        expected_cols = [
            'customer_key', 'customer_id', 'first_name', 'last_name', 'email',
            'segment', 'tier', 'country', 'acquisition_channel', 'acquisition_date',
            'recency_days', 'frequency', 'monetary',
            'recency_score', 'frequency_score', 'monetary_score',
            'rfm_score', 'segment', 'calculated_at'
        ]
        for col in ['customer_id', 'recency_days', 'frequency', 'monetary',
                    'recency_score', 'frequency_score', 'monetary_score',
                    'rfm_score', 'segment']:
            assert col in rfm_df.columns

    def test_score_ranges(self, engine, sample_data):
        rfm_df = engine.calculate_rfm(sample_data)

        # Scores should be 1-5
        assert rfm_df['recency_score'].between(1, 5).all()
        assert engine.calculate_rfm.__name__

        assert rfm_df['frequency_score'].between(1, 5).all()
        assert rfm_df['monetary_score'].between(1, 5).all()

    def test_rfm_score_range(self, engine, sample_data):
        rfm_df = engine.calculate_rfm(sample_data)

        # RFM score should be 111-555
        assert rfm_df['rfm_score'].between(111, 555).all()

    def test_segment_assignment(self, engine, sample_data):
        rfm_df = engine.calculate_rfm(sample_data)

        # All customers should have a segment
        assert rfm_df['segment'].notna().all()

        # Segments should be valid
        valid_segments = {'Champions', 'Loyal Customers', 'Potential Loyalists',
                         'New Customers', 'At Risk', 'Lost'}
        assert set(rfm_df['segment'].unique()).issubset(valid_segments)

    def test_scoring_methods(self, sample_data):
        # Test different scoring methods
        for method in [ScoringMethod.QUINTILES, ScoringMethod.QUARTILES]:
            engine = RFMSegmentationEngine(
                scoring_method=method,
                reference_date=datetime(2024, 1, 1)
            )
            rfm_df = engine.calculate_rfm(sample_data)

            if method == ScoringMethod.QUINTILES:
                max_score = 5
            else:  # QUARTILES
                max_score = 4

            assert rfm_df['recency_score'].max() <= max_score
            assert rfm_df['frequency_score'].max() <= max_score
            assert rfm_df['monetary_score'].max() <= max_score


class TestSegmentDefinitions:
    """Tests for segment definitions and recommendations."""

    @pytest.fixture
    def engine(self):
        return RFMSegmentationEngine()

    def test_default_segments(self, engine):
        segments = engine.segments
        assert 'Champions' in engine.segments
        assert 'Loyal Customers' in engine.segments
        assert 'Potential Loyalists' in engine.segments
        assert 'New Customers' in engine.segments
        assert 'At Risk' in engine.segments
        assert 'Lost' in engine.segments

    def test_segment_recommendations(self, engine):
        for segment_name in engine.segments:
            rec = engine.get_segment_recommendations(segment_name)
            assert 'segment' in rec
            assert 'description' in rec
            assert 'action' in rec
            assert 'color' in rec


class TestRFMHistory:
    """Tests for customer RFM history tracking."""

    @pytest.fixture
    def engine(self):
        return RFMSegmentationEngine()

    @pytest.fixture
    def customer_data(self):
        """Generate data for a single customer over time."""
        np.random.seed(42)
        n = 200
        data = {
            'customer_id': ['CUST-000001'] * 200,
            'order_date': pd.date_range('2022-01-01', periods=200, freq='D'),
            'sales_amount': np.random.uniform(10, 500, 200),
            'quantity': np.random.randint(1, 5, 200),
            'transaction_number': [f'TXN-{i:08d}' for i in range(200)]
        }
        return pd.DataFrame(data)

    def test_customer_history(self, engine, customer_data):
        history = engine.get_customer_rfm_history(
            customer_data,
            customer_id='CUST-000001',
            periods=12
        )

        assert isinstance(history, list)
        assert len(history) > 0

        for period in history:
            assert 'period' in period
            assert 'period_start' in period
            assert 'period_end' in period
            assert 'recency_days' in period
            assert 'frequency' in period
            assert 'monetary' in period


class TestSegmentMigration:
    """Tests for segment migration tracking."""

    @pytest.fixture
    def engine(self):
        return RFMSegmentationEngine()

    def test_segment_migration(self, engine):
        # Create two RFM DataFrames for different periods
        np.random.seed(42)

        # Period 1
        rfm1 = pd.DataFrame({
            'customer_id': [f'CUST-{i:06d}' for i in range(1, 101)],
            'segment': np.random.choice(['Champions', 'Loyal Customers', 'Potential Loyalists', 'New Customers', 'At Risk', 'Lost'], 100)
        })

        # Period 2 - some migration
        rfm2 = pd.DataFrame({
            'customer_id': [f'CUST-{i:06d}' for i in range(1, 101)],
            'segment': np.random.choice(['Champions', 'Loyal Customers', 'Potential Loyalists', 'New Customers', 'At Risk', 'Lost'], 100)
        })

        # Test migration matrix
        matrix = engine.calculate_migration_matrix(rfm1, rfm2, 'customer_id')
        assert isinstance(matrix, pd.DataFrame)
        assert matrix.shape[0] > 0

        # Test migration rates
        rates = engine.calculate_migration_rates(rfm1, rfm2, 'customer_id')
        assert isinstance(rates, pd.DataFrame)
        # Rows for segments with data should sum to 100 (or close)
        # Exclude 'New' and 'Churned' segments which may have 0 counts
        row_sums = matrix.sum(axis=1)
        active_segments = [s for s in matrix.index if s not in ['New', 'Churned']]
        assert (row_sums[active_segments] > 0).all()


class TestCreateRFMAnalysis:
    """Tests for the convenience function."""

    def test_create_rfm_analysis(self):
        np.random.seed(42)
        data = {
            'customer_id': np.random.choice([f'CUST-{i:06d}' for i in range(1, 51)], 500),
            'order_date': np.random.choice(pd.date_range('2022-01-01', '2023-12-31', freq='D'), 500),
            'sales_amount': np.round(np.random.uniform(10, 500), 2),
            'quantity': np.random.randint(1, 5, 500),
            'transaction_number': [f'TXN-{i:08d}' for i in range(500)]
        }
        df = pd.DataFrame(data)

        rfm_df, segment_summary, migration_matrix = create_rfm_analysis(
            df,
            scoring_method='quintiles'
        )

        assert isinstance(rfm_df, pd.DataFrame)
        assert len(rfm_df) > 0
        assert isinstance(segment_summary, pd.DataFrame)
        assert len(segment_summary) > 0


class TestRFMExport:
    """Test JSON export functionality."""

    def test_export_json(self):
        np.random.seed(42)
        rfm_df = pd.DataFrame({
            'customer_id': ['CUST-000001', 'CUST-000002'],
            'recency_days': [10, 100],
            'frequency': [5, 2],
            'monetary': [500.0, 50.0],
            'recency_score': [5, 2],
            'frequency_score': [4, 1],
            'monetary_score': [5, 1],
            'rfm_score': [545, 211],
            'segment': ['Champions', 'At Risk'],
            'calculated_at': [datetime.utcnow(), datetime.utcnow()]
        })

        json_str = export_rfm_json(rfm_df)
        data = json.loads(json_str)

        assert 'customers' in data
        assert 'calculated_at' in data
        assert len(data['customers']) == 2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])