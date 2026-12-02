#!/usr/bin/env python
"""
End-to-End Testing Script
Validates the complete data pipeline from source to marts.
"""

import os
import sys
import logging
import time
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Dict, List, Any, Tuple

sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import psycopg2
import psycopg2.extras
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class E2ETester:
    """End-to-end testing for the data warehouse pipeline."""

    def __init__(self, conn):
        self.conn = conn
        self.results = []

    def run_query(self, query: str, params: tuple = None) -> pd.DataFrame:
        """Execute query and return DataFrame."""
        return pd.read_sql(query, self.conn, params=params)

    def run_scalar(self, query: str, params: tuple = None) -> Any:
        """Execute query and return single value."""
        with self.conn.cursor() as cur:
            cur.execute(query, params)
            result = cur.fetchone()
            return result[0] if result else None

    def test_row_counts(self) -> Dict[str, bool]:
        """Test that all tables have expected row counts."""
        logger.info("Testing row counts...")

        tables = {
            'warehouse.dim_date': 5000,      # ~15 years
            'warehouse.dim_customer': 1000,  # Sample data
            'warehouse.dim_product': 500,
            'warehouse.dim_store': 50,
            'warehouse.dim_promotion': 30,
            'warehouse.fact_sales': 10000,   # Sample data
            'marts.mart_sales_daily': 5000,
            'marts.mart_customer_analytics': 1000,
            'marts.mart_inventory_daily': 5000,
        }

        results = {}
        for table, min_rows in tables.items():
            count = self.run_scalar(f"SELECT COUNT(*) FROM {table}")
            passed = count >= min_rows
            results[table] = {'count': count, 'min_expected': min_rows, 'passed': passed}
            status = "PASS" if passed else "FAIL"
            logger.info(f"  [{status}] {table}: {count:,} rows (min: {min_rows:,})")

        return results

    def test_data_integrity(self) -> Dict[str, bool]:
        """Test referential integrity and data quality."""
        logger.info("Testing data integrity...")

        tests = {
            'fact_sales_date_fk': (
                "SELECT COUNT(*) FROM warehouse.fact_sales fs "
                "LEFT JOIN warehouse.dim_date dd ON fs.date_key = dd.date_key "
                "WHERE dd.date_key IS NULL"
            ),
            'fact_sales_customer_fk': (
                "SELECT COUNT(*) FROM warehouse.fact_sales fs "
                "LEFT JOIN warehouse.dim_customer dc ON fs.customer_key = dc.customer_key "
                "WHERE dc.customer_key IS NULL"
            ),
            'fact_sales_product_fk': (
                "SELECT COUNT(*) FROM warehouse.fact_sales fs "
                "LEFT JOIN warehouse.dim_product dp ON fs.product_key = dp.product_key "
                "WHERE dp.product_key IS NULL"
            ),
            'fact_sales_store_fk': (
                "SELECT COUNT(*) FROM warehouse.fact_sales fs "
                "LEFT JOIN warehouse.dim_store ds ON fs.store_key = ds.store_key "
                "WHERE ds.store_key IS NULL"
            ),
            'fact_sales_promo_fk': (
                "SELECT COUNT(*) FROM warehouse.fact_sales fs "
                "LEFT JOIN warehouse.dim_promotion dpr ON fs.promotion_key = dpr.promotion_key "
                "WHERE dpr.promotion_key IS NULL AND fs.promotion_key != -1"
            ),
            'dim_customer_unique_key': (
                "SELECT COUNT(*) - COUNT(DISTINCT customer_key) FROM warehouse.dim_customer"
            ),
            'dim_customer_unique_nk': (
                "SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM warehouse.dim_customer WHERE is_current = true"
            ),
            'dim_product_unique_key': (
                "SELECT COUNT(*) - COUNT(DISTINCT product_key) FROM warehouse.dim_product"
            ),
            'dim_store_unique_key': (
                "SELECT COUNT(*) - COUNT(DISTINCT store_key) FROM warehouse.dim_store"
            ),
            'fact_sales_unique': (
                "SELECT COUNT(*) - COUNT(DISTINCT (transaction_number, line_number)) FROM warehouse.fact_sales"
            ),
        }

        results = {}
        for test_name, query in tests.items():
            count = self.run_scalar(query)
            passed = count == 0
            results[test_name] = {'violations': count, 'passed': passed}
            status = "PASS" if passed else "FAIL"
            logger.info(f"  [{status}] {test_name}: {count} violations")

        return results

    def test_data_quality(self) -> Dict[str, bool]:
        """Test data quality rules."""
        logger.info("Testing data quality...")

        tests = {
            'fact_sales_quantity_positive': (
                "SELECT COUNT(*) FROM warehouse.fact_sales WHERE quantity <= 0"
            ),
            'fact_sales_unit_price_positive': (
                "SELECT COUNT(*) FROM warehouse.fact_sales WHERE unit_price < 0"
            ),
            'fact_sales_sales_amount_positive': (
                "SELECT COUNT(*) FROM warehouse.fact_sales WHERE sales_amount < 0"
            ),
            'fact_sales_cost_positive': (
                "SELECT COUNT(*) FROM warehouse.fact_sales WHERE cost_amount < 0"
            ),
            'fact_sales_profit_margin_range': (
                "SELECT COUNT(*) FROM warehouse.fact_sales "
                "WHERE profit_margin_pct < -100 OR profit_margin_pct > 100"
            ),
            'dim_customer_email_format': (
                "SELECT COUNT(*) FROM warehouse.dim_customer "
                "WHERE email NOT LIKE '%@%.%' AND email != 'unknown@unknown.com'"
            ),
            'dim_customer_segment_valid': (
                "SELECT COUNT(*) FROM warehouse.dim_customer "
                "WHERE segment NOT IN ('Premium', 'Standard', 'Basic', 'Enterprise', 'Unknown')"
            ),
            'dim_product_category_valid': (
                "SELECT COUNT(*) FROM warehouse.dim_product "
                "WHERE category NOT IN ('Electronics', 'Clothing', 'Home & Garden', 'Sports', 'Books', 'Toys', 'Beauty', 'Automotive', 'Unknown')"
            ),
            'mart_sales_profit_margin_range': (
                "SELECT COUNT(*) FROM marts.mart_sales_daily "
                "WHERE profit_margin_pct < -100 OR profit_margin_pct > 100"
            ),
            'mart_customer_rfm_score_format': (
                "SELECT COUNT(*) FROM marts.mart_customer_analytics "
                "WHERE rfm_score !~ '^[1-5]{3}$'"
            ),
        }

        results = {}
        for test_name, query in tests.items():
            count = self.run_scalar(query)
            passed = count == 0
            results[test_name] = {'violations': count, 'passed': passed}
            status = "PASS" if passed else "FAIL"
            logger.info(f"  [{status}] {test_name}: {count} violations")

        return results

    def test_performance(self) -> Dict[str, bool]:
        """Test query performance benchmarks."""
        logger.info("Testing query performance...")

        queries = {
            'mart_sales_daily_filter_date': (
                "SELECT * FROM marts.mart_sales_daily "
                "WHERE date_key >= 20240101 AND date_key <= 20240131"
            ),
            'mart_sales_daily_filter_store': (
                "SELECT * FROM marts.mart_sales_daily "
                "WHERE store_key = 1"
            ),
            'mart_customer_analytics_filter_segment': (
                "SELECT * FROM marts.mart_customer_analytics "
                "WHERE segment = 'Premium'"
            ),
            'mart_inventory_filter_stockout': (
                "SELECT * FROM marts.mart_inventory_daily "
                "WHERE stockout_flag = true"
            ),
            'fact_sales_join_dims': (
                "SELECT fs.*, dd.year, dc.segment, dp.category "
                "FROM warehouse.fact_sales fs "
                "JOIN warehouse.dim_date dd ON fs.date_key = dd.date_key "
                "JOIN warehouse.dim_customer dc ON fs.customer_key = dc.customer_key "
                "JOIN warehouse.dim_product dp ON fs.product_key = dp.product_key "
                "WHERE fs.date_key >= 20240101 AND fs.date_key <= 20241231 "
                "LIMIT 1000"
            ),
        }

        results = {}
        for test_name, query in queries.items():
            start = time.time()
            try:
                df = pd.read_sql(query, self.conn)
                elapsed = (time.time() - start) * 1000
                passed = elapsed < 5000  # 5 second threshold
                results[test_name] = {'elapsed_ms': round(elapsed, 2), 'rows': len(df), 'passed': passed}
                status = "PASS" if passed else "FAIL"
                logger.info(f"  [{status}] {test_name}: {elapsed:.2f}ms, {len(df)} rows")
            except Exception as e:
                logger.error(f"  [ERROR] {test_name}: {e}")
                results[test_name] = {'error': str(e), 'passed': False}

        return results

    def test_data_reconciliation(self) -> Dict[str, bool]:
        """Reconcile source -> staging -> warehouse counts."""
        logger.info("Testing data reconciliation...")

        # This would compare counts across layers
        # For now, basic checks
        tests = {
            'stg_to_dim_customer': (
                "SELECT "
                "  (SELECT COUNT(*) FROM staging.stg_crm_customers) as stg_count, "
                "  (SELECT COUNT(*) FROM warehouse.dim_customer WHERE is_current = true) as dim_count"
            ),
            'stg_to_dim_product': (
                "SELECT "
                "  (SELECT COUNT(*) FROM staging.stg_erp_products) as stg_count, "
                "  (SELECT COUNT(*) FROM warehouse.dim_product) as dim_count"
            ),
        }

        results = {}
        for test_name, query in tests.items():
            df = pd.read_sql(query, self.conn)
            stg_count = df['stg_count'].iloc[0]
            dim_count = df['dim_count'].iloc[0]
            # Allow small variance for SCD2
            variance = abs(stg_count - dim_count) / max(stg_count, 1)
            passed = variance < 0.05  # 5% variance allowed
            results[test_name] = {
                'stg_count': int(stg_count),
                'dim_count': int(dim_count),
                'variance_pct': round(variance * 100, 2),
                'passed': passed
            }
            status = "PASS" if passed else "FAIL"
            logger.info(f"  [{status}] {test_name}: staging={stg_count}, warehouse={dim_count}, variance={variance*100:.1f}%")

        return results

    def run_all_tests(self) -> Dict[str, Any]:
        """Run all test suites."""
        logger.info("Starting E2E test suite...")
        start_time = time.time()

        all_results = {
            'row_counts': self.test_row_counts(),
            'data_integrity': self.test_data_integrity(),
            'data_quality': self.test_data_quality(),
            'performance': self.test_performance(),
            'reconciliation': self.test_data_reconciliation(),
        }

        # Calculate overall status
        all_passed = all(
            all(t['passed'] for t in suite.values())
            for suite in all_results.values()
        )

        elapsed = time.time() - start_time

        summary = {
            'timestamp': datetime.now().isoformat(),
            'duration_seconds': round(elapsed, 2),
            'overall_passed': all_passed,
            'results': all_results,
            'summary': self._generate_summary(all_results)
        }

        return summary

    def _generate_summary(self, results: Dict) -> Dict:
        """Generate summary statistics."""
        total_tests = 0
        passed_tests = 0

        for suite_name, suite_results in results.items():
            for test_name, result in suite_results.items():
                total_tests += 1
                if result.get('passed', False):
                    passed_tests += 1

        return {
            'total_tests': total_tests,
            'passed': passed_tests,
            'failed': total_tests - passed_tests,
            'pass_rate_pct': round(passed_tests / total_tests * 100, 1) if total_tests > 0 else 0
        }


def run_security_review(conn) -> Dict[str, Any]:
    """Run security review checks."""
    logger.info("Running security review...")

    checks = {
        'no_superuser_in_etl': (
            "SELECT rolname FROM pg_roles WHERE rolsuper = true AND rolname NOT IN ('postgres', 'rdsadmin')"
        ),
        'no_default_passwords': (
            "SELECT rolname FROM pg_roles WHERE rolpassword = 'md5' || md5(rolname || rolname) "
            "AND rolname NOT IN ('postgres')"
        ),
        'ssl_enforced': (
            "SELECT name, setting FROM pg_settings WHERE name = 'ssl'"
        ),
        'row_level_security_enabled': (
            "SELECT schemaname, tablename, rowsecurity FROM pg_tables "
            "WHERE schemaname IN ('warehouse', 'marts', 'analytics') AND rowsecurity = false"
        ),
        'public_schema_access': (
            "SELECT nspname FROM pg_namespace WHERE nspname = 'public' "
            "AND has_schema_privilege('PUBLIC', nspname, 'CREATE')"
        ),
    }

    results = {}
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        for check_name, query in checks.items():
            try:
                cur.execute(query)
                rows = cur.fetchall()
                issue_count = len(rows)
                passed = issue_count == 0
                results[check_name] = {
                    'issues_found': issue_count,
                    'details': rows,
                    'passed': passed
                }
                status = "PASS" if passed else "FAIL"
                logger.info(f"  [{status}] {check_name}: {issue_count} issues")
            except Exception as e:
                logger.error(f"  [ERROR] {check_name}: {e}")
                results[check_name] = {'error': str(e), 'passed': False}

    return results


def run_performance_benchmark(conn) -> Dict[str, Any]:
    """Run performance benchmarks on key queries."""
    logger.info("Running performance benchmarks...")

    benchmarks = {
        'daily_sales_by_store': (
            "SELECT ds.store_key, dd.year, dd.month, sum(ds.total_sales) "
            "FROM marts.mart_sales_daily ds "
            "JOIN warehouse.dim_date dd ON ds.date_key = dd.date_key "
            "WHERE ds.date_key >= 20240101 "
            "GROUP BY ds.store_key, dd.year, dd.month "
            "ORDER BY ds.store_key, dd.year, dd.month"
        ),
        'customer_rfm_lookup': (
            "SELECT * FROM marts.mart_customer_analytics "
            "WHERE customer_key IN (SELECT customer_key FROM marts.mart_customer_analytics "
            "WHERE rfm_segment = 'Champions' LIMIT 100)"
        ),
        'inventory_stockout_alert': (
            "SELECT im.*, ds.store_name, dp.product_name "
            "FROM marts.mart_inventory_daily im "
            "JOIN warehouse.dim_store ds ON im.store_key = ds.store_key "
            "JOIN warehouse.dim_product dp ON im.product_key = dp.product_key "
            "WHERE im.stockout_flag = true "
            "ORDER BY im.days_of_supply ASC "
            "LIMIT 50"
        ),
        'sales_yoy_growth': (
            "SELECT * FROM marts.mart_sales_monthly "
            "WHERE year = 2024 AND yoy_growth_pct IS NOT NULL "
            "ORDER BY yoy_growth_pct DESC "
            "LIMIT 20"
        ),
    }

    results = {}
    for name, query in benchmarks.items():
        times = []
        for i in range(3):  # Run 3 times
            start = time.time()
            try:
                df = pd.read_sql(query, conn)
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)
            except Exception as e:
                logger.error(f"Benchmark {name} failed: {e}")
                times.append(None)

        valid_times = [t for t in times if t is not None]
        if valid_times:
            results[name] = {
                'avg_ms': round(sum(valid_times) / len(valid_times), 2),
                'min_ms': round(min(valid_times), 2),
                'max_ms': round(max(valid_times), 2),
                'runs': len(valid_times),
                'passed': sum(valid_times) / len(valid_times) < 5000
            }
        else:
            results[name] = {'error': 'All runs failed', 'passed': False}

        status = "PASS" if results[name].get('passed', False) else "FAIL"
        avg = results[name].get('avg_ms', 'N/A')
        logger.info(f"  [{status}] {name}: avg {avg}ms")

    return results


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    global logger
    logger = logging.getLogger(__name__)

    logger.info("=" * 60)
    logger.info("STARTING E2E TESTING & VALIDATION")
    logger.info("=" * 60)

    conn = psycopg2.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=os.getenv('DB_PORT', '5432'),
        database=os.getenv('DB_NAME', 'warehouse'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'postgres')
    )
    conn.autocommit = True

    try:
        # Run all test suites
        tester = E2ETester(conn)
        e2e_results = tester.run_all_tests()

        # Security review
        security_results = run_security_review(conn)

        # Performance benchmarks
        benchmark_results = run_performance_benchmark(conn)

        # Combine all results
        final_results = {
            'timestamp': datetime.now().isoformat(),
            'e2e_tests': e2e_results,
            'security_review': security_results,
            'performance_benchmarks': benchmark_results,
            'overall_passed': (
                e2e_results['overall_passed'] and
                all(r.get('passed', False) for r in security_results.values()) and
                all(r.get('passed', False) for r in benchmark_results.values())
            )
        }

        # Print summary
        print("\n" + "=" * 60)
        print("FINAL VALIDATION SUMMARY")
        print("=" * 60)
        print(f"E2E Tests:     {'PASS' if e2e_results['overall_passed'] else 'FAIL'} ({e2e_results['summary']['passed']}/{e2e_results['summary']['total_tests']} passed)")

        sec_passed = sum(1 for r in security_results.values() if r.get('passed', False))
        sec_total = len(security_results)
        print(f"Security:      {'PASS' if sec_passed == sec_total else 'FAIL'} ({sec_passed}/{sec_total} passed)")

        bench_passed = sum(1 for r in benchmark_results.values() if r.get('passed', False))
        bench_total = len(benchmark_results)
        print(f"Performance:   {'PASS' if bench_passed == bench_total else 'FAIL'} ({bench_passed}/{bench_total} passed)")

        overall = final_results['overall_passed']
        print(f"\nOVERALL:       {'PASS' if overall else 'FAIL'}")
        print("=" * 60)

        # Save detailed results
        import json
        with open('validation_report.json', 'w') as f:
            json.dump(final_results, f, indent=2, default=str)

        logger.info("Detailed report saved to validation_report.json")

        if not overall:
            sys.exit(1)

    except Exception as e:
        logger.error(f"Validation failed: {e}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == '__main__':
    main()