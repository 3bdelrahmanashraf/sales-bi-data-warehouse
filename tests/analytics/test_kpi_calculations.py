"""
Unit tests for KPI Calculations
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from analytics.kpi_calculations import (
    TimeGranularity,
    KPICategory,
    RevenueKPICalculator,
    SalesKPICalculator,
    ProfitabilityKPICalculator,
    CustomerKPICalculator,
    KPICalculatorEngine,
    calculate_kpis,
    kpis_to_dataframe
)


@pytest.fixture
def sample_sales_data():
    """Generate sample sales data for testing."""
    np.random.seed(42)
    n = 2000

    # Generate 2 years of data to support YoY comparisons
    dates = pd.date_range('2022-01-01', periods=730, freq='D')
    data = {
        'order_date': np.random.choice(dates, n),
        'transaction_number': [f'TXN-{i:08d}' for i in range(n)],
        'line_number': np.random.randint(1, 5, n),
        'customer_id': np.random.choice([f'CUST-{i:06d}' for i in range(1, 101)], n),
        'product_id': np.random.choice([f'PROD-{i:06d}' for i in range(1, 51)], n),
        'store_id': np.random.choice([f'STORE-{i:04d}' for i in range(1, 21)], n),
        'promotion_id': np.random.choice(['', 'PROMO-0001', 'PROMO-0002'], n, p=[0.7, 0.2, 0.1]),
        'quantity': np.random.randint(1, 10, n),
        'unit_price': np.round(np.random.uniform(10, 500), 2),
        'discount_amount': np.round(np.random.uniform(0, 50), 2),
        'sales_amount': np.round(np.random.uniform(10, 1000), 2),
        'cost_amount': np.round(np.random.uniform(5, 500), 2),
    }
    df = pd.DataFrame(data)
    df['sales_amount'] = df['quantity'] * df['unit_price'] - df['discount_amount']
    df['cost_amount'] = df['quantity'] * df['unit_price'] * 0.6  # 40% margin
    df['profit_amount'] = df['sales_amount'] - df['cost_amount']
    df['profit_margin_pct'] = np.where(
        df['sales_amount'] != 0,
        (df['profit_amount'] / df['sales_amount']) * 100,
        0
    )
    return df


class TestRevenueKPICalculator:
    """Tests for RevenueKPICalculator."""

    @pytest.fixture
    def calculator(self):
        return RevenueKPICalculator()

    @pytest.fixture
    def sample_data(self, sample_sales_data):
        return sample_sales_data

    def test_calculate_monthly(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        assert len(results) > 0

        # Check for expected KPIs
        kpi_names = {r.kpi_name for r in results}
        assert 'total_revenue' in kpi_names
        assert 'avg_order_value' in kpi_names
        assert 'revenue_per_customer' in kpi_names
        assert 'revenue_per_product' in kpi_names

    def test_revenue_values_positive(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        for r in results:
            if r.kpi_name == 'total_revenue':
                assert r.value >= 0
            if r.kpi_name == 'avg_order_value':
                assert r.value >= 0

    def test_growth_calculations(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        kpi_names = {r.kpi_name for r in results}
        assert 'revenue_growth_mom' in kpi_names
        assert 'revenue_growth_yoy' in kpi_names


class TestSalesKPICalculator:
    """Tests for SalesKPICalculator."""

    @pytest.fixture
    def calculator(self):
        return SalesKPICalculator()

    @pytest.fixture
    def sample_data(self, sample_sales_data):
        return sample_sales_data

    def test_calculate_monthly(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        assert len(results) > 0

        kpi_names = {r.kpi_name for r in results}
        assert 'units_sold' in kpi_names
        assert 'transactions_count' in kpi_names
        assert 'avg_items_per_transaction' in kpi_names
        assert 'sales_per_store' in kpi_names

    def test_values_positive(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        for r in results:
            assert r.value >= 0


class TestProfitabilityKPICalculator:
    """Tests for ProfitabilityKPICalculator."""

    @pytest.fixture
    def calculator(self):
        return ProfitabilityKPICalculator()

    @pytest.fixture
    def sample_data(self, sample_sales_data):
        return sample_sales_data

    def test_calculate_monthly(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        assert len(results) > 0

        kpi_names = {r.kpi_name for r in results}
        assert 'gross_margin' in kpi_names
        assert 'profit_per_transaction' in kpi_names
        assert 'profit_per_customer' in kpi_names

    def test_margin_range(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        for r in results:
            if r.kpi_name == 'gross_margin':
                assert -100 <= r.value <= 100


class TestCustomerKPICalculator:
    """Tests for CustomerKPICalculator."""

    @pytest.fixture
    def calculator(self):
        return CustomerKPICalculator()

    @pytest.fixture
    def sample_data(self, sample_sales_data):
        return sample_sales_data

    def test_calculate_monthly(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        assert len(results) > 0

        kpi_names = {r.kpi_name for r in results}
        assert 'repeat_purchase_rate' in kpi_names

    def test_repeat_rate_range(self, calculator, sample_data):
        results = calculator.calculate(sample_data, granularity=TimeGranularity.MONTHLY)
        for r in results:
            if r.kpi_name == 'repeat_purchase_rate':
                assert 0 <= r.value <= 100


class TestKPICalculatorEngine:
    """Tests for KPICalculatorEngine."""

    @pytest.fixture
    def engine(self):
        return KPICalculatorEngine()

    @pytest.fixture
    def sample_data(self, sample_sales_data):
        return sample_sales_data

    def test_calculate_all(self, engine, sample_data):
        results = engine.calculate_all(sample_data)
        assert len(results) > 0

        # Should have KPIs from all categories
        kpi_names = {r.kpi_name for r in results}
        expected_kpis = {
            'total_revenue', 'avg_order_value', 'revenue_per_customer',
            'units_sold', 'transactions_count',
            'gross_margin', 'profit_per_transaction',
            'repeat_purchase_rate'
        }
        for kpi in expected_kpis:
            assert kpi in kpi_names

    def test_calculate_specific_categories(self, engine, sample_data):
        results = engine.calculate_all(
            sample_data,
            categories=[KPICategory.REVENUE, KPICategory.SALES]
        )
        kpi_names = {r.kpi_name for r in results}
        # Should only have revenue and sales KPIs
        assert 'total_revenue' in kpi_names
        assert 'units_sold' in kpi_names
        assert 'gross_margin' not in kpi_names

    def test_get_all_kpi_definitions(self, engine):
        definitions = engine.get_all_kpi_definitions()
        assert len(definitions) > 0
        for name, defn in definitions.items():
            assert defn.name == name
            assert defn.category in KPICategory


class TestKPIConversion:
    """Tests for KPI result conversion utilities."""

    @pytest.fixture
    def sample_results(self):
        return [
            pytest.importorskip('analytics.kpi_calculations').KPIResult(
                kpi_name='total_revenue',
                value=10000.0,
                timestamp=datetime(2024, 1, 15),
                granularity=TimeGranularity.MONTHLY,
                period_start=datetime(2024, 1, 1),
                period_end=datetime(2024, 1, 31),
                dimensions={'store': 'STORE-001'},
                metadata={'sample_size': 100}
            ),
            pytest.importorskip('analytics.kpi_calculations').KPIResult(
                kpi_name='avg_order_value',
                value=150.5,
                timestamp=datetime(2024, 1, 15),
                granularity=TimeGranularity.MONTHLY,
                period_start=datetime(2024, 1, 1),
                period_end=datetime(2024, 1, 31),
                dimensions={'store': 'STORE-001'},
                metadata={}
            )
        ]

    def test_kpis_to_dataframe(self, sample_results):
        df = kpis_to_dataframe(sample_results)
        assert len(df) == 2
        assert 'kpi_name' in df.columns
        assert 'value' in df.columns
        assert 'timestamp' in df.columns
        assert 'granularity' in df.columns
        assert 'period_start' in df.columns
        assert 'period_end' in df.columns
        assert 'store' in df.columns


if __name__ == '__main__':
    pytest.main([__file__, '-v'])