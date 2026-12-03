#!/usr/bin/env python3
"""
Data Reconciliation Script

Compares source -> staging -> warehouse -> marts data for consistency.
Alerts on variance > 0.1%
"""

import logging
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from contextlib import contextmanager

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class ReconciliationResult:
    """Result of a reconciliation check."""
    check_name: str
    source_count: int
    target_count: int
    variance: float
    variance_pct: float
    status: str  # PASS, WARN, FAIL
    details: Dict[str, Any]
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class ReconciliationEngine:
    """Run data reconciliation checks across pipeline layers."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self._engine: Optional[Engine] = None
        self.results: List[ReconciliationResult] = []
        self.threshold_warn = 0.001  # 0.1%
        self.threshold_fail = 0.01   # 1%

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            conn_config = self.connection_config
            url = (
                f"postgresql+psycopg2://{conn_config['username']}:"
                f"{conn_config['password']}@{conn_config['host']}:"
                f"{conn_config['port']}/{conn_config['database']}"
            )
            self._engine = create_engine(
                url,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
                connect_args={"connect_timeout": 30}
            )
        return self._engine

    def run_all_checks(self, lookback_days: int = 7) -> List[ReconciliationResult]:
        """Run all reconciliation checks."""
        logger.info("Starting data reconciliation checks...")

        # Source -> Staging
        self._check_source_to_staging('crm', 'customers', lookback_days)
        self._check_source_to_staging('erp', 'products', lookback_days)
        self._check_source_to_staging('erp', 'sales_orders', lookback_days)

        # Staging -> Dimensions
        self._check_staging_to_dimensions('customer')
        self._check_staging_to_dimensions('product')
        self._check_staging_to_dimensions('store')
        self._check_staging_to_dimensions('promotion')

        # Staging -> Facts
        self._check_staging_to_facts('sales', lookback_days)

        # Facts -> Marts
        self._check_facts_to_marts('sales_performance', lookback_days)
        self._check_facts_to_marts('customer_analytics')
        self._check_facts_to_marts('inventory_mart')

        logger.info(f"Completed {len(self.results)} reconciliation checks")
        return self.results

    def _check_source_to_staging(self, source: str, table: str, lookback_days: int):
        """Check source -> staging row counts match."""
        check_name = f"source_to_staging_{source}_{table}"

        with self.engine.connect() as conn:
            # Get source count
            source_query = f"""
                SELECT count(*) FROM {source}.{table}
                WHERE updated_at >= CURRENT_DATE - INTERVAL '{7} days'
            """
            source_count = conn.execute(text(source_query)).scalar()

            # Get staging count
            staging_query = f"""
                SELECT count(*) FROM staging.{table}
                WHERE _loaded_at >= CURRENT_DATE - INTERVAL '{7} days'
            """
            staging_count = conn.execute(text(staging_query)).scalar()

        self._evaluate_check(
            check_name=check_name,
            source_count=source_count,
            target_count=staging_count,
            details={'source': f'{source}.{table}', 'target': f'staging.{table}'}
        )

    def _check_staging_to_dimensions(self, dimension: str):
        """Check staging -> dimension key coverage."""
        check_name = f"staging_to_dim_{dimension}"

        staging_table = f'stg_crm_customers' if dimension == 'customer' else f'stg_erp_{dimension}s'
        dim_table = f'dim_{dimension}'

        with self.engine.connect() as conn:
            # Get distinct keys from staging
            staging_query = f"""
                SELECT count(DISTINCT customer_id) FROM staging.{staging_table}
            """ if dimension == 'customer' else f"""
                SELECT count(DISTINCT {dimension}_id) FROM staging.{staging_table}
            """
            staging_count = conn.execute(text(staging_query)).scalar()

            # Get dimension keys
            dim_query = f"""
                SELECT count(*) FROM warehouse.dim_{dimension}
                WHERE is_current = true
            """
            dim_count = conn.execute(text(dim_query)).scalar()

        self._evaluate_check(
            check_name=check_name,
            source_count=staging_count,
            target_count=dim_count,
            details={'staging': f'staging.{staging_table}', 'dimension': f'warehouse.dim_{dimension}'}
        )

    def _check_staging_to_facts(self, fact: str, lookback_days: int):
        """Check staging -> fact row counts and measures."""
        check_name = f"staging_to_fact_{fact}"

        with self.engine.connect() as conn:
            # Staging count
            staging_query = f"""
                SELECT count(*) FROM staging.stg_erp_sales
                WHERE order_date >= CURRENT_DATE - INTERVAL '{lookback_days} days'
            """
            staging_count = conn.execute(text(staging_query)).scalar()

            # Fact count
            fact_query = f"""
                SELECT count(*) FROM warehouse.fact_sales
                WHERE order_date >= CURRENT_DATE - INTERVAL '{lookback_days} days'
            """
            fact_count = conn.execute(text(fact_query)).scalar()

            # Measure sums
            staging_sum = conn.execute(text("""
                SELECT sum(sales_amount) FROM staging.stg_erp_sales
                WHERE order_date >= CURRENT_DATE - INTERVAL '7 days'
            """)).scalar()

            fact_sum = conn.execute(text("""
                SELECT sum(sales_amount) FROM warehouse.fact_sales
                WHERE order_date >= CURRENT_DATE - INTERVAL '7 days'
            """)).scalar()

        self._evaluate_check(
            check_name=check_name,
            source_count=staging_count,
            target_count=fact_count,
            details={
                'staging_count': staging_count,
                'fact_count': fact_count,
                'staging_sales_sum': float(staging_sum or 0),
                'fact_sales_sum': float(fact_sum or 0),
                'sales_variance_pct': abs(float(staging_sum or 0) - float(fact_sum or 0)) / max(float(fact_sum or 1), 1) * 100
            }
        )

    def _check_facts_to_marts(self, mart: str, lookback_days: Optional[int] = None):
        """Check facts -> marts aggregation accuracy."""
        check_name = f"facts_to_mart_{mart}"

        if mart == 'sales_performance':
            with self.engine.connect() as conn:
                # Get fact totals
                fact_query = """
                    SELECT sum(sales_amount), sum(quantity), count(distinct transaction_number)
                    FROM warehouse.fact_sales
                """
                if lookback_days:
                    fact_query += f" WHERE order_date >= CURRENT_DATE - INTERVAL '{lookback_days} days'"

                fact_totals = conn.execute(text(fact_query)).fetchone()

                # Get mart totals
                mart_query = """
                    SELECT sum(total_sales_amount), sum(total_quantity), sum(total_transactions)
                    FROM marts.sales_performance
                """
                mart_totals = conn.execute(text(mart_query)).fetchone()

                self._evaluate_check(
                    check_name=check_name,
                    source_count=fact_totals[2] if fact_totals else 0,
                    target_count=mart_totals[2] if mart_totals else 0,
                    details={
                        'fact_sales': float(fact_totals[0] or 0) if fact_totals else 0,
                        'mart_sales': float(mart_totals[0] or 0) if mart_totals else 0,
                        'fact_qty': float(fact_totals[1] or 0) if fact_totals else 0,
                        'mart_qty': float(mart_totals[1] or 0) if mart_totals else 0
                    }
                )

    def _evaluate_check(
        self,
        check_name: str,
        source_count: int,
        target_count: int,
        details: Dict[str, Any]
    ):
        """Evaluate a reconciliation check."""
        variance = abs(source_count - target_count)
        variance_pct = variance / max(target_count, 1) * 100

        if variance_pct <= self.threshold_warn * 100:
            status = 'PASS'
        elif variance_pct <= self.threshold_fail * 100:
            status = 'WARN'
        else:
            status = 'FAIL'

        result = ReconciliationResult(
            check_name=check_name,
            source_count=source_count,
            target_count=target_count,
            variance=variance,
            variance_pct=variance_pct,
            status=status,
            details=details
        )

        self.results.append(result)

        status_emoji = {'PASS': '✅', 'WARN': '⚠️', 'FAIL': '❌'}
        logger.info(f"{status_emoji.get(status, '❓')} {check_name}: "
                   f"source={source_count}, target={target_count}, "
                   f"variance={variance} ({variance_pct:.2f}%)")

    def print_summary(self):
        """Print reconciliation summary."""
        print("\n" + "="*80)
        print("RECONCILIATION SUMMARY")
        print("="*80)

        passed = sum(1 for r in self.results if r.status == 'PASS')
        warned = sum(1 for r in self.results if r.status == 'WARN')
        failed = sum(1 for r in self.results if r.status == 'FAIL')

        print(f"Total Checks: {len(self.results)}")
        print(f"✅ Passed: {passed}")
        print(f"⚠️  Warnings: {warned}")
        print(f"❌ Failed: {failed}")

        if warned or failed:
            print("\nIssues:")
            for r in self.results:
                if r.status != 'PASS':
                    print(f"  {r.status}: {r.check_name} - "
                          f"source={r.source_count}, target={r.target_count}, "
                          f"variance={r.variance_pct:.2f}%")

        print("="*80)

    def has_failures(self) -> bool:
        """Check if any checks failed."""
        return any(r.status == 'FAIL' for r in self.results)


@contextmanager
def get_engine(connection_config: Dict[str, Any]):
    """Context manager for database engine."""
    engine = create_engine(
        f"postgresql+psycopg2://{connection_config['username']}:"
        f"{connection_config['password']}@{connection_config['host']}:"
        f"{connection_config['port']}/{connection_config['database']}",
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 30}
    )
    try:
        yield engine
    finally:
        engine.dispose()


def main():
    """Main entry point for reconciliation script."""
    import argparse
    import os

    parser = argparse.ArgumentParser(description='Run data reconciliation checks')
    parser.add_argument('--host', default=os.getenv('DB_HOST', 'localhost'))
    parser.add_argument('--port', type=int, default=int(os.getenv('DB_PORT', 5432)))
    parser.add_argument('--database', default=os.getenv('DB_NAME', 'warehouse'))
    parser.add_argument('--user', default=os.getenv('DB_USER', 'postgres'))
    parser.add_argument('--password', default=os.getenv('DB_PASSWORD', 'postgres'))
    parser.add_argument('--lookback-days', type=int, default=7)
    parser.add_argument('--fail-on-warn', action='store_true', help='Exit with error on warnings')
    args = parser.parse_args()

    connection_config = {
        'host': args.host,
        'port': args.port,
        'database': args.database,
        'username': args.user,
        'password': args.password
    }

    engine = ReconciliationEngine(connection_config)
    results = engine.run_all_checks(lookback_days=args.lookback_days)
    engine.print_summary()

    # Exit code
    if args.fail_on_warn:
        if any(r.status in ('WARN', 'FAIL') for r in results):
            sys.exit(1)
    elif engine.has_failures():
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()