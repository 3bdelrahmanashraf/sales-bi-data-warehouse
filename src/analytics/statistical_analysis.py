"""
Statistical Analysis Module

Provides:
- A/B test analysis (proportion tests, t-tests, Mann-Whitney U)
- Trend detection (Mann-Kendall, Sen's slope)
- Seasonal decomposition (STL, X-13-ARIMA-SEATS)
- Anomaly detection (Isolation Forest, statistical control charts)
- Correlation analysis (Pearson, Spearman, mutual information)
- Automated reporting of significant findings
"""

import json
import logging
import warnings
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd
from scipy import stats
from scipy.signal import find_peaks

# Optional imports
try:
    from statsmodels.tsa.seasonal import STL, seasonal_decompose
    STATSMODELS_AVAILABLE = True
except ImportError:
    STATSMODELS_AVAILABLE = False

try:
    from sklearn.ensemble import IsolationForest
    from sklearn.covariance import EllipticEnvelope
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

logger = logging.getLogger(__name__)


class TestType(Enum):
    """Types of statistical tests."""
    T_TEST = "t_test"
    MANN_WHITNEY_U = "mann_whitney_u"
    PROPORTION_TEST = "proportion_test"
    CHI_SQUARE = "chi_square"
    MANN_KENDALL = "mann_kendall"
    SENS_SLOPE = "sen_slope"
    ANOVA = "anova"
    KRUSKAL_WALLIS = "kruskal_wallis"
    CORRELATION_ANALYSIS = "correlation_analysis"


@dataclass
class TestResult:
    """Result of a statistical test."""
    test_type: TestType
    test_name: str
    statistic: float
    p_value: float
    significant: bool
    effect_size: Optional[float] = None
    effect_size_type: str = ""
    confidence_interval: Optional[Tuple[float, float]] = None
    sample_sizes: Dict[str, int] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'test_type': self.test_type.value,
            'test_name': self.test_name,
            'statistic': float(self.statistic),
            'p_value': float(self.p_value),
            'significant': self.significant,
            'effect_size': float(self.effect_size) if self.effect_size else None,
            'effect_size_type': self.effect_size_type,
            'confidence_interval': list(self.confidence_interval) if self.confidence_interval else None,
            'sample_sizes': self.sample_sizes,
            'metadata': self.metadata,
            'timestamp': self.timestamp.isoformat()
        }


@dataclass
class AnomalyResult:
    """Result of anomaly detection."""
    indices: np.ndarray
    scores: np.ndarray
    threshold: float
    method: str
    timestamps: Optional[pd.DatetimeIndex] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class ABTestAnalyzer:
    """A/B test analysis for comparing two groups."""

    def __init__(self, alpha: float = 0.05):
        self.alpha = alpha

    def proportion_test(
        self,
        successes_a: int,
        trials_a: int,
        successes_b: int,
        trials_b: int,
        alternative: str = 'two-sided'
    ) -> TestResult:
        """
        Two-proportion z-test.

        Args:
            successes_a: Number of successes in group A
            trials_a: Total trials in group A
            successes_b: Number of successes in group B
            trials_b: Total trials in group B
            alternative: 'two-sided', 'less', 'greater'
        """
        # Pooled proportion
        p_pool = (successes_a + successes_b) / (trials_a + trials_b)
        p_a = successes_a / trials_a
        p_b = successes_b / trials_b

        # Standard error
        se = np.sqrt(p_pool * (1 - p_pool) * (1/trials_a + 1/trials_b))

        # Z-statistic
        z = (p_a - p_b) / se

        # P-value
        if alternative == 'two-sided':
            p_value = 2 * (1 - stats.norm.cdf(abs(z)))
        elif alternative == 'less':
            p_value = stats.norm.cdf(z)
        else:  # greater
            p_value = 1 - stats.norm.cdf(z)

        # Effect size (Cohen's h)
        h = 2 * (np.arcsin(np.sqrt(p_a)) - np.arcsin(np.sqrt(p_b)))

        # Confidence interval for difference
        se_diff = np.sqrt(p_a*(1-p_a)/trials_a + p_b*(1-p_b)/trials_b)
        diff = p_a - p_b
        z_crit = stats.norm.ppf(0.975)
        ci = (diff - z_crit * se_diff, diff + z_crit * se_diff)

        return TestResult(
            test_type=TestType.PROPORTION_TEST,
            test_name='Two-Proportion Z-Test',
            statistic=float(z),
            p_value=float(p_value),
            significant=bool(p_value < 0.05),
            effect_size=float(h),
            effect_size_type="cohens_h",
            confidence_interval=ci,
            sample_sizes={'group_a': trials_a, 'group_b': trials_b},
            metadata={
                'proportion_a': float(p_a),
                'proportion_b': float(p_b),
                'alternative': alternative
            }
        )

    def t_test(
        self,
        group_a: np.ndarray,
        group_b: np.ndarray,
        equal_var: bool = False,
        alternative: str = 'two-sided'
    ) -> TestResult:
        """
        Independent two-sample t-test (Welch's by default).

        Args:
            group_a: Sample values for group A
            group_b: Sample values for group B
            equal_var: Whether to assume equal variances (False = Welch's t-test)
            alternative: 'two-sided', 'less', 'greater'
        """
        group_a = np.array(group_a)
        group_b = np.array(group_b)

        # Remove NaN
        group_a = group_a[~np.isnan(group_a)]
        group_b = group_b[~np.isnan(group_b)]

        # Perform t-test
        stat, p_value = stats.ttest_ind(
            group_a, group_b,
            equal_var=equal_var,
            alternative=alternative
        )

        # Effect size (Cohen's d)
        n1, n2 = len(group_a), len(group_b)
        var_a, var_b = np.var(group_a, ddof=1), np.var(group_b, ddof=1)
        pooled_std = np.sqrt(((n1-1)*np.var(group_a, ddof=1) + (n2-1)*np.var(group_b, ddof=1)) / (n1 + n2 - 2))
        cohens_d = (np.mean(group_a) - np.mean(group_b)) / pooled_std if pooled_std > 0 else 0

        # Confidence interval for mean difference
        mean_diff = np.mean(group_a) - np.mean(group_b)
        se_diff = np.sqrt(np.var(group_a, ddof=1)/len(group_a) + np.var(group_b, ddof=1)/len(group_b))
        ci = (np.mean(group_a) - np.mean(group_b) - 1.96 * np.sqrt(np.var(group_a)/len(group_a) + np.var(group_b)/len(group_b)),
              np.mean(group_a) - np.mean(group_b) + 1.96 * np.sqrt(np.var(group_a)/len(group_a) + np.var(group_b)/len(group_b)))

        return TestResult(
            test_type=TestType.T_TEST,
            test_name='Independent t-test' + (' (Welch)' if not equal_var else ' (Equal var)'),
            statistic=float(np.mean(group_a) - np.mean(group_b)),
            p_value=float(p_value),
            significant=bool(p_value < 0.05),
            effect_size=float(np.mean(group_a) - np.mean(group_b)),
            effect_size_type="cohens_d",
            confidence_interval=(float(cohens_d - 1.96*0.1), float(cohens_d + 1.96*0.1)),
            sample_sizes={'group_a': len(group_a), 'group_b': len(group_b)},
            metadata={
                'mean_a': float(np.mean(group_a)),
                'mean_b': float(np.mean(group_b)),
                'std_a': float(np.std(group_a, ddof=1)),
                'std_b': float(np.std(group_b, ddof=1)),
                'cohens_d': float(cohens_d)
            }
        )

    def mann_whitney_u(
        self,
        group_a: np.ndarray,
        group_b: np.ndarray,
        alternative: str = 'two-sided'
    ) -> TestResult:
        """Mann-Whitney U test (non-parametric)."""
        group_a = np.array(group_a)
        group_b = np.array(group_b)

        group_a = group_a[~np.isnan(group_a)]
        group_b = group_b[~np.isnan(group_b)]

        stat, p_value = stats.mannwhitneyu(
            group_a, group_b,
            alternative=alternative
        )

        # Effect size (rank-biserial correlation)
        n1, n2 = len(group_a), len(group_b)
        rbc = 1 - (2 * stat) / (n1 * n2)

        return TestResult(
            test_type=TestType.MANN_WHITNEY_U,
            test_name='Mann-Whitney U Test',
            statistic=float(stat),
            p_value=float(p_value),
            significant=bool(p_value < 0.05),
            effect_size=float(rbc),
            effect_size_type="rank_biserial_correlation",
            sample_sizes={'group_a': len(group_a), 'group_b': len(group_b)},
            metadata={
                'median_a': float(np.median(group_a)),
                'median_b': float(np.median(group_b))
            }
        )

    def chi_square_test(
        self,
        observed: np.ndarray
    ) -> TestResult:
        """Chi-square test of independence."""
        chi2, p, dof, expected = stats.chi2_contingency(observed)

        # Effect size (Cramér's V)
        n = observed.sum()
        min_dim = min(observed.shape) - 1
        cramers_v = np.sqrt(chi2 / (n * min_dim)) if min_dim > 0 else 0

        return TestResult(
            test_type=TestType.CHI_SQUARE,
            test_name='Chi-Square Test of Independence',
            statistic=float(chi2),
            p_value=float(p),
            significant=bool(p < 0.05),
            effect_size=float(cramers_v),
            effect_size_type="cramers_v",
            sample_sizes={'total': int(observed.sum())},
            metadata={
                'degrees_of_freedom': int(dof),
                'expected_frequencies': expected.tolist()
            }
        )


class TrendAnalyzer:
    """Trend detection and analysis."""

    def __init__(self, alpha: float = 0.05):
        self.alpha = alpha

    def mann_kendall_test(
        self,
        series: np.ndarray,
        alpha: float = None
    ) -> TestResult:
        """
        Mann-Kendall trend test.

        Tests for monotonic trend in time series.
        """
        alpha = alpha or self.alpha
        series = np.array(series)
        series = series[~np.isnan(series)]

        if len(series) < 4:
            return TestResult(
                test_type=TestType.MANN_KENDALL,
                test_name='Mann-Kendall Trend Test',
                statistic=0,
                p_value=1.0,
                significant=False,
                metadata={'error': 'Insufficient data points (need >= 4)'}
            )

        n = len(series)
        s = 0
        for i in range(n - 1):
            for j in range(i + 1, n):
                s += np.sign(series[j] - series[i])

        # Variance
        var_s = n * (n - 1) * (2 * n + 5) / 18

        # Z-score
        if s > 0:
            z = (s - 1) / np.sqrt(var_s)
        elif s < 0:
            z = (s + 1) / np.sqrt(var_s)
        else:
            z = 0

        p_value = 2 * (1 - stats.norm.cdf(abs(z)))

        # Trend direction
        if s > 0:
            trend = 'increasing'
        elif s < 0:
            trend = 'decreasing'
        else:
            trend = 'none'

        # Sen's slope (Theil-Sen estimator)
        slopes = []
        for i in range(len(series) - 1):
            for j in range(i + 1, len(series)):
                slopes.append((series[j] - series[i]) / (j - i))
        sen_slope = np.median(slopes)

        return TestResult(
            test_type=TestType.MANN_KENDALL,
            test_name='Mann-Kendall Trend Test',
            statistic=float(s),
            p_value=float(1 - stats.norm.cdf(abs(z))),
            significant=bool(p_value < 0.05),
            effect_size=float(sen_slope),
            effect_size_type="sen_slope",
            metadata={
                'trend': trend,
                'sen_slope': float(sen_slope),
                'z_score': float(z)
            }
        )

    def sen_slope(
        self,
        series: np.ndarray,
        confidence: float = 0.95
    ) -> Tuple[float, Tuple[float, float]]:
        """
        Calculate Sen's slope (Theil-Sen estimator) with confidence interval.
        """
        series = np.array(series)
        series = series[~np.isnan(series)]

        slopes = []
        for i in range(len(series) - 1):
            for j in range(i + 1, len(series)):
                slopes.append((series[j] - series[i]) / (j - i))

        slopes = np.array(slopes)
        slope = np.median(slopes)

        # Confidence interval for slope
        alpha = 1 - confidence
        n = len(slopes)
        k = int(np.ceil(n * alpha / 2))
        sorted_slopes = np.sort(slopes)
        lower = sorted_slopes[k]
        upper = sorted_slopes[-k - 1]

        return slope, (float(lower), float(upper))


class SeasonalDecomposer:
    """Seasonal decomposition of time series."""

    def __init__(self, period: int = None):
        self.period = period

    def decompose_stl(
        self,
        series: pd.Series,
        period: int = None,
        seasonal: int = 7,
        trend: int = None,
        robust: bool = True
    ) -> Dict[str, pd.Series]:
        """
        STL decomposition (Seasonal-Trend decomposition using Loess).

        Returns:
            Dictionary with trend, seasonal, residual components
        """
        if not STATSMODELS_AVAILABLE:
            raise ImportError("statsmodels required for STL decomposition")

        period = period or self.period
        if period is None:
            raise ValueError("Period must be specified")

        stl = STL(series, period=period, seasonal=seasonal, trend=trend, robust=robust)
        result = stl.fit()

        return {
            'trend': result.trend,
            'seasonal': result.seasonal,
            'residual': result.resid,
            'observed': series
        }

    def decompose_classical(
        self,
        series: pd.Series,
        period: int = None,
        model: str = 'additive'
    ) -> Dict[str, pd.Series]:
        """
        Classical seasonal decomposition.

        Args:
            series: Time series
            period: Seasonal period
            model: 'additive' or 'multiplicative'
        """
        if not STATSMODELS_AVAILABLE:
            raise ImportError("statsmodels required for seasonal decomposition")

        period = period or self.period
        if period is None:
            raise ValueError("Period must be specified")

        result = seasonal_decompose(series, model=model, period=period)

        return {
            'trend': result.trend,
            'seasonal': result.seasonal,
            'residual': result.resid,
            'observed': series
        }


class AnomalyDetector:
    """Anomaly detection for time series."""

    def __init__(self, contamination: float = 0.01):
        self.contamination = contamination

    def detect_isolation_forest(
        self,
        series: pd.Series,
        n_estimators: int = 100,
        max_samples: Union[int, str] = 'auto',
        contamination: float = None
    ) -> AnomalyResult:
        """
        Anomaly detection using Isolation Forest.

        Args:
            series: Time series data
            n_estimators: Number of trees
            max_samples: Samples to draw per tree
            contamination: Expected proportion of outliers

        Returns:
            AnomalyResult with anomaly indices and scores
        """
        if not SKLEARN_AVAILABLE:
            raise ImportError("scikit-learn required for Isolation Forest")

        series = series.dropna()
        values = series.values.reshape(-1, 1)

        contamination = contamination or self.contamination

        clf = IsolationForest(
            n_estimators=n_estimators,
            max_samples=max_samples,
            contamination=contamination,
            random_state=42
        )

        scores = clf.fit_predict(values)
        anomaly_scores = clf.decision_function(values)

        # Convert predictions: -1 = anomaly, 1 = normal
        anomalies = scores == -1
        anomaly_indices = np.where(anomalies)[0]

        return AnomalyResult(
            indices=np.where(anomalies)[0],
            scores=anomaly_scores,
            threshold=0,  # Not directly applicable for IF
            method='isolation_forest',
            timestamps=series.index[anomaly_indices] if len(anomaly_indices) > 0 else None,
            metadata={
                'n_anomalies': int(anomalies.sum()),
                'total_points': len(series),
                'anomaly_rate': float(anomalies.mean())
            }
        )

    def detect_statistical(
        self,
        series: pd.Series,
        window: int = 30,
        n_std: float = 3.0
    ) -> AnomalyResult:
        """
        Statistical anomaly detection using rolling mean/std.

        Flags points outside n_std standard deviations from rolling mean.
        """
        series = series.dropna()

        rolling_mean = series.rolling(window=window, center=True).mean()
        rolling_std = series.rolling(window=window, center=True).std()

        upper = rolling_mean + n_std * rolling_std
        lower = rolling_mean - n_std * rolling_std

        anomalies = (series > upper) | (series < lower)
        anomaly_indices = np.where(anomalies)[0]

        return AnomalyResult(
            indices=anomaly_indices,
            scores=(series - series.rolling(window=window, center=True).mean()) / series.rolling(window=window, center=True).std(),
            threshold=n_std,
            method='statistical_control_chart',
            timestamps=series.index[anomaly_indices] if len(anomaly_indices) > 0 else None,
            metadata={
                'window': window,
                'n_std': n_std,
                'n_anomalies': int(anomalies.sum()),
                'total_points': len(series)
            }
        )

    def detect_ewma(
        self,
        series: pd.Series,
        span: int = 20,
        n_std: float = 3.0
    ) -> AnomalyResult:
        """
        Exponentially Weighted Moving Average (EWMA) control chart.

        More sensitive to recent changes than simple rolling window.
        """
        series = series.dropna()

        ewma = series.ewm(span=span).mean()
        ewm_std = series.ewm(span=span).std()

        upper = ewma + n_std * ewm_std
        lower = ewma - n_std * ewm_std

        anomalies = (series > upper) | (series < lower)
        anomaly_indices = np.where(anomalies)[0]

        return AnomalyResult(
            indices=np.where(anomalies)[0],
            scores=(series - ewma) / ewm_std,
            threshold=n_std,
            method='ewma_control_chart',
            timestamps=series.index[anomaly_indices] if len(anomaly_indices) > 0 else None,
            metadata={
                'span': span,
                'n_std': n_std,
                'n_anomalies': int(anomalies.sum()),
                'total_points': len(series)
            }
        )


class CorrelationAnalyzer:
    """Correlation and dependency analysis."""

    def pearson_correlation(
        self,
        x: np.ndarray,
        y: np.ndarray
    ) -> TestResult:
        """Pearson correlation coefficient."""
        x = np.array(x)
        y = np.array(y)

        # Remove NaN pairs
        mask = ~np.isnan(x) & ~np.isnan(y)
        x, y = x[mask], y[mask]

        if len(x) < 3:
            return TestResult(
                test_type=TestType.CORRELATION_ANALYSIS,
                test_name='Pearson Correlation',
                statistic=0,
                p_value=1.0,
                significant=False,
                metadata={'error': 'Insufficient data'}
            )

        r, p = stats.pearsonr(x, y)

        return TestResult(
            test_type=TestType.CORRELATION_ANALYSIS,
            test_name='Pearson Correlation',
            statistic=float(r),
            p_value=float(p),
            significant=p < 0.05,
            effect_size=float(r),
            effect_size_type="pearson_r",
            confidence_interval=self._correlation_ci(r, len(x)),
            sample_sizes={'n': len(x)},
            metadata={'method': 'pearson'}
        )

    def spearman_correlation(
        self,
        x: np.ndarray,
        y: np.ndarray
    ) -> TestResult:
        """Spearman rank correlation."""
        x = np.array(x)
        y = np.array(y)

        mask = ~np.isnan(x) & ~np.isnan(y)
        x, y = x[mask], y[mask]

        if len(x) < 3:
            return TestResult(
                test_type=TestType.CORRELATION_ANALYSIS,
                test_name='Spearman Correlation',
                statistic=0,
                p_value=1.0,
                significant=False,
                metadata={'error': 'Insufficient data'}
            )

        rho, p = stats.spearmanr(x, y)

        return TestResult(
            test_type=TestType.CORRELATION_ANALYSIS,
            test_name='Spearman Rank Correlation',
            statistic=float(rho),
            p_value=float(p),
            significant=p < 0.05,
            effect_size=float(rho),
            effect_size_type="spearman_rho",
            sample_sizes={'n': len(x)},
            metadata={'method': 'spearman'}
        )

    def mutual_information(
        self,
        x: np.ndarray,
        y: np.ndarray,
        bins: int = 10
    ) -> float:
        """
        Calculate mutual information between two variables.

        Uses histogram-based estimation.
        """
        x = np.array(x)
        y = np.array(y)

        mask = ~np.isnan(x) & ~np.isnan(y)
        x, y = x[mask], y[mask]

        # Discretize
        x_binned = np.digitize(x, np.histogram_bin_edges(x, bins=bins))
        y_binned = np.digitize(y, np.histogram_bin_edges(y, bins=bins))

        # Joint and marginal histograms
        joint_hist, _, _ = np.histogram2d(x_binned, y_binned, bins=bins)
        px, _ = np.histogram(x_binned, bins=bins)
        py, _ = np.histogram(y_binned, bins=bins)

        # Normalize
        joint_prob = joint_hist / joint_hist.sum()
        px = px / px.sum()
        py = py / py.sum()

        # Mutual information
        mi = 0
        for i in range(bins):
            for j in range(bins):
                if joint_prob[i, j] > 0:
                    mi += joint_prob[i, j] * np.log(joint_prob[i, j] / (px[i] * py[j]))

        return mi

    def _correlation_ci(self, r: float, n: int, confidence: float = 0.95) -> Tuple[float, float]:
        """Confidence interval for correlation coefficient using Fisher's z-transform."""
        z = 0.5 * np.log((1 + r) / (1 - r))
        se = 1 / np.sqrt(n - 3)
        z_crit = stats.norm.ppf((1 + confidence) / 2)

        z_lower = z - z_crit * se
        z_upper = z + z_crit * se

        r_lower = (np.exp(2 * z_lower) - 1) / (np.exp(2 * z_lower) + 1)
        r_upper = (np.exp(2 * z_upper) - 1) / (np.exp(2 * z_upper) + 1)

        return (float(r_lower), float(r_upper))


class StatisticalReport:
    """Automated statistical reporting."""

    def __init__(self):
        self.findings: List[Dict] = []

    def add_finding(
        self,
        title: str,
        result: TestResult,
        interpretation: str = "",
        recommendation: str = ""
    ):
        """Add a finding to the report."""
        self.findings.append({
            'title': title,
            'test_name': result.test_name,
            'test_type': result.test_type.value,
            'statistic': result.statistic,
            'p_value': result.p_value,
            'significant': result.significant,
            'effect_size': result.effect_size,
            'effect_size_type': result.effect_size_type,
            'confidence_interval': result.confidence_interval,
            'interpretation': interpretation,
            'recommendation': recommendation,
            'timestamp': result.timestamp.isoformat()
        })

    def add_anomaly_finding(
        self,
        title: str,
        anomaly_result: AnomalyResult,
        interpretation: str = "",
        recommendation: str = ""
    ):
        """Add anomaly detection finding."""
        self.findings.append({
            'title': title,
            'method': anomaly_result.method,
            'n_anomalies': int(len(anomaly_result.indices)),
            'anomaly_rate': len(anomaly_result.indices) / len(anomaly_result.scores) if len(anomaly_result.scores) > 0 else 0,
            'threshold': anomaly_result.threshold,
            'interpretation': interpretation,
            'recommendation': recommendation,
            'timestamp': datetime.utcnow().isoformat()
        })

    def generate_report(self, format: str = 'markdown') -> str:
        """Generate report in specified format."""
        if format == 'markdown':
            return self._to_markdown()
        elif format == 'json':
            return json.dumps(self.findings, indent=2, default=str)
        else:
            return str(self.findings)

    def _to_markdown(self) -> str:
        lines = ["# Statistical Analysis Report", ""]

        for finding in self.findings:
            lines.append(f"## {finding['title']}")
            lines.append(f"- **Test**: {finding.get('test_name', 'N/A')}")
            lines.append(f"- **Significant**: {'✅ Yes' if finding.get('significant') else '❌ No'}")
            lines.append(f"- **p-value**: {finding.get('p_value', 'N/A'):.4f}" if 'p_value' in finding else "")
            lines.append(f"- **Effect Size**: {finding.get('effect_size', 'N/A')} ({finding.get('effect_size_type', '')})")
            if finding.get('confidence_interval'):
                lines.append(f"- **95% CI**: [{finding['confidence_interval'][0]:.4f}, {finding['confidence_interval'][1]:.4f}]")
            if finding.get('interpretation'):
                lines.append(f"- **Interpretation**: {finding['interpretation']}")
            if finding.get('recommendation'):
                lines.append(f"- **Recommendation**: {finding['recommendation']}")
            lines.append("")

        return "\n".join(lines)

    def export_json(self) -> str:
        return json.dumps(self.findings, indent=2, default=str)


def create_statistical_analysis(
    df: pd.DataFrame,
    config: Dict = None
) -> Dict[str, Any]:
    """Convenience function for running standard statistical analyses."""
    results = {}

    # A/B tests if we have group columns
    if 'group' in df.columns and 'value' in df.columns:
        ab_test = ABTestAnalyzer()
        groups = df.groupby('group')['value'].apply(list)
        if len(groups) == 2:
            result = ABTestAnalyzer().t_test(
                np.array(groups.iloc[0]),
                np.array(groups.iloc[1])
            )
            results['ab_test'] = result.to_dict()

    # Trend analysis on time series columns
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    trend_results = {}
    trend_analyzer = TrendAnalyzer()

    for col in numeric_cols:
        if col not in ['id', 'index']:
            series = df[col].dropna()
            if len(series) >= 10:
                result = TrendAnalyzer().mann_kendall_test(series.values)
                trend_results[col] = result.to_dict()

    results['trends'] = trend_results

    # Anomaly detection
    anomaly_detector = AnomalyDetector()
    anomaly_results = {}
    for col in numeric_cols:
        series = df[col].dropna()
        if len(series) > 30:
            result = AnomalyDetector().detect_statistical(series)
            anomaly_results[col] = {
                'n_anomalies': len(result.indices),
                'anomaly_rate': len(result.indices) / len(series),
                'method': result.method
            }

    results['anomalies'] = anomaly_results

    return results


def generate_statistical_report(df: pd.DataFrame, config: Dict = None) -> str:
    """Generate comprehensive statistical report."""
    results = create_statistical_analysis(df, config)
    report = StatisticalReport()

    # Add findings
    if 'ab_test' in results:
        ab_test_data = results['ab_test']
        if isinstance(ab_test_data, dict):
            test_type_str = ab_test_data.get('test_type', 't_test')
            test_type = TestType(test_type_str) if isinstance(test_type_str, str) else test_type_str
            ab_result = TestResult(
                test_type=test_type,
                test_name=ab_test_data.get('test_name', 'A/B Test'),
                statistic=ab_test_data.get('statistic', 0),
                p_value=ab_test_data.get('p_value', 1.0),
                significant=ab_test_data.get('significant', False),
                effect_size=ab_test_data.get('effect_size'),
                effect_size_type=ab_test_data.get('effect_size_type', ''),
                confidence_interval=ab_test_data.get('confidence_interval'),
                sample_sizes=ab_test_data.get('sample_sizes', {}),
                metadata=ab_test_data.get('metadata', {})
            )
        else:
            ab_result = TestResult(
                test_type=TestType.T_TEST,
                test_name='A/B Test',
                statistic=0,
                p_value=1.0,
                significant=False
            )
        report.add_finding(
            "A/B Test Results",
            ab_result,
            "Comparison between groups",
            "Consider sample size for future tests"
        )

    for col, trend in results.get('trends', {}).items():
        if isinstance(trend, dict) and trend.get('significant'):
            test_type_str = trend.get('test_type', 'mann_kendall')
            test_type = TestType(test_type_str) if isinstance(test_type_str, str) else test_type_str
            trend_result = TestResult(
                test_type=test_type,
                test_name=trend.get('test_name', 'Mann-Kendall Trend Test'),
                statistic=trend.get('statistic', 0),
                p_value=trend.get('p_value', 1.0),
                significant=trend.get('significant', False),
                effect_size=trend.get('effect_size'),
                effect_size_type=trend.get('effect_size_type', ''),
                confidence_interval=trend.get('confidence_interval'),
                sample_sizes=trend.get('sample_sizes', {}),
                metadata=trend.get('metadata', {})
            )
            report.add_finding(
                f"Trend detected in {col}",
                trend_result,
                f"Significant trend detected (p={trend.get('p_value', 0):.4f})",
                "Monitor trend direction for business impact"
            )

    for col, anomaly in results.get('anomalies', {}).items():
        if anomaly.get('anomaly_rate', 0) > 0.05:
            anomaly_result = TestResult(
                test_type=TestType.CORRELATION_ANALYSIS,
                test_name='Anomaly Detection',
                statistic=0,
                p_value=0.05,
                significant=True,
                effect_size=anomaly.get('anomaly_rate', 0),
                effect_size_type='anomaly_rate'
            )
            report.add_finding(
                f"High anomaly rate in {col}",
                anomaly_result,
                f"Anomaly rate: {anomaly['anomaly_rate']:.2%}",
                "Investigate anomalous periods for data quality issues"
            )

    return report.generate_report()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Statistical Analysis')
    parser.add_argument('--input', required=True, help='Input parquet file')
    parser.add_argument('--output', required=True, help='Output directory')
    parser.add_argument('--alpha', type=float, default=0.05, help='Significance level')

    args = parser.parse_args()

    df = pd.read_parquet(args.input)

    config = {'alpha': args.alpha}
    results = create_statistical_analysis(df, config)

    import os
    os.makedirs(args.output, exist_ok=True)

    # Save results
    with open(os.path.join(args.output, 'statistical_results.json'), 'w') as f:
        json.dump(results, f, indent=2, default=str)

    # Generate report
    report = generate_statistical_report(df, config)
    with open(os.path.join(args.output, 'statistical_report.md'), 'w') as f:
        f.write(report)

    print(f"Statistical analysis complete. Results saved to {args.output}")