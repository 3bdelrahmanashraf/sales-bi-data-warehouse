"""
Pytest configuration and shared fixtures
"""

import os
import sys
from pathlib import Path

import pytest

# Add src to path for all tests
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

# Set test environment variables
os.environ.setdefault('DB_HOST', 'localhost')
os.environ.setdefault('DB_PORT', '5432')
os.environ.setdefault('DB_NAME', 'warehouse_test')
os.environ.setdefault('DB_USER', 'test_user')
os.environ.setdefault('DB_PASSWORD', 'test_pass')

os.environ.setdefault('CRM_HOST', 'localhost')
os.environ.setdefault('CRM_PORT', '5432')
os.environ.setdefault('CRM_DATABASE', 'crm_test')
os.environ.setdefault('CRM_USER', 'crm_user')
os.environ.setdefault('CRM_PASSWORD', 'crm_pass')

os.environ.setdefault('ERP_HOST', 'localhost')
os.environ.setdefault('ERP_PORT', '5432')
os.environ.setdefault('ERP_DATABASE', 'erp_test')
os.environ.setdefault('ERP_USER', 'erp_user')
os.environ.setdefault('ERP_PASSWORD', 'erp_pass')

os.environ.setdefault('FLAT_FILE_BASE_PATH', './data/raw')


@pytest.fixture(scope="session")
def sample_data():
    """Generate sample test data."""
    import pandas as pd
    import numpy as np
    from datetime import datetime, date, timedelta

    np.random.seed(42)

    # Customers
    n_customers = 100
    customers = pd.DataFrame({
        'customer_id': [f'CUST-{i:06d}' for i in range(1, n_customers + 1)],
        'first_name': np.random.choice(['John', 'Jane', 'Bob', 'Alice', 'Charlie', 'Diana'], n_customers),
        'last_name': np.random.choice(['Smith', 'Johnson', 'Williams', 'Brown', 'Jones'], n_customers),
        'email': [f'user{i}@example.com' for i in range(1, n_customers + 1)],
        'phone': [f'+1-555-{np.random.randint(100,999)}-{np.random.randint(1000,9999):04d}' for _ in range(n_customers)],
        'city': np.random.choice(['New York', 'Los Angeles', 'Chicago', 'Houston', 'Phoenix'], n_customers),
        'state': np.random.choice(['NY', 'CA', 'IL', 'TX', 'AZ'], n_customers),
        'country': np.random.choice(['US', 'CA', 'GB'], n_customers),
        'segment': np.random.choice(['Premium', 'Standard', 'Basic'], n_customers, p=[0.2, 0.5, 0.3]),
        'tier': np.random.choice(['Gold', 'Silver', 'Bronze'], n_customers, p=[0.1, 0.3, 0.6]),
        'acquisition_channel': np.random.choice(['Website', 'Referral', 'Social', 'Email'], n_customers),
        'acquisition_date': pd.date_range('2020-01-01', '2024-01-01', periods=n_customers),
        'created_at': pd.date_range('2020-01-01', '2024-01-01', periods=n_customers),
        'updated_at': pd.date_range('2020-01-01', '2024-01-01', periods=n_customers)
    })

    # Products
    n_products = 50
    categories = ['Electronics', 'Clothing', 'Home & Garden', 'Sports', 'Books']
    subcategories = {
        'Electronics': ['Phones', 'Laptops', 'Accessories'],
        'Clothing': ['Men', 'Women', 'Kids', 'Shoes'],
        'Home & Garden': ['Furniture', 'Decor', 'Kitchen'],
        'Sports': ['Fitness', 'Outdoor', 'Team Sports'],
        'Books': ['Fiction', 'Non-Fiction', 'Children']
    }
    brands = ['BrandA', 'BrandB', 'BrandC', 'BrandD', 'BrandE']

    products = pd.DataFrame({
        'product_id': [f'PROD-{i:06d}' for i in range(1, n_products + 1)],
        'product_name': [f'Product {i}' for i in range(1, n_products + 1)],
        'category': np.random.choice(categories, n_products),
        'subcategory': [np.random.choice(subcategories[c]) for c in np.random.choice(categories, n_products)],
        'brand': np.random.choice(brands, n_products),
        'sku': [f'SKU-{i:06d}' for i in range(1, n_products + 1)],
        'unit_cost': np.round(np.random.uniform(5, 500), 2).tolist(),
        'unit_price': np.round(np.random.uniform(10, 1000), 2).tolist(),
        'is_active': [True] * n_products,
        'created_at': pd.date_range('2020-01-01', periods=n_products, freq='D'),
        'updated_at': pd.date_range('2020-01-01', periods=n_products, freq='D')
    })

    # Stores
    n_stores = 20
    stores = pd.DataFrame({
        'store_id': [f'STORE-{i:04d}' for i in range(1, n_stores + 1)],
        'store_name': [f'Store {i}' for i in range(1, n_stores + 1)],
        'region': np.random.choice(['North', 'South', 'East', 'West'], n_stores),
        'country': np.random.choice(['US', 'CA'], n_stores),
        'city': np.random.choice(['NYC', 'LA', 'Chicago', 'Houston', 'Toronto'], n_stores),
        'manager': [f'Manager {i}' for i in range(1, n_stores + 1)],
        'address': [f'{i} Main St' for i in range(1, n_stores + 1)],
        'open_date': pd.date_range('2015-01-01', '2023-01-01', periods=n_stores),
        'size_sqft': np.random.randint(1000, 50000, n_stores),
        'store_type': np.random.choice(['Flagship', 'Standard', 'Outlet'], n_stores),
        'created_at': pd.date_range('2020-01-01', periods=n_stores, freq='D'),
        'updated_at': pd.date_range('2020-01-01', periods=n_stores, freq='D')
    })

    # Promotions
    n_promos = 15
    promos = pd.DataFrame({
        'promotion_id': [f'PROMO-{i:04d}' for i in range(1, n_promos + 1)],
        'promotion_name': [f'Promo {i}' for i in range(1, n_promos + 1)],
        'promotion_type': np.random.choice(['Percentage', 'Fixed', 'BOGO'], n_promos),
        'discount_percent': np.round(np.random.uniform(5, 50), 2).tolist(),
        'discount_amount': np.round(np.random.uniform(5, 100), 2).tolist(),
        'start_date': pd.date_range('2023-01-01', periods=n_promos, freq='W'),
        'end_date': pd.date_range('2023-01-15', periods=n_promos, freq='W'),
        'is_active': [True] * n_promos,
        'created_at': pd.date_range('2023-01-01', periods=n_promos, freq='D'),
        'updated_at': pd.date_range('2023-01-01', periods=n_promos, freq='D')
    })

    return {
        'customers': customers,
        'products': products,
        'stores': stores,
        'promotions': promos
    }


@pytest.fixture
def sample_sales_data(sample_data):
    """Generate sample sales fact data."""
    n_rows = 1000
    customers = sample_data['customers']
    products = sample_data['products']
    stores = sample_data['stores']
    promos = sample_data['promotions']

    np.random.seed(42)

    sales = pd.DataFrame({
        'transaction_number': [f'TXN-{i:08d}' for i in range(1, n_rows + 1)],
        'line_number': np.random.randint(1, 5, n_rows),
        'order_date': pd.date_range('2023-01-01', '2023-12-31', periods=n_rows),
        'customer_id': np.random.choice(sample_data['customers']['customer_id'].values, n_rows),
        'product_id': np.random.choice(sample_data['products']['product_id'].values, n_rows),
        'store_id': np.random.choice(sample_data['stores']['store_id'].values, n_rows),
        'promotion_id': np.random.choice([''] + promos['promotion_id'].tolist(), n_rows, p=[0.7] + [0.3/(len(promos))]*len(promos)),
        'quantity': np.random.randint(1, 10, n_rows),
        'unit_price': np.round(np.random.uniform(10, 500), 2).tolist(),
        'discount_amount': np.round(np.random.uniform(0, 50), 2).tolist(),
        'sales_amount': np.round(np.random.uniform(10, 1000), 2).tolist(),
        'cost_amount': np.round(np.random.uniform(5, 500), 2).tolist()
    })

    # Calculate derived
    sales['profit_amount'] = sales['sales_amount'] - sales['cost_amount']
    sales['profit_margin_pct'] = np.where(
        sales['sales_amount'] != 0,
        (sales['profit_amount'] / sales['sales_amount']) * 100,
        0
    )

    return sales


@pytest.fixture
def mock_db_connection():
    """Mock database connection for testing."""
    from unittest.mock import Mock, MagicMock
    conn = Mock()
    conn.cursor.return_value.__enter__ = Mock(return_value=Mock())
    conn.cursor.return_value.__exit__ = Mock(return_value=None)
    return conn


@pytest.fixture
def mock_engine():
    """Mock SQLAlchemy engine."""
    from unittest.mock import Mock
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=Mock())
    engine.connect.return_value.__exit__ = Mock(return_value=None)
    return engine