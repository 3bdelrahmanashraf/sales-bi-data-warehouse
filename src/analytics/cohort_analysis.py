"""
Cohort Analysis Module

Provides:
- Monthly acquisition cohorts (retention tracking)
- Revenue cohorts (revenue contribution by acquisition cohort)
- Behavioral cohorts (first purchase category, channel, promotion)
- Cohort heatmaps (retention matrix, revenue matrix)
- Cohort comparison with statistical significance
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
import json

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)


class CohortType(Enum):
    """Types of cohorts."""
    ACQUISITION = "acquisition"  # Based on first purchase date
    REVENUE = "revenue"  # Based on revenue contribution
    BEHAVIORAL = "behavioral"  # Based on first purchase attributes


class CohortPeriod(Enum):
    """Cohort period granularity."""
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


@dataclass
class CohortDefinition:
    """Definition of a cohort."""
    cohort_id: str
    cohort_type: CohortType
    period_start: datetime
    period_end: datetime
    size: int
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CohortMetrics:
    """Metrics for a cohort at a specific period."""
    cohort_id: str
    period_number: int  # 0 = acquisition period, 1 = first follow-up period, etc.
    period_start: datetime
    period_end: datetime
    active_users: int
    total_users: int
    retention_rate: float
    revenue: float = 0.0
    avg_revenue_per_user: float = 0.0
    transactions: int = 0
    avg_order_value: float = 0.0


@dataclass
class CohortHeatmapData:
    """Data for cohort heatmap visualization."""
    cohort_ids: List[str]
    period_numbers: List[int]
    retention_matrix: np.ndarray  # cohort x period
    revenue_matrix: Optional[np.ndarray] = None
    size_vector: np.ndarray = None  # cohort sizes
    cohort_labels: List[str] = None
    period_labels: List[str] = None


class CohortAnalyzer:
    """Main cohort analysis engine."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.max_periods = config.get('max_periods', 24)  # Max follow-up periods
        self.min_cohort_size = config.get('min_cohort_size', 10)

    def create_acquisition_cohorts(
        self,
        df: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        period: CohortPeriod = CohortPeriod.MONTHLY
    ) -> pd.DataFrame:
        """
        Create monthly acquisition cohorts based on first purchase date.

        Returns:
            DataFrame with cohort assignments for each customer
        """
        df = df.copy()

        # Find first purchase per customer
        first_purchase = df.groupby(customer_id_col)[date_col].min().reset_index()
        first_purchase.columns = [customer_id_col, 'first_purchase_date']

        # Assign cohort period
        if period == CohortPeriod.MONTHLY:
            first_purchase['cohort'] = first_purchase['first_purchase_date'].dt.to_period('M')
        elif period == CohortPeriod.WEEKLY:
            first_purchase['cohort'] = first_purchase['first_purchase_date'].dt.to_period('W')
        elif period == CohortPeriod.QUARTERLY:
            first_purchase['cohort'] = first_purchase['first_purchase_date'].dt.to_period('Q')
        else:
            first_purchase['cohort'] = first_purchase['first_purchase_date'].dt.to_period('D')

        # Merge back to original data
        df_with_cohort = df.merge(first_purchase[[customer_id_col, 'cohort', 'first_purchase_date']],
                                   on=customer_id_col, how='left')

        return df_with_cohort

    def calculate_retention_matrix(
        self,
        df: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        period: CohortPeriod = CohortPeriod.MONTHLY,
        max_periods: int = None
    ) -> CohortHeatmapData:
        """
        Calculate retention matrix for cohorts.

        Returns:
            CohortHeatmapData with retention matrix
        """
        max_periods = max_periods or self.max_periods

        # Create cohorts
        df_with_cohort = self.create_acquisition_cohorts(df, customer_id_col, date_col, period)

        # Get unique cohorts
        cohorts = sorted(df_with_cohort['cohort'].dropna().unique())
        if len(cohorts) == 0:
            return CohortHeatmapData(
                cohort_ids=[],
                period_numbers=[],
                retention_matrix=np.array([]),
                size_vector=np.array([]),
                cohort_labels=[],
                period_labels=[]
            )

        # For each cohort, track activity in each subsequent period
        max_period_num = max_periods
        retention_data = []

        for cohort in cohorts:
            cohort_customers = df_with_cohort[df_with_cohort['cohort'] == cohort]['customer_id'].unique()
            cohort_size = len(cohort_customers)

            if cohort_size < self.min_cohort_size:
                continue

            # Get cohort start date
            cohort_start = cohort.to_timestamp() if hasattr(cohort, 'to_timestamp') else pd.Timestamp(str(cohort))

            # Track activity for each period
            cohort_retention = []
            for period_num in range(max_period_num):
                if period == CohortPeriod.MONTHLY:
                    period_start = cohort_start + pd.DateOffset(months=period_num)
                    period_end = cohort_start + pd.DateOffset(months=period_num + 1)
                elif period == CohortPeriod.WEEKLY:
                    period_start = cohort_start + timedelta(weeks=period_num)
                    period_end = period_start + timedelta(weeks=1)
                else:
                    period_start = cohort_start + pd.DateOffset(months=period_num * 3)
                    period_end = period_start + pd.DateOffset(months=3)

                # Count active customers in this period
                period_active = df_with_cohort[
                    (df_with_cohort['cohort'] == cohort) &
                    (df_with_cohort[date_col] >= period_start) &
                    (df_with_cohort[date_col] < period_end)
                ][customer_id_col].nunique()

                retention_rate = period_active / cohort_size if cohort_size > 0 else 0
                cohort_retention.append(retention_rate)

            retention_data.append(cohort_retention)

        # Pad shorter cohorts with NaN
        max_len = max(len(r) for r in retention_data) if retention_data else 0
        for i in range(len(retention_data)):
            if len(retention_data[i]) < max_len:
                retention_data[i].extend([np.nan] * (max_len - len(retention_data[i])))

        retention_matrix = np.array(retention_data)
        cohort_ids = [str(c) for c in cohorts[:len(retention_data)]]
        size_vector = np.array([
            len(df_with_cohort[df_with_cohort['cohort'] == c]['customer_id'].unique())
            for c in cohorts[:len(retention_data)]
        ])

        # Generate labels
        cohort_labels = [str(c) for c in cohorts[:len(retention_data)]]
        period_labels = [f'Period {i}' for i in range(max_len)]

        return CohortHeatmapData(
            cohort_ids=cohort_ids,
            period_numbers=list(range(max_len)),
            retention_matrix=retention_matrix,
            size_vector=size_vector,
            cohort_labels=cohort_labels,
            period_labels=period_labels
        )

    def calculate_revenue_cohorts(
        self,
        df: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        revenue_col: str = 'sales_amount',
        period: CohortPeriod = CohortPeriod.MONTHLY,
        max_periods: int = None
    ) -> Tuple[CohortHeatmapData, CohortHeatmapData]:
        """
        Calculate revenue cohorts (revenue contribution by acquisition cohort).

        Returns:
            Tuple of (retention_heatmap, revenue_heatmap)
        """
        max_periods = max_periods or self.max_periods

        df_with_cohort = self.create_acquisition_cohorts(df, customer_id_col, date_col, period)
        cohorts = sorted(df_with_cohort['cohort'].dropna().unique())

        retention_data = []
        revenue_data = []

        for cohort in cohorts:
            cohort_customers = df_with_cohort[df_with_cohort['cohort'] == cohort][customer_id_col].unique()
            cohort_size = len(cohort_customers)

            if cohort_size < self.min_cohort_size:
                continue

            cohort_start = cohort.to_timestamp() if hasattr(cohort, 'to_timestamp') else pd.Timestamp(str(cohort))

            cohort_retention = []
            cohort_revenue = []

            for period_num in range(max_periods or 24):
                if period == CohortPeriod.MONTHLY:
                    period_start = cohort_start + pd.DateOffset(months=period_num)
                    period_end = cohort_start + pd.DateOffset(months=period_num + 1)
                else:
                    period_start = cohort_start + timedelta(weeks=period_num)
                    period_end = period_start + timedelta(weeks=1)

                # Active customers
                period_active = df_with_cohort[
                    (df_with_cohort['cohort'] == cohort) &
                    (df_with_cohort[date_col] >= period_start) &
                    (df_with_cohort[date_col] < period_end)
                ][customer_id_col].nunique()

                # Revenue
                period_revenue = df_with_cohort[
                    (df_with_cohort['cohort'] == cohort) &
                    (df_with_cohort[date_col] >= period_start) &
                    (df_with_cohort[date_col] < period_end)
                ][revenue_col].sum()

                retention_rate = period_active / cohort_size if cohort_size > 0 else 0
                cohort_retention.append(retention_rate)
                cohort_revenue.append(period_revenue)

            # Pad
            max_len = max(len(r) for r in [cohort_retention, cohort_revenue]) if cohort_retention else 0
            if len(cohort_retention) < max_len:
                cohort_retention.extend([np.nan] * (max_len - len(cohort_retention)))
            if len(cohort_revenue) < max_len:
                cohort_revenue.extend([np.nan] * (max_len - len(cohort_revenue)))

            retention_data.append(cohort_retention)
            revenue_data.append(cohort_revenue)

        retention_matrix = np.array(retention_data) if retention_data else np.array([])
        revenue_matrix = np.array(revenue_data) if revenue_data else np.array([])

        cohort_ids = [str(c) for c in cohorts[:len(retention_data)]]
        size_vector = np.array([
            len(df_with_cohort[df_with_cohort['cohort'] == c][customer_id_col].unique())
            for c in cohorts[:len(retention_data)]
        ])

        max_len = max(len(r) for r in retention_data) if retention_data else 0
        period_labels = [f'Period {i}' for i in range(max_len)]
        cohort_labels = [str(c) for c in cohorts[:len(retention_data)]]

        retention_heatmap = CohortHeatmapData(
            cohort_ids=cohort_ids,
            period_numbers=list(range(max_len)),
            retention_matrix=retention_matrix,
            revenue_matrix=revenue_matrix,
            size_vector=size_vector,
            cohort_labels=cohort_labels,
            period_labels=period_labels
        )

        return retention_heatmap, CohortHeatmapData(
            cohort_ids=cohort_ids,
            period_numbers=list(range(max_len)),
            retention_matrix=revenue_matrix,
            revenue_matrix=revenue_matrix,
            size_vector=size_vector,
            cohort_labels=cohort_labels,
            period_labels=period_labels
        )

    def calculate_behavioral_cohorts(
        self,
        df: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        behavior_cols: List[str] = None,
        period: CohortPeriod = CohortPeriod.MONTHLY
    ) -> Dict[str, CohortHeatmapData]:
        """
        Calculate behavioral cohorts based on first purchase attributes.

        Args:
            behavior_cols: Columns to segment by (e.g., ['category', 'channel', 'promotion_id'])

        Returns:
            Dictionary mapping behavior value to CohortHeatmapData
        """
        if behavior_cols is None:
            behavior_cols = ['category', 'acquisition_channel']

        results = {}

        for behavior_col in behavior_cols:
            if behavior_col not in df.columns:
                continue

            # Get first purchase behavior for each customer
            first_purchase = df.sort_values(date_col).groupby('customer_id').first().reset_index()
            first_purchase = first_purchase[[customer_id_col, behavior_col, 'order_date']]
            first_purchase.columns = [customer_id_col, 'behavior_value', 'first_purchase_date']

            # Assign cohort based on behavior value
            first_purchase['cohort'] = first_purchase['behavior_value'].astype(str)

            # Merge back
            df_with_behavior = df.merge(first_purchase[[customer_id_col, 'cohort']],
                                         on=customer_id_col, how='left')

            # Calculate retention for each behavior cohort
            cohorts = sorted(df_with_behavior['cohort'].dropna().unique())
            retention_data = []

            for cohort in cohorts:
                cohort_customers = df_with_behavior[df_with_behavior['cohort'] == cohort]['customer_id'].unique()
                cohort_size = len(cohort_customers)

                if cohort_size < self.min_cohort_size:
                    continue

                cohort_retention = []
                for period_num in range(12):  # 12 months default
                    period_start = pd.Timestamp('2024-01-01') + pd.DateOffset(months=period_num)
                    period_end = period_start + pd.DateOffset(months=1)

                    period_active = df_with_behavior[
                        (df_with_behavior['cohort'] == cohort) &
                        (df_with_behavior['order_date'] >= period_start) &
                        (df_with_behavior['order_date'] < period_end)
                    ]['customer_id'].nunique()

                    retention_rate = period_active / cohort_size if cohort_size > 0 else 0
                    cohort_retention.append(retention_rate)

                retention_data.append(cohort_retention)

            if retention_data:
                max_len = max(len(r) for r in retention_data)
                for i in range(len(retention_data)):
                    if len(retention_data[i]) < max_len:
                        retention_data[i].extend([np.nan] * (max_len - len(retention_data[i])))

                matrix = np.array(retention_data)
                cohort_ids = [str(c) for c in cohorts[:len(retention_data)]]
                size_vector = np.array([
                    len(df_with_behavior[df_with_behavior['cohort'] == c]['customer_id'].unique())
                    for c in cohorts[:len(retention_data)]
                ])

                results[behavior_col] = CohortHeatmapData(
                    cohort_ids=cohort_ids,
                    period_numbers=list(range(len(retention_data[0]))) if retention_data else [],
                    retention_matrix=matrix,
                    size_vector=size_vector,
                    cohort_labels=[str(c) for c in cohorts[:len(retention_data)]],
                    period_labels=[f'Month {i}' for i in range(len(retention_data[0]))] if retention_data else []
                )

        return results

    def calculate_cohort_metrics(
        self,
        df: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        revenue_col: str = 'sales_amount',
        period: CohortPeriod = CohortPeriod.MONTHLY
    ) -> pd.DataFrame:
        """
        Calculate detailed cohort metrics for each cohort and period.

        Returns:
            DataFrame with cohort metrics
        """
        df_with_cohort = self.create_acquisition_cohorts(df, customer_id_col, date_col, CohortPeriod.MONTHLY)

        # Get cohort assignments
        cohort_assignments = df.sort_values(date_col).groupby(customer_id_col).first().reset_index()
        cohort_assignments = cohort_assignments[[customer_id_col, 'order_date']]
        cohort_assignments.columns = [customer_id_col, 'first_purchase_date']
        cohort_assignments['cohort'] = cohort_assignments['first_purchase_date'].dt.to_period('M')

        # Merge cohort info
        df_with_cohort = df.merge(cohort_assignments[[customer_id_col, 'cohort']], on=customer_id_col, how='left')

        # Calculate metrics per cohort per period
        results = []

        cohorts = sorted(df_with_cohort['cohort'].dropna().unique())
        for cohort in cohorts:
            cohort_data = df_with_cohort[df_with_cohort['cohort'] == cohort]
            cohort_customers = cohort_data[customer_id_col].unique()
            cohort_size = len(cohort_customers)

            if cohort_size < self.min_cohort_size:
                continue

            cohort_start = cohort.to_timestamp()

            for period_num in range(12):
                period_start = cohort_start + pd.DateOffset(months=period_num)
                period_end = period_start + pd.DateOffset(months=1)

                period_data = cohort_data[
                    (cohort_data['order_date'] >= period_start) &
                    (cohort_data['order_date'] < period_end)
                ]

                active_users = period_data[customer_id_col].nunique()
                revenue = period_data['sales_amount'].sum()
                transactions = period_data['transaction_number'].nunique()
                quantity = period_data['quantity'].sum()

                metrics = CohortMetrics(
                    cohort_id=str(cohort),
                    period_number=period_num,
                    period_start=period_start,
                    period_end=period_end,
                    active_users=active_users,
                    total_users=cohort_size,
                    retention_rate=active_users / cohort_size if cohort_size > 0 else 0,
                    revenue=revenue,
                    avg_revenue_per_user=revenue / active_users if active_users > 0 else 0,
                    transactions=transactions,
                    avg_order_value=revenue / transactions if transactions > 0 else 0
                )
                results.append(metrics)

        # Convert to DataFrame
        if results:
            df_metrics = pd.DataFrame([vars(m) for m in results])
            return df_metrics
        return pd.DataFrame()

    def export_heatmap_json(self, heatmap: CohortHeatmapData) -> str:
        """Export heatmap data as JSON for visualization."""
        data = {
            'cohort_ids': heatmap.cohort_ids,
            'cohort_labels': heatmap.cohort_labels,
            'period_labels': heatmap.period_labels,
            'period_numbers': heatmap.period_numbers,
            'retention_matrix': heatmap.retention_matrix.tolist() if heatmap.retention_matrix.size > 0 else [],
            'revenue_matrix': heatmap.revenue_matrix.tolist() if heatmap.revenue_matrix is not None and heatmap.revenue_matrix.size > 0 else [],
            'size_vector': heatmap.size_vector.tolist() if heatmap.size_vector is not None else [],
            'cohort_ids': heatmap.cohort_ids
        }
        return json.dumps(data, indent=2)

    def get_cohort_summary(self, heatmap: CohortHeatmapData) -> pd.DataFrame:
        """Get summary statistics for cohorts."""
        if heatmap.retention_matrix.size == 0:
            return pd.DataFrame()

        summary_data = []
        for i, cohort_id in enumerate(heatmap.cohort_ids):
            cohort_retention = heatmap.retention_matrix[i]
            cohort_size = heatmap.size_vector[i] if heatmap.size_vector is not None else 0

            # Calculate average retention (excluding NaN)
            valid_retention = cohort_retention[~np.isnan(cohort_retention)]
            avg_retention = np.mean(valid_retention) if len(valid_retention) > 0 else 0
            retention_1 = valid_retention[1] if len(valid_retention) > 1 else 0
            retention_3 = valid_retention[3] if len(valid_retention) > 3 else 0
            retention_6 = valid_retention[6] if len(valid_retention) > 6 else 0
            retention_12 = valid_retention[12] if len(valid_retention) > 12 else 0

            summary_data.append({
                'cohort_id': cohort_id,
                'cohort_label': heatmap.cohort_labels[i] if heatmap.cohort_labels else cohort_id,
                'cohort_size': cohort_size,
                'avg_retention': avg_retention,
                'retention_month_1': retention_1,
                'retention_month_3': retention_3,
                'retention_month_6': retention_6,
                'retention_month_12': retention_12,
                'periods_tracked': len(valid_retention)
            })

        return pd.DataFrame(summary_data)


class CohortComparison:
    """Statistical comparison of cohorts."""

    def __init__(self, alpha: float = 0.05):
        self.alpha = alpha

    def compare_cohorts(
        self,
        heatmap1: CohortHeatmapData,
        heatmap2: CohortHeatmapData,
        period: int = 1
    ) -> Dict[str, Any]:
        """
        Compare retention between two cohort heatmaps at a specific period.

        Returns statistical test results.
        """
        # Get retention rates for the specified period
        ret1 = heatmap1.retention_matrix[:, period] if heatmap1.retention_matrix.size > 0 else np.array([])
        ret2 = heatmap2.retention_matrix[:, period] if heatmap2.retention_matrix.size > 0 else np.array([])

        # Remove NaN
        ret1 = ret1[~np.isnan(ret1)]
        ret2 = ret2[~np.isnan(ret2)]

        if len(ret1) == 0 or len(ret2) == 0:
            return {'error': 'Insufficient data for comparison'}

        # Mann-Whitney U test (non-parametric)
        stat, p_value = stats.mannwhitneyu(ret1, ret2, alternative='two-sided')

        # Effect size (Cohen's d)
        pooled_std = np.sqrt((np.var(ret1) + np.var(ret2)) / 2)
        cohens_d = (np.mean(ret1) - np.mean(ret2)) / pooled_std if pooled_std > 0 else 0

        return {
            'test': 'mannwhitneyu',
            'statistic': float(stat),
            'p_value': float(p_value),
            'significant': p_value < 0.05,
            'mean_group1': float(np.mean(ret1)),
            'mean_group2': float(np.mean(ret2)),
            'cohens_d': float(cohens_d),
            'sample_size_group1': len(ret1),
            'sample_size_group2': len(ret2)
        }

    def trend_test(self, heatmap: CohortHeatmapData, cohort_idx: int = 0) -> Dict[str, Any]:
        """
        Test for trend in retention over time for a specific cohort.
        Uses Mann-Kendall trend test.
        """
        if heatmap.retention_matrix.size == 0:
            return {'error': 'No data'}

        retention = heatmap.retention_matrix[cohort_idx]
        retention = retention[~np.isnan(retention)]

        if len(retention) < 4:
            return {'error': 'Insufficient data points for trend test'}

        # Mann-Kendall test
        n = len(retention)
        s = 0
        for i in range(n - 1):
            for j in range(i + 1, n):
                s += np.sign(retention[j] - retention[i])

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

        return {
            'test': 'mann_kendall',
            'statistic': float(s),
            'z_score': float(z),
            'p_value': float(p_value),
            'trend': 'increasing' if s > 0 else 'decreasing' if s < 0 else 'none',
            'significant': p_value < 0.05
        }


def create_cohort_analysis(df: pd.DataFrame, config: Dict = None) -> Tuple[CohortHeatmapData, pd.DataFrame]:
    """Convenience function to run full cohort analysis."""
    analyzer = CohortAnalyzer(config or {})

    # Retention heatmap
    heatmap = analyzer.calculate_retention_matrix(df)

    # Cohort metrics
    metrics_df = analyzer.calculate_cohort_metrics(df)

    return heatmap, metrics_df


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Cohort Analysis')
    parser.add_argument('--input', required=True, help='Input parquet file')
    parser.add_argument('--output', required=True, help='Output directory')
    parser.add_argument('--period', default='monthly', choices=['daily', 'weekly', 'monthly', 'quarterly'])
    parser.add_argument('--max-periods', type=int, default=24)

    args = parser.parse_args()

    df = pd.read_parquet(args.input)

    config = {
        'max_periods': args.max_periods,
        'min_cohort_size': 10
    }

    analyzer = CohortAnalyzer(config)

    # Run analyses
    period_enum = CohortPeriod(args.period.upper())

    # Retention matrix
    heatmap = analyzer.calculate_retention_matrix(df, period=CohortPeriod(args.period.upper()))
    print(f"Retention matrix shape: {heatmap.retention_matrix.shape}")

    # Revenue cohorts
    retention_hm, revenue_hm = analyzer.calculate_revenue_cohorts(df)
    print(f"Revenue matrix shape: {revenue_hm.revenue_matrix.shape}")

    # Cohort metrics
    metrics_df = analyzer.calculate_cohort_metrics(df)
    print(f"Cohort metrics: {len(metrics_df)} rows")

    # Export heatmaps
    import os
    os.makedirs(args.output, exist_ok=True)

    with open(os.path.join(args.output, 'retention_heatmap.json'), 'w') as f:
        f.write(CohortAnalyzer.export_heatmap_json(heatmap))

    with open(os.path.join(args.output, 'revenue_heatmap.json'), 'w') as f:
        f.write(CohortAnalyzer.export_heatmap_json(CohortHeatmapData(
            cohort_ids=revenue_hm.cohort_ids,
            period_numbers=revenue_hm.period_numbers,
            retention_matrix=revenue_hm.revenue_matrix,
            revenue_matrix=revenue_hm.revenue_matrix,
            size_vector=revenue_hm.size_vector,
            cohort_labels=revenue_hm.cohort_labels,
            period_labels=revenue_hm.period_labels
        )))

    metrics_df.to_parquet(os.path.join(args.output, 'cohort_metrics.parquet'), index=False)

    print(f"Results saved to {args.output}")