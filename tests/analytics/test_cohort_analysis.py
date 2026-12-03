"""
Unit tests for Cohort Analysis
"""

import pytest
import pandas as pd
import numpy as np
import json
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from analytics.cohort_analysis import (
    CohortAnalyzer,
    CohortComparison,
    CohortPeriod,
    CohortType,
    CohortHeatmapData,
    CohortMetrics
)


@pytest.fixture
def sample_cohort_data():
    """Generate sample cohort data for testing."""
    np.random.seed(42)
    n_customers = 500
    n_transactions = 5000

    # Generate customer acquisition dates
    acquisition_dates = pd.date_range('2023-01-01', '2023-12-01', freq='MS')
    customer_acquisition = np.random.choice(acquisition_dates, n_customers)

    # Generate transactions
    data = []
    for i in range(n_customers):
        cust_id = f'CUST-{i:06d}'
        acq_date = customer_acquisition[i]

        # Generate transactions over 12 months
        n_txns = np.random.randint(1, 15)
        for _ in range(n_txns):
            days_offset = np.random.randint(0, 365)
            txn_date = acq_date + timedelta(days=days_offset)
            if txn_date > pd.Timestamp('2024-01-01'):
                continue

            data.append({
                'customer_id': f'CUST-{i:06d}',
                'order_date': acq_date + timedelta(days=days_offset),
                'sales_amount': np.round(np.random.uniform(10, 500), 2),
                'quantity': np.random.randint(1, 5),
                'transaction_number': f'TXN-{np.random.randint(1, 1000000):08d}'
            })

    return pd.DataFrame(data)


class TestCohortAnalyzer:
    """Tests for CohortAnalyzer."""

    @pytest.fixture
    def analyzer(self):
        return CohortAnalyzer(config={'max_periods': 12, 'min_cohort_size': 5})

    @pytest.fixture
    def sample_data(self, sample_cohort_data):
        return sample_cohort_data

    def test_create_acquisition_cohorts(self, analyzer, sample_data):
        df_with_cohort = analyzer.create_acquisition_cohorts(sample_data)

        assert 'cohort' in df_with_cohort.columns
        assert df_with_cohort['cohort'].notna().all()

        # Check cohort assignment
        cohorts = df_with_cohort['cohort'].unique()
        assert len(cohorts) > 0

        # Check cohort is monthly period
        for cohort in cohorts:
            assert isinstance(cohort, pd.Period)

    def test_calculate_retention_matrix(self, analyzer, sample_data):
        heatmap = analyzer.calculate_retention_matrix(sample_data)

        assert isinstance(heatmap, CohortHeatmapData)
        assert heatmap.retention_matrix.ndim == 2
        assert heatmap.retention_matrix.shape[0] > 0  # cohorts
        assert heatmap.retention_matrix.shape[1] > 0  # periods

        # Check size vector
        assert heatmap.size_vector is not None
        assert len(heatmap.size_vector) == heatmap.retention_matrix.shape[0]

        # Check labels
        assert heatmap.cohort_labels is not None
        assert heatmap.period_labels is not None

        # Retention rates should be between 0 and 1
        valid_rates = heatmap.retention_matrix[~np.isnan(heatmap.retention_matrix)]
        assert np.all((valid_rates >= 0) & (valid_rates <= 1))

    def test_calculate_revenue_cohorts(self, analyzer, sample_data):
        retention_hm, revenue_hm = analyzer.calculate_revenue_cohorts(sample_data)

        assert isinstance(retention_hm, CohortHeatmapData)
        assert isinstance(revenue_hm, CohortHeatmapData)

        # Revenue matrix should have same shape as retention
        assert revenue_hm.revenue_matrix.shape == retention_hm.retention_matrix.shape

        # Revenue values should be non-negative
        valid_revenue = revenue_hm.revenue_matrix[~np.isnan(revenue_hm.revenue_matrix)]
        assert np.all(valid_revenue >= 0)

    def test_calculate_cohort_metrics(self, analyzer, sample_data):
        metrics_df = analyzer.calculate_cohort_metrics(sample_data)

        assert isinstance(metrics_df, pd.DataFrame)
        if len(metrics_df) > 0:
            expected_cols = [
                'cohort_id', 'period_number', 'period_start', 'period_end',
                'active_users', 'total_users', 'retention_rate',
                'revenue', 'avg_revenue_per_user', 'transactions', 'avg_order_value'
            ]
            for col in expected_cols:
                assert col in metrics_df.columns

    def test_cohort_summary(self, analyzer, sample_data):
        heatmap = analyzer.calculate_retention_matrix(sample_data)
        summary_df = analyzer.get_cohort_summary(heatmap)

        assert isinstance(summary_df, pd.DataFrame)
        if len(summary_df) > 0:
            expected_cols = [
                'cohort_id', 'cohort_label', 'cohort_size',
                'avg_retention', 'retention_month_1', 'retention_month_3',
                'retention_month_6', 'retention_month_12'
            ]
            for col in expected_cols:
                assert col in summary_df.columns


class TestCohortComparison:
    """Tests for CohortComparison statistical tests."""

    @pytest.fixture
    def comparison(self):
        return CohortComparison(alpha=0.05)

    def test_compare_cohorts(self, comparison):
        # Create two heatmaps with different retention
        np.random.seed(42)
        n_cohorts = 6
        n_periods = 12

        # Group 1: higher retention
        ret1 = np.random.beta(2, 5, size=(n_cohorts, n_periods))
        ret1[:, 0] = 1.0  # Period 0 is always 100%

        # Group 2: lower retention
        ret2 = np.random.beta(1, 5, size=(n_cohorts, n_periods))
        ret2[:, 0] = 1.0

        heatmap1 = CohortHeatmapData(
            cohort_ids=[f'C{i}' for i in range(n_cohorts)],
            period_numbers=list(range(12)),
            retention_matrix=ret1,
            size_vector=np.array([100] * n_cohorts),
            cohort_labels=[f'C{i}' for i in range(n_cohorts)],
            period_labels=[f'M{i}' for i in range(12)]
        )

        heatmap2 = CohortHeatmapData(
            cohort_ids=[f'C{i}' for i in range(n_cohorts)],
            period_numbers=list(range(12)),
            retention_matrix=ret2,
            size_vector=np.array([100] * n_cohorts),
            cohort_labels=[f'C{i}' for i in range(n_cohorts)],
            period_labels=[f'M{i}' for i in range(12)]
        )

        result = comparison.compare_cohorts(heatmap1, heatmap2, period=1)

        assert 'test' in result
        assert 'p_value' in result
        assert 'significant' in result
        assert 'cohens_d' in result
        assert result['test'] == 'mannwhitneyu'

    def test_trend_test(self, comparison):
        # Create heatmap with increasing trend
        ret = np.array([[0.1 * i + np.random.normal(0, 0.05) for i in range(12)]])
        ret[0, 0] = 1.0  # Period 0 is 100%

        heatmap = CohortHeatmapData(
            cohort_ids=['C1'],
            period_numbers=list(range(12)),
            retention_matrix=ret,
            size_vector=np.array([100]),
            cohort_labels=['C1'],
            period_labels=[f'M{i}' for i in range(12)]
        )

        result = comparison.trend_test(heatmap, cohort_idx=0)

        assert 'test' in result
        assert 'p_value' in result
        assert 'trend' in result
        assert result['trend'] in ['increasing', 'decreasing', 'none']


class TestCohortHeatmapData:
    """Tests for CohortHeatmapData serialization."""

    def test_export_json(self):
        np.random.seed(42)
        ret = np.random.rand(3, 6)
        ret[:, 0] = 1.0

        heatmap = CohortHeatmapData(
            cohort_ids=['C1', 'C2', 'C3'],
            period_numbers=list(range(6)),
            retention_matrix=ret,
            size_vector=np.array([100, 200, 150]),
            cohort_labels=['Jan 2024', 'Feb 2024', 'Mar 2024'],
            period_labels=[f'M{i}' for i in range(6)]
        )

        analyzer = CohortAnalyzer(config={})
        json_str = analyzer.export_heatmap_json(heatmap)
        data = json.loads(json_str)

        assert 'cohort_ids' in data
        assert 'retention_matrix' in data
        assert 'size_vector' in data
        assert len(data['retention_matrix']) == 3
        assert len(data['retention_matrix'][0]) == 6


class TestCreateCohortAnalysis:
    """Integration test for full cohort analysis."""

    def test_full_analysis(self):
        # Create sample data
        np.random.seed(42)
        n = 1000
        data = {
            'customer_id': [f'CUST-{i:06d}' for i in range(n)],
            'order_date': pd.date_range('2023-01-01', periods=n, freq='D'),
            'sales_amount': np.random.uniform(10, 500, n),
            'quantity': np.random.randint(1, 5, n),
            'transaction_number': [f'TXN-{i:08d}' for i in range(n)]
        }
        df = pd.DataFrame(data)

        from analytics.cohort_analysis import create_cohort_analysis
        heatmap, metrics_df = create_cohort_analysis(df)

        assert isinstance(heatmap, CohortHeatmapData)
        assert isinstance(metrics_df, pd.DataFrame)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])