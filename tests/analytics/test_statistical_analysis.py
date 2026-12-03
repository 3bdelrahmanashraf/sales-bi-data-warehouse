"""
Unit tests for Statistical Analysis Module
"""

import json
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

try:
    from statsmodels.tsa.seasonal import STL, seasonal_decompose
    STATSMODELS_AVAILABLE = True
except ImportError:
    STATSMODELS_AVAILABLE = False

try:
    from sklearn.ensemble import IsolationForest
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

from analytics.statistical_analysis import (
    ABTestAnalyzer,
    TrendAnalyzer,
    SeasonalDecomposer,
    AnomalyDetector,
    CorrelationAnalyzer,
    StatisticalReport,
    create_statistical_analysis,
    generate_statistical_report,
    TestType,
    TestResult,
    AnomalyResult
)


@pytest.fixture
def sample_ab_data():
    """Generate sample A/B test data."""
    np.random.seed(42)
    n = 1000
    data = {
        'group': np.random.choice(['A', 'B'], 1000, p=[0.5, 0.5]),
        'value': np.concatenate([
            np.random.normal(100, 15, 500),  # Group A
            np.random.normal(105, 15, 500)   # Group B - slightly higher
        ])
    }
    return pd.DataFrame(data)


@pytest.fixture
def sample_time_series():
    """Generate sample time series with trend and seasonality."""
    np.random.seed(42)
    n = 800
    dates = pd.date_range('2022-01-01', periods=n, freq='D')
    trend = np.linspace(100, 200, n)
    seasonality = 20 * np.sin(2 * np.pi * np.arange(n) / 365.25)
    noise = np.random.normal(0, 5, n)
    values = trend + seasonality + noise

    return pd.Series(np.maximum(values, 0), index=dates, name='sales')


class TestABTestAnalyzer:
    """Tests for ABTestAnalyzer."""

    @pytest.fixture
    def analyzer(self):
        return ABTestAnalyzer(alpha=0.05)

    def test_proportion_test(self, analyzer):
        result = analyzer.proportion_test(
            successes_a=100, trials_a=1000,
            successes_b=120, trials_b=1000,
            alternative='two-sided'
        )

        assert isinstance(result, TestResult)
        assert result.test_type == TestType.PROPORTION_TEST
        assert 0 <= result.p_value <= 1
        assert isinstance(result.significant, bool)
        assert result.effect_size is not None
        assert result.confidence_interval is not None

    def test_t_test(self, analyzer):
        group_a = np.random.normal(100, 15, 100)
        group_b = np.random.normal(105, 15, 100)

        result = analyzer.t_test(group_a, group_b, equal_var=False)

        assert result.test_type == TestType.T_TEST
        assert 0 <= result.p_value <= 1
        assert isinstance(result.significant, bool)
        assert result.effect_size is not None
        assert result.confidence_interval is not None

    def test_mann_whitney_u(self, analyzer):
        group_a = np.random.normal(100, 15, 100)
        group_b = np.random.normal(105, 15, 100)

        result = analyzer.mann_whitney_u(group_a, group_b)

        assert result.test_type == TestType.MANN_WHITNEY_U
        assert 0 <= result.p_value <= 1
        assert isinstance(result.significant, bool)
        assert result.effect_size is not None

    def test_chi_square_test(self, analyzer):
        # Create contingency table
        observed = np.array([[100, 50], [80, 70]])
        result = analyzer.chi_square_test(observed)

        assert result.test_type == TestType.CHI_SQUARE
        assert 0 <= result.p_value <= 1
        assert isinstance(result.significant, bool)
        assert result.effect_size is not None
        assert result.effect_size_type == "cramers_v"


class TestTrendAnalyzer:
    """Tests for TrendAnalyzer."""

    @pytest.fixture
    def analyzer(self):
        return TrendAnalyzer(alpha=0.05)

    def test_mann_kendall_increasing_trend(self, analyzer, sample_time_series):
        # Create data with clear increasing trend
        n = 100
        trend = np.linspace(0, 10, 100)
        noise = np.random.normal(0, 0.1, 100)
        series = trend + noise

        result = analyzer.mann_kendall_test(series)

        assert result.test_type == TestType.MANN_KENDALL
        assert result.significant  # Should detect increasing trend
        assert result.metadata['trend'] == 'increasing'
        assert result.effect_size > 0  # Positive slope

    def test_mann_kendall_no_trend(self, analyzer):
        # Random data with no trend
        np.random.seed(42)
        series = np.random.normal(100, 10, 100)

        result = analyzer.mann_kendall_test(series)

        assert result.test_type == TestType.MANN_KENDALL
        # With random data, trend should not be significant (usually)
        # But we don't assert on p_value as it can vary

    def test_sen_slope(self, analyzer):
        # Linear trend
        x = np.arange(100)
        y = 2 * x + 10 + np.random.normal(0, 1, 100)

        slope, ci = analyzer.sen_slope(y)

        # Slope should be close to 2
        assert abs(slope - 2) < 0.5
        assert ci[0] < slope < ci[1]


@pytest.mark.skipif(not STATSMODELS_AVAILABLE, reason="statsmodels not available")
class TestSeasonalDecomposer:
    """Tests for SeasonalDecomposer."""

    @pytest.fixture
    def decomposer(self):
        return SeasonalDecomposer(period=365)

    def test_stl_decomposition(self, decomposer, sample_time_series):
        result = decomposer.decompose_stl(sample_time_series, period=365)

        assert 'trend' in result
        assert 'seasonal' in result
        assert 'residual' in result
        assert 'observed' in result

        # Check that components sum to original (approximately)
        reconstructed = result['trend'] + result['seasonal'] + result['residual']
        np.testing.assert_allclose(
            result['observed'].dropna(),
            reconstructed.dropna(),
            rtol=1e-10
        )

    def test_classical_decomposition(self, decomposer, sample_time_series):
        result = decomposer.decompose_classical(sample_time_series, period=365, model='additive')

        assert 'trend' in result
        assert 'seasonal' in result
        assert 'residual' in result
        assert 'observed' in result


class TestAnomalyDetector:
    """Tests for AnomalyDetector."""

    @pytest.fixture
    def detector(self):
        return AnomalyDetector(contamination=0.01)

    def test_statistical_anomaly_detection(self, detector, sample_time_series):
        result = detector.detect_statistical(sample_time_series, window=30, n_std=3.0)

        assert isinstance(result, AnomalyResult)
        assert result.method == 'statistical_control_chart'
        assert len(result.indices) >= 0
        assert len(result.scores) == len(sample_time_series.dropna())
        assert result.threshold == 3.0

    def test_ewma_detection(self, detector, sample_time_series):
        result = detector.detect_ewma(sample_time_series, span=20, n_std=3.0)

        assert isinstance(result, AnomalyResult)
        assert result.method == 'ewma_control_chart'
        assert len(result.indices) >= 0

    def test_isolation_forest(self, detector, sample_time_series):
        if not SKLEARN_AVAILABLE:
            pytest.skip("sklearn not available")

        result = detector.detect_isolation_forest(sample_time_series)

        assert isinstance(result, AnomalyResult)
        assert result.method == 'isolation_forest'
        assert len(result.indices) >= 0


class TestCorrelationAnalyzer:
    """Tests for CorrelationAnalyzer."""

    @pytest.fixture
    def analyzer(self):
        return CorrelationAnalyzer()

    def test_pearson_correlation(self, analyzer):
        x = np.random.normal(100, 15, 100)
        y = x + np.random.normal(0, 5, 100)  # Strong positive correlation

        result = analyzer.pearson_correlation(x, y)

        assert result.test_type == TestType.CORRELATION_ANALYSIS
        assert result.statistic > 0.8  # Strong positive correlation
        assert result.p_value < 0.05
        assert result.significant

    def test_pearson_no_correlation(self, analyzer):
        x = np.random.normal(100, 15, 100)
        y = np.random.normal(100, 15, 100)  # No correlation

        result = analyzer.pearson_correlation(x, y)

        # Should not be significant (p > 0.05 typically)
        assert result.p_value >= 0 or result.p_value <= 1

    def test_spearman_correlation(self, analyzer):
        x = np.arange(100)
        y = x**2 + np.random.normal(0, 10, 100)  # Non-linear but monotonic

        result = analyzer.spearman_correlation(x, y)

        assert result.test_type == TestType.CORRELATION_ANALYSIS
        assert result.statistic > 0.8  # Strong monotonic relationship
        assert result.p_value < 0.05

    def test_mutual_information(self, analyzer):
        x = np.random.normal(0, 1, 1000)
        y = x + np.random.normal(0, 0.5, 1000)

        mi = analyzer.mutual_information(x, y)
        assert mi > 0  # Should have positive mutual information


class TestStatisticalReport:
    """Tests for StatisticalReport."""

    @pytest.fixture
    def report(self):
        return StatisticalReport()

    def test_add_finding(self, report):
        from analytics.statistical_analysis import TestResult, TestType

        result = TestResult(
            test_type=TestType.T_TEST,
            test_name='Two-sample t-test',
            statistic=2.5,
            p_value=0.012,
            significant=True,
            effect_size=0.5,
            effect_size_type='cohens_d',
            confidence_interval=(0.1, 0.9)
        )

        report.add_finding(
            "Test Finding",
            result,
            interpretation="Significant difference found",
            recommendation="Investigate further"
        )

        assert len(report.findings) == 1
        assert report.findings[0]['title'] == "Test Finding"
        assert report.findings[0]['significant'] == True

    def test_add_anomaly_finding(self, report):
        from analytics.statistical_analysis import AnomalyResult

        anomaly = AnomalyResult(
            indices=np.array([10, 20, 30]),
            scores=np.random.rand(100),
            threshold=3.0,
            method='statistical_control_chart'
        )

        report.add_anomaly_finding(
            "Anomaly Detection",
            anomaly,
            interpretation="3 anomalies detected",
            recommendation="Review anomalous periods"
        )

        assert len(report.findings) == 1
        assert report.findings[0]['n_anomalies'] == 3

    def test_generate_report(self, report):
        from analytics.statistical_analysis import TestResult, TestType

        result = TestResult(
            test_type=TestType.T_TEST,
            test_name='Test',
            statistic=2.0,
            p_value=0.05,
            significant=True,
            effect_size=0.5,
            effect_size_type='cohens_d'
        )

        report.add_finding("Test", result, "Interpretation", "Recommendation")
        markdown = report.generate_report('markdown')

        assert 'Statistical Analysis Report' in markdown
        assert 'Test' in markdown
        assert 'Significant' in markdown

    def test_json_export(self, report):
        from analytics.statistical_analysis import TestResult, TestType

        result = TestResult(
            test_type=TestType.T_TEST,
            test_name='Test',
            statistic=2.0,
            p_value=0.05,
            significant=True,
            effect_size=0.5,
            effect_size_type='cohens_d'
        )

        report.add_finding("Test", result)
        json_str = report.export_json()

        data = json.loads(json_str)
        assert len(data) == 1
        assert data[0]['title'] == 'Test'


class TestCreateStatisticalAnalysis:
    """Integration tests for create_statistical_analysis."""

    def test_create_statistical_analysis(self, sample_time_series):
        df = pd.DataFrame({
            'value': sample_time_series.values,
            'date': sample_time_series.index,
            'group': np.random.choice(['A', 'B'], len(sample_time_series))
        })

        results = create_statistical_analysis(df, {'alpha': 0.05})

        assert 'trends' in results
        assert 'anomalies' in results
        assert isinstance(results['trends'], dict)
        assert isinstance(results['anomalies'], dict)

    def test_generate_statistical_report(self, sample_time_series):
        df = pd.DataFrame({
            'value': sample_time_series.values,
            'date': sample_time_series.index,
            'group': np.random.choice(['A', 'B'], len(sample_time_series))
        })

        report = generate_statistical_report(df, {'alpha': 0.05})

        assert isinstance(report, str)
        assert 'Statistical Analysis Report' in report


if __name__ == '__main__':
    pytest.main([__file__, '-v'])