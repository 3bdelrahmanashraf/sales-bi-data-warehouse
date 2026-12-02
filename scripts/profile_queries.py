#!/usr/bin/env python
"""
Query Profiling Script
Profiles slow queries and identifies optimization opportunities.
"""

import os
import sys
import logging
import time
from pathlib import Path
from typing import List, Dict, Any

sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import psycopg2
import psycopg2.extras
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class QueryProfiler:
    """Profiles query performance and identifies bottlenecks."""

    def __init__(self, conn):
        self.conn = conn

    def get_slow_queries(self, min_duration_ms: int = 1000) -> pd.DataFrame:
        """Get slow queries from pg_stat_statements."""
        query = """
            SELECT
                queryid,
                query,
                calls,
                total_exec_time,
                mean_exec_time,
                max_exec_time,
                stddev_exec_time,
                rows,
                shared_blks_hit,
                shared_blks_read,
                shared_blks_dirtied,
                shared_blks_written,
                local_blks_hit,
                local_blks_read,
                local_blks_dirtied,
                local_blks_written,
                temp_blks_read,
                temp_blks_written,
                blk_read_time,
                blk_write_time,
                wal_records,
                wal_fpi,
                wal_bytes
            FROM pg_stat_statements
            WHERE mean_exec_time > %s
            ORDER BY mean_exec_time DESC
            LIMIT 50
        """
        return pd.read_sql(query, self.conn, params=(min_duration_ms,))

    def analyze_table_bloat(self) -> pd.DataFrame:
        """Check table bloat and index usage."""
        query = """
            SELECT
                schemaname,
                relname as tablename,
                n_live_tup as live_rows,
                n_dead_tup as dead_rows,
                round(n_dead_tup::numeric / nullif(n_live_tup + n_dead_tup, 0) * 100, 2) as dead_pct,
                last_vacuum,
                last_autovacuum,
                last_analyze,
                last_autoanalyze
            FROM pg_stat_user_tables
            WHERE schemaname IN ('warehouse', 'marts', 'analytics')
            ORDER BY dead_pct DESC
        """
        return pd.read_sql(query, self.conn)

    def analyze_index_usage(self) -> pd.DataFrame:
        """Analyze index usage statistics."""
        query = """
            SELECT
                schemaname,
                relname as table_name,
                indexrelname as index_name,
                idx_scan as scans,
                idx_tup_read as tuples_read,
                idx_tup_fetch as tuples_fetched,
                pg_size_pretty(pg_relation_size(indexrelid)) as index_size,
                CASE
                    WHEN idx_scan = 0 THEN 'UNUSED'
                    WHEN idx_scan < 100 THEN 'LOW'
                    ELSE 'ACTIVE'
                END as usage_status
            FROM pg_stat_user_indexes
            WHERE schemaname IN ('warehouse', 'marts', 'analytics')
            ORDER BY idx_scan ASC
        """
        return pd.read_sql(query, self.conn)

    def analyze_query_plan(self, query: str) -> Dict[str, Any]:
        """Get detailed query plan with timing."""
        explain_query = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}"
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(explain_query)
            result = cur.fetchall()
        return result[0][0] if result else {}

    def check_partition_stats(self) -> pd.DataFrame:
        """Check partition sizes for fact_sales."""
        query = """
            SELECT
                nmsp_parent.nspname as parent_schema,
                parent.relname as parent_table,
                nmsp_child.nspname as child_schema,
                child.relname as partition_name,
                pg_size_pretty(pg_relation_size(child.oid)) as partition_size,
                pg_relation_size(child.oid) as partition_size_bytes
            FROM pg_inherits
            JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
            JOIN pg_class child ON pg_inherits.inhrelid = child.oid
            JOIN pg_namespace nmsp_parent ON parent.relnamespace = nmsp_parent.oid
            JOIN pg_namespace nmsp_child ON child.relnamespace = nmsp_child.oid
            WHERE parent.relname = 'fact_sales'
            ORDER BY pg_relation_size(child.oid) DESC
        """
        return pd.read_sql(query, self.conn)

    def run_full_analysis(self) -> Dict[str, Any]:
        """Run complete performance analysis."""
        logger.info("Starting performance analysis...")

        results = {}

        logger.info("1. Checking slow queries...")
        results['slow_queries'] = self.get_slow_queries(1000)

        logger.info("2. Checking table bloat...")
        results['table_bloat'] = self.analyze_table_bloat()

        logger.info("3. Analyzing index usage...")
        results['index_usage'] = self.analyze_index_usage()

        logger.info("4. Checking partition stats...")
        results['partition_stats'] = self.check_partition_stats()

        return results

    def generate_report(self, results: Dict[str, Any]) -> str:
        """Generate human-readable performance report."""
        report = []
        report.append("=" * 80)
        report.append("PERFORMANCE ANALYSIS REPORT")
        report.append("=" * 80)

        # Slow queries
        sq = results.get('slow_queries', pd.DataFrame())
        if not sq.empty:
            report.append(f"\n--- SLOW QUERIES (>1s avg) ---")
            report.append(f"Found {len(sq)} slow queries")
            for _, row in sq.head(10).iterrows():
                report.append(f"  Query: {row['query'][:100]}...")
                report.append(f"    Calls: {row['calls']}, Avg: {row['mean_exec_time']:.2f}ms, Max: {row['max_exec_time']:.2f}ms")
        else:
            report.append("\n--- SLOW QUERIES ---")
            report.append("  No queries exceed 1s average")

        # Table bloat
        tb = results.get('table_bloat', pd.DataFrame())
        if not tb.empty:
            report.append(f"\n--- TABLE BLOAT ---")
            high_bloat = tb[tb['dead_pct'] > 20]
            if not high_bloat.empty:
                report.append(f"  Tables with >20% dead tuples:")
                for _, row in high_bloat.iterrows():
                    report.append(f"  {row['schemaname']}.{row['tablename']}: {row['dead_pct']}% dead ({row['dead_rows']:,} dead rows)")
            else:
                report.append("  No significant bloat detected")

        # Index usage
        iu = results.get('index_usage', pd.DataFrame())
        if not iu.empty:
            report.append(f"\n--- INDEX USAGE ---")
            unused = iu[iu['idx_scan'] == 0]
            if not unused.empty:
                report.append(f"  Unused indexes ({len(unused)}):")
                for _, row in unused.head(10).iterrows():
                    report.append(f"  {row['schemaname']}.{row['table_name']}.{row['index_name']} (size: {row['index_size']})")
            else:
                report.append("  All indexes are being used")

            low_usage = iu[(iu['idx_scan'] > 0) & (iu['idx_scan'] < 100)]
            if not low_usage.empty:
                report.append(f"  Low usage indexes (<100 scans): {len(low_usage)}")

        # Partition stats
        ps = results.get('partition_stats', pd.DataFrame())
        if not ps.empty:
            report.append(f"\n--- FACT_SALES PARTITIONS ---")
            report.append(f"  Total partitions: {len(ps)}")
            total_size = ps['partition_size_bytes'].sum()
            report.append(f"  Total size: {sum(ps['partition_size_bytes']) / (1024**3):.2f} GB")
            for _, row in ps.head(5).iterrows():
                report.append(f"  {row['partition_name']}: {row['partition_size']}")

        return "\n".join(report)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)

    conn = psycopg2.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=os.getenv('DB_PORT', '5432'),
        database=os.getenv('DB_NAME', 'warehouse'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'postgres')
    )

    try:
        profiler = QueryProfiler(conn)
        results = profiler.run_full_analysis()
        report = profiler.generate_report(results)
        print(report)

        # Save results
        import json
        from datetime import datetime
        output = {
            'timestamp': datetime.now().isoformat(),
            'slow_queries': results['slow_queries'].to_dict('records') if 'slow_queries' in results else [],
            'table_bloat': results['table_bloat'].to_dict('records') if 'table_bloat' in results else [],
            'index_usage': results['index_usage'].to_dict('records') if 'index_usage' in results else [],
            'partition_stats': results['partition_stats'].to_dict('records') if 'partition_stats' in results else []
        }
        with open('performance_report.json', 'w') as f:
            json.dump(output, f, indent=2, default=str)

        logger.info("Performance analysis complete. Report saved to performance_report.json")

    except Exception as e:
        logger.error(f"Performance analysis failed: {e}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == '__main__':
    main()