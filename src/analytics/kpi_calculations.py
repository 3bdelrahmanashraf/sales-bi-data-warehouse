"""
KPI Calculation Framework

Provides configurable KPI calculations for:
- Revenue KPIs: Total Revenue, Revenue Growth, AOV, Revenue per Customer
- Sales KPIs: Units Sold, Transactions, Conversion Rate, Sales per Rep/Store
- Profitability KPIs: Gross/Net Margin, Contribution Margin, Profit per Transaction
- Customer KPIs: CAC, LTV, LTV:CAC Ratio, Churn Rate, Retention Rate
- Inventory KPIs: Turnover, DSI, Stockout Rate, Fill Rate
- Operational KPIs: Fulfillment Time, On-Time Delivery, Return Rate
"""

import logging
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Union
import yaml

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)


class KPICategory(Enum):
    """Categories of KPIs."""
    REVENUE = "revenue"
    SALES = "sales"
    PROFITABILITY = "profitability"
    CUSTOMER = "customer"
    INVENTORY = "inventory"
    OPERATIONAL = "operational"


class TimeGranularity(Enum):
    """Time granularity for KPI calculations."""
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"


@dataclass
class KPIDefinition:
    """Definition of a KPI with its calculation logic."""
    name: str
    category: KPICategory
    description: str
    formula: str  # Human-readable formula
    unit: str  # Unit of measurement (%, $, count, days, etc.)
    higher_is_better: bool = True  # Whether higher values are better
    threshold_warning: Optional[float] = None  # Warning threshold
    threshold_critical: Optional[float] = None  # Critical threshold
    tags: List[str] = field(default_factory=list)


@dataclass
class KPIResult:
    """Result of a KPI calculation."""
    kpi_name: str
    value: float
    timestamp: datetime
    granularity: TimeGranularity
    period_start: datetime
    period_end: datetime
    dimensions: Dict[str, Any] = field(default_factory=dict)  # e.g., {'store': 'STORE-001', 'region': 'North'}
    metadata: Dict[str, Any] = field(default_factory=dict)  # Additional info (sample size, confidence, etc.)


class BaseKPICalculator(ABC):
    """Abstract base class for KPI calculators."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.kpi_definitions: Dict[str, KPIDefinition] = {}
        self._register_kpis()

    @abstractmethod
    def _register_kpis(self) -> None:
        """Register KPI definitions for this calculator."""
        pass

    @abstractmethod
    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate all KPIs for this category."""
        pass

    def _filter_by_period(self, df: pd.DataFrame, date_col: str,
                          period_start: datetime, period_end: datetime) -> pd.DataFrame:
        """Filter DataFrame by date range."""
        mask = (df[date_col] >= period_start) & (df[date_col] <= period_end)
        return df.loc[mask].copy()

    def _group_by_granularity(self, df: pd.DataFrame, date_col: str,
                              granularity: TimeGranularity) -> pd.DataFrame:
        """Add period columns based on granularity."""
        df = df.copy()
        if granularity == TimeGranularity.DAILY:
            df['period'] = df[date_col].dt.date
        elif granularity == TimeGranularity.WEEKLY:
            df['period'] = df[date_col].dt.to_period('W').dt.start_time
        elif granularity == TimeGranularity.MONTHLY:
            df['period'] = df[date_col].dt.to_period('M').dt.start_time
        elif granularity == TimeGranularity.QUARTERLY:
            df['period'] = df[date_col].dt.to_period('Q').dt.start_time
        elif granularity == TimeGranularity.YEARLY:
            df['period'] = df[date_col].dt.to_period('Y').dt.start_time
        return df


class RevenueKPICalculator(BaseKPICalculator):
    """Revenue KPI calculator."""

    def _register_kpis(self) -> None:
        self.kpi_definitions = {
            'total_revenue': KPIDefinition(
                name='total_revenue',
                category=KPICategory.REVENUE,
                description='Total revenue generated in the period',
                formula='SUM(sales_amount)',
                unit='$',
                higher_is_better=True
            ),
            'revenue_growth_yoy': KPIDefinition(
                name='revenue_growth_yoy',
                category=KPICategory.REVENUE,
                description='Year-over-year revenue growth rate',
                formula='(current_period_revenue - same_period_last_year) / same_period_last_year * 100',
                unit='%',
                higher_is_better=True,
                threshold_warning=5.0,
                threshold_critical=0.0
            ),
            'revenue_growth_qoq': KPIDefinition(
                name='revenue_growth_qoq',
                category=KPICategory.REVENUE,
                description='Quarter-over-quarter revenue growth rate',
                formula='(current_quarter_revenue - previous_quarter_revenue) / previous_quarter_revenue * 100',
                unit='%',
                higher_is_better=True
            ),
            'revenue_growth_mom': KPIDefinition(
                name='revenue_growth_mom',
                category=KPICategory.REVENUE,
                description='Month-over-month revenue growth rate',
                formula='(current_month_revenue - previous_month_revenue) / previous_month_revenue * 100',
                unit='%',
                higher_is_better=True
            ),
            'avg_order_value': KPIDefinition(
                name='avg_order_value',
                category=KPICategory.REVENUE,
                description='Average order value (AOV)',
                formula='total_revenue / total_transactions',
                unit='$',
                higher_is_better=True,
                threshold_warning=50.0
            ),
            'revenue_per_customer': KPIDefinition(
                name='revenue_per_customer',
                category=KPICategory.REVENUE,
                description='Revenue per active customer',
                formula='total_revenue / unique_customers',
                unit='$',
                higher_is_better=True
            ),
            'revenue_per_product': KPIDefinition(
                name='revenue_per_product',
                category=KPICategory.REVENUE,
                description='Revenue per product sold',
                formula='total_revenue / unique_products_sold',
                unit='$',
                higher_is_better=True
            ),
        }

    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate revenue KPIs."""
        results = []
        df = df.copy()

        # Ensure required columns
        required_cols = ['sales_amount', 'order_date', 'transaction_number', 'customer_id', 'product_id']
        for col in required_cols:
            if col not in df.columns:
                logger.warning(f"Required column {col} not found in data")
                return results

        df = self._group_by_granularity(df, 'order_date', granularity)

        # Get periods
        periods = sorted(df['period'].unique())

        for i, period in enumerate(periods):
            period_df = df[df['period'] == period]
            period_start = period
            period_end = period + self._get_period_offset(granularity)

            # Total Revenue
            total_revenue = period_df['sales_amount'].sum()
            results.append(KPIResult(
                kpi_name='total_revenue',
                value=float(total_revenue),
                timestamp=period_start,
                granularity=granularity,
                period_start=period_start,
                period_end=period_end,
                dimensions=dimensions or {}
            ))

            # Average Order Value
            total_transactions = period_df['transaction_number'].nunique()
            aov = total_revenue / total_transactions if total_transactions > 0 else 0
            results.append(KPIResult(
                kpi_name='avg_order_value',
                value=float(aov),
                timestamp=period_start,
                granularity=granularity,
                period_start=period_start,
                period_end=period_end,
                dimensions=dimensions or {}
            ))

            # Revenue per Customer
            unique_customers = period_df['customer_id'].nunique()
            rev_per_cust = total_revenue / unique_customers if unique_customers > 0 else 0
            results.append(KPIResult(
                kpi_name='revenue_per_customer',
                value=float(rev_per_cust),
                timestamp=period_start,
                granularity=granularity,
                period_start=period_start,
                period_end=period_end,
                dimensions=dimensions or {}
            ))

            # Revenue per Product
            unique_products = period_df['product_id'].nunique()
            rev_per_prod = total_revenue / unique_products if unique_products > 0 else 0
            results.append(KPIResult(
                kpi_name='revenue_per_product',
                value=float(rev_per_prod),
                timestamp=period_start,
                granularity=granularity,
                period_start=period_start,
                period_end=period_end,
                dimensions=dimensions or {}
            ))

            # Growth calculations (YoY, QoQ, MoM)
            if i > 0:
                prev_period = periods[i - 1]
                prev_df = df[df['period'] == prev_period]
                prev_revenue = prev_df['sales_amount'].sum()

                if prev_revenue > 0:
                    mom_growth = ((total_revenue - prev_revenue) / prev_revenue) * 100
                    results.append(KPIResult(
                        kpi_name='revenue_growth_mom',
                        value=float(mom_growth),
                        timestamp=period_start,
                        granularity=granularity,
                        period_start=period_start,
                        period_end=period_end,
                        dimensions=dimensions or {}
                    ))

            # YoY growth (same period last year)
            if granularity == TimeGranularity.MONTHLY:
                yoy_period = period_start - timedelta(days=365)
                yoy_df = df[df['period'] == yoy_period]
                if not yoy_df.empty:
                    yoy_revenue = yoy_df['sales_amount'].sum()
                    if yoy_revenue > 0:
                        yoy_growth = ((total_revenue - yoy_revenue) / yoy_revenue) * 100
                        results.append(KPIResult(
                            kpi_name='revenue_growth_yoy',
                            value=float(yoy_growth),
                            timestamp=period_start,
                            granularity=granularity,
                            period_start=period_start,
                            period_end=period_end,
                            dimensions=dimensions or {}
                        ))

        return results

    def _get_period_offset(self, granularity: TimeGranularity) -> timedelta:
        """Get timedelta for period end based on granularity."""
        if granularity == TimeGranularity.DAILY:
            return timedelta(days=1)
        elif granularity == TimeGranularity.WEEKLY:
            return timedelta(weeks=1)
        elif granularity == TimeGranularity.MONTHLY:
            return timedelta(days=32)  # Approximate
        elif granularity == TimeGranularity.QUARTERLY:
            return timedelta(days=92)
        elif granularity == TimeGranularity.YEARLY:
            return timedelta(days=366)
        return timedelta(days=1)


class SalesKPICalculator(BaseKPICalculator):
    """Sales KPI calculator."""

    def _register_kpis(self) -> None:
        self.kpi_definitions = {
            'units_sold': KPIDefinition(
                name='units_sold',
                category=KPICategory.SALES,
                description='Total units sold',
                formula='SUM(quantity)',
                unit='units',
                higher_is_better=True
            ),
            'transactions_count': KPIDefinition(
                name='transactions_count',
                category=KPICategory.SALES,
                description='Total number of transactions',
                formula='COUNT(DISTINCT transaction_number)',
                unit='count',
                higher_is_better=True
            ),
            'conversion_rate': KPIDefinition(
                name='conversion_rate',
                category=KPICategory.SALES,
                description='Conversion rate (orders / sessions or visitors)',
                formula='transactions / sessions * 100',
                unit='%',
                higher_is_better=True,
                threshold_warning=2.0,
                threshold_critical=1.0
            ),
            'avg_items_per_transaction': KPIDefinition(
                name='avg_items_per_transaction',
                category=KPICategory.SALES,
                description='Average items per transaction',
                formula='total_units / total_transactions',
                unit='items',
                higher_is_better=False  # Depends on business
            ),
            'sales_per_store': KPIDefinition(
                name='sales_per_store',
                category=KPICategory.SALES,
                description='Average sales per store',
                formula='total_revenue / active_stores',
                unit='$',
                higher_is_better=True
            ),
        }

    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate sales KPIs."""
        results = []
        df = df.copy()
        df = self._group_by_granularity(df, 'order_date', granularity)

        periods = sorted(df['period'].unique())

        for period in periods:
            period_df = df[df['period'] == period]
            period_start = period

            # Units Sold
            units_sold = period_df['quantity'].sum()
            results.append(KPIResult(
                kpi_name='units_sold',
                value=float(units_sold),
                timestamp=period,
                granularity=granularity,
                period_start=period,
                period_end=period + timedelta(days=32),
                dimensions=dimensions or {}
            ))

            # Transactions Count
            transactions = period_df['transaction_number'].nunique()
            results.append(KPIResult(
                kpi_name='transactions_count',
                value=float(transactions),
                timestamp=period,
                granularity=granularity,
                period_start=period,
                period_end=period + timedelta(days=32),
                dimensions=dimensions or {}
            ))

            # Average Items per Transaction
            if transactions > 0:
                avg_items = period_df['quantity'].sum() / transactions
                results.append(KPIResult(
                    kpi_name='avg_items_per_transaction',
                    value=float(avg_items),
                    timestamp=period,
                    granularity=granularity,
                    period_start=period,
                    period_end=period + timedelta(days=32),
                    dimensions=dimensions or {}
                ))

            # Sales per Store
            active_stores = period_df['store_id'].nunique()
            total_revenue = df[df['period'] == period]['sales_amount'].sum()
            if active_stores > 0:
                sales_per_store = total_revenue / active_stores
                results.append(KPIResult(
                    kpi_name='sales_per_store',
                    value=float(sales_per_store),
                    timestamp=period,
                    granularity=granularity,
                    period_start=period,
                    period_end=period + timedelta(days=32),
                    dimensions=dimensions or {}
                ))

        return results


class ProfitabilityKPICalculator(BaseKPICalculator):
    """Profitability KPI calculator."""

    def _register_kpis(self) -> None:
        self.kpi_definitions = {
            'gross_margin': KPIDefinition(
                name='gross_margin',
                category=KPICategory.PROFITABILITY,
                description='Gross margin percentage',
                formula='(revenue - cogs) / revenue * 100',
                unit='%',
                higher_is_better=True,
                threshold_warning=30.0,
                threshold_critical=20.0
            ),
            'net_margin': KPIDefinition(
                name='net_margin',
                category=KPICategory.PROFITABILITY,
                description='Net margin percentage',
                formula='net_profit / revenue * 100',
                unit='%',
                higher_is_better=True
            ),
            'contribution_margin': KPIDefinition(
                name='contribution_margin',
                category=KPICategory.PROFITABILITY,
                description='Contribution margin percentage',
                formula='(revenue - variable_costs) / revenue * 100',
                unit='%',
                higher_is_better=True
            ),
            'profit_per_transaction': KPIDefinition(
                name='profit_per_transaction',
                category=KPICategory.PROFITABILITY,
                description='Average profit per transaction',
                formula='total_profit / total_transactions',
                unit='$',
                higher_is_better=True
            ),
            'profit_per_customer': KPIDefinition(
                name='profit_per_customer',
                category=KPICategory.PROFITABILITY,
                description='Profit per customer',
                formula='total_profit / unique_customers',
                unit='$',
                higher_is_better=True
            ),
        }

    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate profitability KPIs."""
        results = []
        df = df.copy()
        df = self._group_by_granularity(df, 'order_date', granularity)

        periods = sorted(df['period'].unique())

        for period in periods:
            period_df = df[df['period'] == period]

            total_revenue = period_df['sales_amount'].sum()
            total_cost = period_df['cost_amount'].sum()
            total_profit = total_revenue - total_cost

            # Gross Margin
            if total_revenue > 0:
                gross_margin = (total_profit / total_revenue) * 100
                results.append(KPIResult(
                    kpi_name='gross_margin',
                    value=float(gross_margin),
                    timestamp=period,
                    granularity=TimeGranularity.MONTHLY,
                    period_start=period,
                    period_end=period + timedelta(days=32),
                    dimensions=dimensions or {}
                ))

            # Profit per Transaction
            transactions = period_df['transaction_number'].nunique()
            if transactions > 0:
                profit_per_txn = total_profit / transactions
                results.append(KPIResult(
                    kpi_name='profit_per_transaction',
                    value=float(profit_per_txn),
                    timestamp=period,
                    granularity=TimeGranularity.MONTHLY,
                    period_start=period,
                    period_end=period + timedelta(days=32),
                    dimensions=dimensions or {}
                ))

            # Profit per Customer
            unique_customers = period_df['customer_id'].nunique()
            if unique_customers > 0:
                profit_per_cust = total_profit / unique_customers
                results.append(KPIResult(
                    kpi_name='profit_per_customer',
                    value=float(profit_per_cust),
                    timestamp=period,
                    granularity=TimeGranularity.MONTHLY,
                    period_start=period,
                    period_end=period + timedelta(days=32),
                    dimensions=dimensions or {}
                ))

        return results


class CustomerKPICalculator(BaseKPICalculator):
    """Customer KPI calculator."""

    def _register_kpis(self) -> None:
        self.kpi_definitions = {
            'cac': KPIDefinition(
                name='cac',
                category=KPICategory.CUSTOMER,
                description='Customer Acquisition Cost',
                formula='marketing_spend / new_customers_acquired',
                unit='$',
                higher_is_better=False,  # Lower is better
                threshold_warning=100.0,
                threshold_critical=200.0
            ),
            'ltv': KPIDefinition(
                name='ltv',
                category=KPICategory.CUSTOMER,
                description='Customer Lifetime Value',
                formula='avg_order_value * purchase_frequency * customer_lifespan',
                unit='$',
                higher_is_better=True
            ),
            'ltv_cac_ratio': KPIDefinition(
                name='ltv_cac_ratio',
                category=KPICategory.CUSTOMER,
                description='LTV to CAC Ratio',
                formula='ltv / cac',
                unit='ratio',
                higher_is_better=True,
                threshold_warning=3.0,
                threshold_critical=1.0
            ),
            'churn_rate': KPIDefinition(
                name='churn_rate',
                category=KPICategory.CUSTOMER,
                description='Customer churn rate',
                formula='churned_customers / starting_customers * 100',
                unit='%',
                higher_is_better=False,
                threshold_warning=5.0,
                threshold_critical=10.0
            ),
            'retention_rate': KPIDefinition(
                name='retention_rate',
                category=KPICategory.CUSTOMER,
                description='Customer retention rate',
                formula='retained_customers / starting_customers * 100',
                unit='%',
                higher_is_better=True,
                threshold_warning=80.0,
                threshold_critical=70.0
            ),
            'repeat_purchase_rate': KPIDefinition(
                name='repeat_purchase_rate',
                category=KPICategory.CUSTOMER,
                description='Repeat purchase rate',
                formula='customers_with_multiple_orders / total_customers * 100',
                unit='%',
                higher_is_better=True
            ),
        }

    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate customer KPIs."""
        results = []
        df = df.copy()
        df = self._group_by_granularity(df, 'order_date', granularity)

        periods = sorted(df['period'].unique())

        for period in periods:
            period_df = df[df['period'] == period]

            unique_customers = period_df['customer_id'].nunique()
            transactions = period_df['transaction_number'].nunique()

            # Repeat Purchase Rate
            if unique_customers > 0:
                customers_with_multiple = period_df.groupby('customer_id')['transaction_number'].nunique()
                repeat_customers = (customers_with_multiple > 1).sum()
                repeat_rate = (repeat_customers / unique_customers) * 100
                results.append(KPIResult(
                    kpi_name='repeat_purchase_rate',
                    value=float(repeat_rate),
                    timestamp=period,
                    granularity=TimeGranularity.MONTHLY,
                    period_start=period,
                    period_end=period + timedelta(days=32),
                    dimensions=dimensions or {}
                ))

        return results


class InventoryKPICalculator(BaseKPICalculator):
    """Inventory KPI calculator."""

    def _register_kpis(self) -> None:
        self.kpi_definitions = {
            'inventory_turnover': KPIDefinition(
                name='inventory_turnover',
                category=KPICategory.INVENTORY,
                description='Inventory turnover ratio',
                formula='cogs / average_inventory',
                unit='times',
                higher_is_better=True,
                threshold_warning=4.0,
                threshold_critical=2.0
            ),
            'dsi': KPIDefinition(
                name='dsi',
                category=KPICategory.INVENTORY,
                description='Days Sales of Inventory',
                formula='average_inventory / (cogs / 365)',
                unit='days',
                higher_is_better=False,
                threshold_warning=90.0,
                threshold_critical=180.0
            ),
            'stockout_rate': KPIDefinition(
                name='stockout_rate',
                category=KPICategory.INVENTORY,
                description='Stockout rate',
                formula='stockout_events / total_sku_days * 100',
                unit='%',
                higher_is_better=False,
                threshold_warning=2.0,
                threshold_critical=5.0
            ),
            'fill_rate': KPIDefinition(
                name='fill_rate',
                category=KPICategory.INVENTORY,
                description='Order fill rate',
                formula='orders_filled_complete / total_orders * 100',
                unit='%',
                higher_is_better=True,
                threshold_warning=95.0,
                threshold_critical=90.0
            ),
        }

    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate inventory KPIs. Requires inventory snapshot data."""
        results = []
        # This would require inventory snapshot data
        # Placeholder for integration with inventory mart
        return results


class OperationalKPICalculator(BaseKPICalculator):
    """Operational KPI calculator."""

    def _register_kpis(self) -> None:
        self.kpi_definitions = {
            'fulfillment_time': KPIDefinition(
                name='fulfillment_time',
                category=KPICategory.OPERATIONAL,
                description='Average order fulfillment time',
                formula='avg(ship_date - order_date)',
                unit='days',
                higher_is_better=False,
                threshold_warning=3.0,
                threshold_critical=5.0
            ),
            'on_time_delivery_rate': KPIDefinition(
                name='on_time_delivery_rate',
                category=KPICategory.OPERATIONAL,
                description='On-time delivery rate',
                formula='on_time_deliveries / total_deliveries * 100',
                unit='%',
                higher_is_better=True,
                threshold_warning=95.0,
                threshold_critical=90.0
            ),
            'return_rate': KPIDefinition(
                name='return_rate',
                category=KPICategory.OPERATIONAL,
                description='Product return rate',
                formula='returned_items / sold_items * 100',
                unit='%',
                higher_is_better=False,
                threshold_warning=5.0,
                threshold_critical=10.0
            ),
        }

    def calculate(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                  dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate operational KPIs. Requires fulfillment/delivery data."""
        results = []
        # Placeholder for integration with operational data
        return results


class KPICalculatorEngine:
    """Main engine for calculating all KPIs."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.calculators: Dict[KPICategory, BaseKPICalculator] = {
            KPICategory.REVENUE: RevenueKPICalculator(),
            KPICategory.SALES: SalesKPICalculator(),
            KPICategory.PROFITABILITY: ProfitabilityKPICalculator(),
            KPICategory.CUSTOMER: CustomerKPICalculator(),
            KPICategory.INVENTORY: InventoryKPICalculator(),
            KPICategory.OPERATIONAL: OperationalKPICalculator(),
        }

    def calculate_all(self, df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                      categories: List[KPICategory] = None,
                      dimensions: Dict[str, Any] = None) -> List[KPIResult]:
        """Calculate all KPIs for specified categories."""
        all_results = []
        categories = categories or list(self.calculators.keys())

        for category in categories:
            calculator = self.calculators.get(category)
            if calculator:
                try:
                    results = calculator.calculate(df, granularity, dimensions)
                    all_results.extend(results)
                    logger.info(f"Calculated {len(results)} KPIs for {category.value}")
                except Exception as e:
                    logger.error(f"Error calculating {category.value} KPIs: {e}")

        return all_results

    def get_all_kpi_definitions(self) -> Dict[str, KPIDefinition]:
        """Get all registered KPI definitions."""
        all_defs = {}
        for calculator in self.calculators.values():
            all_defs.update(calculator.kpi_definitions)
        return all_defs


# Convenience functions
def calculate_kpis(df: pd.DataFrame, granularity: TimeGranularity = TimeGranularity.MONTHLY,
                   categories: List[KPICategory] = None) -> List[KPIResult]:
    """Convenience function to calculate KPIs."""
    engine = KPICalculatorEngine()
    return engine.calculate_all(df, granularity, categories)


def kpis_to_dataframe(results: List[KPIResult]) -> pd.DataFrame:
    """Convert KPI results to DataFrame."""
    data = []
    for r in results:
        row = {
            'kpi_name': r.kpi_name,
            'value': r.value,
            'timestamp': r.timestamp,
            'granularity': r.granularity.value,
            'period_start': r.period_start,
            'period_end': r.period_end,
        }
        row.update(r.dimensions)
        row.update(r.metadata)
        data.append(row)
    return pd.DataFrame(data)


if __name__ == '__main__':
    # Example usage
    import argparse

    parser = argparse.ArgumentParser(description='Calculate KPIs')
    parser.add_argument('--input', required=True, help='Input parquet/csv file')
    parser.add_argument('--output', required=True, help='Output parquet file')
    parser.add_argument('--granularity', default='monthly', choices=['daily', 'weekly', 'monthly', 'quarterly', 'yearly'])
    args = parser.parse_args()

    # Load data
    if args.input.endswith('.parquet'):
        df = pd.read_parquet(args.input)
    else:
        df = pd.read_csv(args.input)

    # Calculate KPIs
    results = calculate_kpis(df, TimeGranularity(args.granularity.upper()))

    # Save results
    df_results = kpis_to_dataframe(results)
    df_results.to_parquet(args.output, index=False)
    print(f"Calculated {len(results)} KPIs, saved to {args.output}")