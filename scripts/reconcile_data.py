#!/usr/bin/env python
"""
Data Reconciliation Script
Reconciles data across all layers: Source -> Staging -> Warehouse -> Marts
"""

import os
import sys
import logging
from pathlib import Path
from datetime import datetime, date
from typing import Dict, List, Any

sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import psycopg2
import psycopg2.extras
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DataReconciler:
    """Reconciles data across all warehouse layers."""

    def __init__(self, conn):
        self.conn = conn

    def run_query(self, query: str, params: tuple = None) -> pd.DataFrame:
        return pd.read_sql(query, self.conn, params=params)

    def run_scalar(self, query: str, params: tuple = None) -> Any:
        with self.conn.cursor() as cur:
            cur.execute(query, params)
            result = cur.fetchone()
            return result[0] if result else None

    def reconcile_staging_to_warehouse(self) -> Dict[str, Any]:
        """Reconcile staging tables to warehouse dimensions/facts."""
        logger.info("=== Staging -> Warehouse Reconciliation ===")

        checks = {
            'customer_count': {
                'staging': "SELECT COUNT(DISTINCT customer_id) FROM staging.stg_crm_customers",
                'warehouse': "SELECT COUNT(DISTINCT customer_id) FROM warehouse.dim_customer WHERE is_current = true",
                'tolerance_pct': 5.0
            },
            'product_count': {
                'staging': "SELECT COUNT(DISTINCT product_id) FROM staging.stg_erp_products",
                'warehouse': "SELECT COUNT(DISTINCT product_id) FROM warehouse.dim_product",
                'tolerance_pct': 2.0
            },
            'store_count': {
                'staging': "SELECT COUNT(DISTINCT store_id) FROM staging.stg_erp_stores",
                'warehouse': "SELECT COUNT(DISTINCT store_id) FROM warehouse.dim_store",
                'tolerance_pct': 2.0
            },
            'promotion_count': {
                'staging': "SELECT COUNT(DISTINCT promotion_id) FROM (SELECT promotion_id FROM staging.stg_erp_promotions UNION SELECT promotion_id FROM staging.stg_promotion_calendars) p",
                'warehouse': "SELECT COUNT(DISTINCT promotion_id) FROM warehouse.dim_promotion",
                'tolerance_pct': 5.0
            },
            'sales_fact_count': {
                'staging': "SELECT COUNT(*) FROM staging.stg_sales_exports",
                'warehouse': "SELECT COUNT(*) FROM warehouse.fact_sales",
                'tolerance_pct': 3.0
            },
            'sales_amount_sum': {
                'staging': "SELECT SUM(sales_amount) FROM staging.stg_sales_exports",
                'warehouse': "SELECT SUM(sales_amount) FROM warehouse.fact_sales",
                'tolerance_pct': 1.0
            },
            'sales_quantity_sum': {
                'staging': "SELECT SUM(quantity) FROM staging.stg_sales_exports",
                'warehouse': "SELECT SUM(quantity) FROM warehouse.fact_sales",
                'tolerance_pct': 1.0
            },
        }

        results = {}
        for check_name, config in checks.items():
            stg_val = self.run_scalar(config['staging'])
            wh_val = self.run_scalar(config['warehouse'])

            if stg_val is None or wh_val is None:
                variance_pct = 100.0
            elif stg_val == 0:
                variance_pct = 100.0 if wh_val != 0 else 0.0
            else:
                variance_pct = abs(stg_val - wh_val) / abs(stg_val) * 100

            tolerance = config['tolerance_pct']
            passed = variance_pct <= tolerance

            results[check_name] = {
                'staging_value': stg_val,
                'warehouse_value': wh_val,
                'variance_pct': round(variance_pct, 2),
                'tolerance_pct': tolerance,
                'passed': passed
            }

            status = "PASS" if passed else "FAIL"
            logger.info(f"  [{status}] {check_name}: staging={stg_val:,}, warehouse={wh_val:,}, variance={variance_pct:.2f}% (tolerance: {tolerance}%)")

        return results

    def reconcile_warehouse_to_marts(self) -> Dict[str, Any]:
        """Reconcile warehouse facts to marts."""
        logger.info("=== Warehouse -> Marts Reconciliation ===")

        checks = {
            'sales_daily_row_count': {
                'warehouse': "SELECT COUNT(*) FROM warehouse.fact_sales",
                'mart': "SELECT COUNT(*) FROM marts.mart_sales_daily",
                'tolerance_pct': 10.0  # Mart is aggregated
            },
            'sales_daily_amount': {
                'warehouse': "SELECT SUM(sales_amount) FROM warehouse.fact_sales",
                'mart': "SELECT SUM(total_sales) FROM marts.mart_sales_daily",
                'tolerance_pct': 2.0
            },
            'customer_analytics_count': {
                'warehouse': "SELECT COUNT(DISTINCT customer_key) FROM warehouse.dim_customer WHERE is_current = true",
                'mart': "SELECT COUNT(*) FROM marts.mart_customer_analytics",
                'tolerance_pct': 5.0
            },
            'inventory_snapshots': {
                'warehouse': "SELECT COUNT(*) FROM staging.stg_inventory_snapshots",
                'mart': "SELECT COUNT(*) FROM marts.mart_inventory_daily",
                'tolerance_pct': 10.0
            },
        }

        results = {}
        for check_name, config in checks.items():
            wh_val = self.run_scalar(config['warehouse'])
            mart_val = self.run_scalar(config['mart'])

            if wh_val is None or mart_val is None:
                variance_pct = 100.0
            elif wh_val == 0:
                variance_pct = 100.0 if mart_val != 0 else 0.0
            else:
                variance_pct = abs(wh_val - mart_val) / abs(wh_val) * 100

            tolerance = config['tolerance_pct']
            passed = variance_pct <= tolerance

            results[check_name] = {
                'warehouse_value': wh_val,
                'mart_value': mart_val,
                'variance_pct': round(variance_pct, 2),
                'tolerance_pct': tolerance,
                'passed': passed
            }

            status = "PASS" if passed else "FAIL"
            logger.info(f"  [{status}] {check_name}: warehouse={wh_val:,}, mart={mart_val:,}, variance={variance_pct:.2f}%")

        return results

    def reconcile_source_to_staging(self) -> Dict[str, Any]:
        """Reconcile source system counts to staging (if source accessible)."""
        logger.info("=== Source -> Staging Reconciliation ===")
        logger.info("  Skipping - requires direct source system access")
        return {'skipped': True, 'reason': 'Requires direct source system access'}

    def run_all_reconciliations(self) -> Dict[str, Any]:
        """Run all reconciliation checks."""
        logger.info("=" * 60)
        logger.info("STARTING DATA RECONCILIATION")
        logger.info("=" * 60)

        results = {
            'source_to_staging': self.reconcile_source_to_staging(),
            'staging_to_warehouse': self.reconcile_staging_to_warehouse(),
            'warehouse_to_marts': self.reconcile_warehouse_to_marts(),
        }

        # Overall summary
        all_checks = []
        for layer_name, layer_results in results.items():
            if isinstance(layer_results, dict) and 'skipped' not in layer_results:
                for check_name, result in layer_results.items():
                    all_checks.append({
                        'layer': layer_name,
                        'check': check_name,
                        'passed': result.get('passed', False),
                        'variance_pct': result.get('variance_pct', 0)
                    })

        total = len(all_checks)
        passed = sum(1 for c in all_checks if c['passed'])

        summary = {
            'total_checks': total,
            'passed': passed,
            'failed': total - passed,
            'pass_rate_pct': round(passed / total * 100, 1) if total > 0 else 0,
            'details': all_checks
        }

        results['summary'] = summary

        logger.info("=" * 60)
        logger.info(f"RECONCILIATION SUMMARY: {passed}/{total} passed ({summary['pass_rate_pct']:.1f}%)")
        logger.info("=" * 60)

        return results


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    conn = psycopg2.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=os.getenv('DB_PORT', '5432'),
        database=os.getenv('DB_NAME', 'warehouse'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'postgres')
    )
    conn.autocommit = True

    try:
        reconciler = DataReconciler(conn)
        results = reconciler.run_all_reconciliations()

        # Save report
        import json
        with open('reconciliation_report.json', 'w') as f:
            json.dump(results, f, indent=2, default=str)

        logger.info("Reconciliation report saved to reconciliation_report.json")

        # Exit code based on results
        if results['summary']['passed'] == results['summary']['total_checks']:
            logger.info("ALL RECONCILIATION CHECKS PASSED")
            sys.exit(0)
        else:
            logger.error(f"RECONCILIATION FAILED: {results['summary']['failed']}/{results['summary']['total_checks']} checks failed")
            sys.exit(1)

    except Exception as e:
        logger.error(f"Reconciliation failed: {e}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == '__main__':
    main()