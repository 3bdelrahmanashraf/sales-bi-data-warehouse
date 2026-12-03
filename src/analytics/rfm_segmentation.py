"""
RFM Segmentation Module

Provides:
- Recency: Days since last purchase (percentile-based scoring 1-5)
- Frequency: Total transactions (percentile-based scoring 1-5)
- Monetary: Total revenue (percentile-based scoring 1-5)
- RFM Score: Combined 3-digit score (111-555)
- Segment mapping: Champions, Loyal, Potential, At Risk, Lost
- Segment migration tracking (month-over-month)
- Actionable recommendations per segment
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


class ScoringMethod(Enum):
    """Scoring methodology for RFM components."""
    QUINTILES = "quintiles"  # 5 equal-sized groups (20% each)
    QUARTILES = "quartiles"  # 4 equal-sized groups (25% each)
    PERCENTILE = "percentile"  # Custom percentile thresholds
    CUSTOM = "custom"  # User-defined thresholds


@dataclass
class RFMScores:
    """RFM scores for a single customer."""
    customer_id: str
    recency_days: int
    frequency: int
    monetary: float
    recency_score: int  # 1-5
    frequency_score: int  # 1-5
    monetary_score: int  # 1-5
    rfm_score: int  # 111-555
    segment: str
    last_purchase_date: datetime
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class SegmentDefinition:
    """Definition of an RFM segment."""
    name: str
    min_score: int
    max_score: int
    description: str
    action: str  # Recommended action
    color: str = ''  # For visualization


@dataclass
class SegmentMigration:
    """Tracks customer movement between segments."""
    customer_id: str
    from_segment: str
    to_segment: str
    period_start: datetime
    period_end: datetime
    migration_type: str  # 'upgrade', 'downgrade', 'new', 'churned'


class RFMSegmentationEngine:
    """Main RFM segmentation engine."""

    # Default segment definitions
    DEFAULT_SEGMENTS = {
        'Champions': SegmentDefinition(
            name='Champions',
            min_score=444,
            max_score=555,
            description='Best customers: recent, frequent, high spenders',
            action='Reward, upsell, ask for referrals',
            color='#1f77b4'
        ),
        'Loyal Customers': SegmentDefinition(
            name='Loyal Customers',
            min_score=334,
            max_score=443,
            description='Frequent buyers with good recency and monetary',
            action='Reward loyalty, offer exclusive access',
            color='#2ca02c'
        ),
        'Potential Loyalists': SegmentDefinition(
            name='Potential Loyalists',
            min_score=223,
            max_score=333,
            description='Recent customers with good frequency/monetary',
            action='Engage, offer incentives to increase frequency',
            color='#ff7f0e'
        ),
        'New Customers': SegmentDefinition(
            name='New Customers',
            min_score=111,
            max_score=222,
            description='Recent first-time buyers',
            action='Welcome series, educate on products',
            color='#d62728'
        ),
        'At Risk': SegmentDefinition(
            name='At Risk',
            min_score=111,
            max_score=333,
            description='Previously good customers losing recency',
            action='Win-back campaigns, special offers',
            color='#9467bd'
        ),
        'Lost': SegmentDefinition(
            name='Lost',
            min_score=111,
            max_score=222,
            description='Haven\'t purchased in a long time',
            action='Re-engagement campaigns, feedback survey',
            color='#8c564b'
        ),
    }

    def __init__(
        self,
        scoring_method: ScoringMethod = ScoringMethod.QUINTILES,
        custom_thresholds: Dict[str, List[float]] = None,
        segments: Dict[str, SegmentDefinition] = None,
        reference_date: datetime = None
    ):
        """
        Initialize RFM engine.

        Args:
            scoring_method: Method for scoring (quintiles, quartiles, percentile, custom)
            custom_thresholds: Custom percentile thresholds for R/F/M
                e.g., {'recency': [20, 40, 60, 80], 'frequency': [20, 40, 60, 80], 'monetary': [20, 40, 60, 80]}
            segments: Custom segment definitions
            reference_date: Reference date for recency calculation (default: now)
        """
        self.scoring_method = scoring_method
        self.custom_thresholds = custom_thresholds or {}
        self.segments = segments or self.DEFAULT_SEGMENTS
        self.reference_date = reference_date or datetime.utcnow()
        self._score_thresholds: Dict[str, np.ndarray] = {}

    def calculate_rfm(
        self,
        df: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        revenue_col: str = 'sales_amount',
        frequency_col: str = 'transaction_number',
        monetary_col: str = None
    ) -> pd.DataFrame:
        """
        Calculate RFM scores for all customers.

        Args:
            df: Transaction data
            customer_id_col: Customer identifier column
            date_col: Order date column
            revenue_col: Revenue column
            frequency_col: Transaction ID column (for counting transactions)
            monetary_col: Explicit monetary column (if different from revenue_col)

        Returns:
            DataFrame with RFM scores and segments
        """
        df = df.copy()

        # Ensure date column is datetime
        df[date_col] = pd.to_datetime(df[date_col])

        # Use revenue_col for monetary if not specified
        if monetary_col is None:
            monetary_col = revenue_col

        # Calculate RFM components
        rfm_data = df.groupby(customer_id_col).agg(
            last_purchase_date=(date_col, 'max'),
            frequency=(frequency_col, 'nunique'),
            monetary=(monetary_col, 'sum')
        ).reset_index()

        # Calculate recency (days since last purchase)
        rfm_data['recency_days'] = (self.reference_date - rfm_data['last_purchase_date']).dt.days

        # Calculate scores
        rfm_data['recency_score'] = self._calculate_scores(
            rfm_data['recency_days'], 'recency', ascending=False  # Lower recency = better
        )
        rfm_data['frequency_score'] = self._calculate_scores(
            rfm_data['frequency'], 'frequency', ascending=True
        )
        rfm_data['monetary_score'] = self._calculate_scores(
            rfm_data['monetary'], 'monetary', ascending=True
        )

        # Calculate RFM score
        rfm_data['rfm_score'] = (
            rfm_data['recency_score'] * 100 +
            rfm_data['frequency_score'] * 10 +
            rfm_data['monetary_score']
        )

        # Assign segments
        rfm_data['segment'] = rfm_data['rfm_score'].apply(self._assign_segment)

        # Add metadata
        rfm_data['calculated_at'] = datetime.utcnow()

        return rfm_data

    def _calculate_scores(
        self,
        series: pd.Series,
        metric: str,
        ascending: bool = True
    ) -> pd.Series:
        """Calculate 1-5 scores based on scoring method."""
        if self.scoring_method == ScoringMethod.QUINTILES:
            # 5 equal-sized groups (20% each)
            try:
                scores = pd.qcut(series, q=5, labels=[1, 2, 3, 4, 5], duplicates='drop')
                return scores.astype(int)
            except ValueError:
                # Fallback for duplicate values
                return pd.cut(series, bins=5, labels=[1, 2, 3, 4, 5]).astype(int)

        elif self.scoring_method == ScoringMethod.QUARTILES:
            # 4 equal-sized groups (25% each)
            try:
                scores = pd.qcut(series, q=4, labels=[1, 2, 3, 4], duplicates='drop')
                return scores.astype(int)
            except ValueError:
                return pd.cut(series, bins=4, labels=[1, 2, 3, 4]).astype(int)

        elif self.scoring_method == ScoringMethod.PERCENTILE:
            # Custom percentiles
            thresholds = self.custom_thresholds.get(metric, [20, 40, 60, 80])
            return pd.cut(series, bins=[-np.inf] + list(np.percentile(series.dropna(), thresholds)) + [np.inf],
                         labels=range(1, len(thresholds) + 2)).astype(int)

        elif self.scoring_method == ScoringMethod.CUSTOM:
            # Custom thresholds from config
            thresholds = self.custom_thresholds.get(metric, [20, 40, 60, 80])
            return pd.cut(series, bins=[-np.inf] + list(np.percentile(series.dropna(), thresholds)) + [np.inf],
                         labels=range(1, len(thresholds) + 2)).astype(int)

        else:
            # Default to quintiles
            return pd.cut(series, bins=5, labels=[1, 2, 3, 4, 5]).astype(int)

    def _assign_segment(self, rfm_score: int) -> str:
        """Assign segment based on RFM score."""
        for segment_name, segment_def in self.segments.items():
            if segment_def.min_score <= rfm_score <= segment_def.max_score:
                return segment_name
        return 'Unknown'

    def get_segment_recommendations(self, segment: str) -> Dict[str, str]:
        """Get actionable recommendations for a segment."""
        if segment in self.segments:
            return {
                'segment': segment,
                'description': self.segments[segment].description,
                'action': self.segments[segment].action,
                'color': self.segments[segment].color
            }
        return {'segment': segment, 'action': 'No recommendation available'}

    def track_segment_migration(
        self,
        current_rfm: pd.DataFrame,
        previous_rfm: pd.DataFrame,
        customer_id_col: str = 'customer_id',
        period_start: datetime = None,
        period_end: datetime = None
    ) -> List[Dict]:
        """
        Track segment migration between two periods.

        Returns:
            List of segment migrations
        """
        migrations = []

        # Merge current and previous RFM
        merged = current_rfm[[customer_id_col, 'segment']].merge(
            previous_rfm[[customer_id_col, 'segment']],
            on=customer_id_col,
            how='outer',
            suffixes=('_current', '_previous')
        )

        merged['segment_current'] = merged['segment_current'].fillna('New')
        merged['segment_previous'] = merged['segment_previous'].fillna('Churned')

        for _, row in merged.iterrows():
            from_seg = row['segment_previous']
            to_seg = row['segment_current']

            if from_seg == to_seg:
                continue

            # Classify migration type
            if from_seg == 'Churned' and to_seg != 'Churned':
                migration_type = 'reactivated'
            elif from_seg != 'Churned' and to_seg == 'Churned':
                migration_type = 'churned'
            elif from_seg == 'New' and to_seg != 'New':
                migration_type = 'activated'
            else:
                # Compare segment hierarchy
                hierarchy = {'Champions': 5, 'Loyal Customers': 4, 'Potential Loyalists': 3,
                            'New Customers': 2, 'At Risk': 1, 'Lost': 0}
                from_rank = hierarchy.get(from_seg, 0)
                to_rank = hierarchy.get(to_seg, 0)

                if to_rank > from_rank:
                    migration_type = 'upgrade'
                elif to_rank < from_rank:
                    migration_type = 'downgrade'
                else:
                    migration_type = 'lateral'

            migrations.append({
                'customer_id': row[customer_id_col],
                'from_segment': from_seg,
                'to_segment': to_seg,
                'migration_type': migration_type,
                'period_start': period_start,
                'period_end': period_end
            })

        return migrations

    def get_segment_summary(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Get summary statistics for each segment."""
        summary = []

        for segment_name in self.segments.keys():
            segment_data = rfm_df[rfm_df['segment'] == segment_name]

            if len(segment_data) == 0:
                continue

            summary.append({
                'segment': segment_name,
                'customer_count': len(segment_data),
                'pct_of_total': len(segment_data) / len(rfm_df) * 100,
                'avg_recency_days': segment_data['recency_days'].mean(),
                'avg_frequency': segment_data['frequency'].mean(),
                'avg_monetary': segment_data['monetary'].mean(),
                'avg_recency_score': segment_data['recency_score'].mean(),
                'avg_frequency_score': segment_data['frequency_score'].mean(),
                'avg_monetary_score': segment_data['monetary_score'].mean(),
                'avg_rfm_score': segment_data['rfm_score'].mean(),
                'total_revenue': segment_data['monetary'].sum() if 'monetary' in segment_data.columns else 0,
                'avg_revenue_per_customer': segment_data['monetary'].mean() if 'monetary' in segment_data.columns else 0
            })

        return pd.DataFrame(summary)

    def calculate_migration_matrix(
        self,
        current_rfm: pd.DataFrame,
        previous_rfm: pd.DataFrame,
        customer_id_col: str = 'customer_id'
    ) -> pd.DataFrame:
        """
        Calculate segment migration matrix.

        Returns:
            DataFrame with migration counts (rows=from, cols=to)
        """
        segments = list(self.segments.keys()) + ['New', 'Churned']

        merged = current_rfm[[customer_id_col, 'segment']].merge(
            previous_rfm[[customer_id_col, 'segment']],
            on=customer_id_col,
            how='outer',
            suffixes=('_current', '_previous')
        )

        merged['segment_current'] = merged['segment_current'].fillna('New')
        merged['segment_previous'] = merged['segment_previous'].fillna('Churned')

        # Create migration matrix
        matrix = pd.crosstab(
            merged['segment_previous'],
            merged['segment_current'],
            margins=False
        )

        # Ensure all segments present
        for seg in segments:
            if seg not in matrix.index:
                matrix.loc[seg] = 0
            if seg not in matrix.columns:
                matrix[seg] = 0

        matrix = matrix.reindex(index=segments, columns=segments, fill_value=0)

        return matrix

    def calculate_migration_rates(
        self,
        current_rfm: pd.DataFrame,
        previous_rfm: pd.DataFrame,
        customer_id_col: str = 'customer_id'
    ) -> pd.DataFrame:
        """Calculate migration rates between segments."""
        matrix = self.calculate_migration_matrix(current_rfm, previous_rfm, customer_id_col)

        # Convert to rates (row-normalized)
        rates = matrix.div(matrix.sum(axis=1), axis=0).fillna(0) * 100

        return rates

    def get_customer_rfm_history(
        self,
        df: pd.DataFrame,
        customer_id: str,
        customer_id_col: str = 'customer_id',
        date_col: str = 'order_date',
        revenue_col: str = 'sales_amount',
        frequency_col: str = 'transaction_number',
        periods: int = 12
    ) -> List[Dict]:
        """
        Get historical RFM scores for a single customer over time.
        """
        customer_data = df[df[customer_id_col] == customer_id].copy()

        if customer_data.empty:
            return []

        customer_data[date_col] = pd.to_datetime(customer_data[date_col])
        customer_data = customer_data.sort_values(date_col)

        # Split into time periods
        max_date = customer_data[date_col].max()
        min_date = customer_data[date_col].min()
        period_length = (max_date - min_date) / periods
        period_days = period_length.days

        history = []

        for i in range(periods):
            period_end = max_date - timedelta(days=period_days * i)
            period_start = period_end - timedelta(days=period_days)

            period_data = customer_data[
                (customer_data[date_col] >= period_start) &
                (customer_data[date_col] <= period_end)
            ]

            if period_data.empty:
                continue

            recency = (period_end - period_data[date_col].max()).days
            frequency = period_data['transaction_number'].nunique() if 'transaction_number' in period_data.columns else len(period_data)
            monetary = period_data['sales_amount'].sum()

            history.append({
                'period': i,
                'period_start': period_start,
                'period_end': period_end,
                'recency_days': recency,
                'frequency': frequency,
                'monetary': monetary
            })

        return history


def create_rfm_analysis(
    df: pd.DataFrame,
    customer_id_col: str = 'customer_id',
    date_col: str = 'order_date',
    revenue_col: str = 'sales_amount',
    frequency_col: str = 'transaction_number',
    scoring_method: str = 'quintiles',
    reference_date: datetime = None,
    custom_thresholds: Dict = None
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Convenience function for complete RFM analysis.

    Returns:
        Tuple of (rfm_scores, segment_summary, migration_matrix)
    """
    engine = RFMSegmentationEngine(
        scoring_method=ScoringMethod(scoring_method),
        custom_thresholds=custom_thresholds,
        reference_date=reference_date
    )

    # Calculate RFM
    rfm_df = engine.calculate_rfm(
        df,
        customer_id_col=customer_id_col,
        date_col=date_col,
        revenue_col=revenue_col
    )

    # Segment summary
    segment_summary = engine.get_segment_summary(rfm_df)

    # Migration matrix (if we had previous period - placeholder)
    migration_matrix = pd.DataFrame()

    return rfm_df, segment_summary, migration_matrix


def calculate_rfm_migration(
    current_rfm: pd.DataFrame,
    previous_rfm: pd.DataFrame,
    customer_id_col: str = 'customer_id'
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate migration between two RFM periods."""
    engine = RFMSegmentationEngine()
    migration_matrix = engine.calculate_migration_matrix(current_rfm, previous_rfm, customer_id_col)
    migration_rates = engine.calculate_migration_rates(current_rfm, previous_rfm, customer_id_col)
    return migration_matrix, migration_rates


def export_rfm_json(rfm_df: pd.DataFrame) -> str:
    """Export RFM results as JSON."""
    data = {
        'customers': rfm_df.to_dict('records'),
        'calculated_at': datetime.utcnow().isoformat()
    }
    return json.dumps(data, indent=2, default=str)


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='RFM Segmentation')
    parser.add_argument('--input', required=True, help='Input parquet file')
    parser.add_argument('--output', required=True, help='Output directory')
    parser.add_argument('--scoring', default='quintiles', choices=['quintiles', 'quartiles', 'percentile'])
    parser.add_argument('--customer-col', default='customer_id')
    parser.add_argument('--date-col', default='order_date')
    parser.add_argument('--revenue-col', default='sales_amount')

    args = parser.parse_args()

    df = pd.read_parquet(args.input)

    engine = RFMSegmentationEngine(
        scoring_method=ScoringMethod(args.scoring),
        reference_date=datetime.utcnow()
    )

    rfm_df = engine.calculate_rfm(
        df,
        customer_id_col=args.customer_col,
        date_col=args.date_col,
        revenue_col=args.revenue_col
    )

    segment_summary = engine.get_segment_summary(rfm_df)

    import os
    os.makedirs(args.output, exist_ok=True)

    rfm_df.to_parquet(os.path.join(args.output, 'rfm_scores.parquet'), index=False)
    segment_summary.to_parquet(os.path.join(args.output, 'segment_summary.parquet'), index=False)

    print(f"RFM Analysis complete. {len(rfm_df)} customers segmented.")
    print(f"Segment summary saved to {args.output}")