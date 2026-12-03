"""
Performance Optimization for ETL Pipeline

Provides:
- Query analysis and optimization recommendations
- Partition management (creation, maintenance, pruning)
- Index analysis and maintenance
- Statistics management
- Workload analysis
"""

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from functools import lru_cache

if hasattr(__builtins__, '__import__'):
    import psycopg2
    import psycopg2.extras
    import psycopg2.sql
else:
    psycopg2 = None

from ..monitoring.logging_config import get_logger
from ..monitoring.metrics import get_metrics

logger = get_logger(__name__)


class IndexType(Enum):
    """PostgreSQL index types."""
    BTREE = 'btree'
    HASH = 'hash'
    GIST = 'gist'
    SPGIST = 'spgist'
    GIN = 'gin'
    BRIN = 'brin'


class PartitionStrategy(Enum):
    """Partition strategies."""
    RANGE = 'range'           # By date, numeric range
    LIST = 'list'             # By discrete values
    HASH = 'hash'             # By hash of column
    RANGE_SUBPARTITION = 'range_subpartition'  # Composite


@dataclass
class IndexDefinition:
    """Index definition for creation/analysis."""
    name: str
    table: str
    columns: List[str]
    index_type: IndexType = IndexType.BTREE
    unique: bool = False
    where_clause: Optional[str] = None  # Partial index
    include_columns: List[str] = field(default_factory=list)  # Covering index
    tablespace: Optional[str] = None
    fillfactor: Optional[int] = None

    def create_sql(self) -> str:
        """Generate CREATE INDEX SQL."""
        parts = ['CREATE']

        if self.unique:
            parts.append('UNIQUE')

        parts.append('INDEX')

        if self.index_type != IndexType.BTREE:
            parts.append(f'USING {self.index_type.value.upper()}')

        parts.append(self.name)
        parts.append(f'ON {self.table}')
        parts.append(f'({", ".join(self.columns)})')

        if self.include_columns:
            parts.append(f'INCLUDE ({", ".join(self.include_columns)})')

        if self.where_clause:
            parts.append(f'WHERE {self.where_clause}')

        if self.fillfactor:
            parts.append(f'WITH (fillfactor={self.fillfactor})')

        if self.tablespace:
            parts.append(f'TABLESPACE {self.tablespace}')

        return ' '.join(parts) + ';'

    def drop_sql(self) -> str:
        return f'DROP INDEX IF EXISTS {self.name};'


@dataclass
class PartitionDefinition:
    """Table partition definition."""
    table: str
    partition_column: str
    strategy: PartitionStrategy
    partitions: List[Dict[str, Any]] = field(default_factory=list)
    subpartition_column: Optional[str] = None
    subpartition_strategy: Optional[PartitionStrategy] = None
    subpartitions: List[Dict[str, Any]] = field(default_factory=list)

    def create_partition_sql(self, partition_name: str, bounds: Dict[str, Any]) -> str:
        """Generate CREATE TABLE ... PARTITION OF SQL."""
        parts = [f'CREATE TABLE {partition_name} PARTITION OF {self.table}']

        if self.strategy == PartitionStrategy.RANGE:
            parts.append(f'FOR VALUES FROM ({bounds["from"]}) TO ({bounds["to"]})')
        elif self.strategy == PartitionStrategy.LIST:
            values = ', '.join(repr(v) for v in bounds['values'])
            parts.append(f'FOR VALUES IN ({values})')
        elif self.strategy == PartitionStrategy.HASH:
            parts.append(f'FOR VALUES WITH (MODULUS {bounds["modulus"]}, REMAINDER {bounds["remainder"]})')

        return ' '.join(parts) + ';'


@dataclass
class QueryPlan:
    """EXPLAIN ANALYZE result."""
    query: str
    plan: Dict[str, Any]
    execution_time: float
    planning_time: float
    total_cost: float
    actual_rows: int
    estimated_rows: int
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def row_estimate_ratio(self) -> float:
        """Ratio of actual to estimated rows."""
        if self.estimated_rows == 0:
            return 0.0
        return self.actual_rows / self.estimated_rows

    @property
    def has_seq_scan(self) -> bool:
        """Check if plan has sequential scan."""
        return self._find_node_type(self.plan, 'Seq Scan') is not None

    @property
    def has_index_scan(self) -> bool:
        return self._find_node_type(self.plan, 'Index Scan') is not None

    def _find_node_type(self, node: Dict, node_type: str) -> Optional[Dict]:
        if node.get('Node Type') == node_type:
            return node
        for plan in node.get('Plans', []):
            result = self._find_node_type(plan, node_type)
            if result:
                return result
        return None


class DatabaseAnalyzer:
    """Analyze database performance and schema."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self._conn = None
        self._metrics = get_metrics()

    def _get_connection(self):
        if psycopg2 is None:
            raise RuntimeError("psycopg2 not installed")
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self.connection_config)
        return self._conn

    def analyze_query(self, query: str, params: Tuple = None) -> QueryPlan:
        """Run EXPLAIN ANALYZE on query."""
        if not self._conn or self._conn.closed:
            self._get_connection()

        explain_query = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}"

        with self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            start = time.time()
            cur.execute(explain_query, params)
            result = cur.fetchone()[0]
            execution_time = time.time() - start

        plan = result[0]['Plan']
        return QueryPlan(
            query=query,
            plan=plan,
            execution_time=execution_time,
            planning_time=result[0].get('Planning Time', 0),
            total_cost=plan.get('Total Cost', 0),
            actual_rows=plan.get('Actual Rows', 0),
            estimated_rows=plan.get('Plan Rows', 0)
        )

    def get_slow_queries(self, min_duration: float = 1.0, limit: int = 20) -> List[Dict]:
        """Get slow queries from pg_stat_statements."""
        query = """
            SELECT
                query,
                calls,
                total_exec_time,
                mean_exec_time,
                max_exec_time,
                stddev_exec_time,
                rows,
                100.0 * shared_blks_hit / nullif(shared_blks_hit + shared_blks_read, 0) as hit_percent
            FROM pg_stat_statements
            WHERE mean_exec_time > %s
            ORDER BY mean_exec_time DESC
            LIMIT %s
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (min_duration, limit))
            return cur.fetchall()

    def get_table_stats(self, schema: str = 'warehouse') -> List[Dict]:
        """Get table size and statistics."""
        query = """
            SELECT
                schemaname,
                tablename,
                pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as total_size,
                pg_size_pretty(pg_relation_size(schemaname||'.'||tablename)) as table_size,
                pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename) - pg_relation_size(schemaname||'.'||tablename)) as index_size,
                n_live_tup as row_count,
                n_dead_tup as dead_rows,
                last_vacuum,
                last_autovacuum,
                last_analyze,
                last_autoanalyze
            FROM pg_stat_user_tables
            WHERE schemaname = %s
            ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (schema,))
            return cur.fetchall()

    def get_index_usage(self, schema: str = 'warehouse') -> List[Dict]:
        """Get index usage statistics."""
        query = """
            SELECT
                schemaname,
                tablename,
                indexname,
                idx_scan as scans,
                idx_tup_read as tuples_read,
                idx_tup_fetch as tuples_fetched,
                pg_size_pretty(pg_relation_size(indexrelid)) as index_size,
                CASE WHEN idx_scan = 0 THEN 'UNUSED' ELSE 'USED' END as status
            FROM pg_stat_user_indexes
            WHERE schemaname = %s
            ORDER BY idx_scan ASC, pg_relation_size(indexrelid) DESC
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (schema,))
            return cur.fetchall()

    def get_missing_indexes(self, schema: str = 'warehouse') -> List[Dict]:
        """Suggest missing indexes based on query patterns."""
        # This is a simplified heuristic
        query = """
            SELECT
                schemaname,
                tablename,
                attname as column,
                n_distinct,
                correlation,
                CASE
                    WHEN n_distinct > 100 AND correlation < 0.1 THEN 'HIGH_CARDINALITY_LOW_CORRELATION'
                    WHEN n_distinct < 10 THEN 'LOW_CARDINALITY'
                    ELSE 'NORMAL'
                END as index_candidate
            FROM pg_stats
            WHERE schemaname = %s
            AND n_distinct > 0
            ORDER BY n_distinct DESC
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (schema,))
            return cur.fetchall()

    def get_table_bloat(self, schema: str = 'warehouse') -> List[Dict]:
        """Estimate table bloat."""
        query = """
            SELECT
                schemaname,
                tablename,
                pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as total_size,
                pg_size_pretty(pg_relation_size(schemaname||'.'||tablename)) as table_size,
                CASE
                    WHEN pg_relation_size(schemaname||'.'||tablename) = 0 THEN 0
                    ELSE round(100 * (pg_total_relation_size(schemaname||'.'||tablename) - pg_relation_size(schemaname||'.'||tablename)) / pg_relation_size(schemaname||'.'||tablename))
                END as bloat_pct
            FROM pg_stat_user_tables
            WHERE schemaname = %s
            AND pg_relation_size(schemaname||'.'||tablename) > 1000000
            ORDER BY bloat_pct DESC
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (schema,))
            return cur.fetchall()

    def get_partition_info(self, table: str, schema: str = 'warehouse') -> List[Dict]:
        """Get partition information for a table."""
        query = """
            SELECT
                nmsp_child.nspname as child_schema,
                child.relname as partition_name,
                pg_size_pretty(pg_relation_size(child.oid)) as size,
                pg_get_expr(child.relpartbound, child.oid) as partition_bound,
                pg_stat_get_live_tuples(child.oid) as row_count
            FROM pg_inherits
            JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
            JOIN pg_class child ON pg_inherits.inhrelid = child.oid
            JOIN pg_namespace nmsp_parent ON parent.relnamespace = nmsp_parent.oid
            JOIN pg_namespace nmsp_child ON child.relnamespace = nmsp_child.oid
            WHERE parent.relname = %s AND nmsp_parent.nspname = %s
            ORDER BY child.relname
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (table, schema))
            return cur.fetchall()

    def recommend_partitioning(self, table: str, schema: str = 'warehouse') -> Dict[str, Any]:
        """Analyze table and recommend partitioning strategy."""
        stats = self.get_table_stats(schema)
        table_stats = next((s for s in stats if s['tablename'] == table), None)

        if not table_stats:
            return {'error': 'Table not found'}

        row_count = table_stats['row_count']
        total_size = table_stats['total_size']

        # Simplified recommendation logic
        recommendations = []

        if row_count > 10_000_000:
            recommendations.append({
                'strategy': 'RANGE',
                'column': 'order_date',  # Common date column
                'reason': f'Large table ({row_count:,} rows), range partitioning by date improves query performance',
                'granularity': 'monthly'
            })
        elif row_count > 1_000_000:
            recommendations.append({
                'strategy': 'RANGE',
                'column': 'order_date',
                'reason': f'Medium table ({row_count:,} rows), consider monthly partitioning',
                'granularity': 'monthly'
            })

        # Check for list partitioning candidates
        # (Would need column statistics)

        return {
            'table': table,
            'schema': schema,
            'row_count': row_count,
            'size': total_size,
            'recommendations': recommendations
        }


class IndexManager:
    """Manage index creation, maintenance, and optimization."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self._conn = None

    def _get_connection(self):
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self.connection_config)
            self._conn.autocommit = True
        return self._conn

    def create_index(self, index_def: IndexDefinition, concurrently: bool = True) -> bool:
        """Create an index."""
        sql = index_def.create_sql()
        if concurrently:
            sql = sql.replace('CREATE INDEX', 'CREATE INDEX CONCURRENTLY')

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Created index: {index_def.name}")
            return True
        except Exception as e:
            logger.error(f"Failed to create index {index_def.name}: {e}")
            return False

    def drop_index(self, index_name: str, concurrently: bool = True) -> bool:
        """Drop an index."""
        sql = f'DROP INDEX {"CONCURRENTLY " if concurrently else ""}IF EXISTS {index_name};'

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Dropped index: {index_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to drop index {index_name}: {e}")
            return False

    def reindex(self, index_name: str = None, table: str = None, concurrently: bool = True) -> bool:
        """Reindex an index or all indexes on a table."""
        if index_name:
            sql = f'REINDEX INDEX {"CONCURRENTLY " if concurrently else ""}{index_name};'
        elif table:
            sql = f'REINDEX TABLE {"CONCURRENTLY " if concurrently else ""}{table};'
        else:
            raise ValueError("Must specify index_name or table")

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Reindexed: {index_name or table}")
            return True
        except Exception as e:
            logger.error(f"Reindex failed: {e}")
            return False

    def get_index_fragmentation(self, index_name: str = None) -> List[Dict]:
        """Check index fragmentation (approximate)."""
        # This is a simplified check - real fragmentation analysis requires pgstattuple
        query = """
            SELECT
                indexrelname as index_name,
                reltuples::bigint as estimated_rows,
                relpages::bigint as pages,
                CASE
                    WHEN relpages > 0 THEN round(reltuples / relpages, 2)
                    ELSE 0
                END as tuples_per_page
            FROM pg_class
            WHERE relkind = 'i'
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query)
            return cur.fetchall()


class PartitionManager:
    """Manage table partitions."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self._conn = None

    def _get_connection(self):
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self.connection_config)
            self._conn.autocommit = True
        return self._conn

    def create_partition(
        self,
        parent_table: str,
        partition_name: str,
        bounds: Dict[str, Any],
        strategy: PartitionStrategy = PartitionStrategy.RANGE
    ) -> bool:
        """Create a new partition."""
        part_def = PartitionDefinition(
            table=parent_table,
            partition_column='',  # Not needed for creation
            strategy=strategy,
            partitions=[bounds]
        )

        sql = part_def.create_partition_sql(partition_name, bounds)

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Created partition: {partition_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to create partition {partition_name}: {e}")
            return False

    def detach_partition(self, partition_name: str) -> bool:
        """Detach a partition (for archiving/dropping)."""
        sql = f'ALTER TABLE {partition_name} DETACH PARTITION;'

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Detached partition: {partition_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to detach partition {partition_name}: {e}")
            return False

    def attach_partition(
        self,
        parent_table: str,
        partition_name: str,
        bounds: Dict[str, Any],
        strategy: PartitionStrategy = PartitionStrategy.RANGE
    ) -> bool:
        """Attach a previously detached partition."""
        part_def = PartitionDefinition(
            table=parent_table,
            partition_column='',
            strategy=strategy,
            partitions=[bounds]
        )

        sql = part_def.create_partition_sql(partition_name, bounds)
        sql = sql.replace('CREATE TABLE', f'ALTER TABLE {parent_table} ATTACH PARTITION')

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Attached partition: {partition_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to attach partition {partition_name}: {e}")
            return False

    def drop_partition(self, partition_name: str) -> bool:
        """Drop a partition (after detaching)."""
        sql = f'DROP TABLE IF EXISTS {partition_name};'

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Dropped partition: {partition_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to drop partition {partition_name}: {e}")
            return False

    def create_monthly_partitions(
        self,
        parent_table: str,
        partition_column: str,
        start_date: str,
        months_ahead: int = 12
    ) -> List[str]:
        """Create monthly partitions for a date range."""
        from dateutil.relativedelta import relativedelta

        created = []
        current = datetime.strptime(start_date, '%Y-%m-%d').replace(day=1)

        for i in range(months_ahead):
            next_month = current + relativedelta(months=1)
            partition_name = f"{parent_table}_{current.strftime('%Y_%m')}"
            bounds = {
                'from': current.strftime('%Y-%m-%d'),
                'to': next_month.strftime('%Y-%m-%d')
            }

            if self.create_partition(parent_table, partition_name, bounds):
                created.append(partition_name)

            current = next_month

        return created

    def prune_old_partitions(
        self,
        parent_table: str,
        retention_months: int,
        partition_column: str = 'order_date'
    ) -> List[str]:
        """Detach and optionally drop partitions older than retention."""
        from dateutil.relativedelta import relativedelta

        cutoff = datetime.utcnow() - relativedelta(months=retention_months)
        dropped = []

        # Get all partitions
        partitions = self.get_partitions(parent_table)

        for part in partitions:
            # Parse partition bound to get date
            bound = part.get('partition_bound', '')
            # Parse bound like "FOR VALUES FROM ('2024-01-01') TO ('2024-02-01')"
            match = re.search(r"FROM \('([^']+)'\)", bound)
            if match:
                part_date = datetime.strptime(match.group(1), '%Y-%m-%d')
                if part_date < cutoff:
                    partition_name = part['partition_name']
                    if self.detach_partition(partition_name):
                        dropped.append(partition_name)
                        logger.info(f"Detached old partition: {partition_name}")

        return dropped

    def get_partitions(self, table: str, schema: str = 'warehouse') -> List[Dict]:
        """Get all partitions for a table."""
        query = """
            SELECT
                nmsp_child.nspname as child_schema,
                child.relname as partition_name,
                pg_get_expr(child.relpartbound, child.oid) as partition_bound,
                pg_stat_get_live_tuples(child.oid) as row_count,
                pg_size_pretty(pg_relation_size(child.oid)) as size
            FROM pg_inherits
            JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
            JOIN pg_class child ON pg_inherits.inhrelid = child.oid
            JOIN pg_namespace nmsp_parent ON parent.relnamespace = nmsp_parent.oid
            JOIN pg_namespace nmsp_child ON child.relnamespace = nmsp_child.oid
            WHERE parent.relname = %s AND nmsp_parent.nspname = %s
            ORDER BY child.relname
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (table, schema))
            return cur.fetchall()


class StatisticsManager:
    """Manage table statistics for query optimizer."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self._conn = None

    def _get_connection(self):
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self.connection_config)
            self._conn.autocommit = True
        return self._conn

    def analyze_table(self, table: str, schema: str = 'warehouse', columns: List[str] = None) -> bool:
        """Run ANALYZE on table."""
        full_table = f"{schema}.{table}"
        if columns:
            cols = ', '.join(columns)
            sql = f"ANALYZE {full_table} ({cols});"
        else:
            sql = f"ANALYZE {full_table};"

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Analyzed table: {full_table}")
            return True
        except Exception as e:
            logger.error(f"Analyze failed for {full_table}: {e}")
            return False

    def vacuum_analyze(self, table: str = None, schema: str = 'warehouse', full: bool = False) -> bool:
        """Run VACUUM (ANALYZE)."""
        if table:
            full_table = f"{schema}.{table}"
            sql = f"VACUUM {'FULL ' if full else ''}(ANALYZE) {full_table};"
        else:
            sql = f"VACUUM {'FULL ' if full else ''}(ANALYZE);"

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Vacuum {'full ' if full else ''}analyze completed for {table or 'all tables'}")
            return True
        except Exception as e:
            logger.error(f"Vacuum analyze failed: {e}")
            return False

    def get_stats_age(self, schema: str = 'warehouse') -> List[Dict]:
        """Get age of table statistics."""
        query = """
            SELECT
                schemaname,
                tablename,
                last_analyze,
                last_autoanalyze,
                last_vacuum,
                last_autovacuum,
                CASE
                    WHEN last_analyze IS NULL THEN 'NEVER'
                    ELSE round(extract(epoch from (now() - last_analyze))/3600)::int
                END as hours_since_analyze
            FROM pg_stat_user_tables
            WHERE schemaname = %s
            ORDER BY last_analyze ASC NULLS FIRST
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (schema,))
            return cur.fetchall()

    def set_statistics_target(self, table: str, column: str, target: int, schema: str = 'warehouse') -> bool:
        """Set statistics target for a column."""
        sql = f"ALTER TABLE {schema}.{table} ALTER COLUMN {column} SET STATISTICS {target};"

        try:
            with self._get_connection().cursor() as cur:
                cur.execute(sql)
            logger.info(f"Set statistics target for {schema}.{table}.{column} = {target}")
            return True
        except Exception as e:
            logger.error(f"Failed to set statistics target: {e}")
            return False


class PerformanceOptimizer:
    """Main performance optimization orchestrator."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self.analyzer = DatabaseAnalyzer(connection_config)
        self.index_manager = IndexManager(connection_config)
        self.partition_manager = PartitionManager(connection_config)
        self.stats_manager = StatisticsManager(connection_config)
        self._metrics = get_metrics()

    def run_health_check(self) -> Dict[str, Any]:
        """Run comprehensive database health check."""
        results = {
            'timestamp': datetime.utcnow().isoformat(),
            'table_stats': [],
            'index_usage': [],
            'missing_indexes': [],
            'table_bloat': [],
            'slow_queries': [],
            'stats_age': [],
            'recommendations': []
        }

        try:
            results['table_stats'] = self.analyzer.get_table_stats()
            results['index_usage'] = self.analyzer.get_index_usage()
            results['missing_indexes'] = self.analyzer.get_missing_indexes()
            results['table_bloat'] = self.analyzer.get_table_bloat()
            results['slow_queries'] = self.analyzer.get_slow_queries()
            results['stats_age'] = self.stats_manager.get_stats_age()

            # Generate recommendations
            results['recommendations'] = self._generate_recommendations(results)

        except Exception as e:
            logger.error(f"Health check failed: {e}")
            results['error'] = str(e)

        return results

    def _generate_recommendations(self, results: Dict) -> List[Dict]:
        """Generate optimization recommendations."""
        recommendations = []

        # Check for unused indexes
        unused = [idx for idx in results['index_usage'] if idx['status'] == 'UNUSED']
        if unused:
            recommendations.append({
                'type': 'unused_indexes',
                'priority': 'medium',
                'count': len(unused),
                'details': f"Found {len(unused)} unused indexes",
                'action': 'Consider dropping unused indexes to save space and improve write performance'
            })

        # Check for missing indexes
        high_card = [idx for idx in results['missing_indexes'] if idx['index_candidate'] == 'HIGH_CARDINALITY_LOW_CORRELATION']
        if high_card:
            recommendations.append({
                'type': 'missing_indexes',
                'priority': 'high',
                'count': len(high_card),
                'details': f"Found {len(high_card)} columns that could benefit from indexes",
                'action': 'Review and create indexes on high-cardinality, low-correlation columns'
            })

        # Check table bloat
        bloated = [t for t in results['table_bloat'] if t.get('bloat_pct', 0) > 30]
        if bloated:
            recommendations.append({
                'type': 'table_bloat',
                'priority': 'high',
                'count': len(bloated),
                'details': f"Found {len(bloated)} tables with >30% bloat",
                'action': 'Run VACUUM FULL or pg_repack on bloated tables'
            })

        # Check stats age
        stale = [s for s in results['stats_age'] if s.get('hours_since_analyze', 0) > 24]
        if stale:
            recommendations.append({
                'type': 'stale_statistics',
                'priority': 'medium',
                'count': len(stale),
                'details': f"Found {len(stale)} tables with statistics older than 24 hours",
                'action': 'Run ANALYZE on tables with stale statistics'
            })

        # Check slow queries
        if results['slow_queries']:
            recommendations.append({
                'type': 'slow_queries',
                'priority': 'high',
                'count': len(results['slow_queries']),
                'details': f"Found {len(results['slow_queries'])} slow queries",
                'action': 'Review and optimize slow queries, check for missing indexes'
            })

        return recommendations

    def optimize_table(self, table: str, schema: str = 'warehouse') -> Dict[str, Any]:
        """Run full optimization on a table."""
        results = {
            'table': table,
            'actions': [],
            'errors': []
        }

        # 1. Analyze current state
        try:
            stats = self.analyzer.get_table_stats(schema)
            table_stat = next((s for s in stats if s['tablename'] == table), None)
            if table_stat:
                results['current_state'] = table_stat
        except Exception as e:
            results['errors'].append(f"Failed to get table stats: {e}")

        # 2. Update statistics
        try:
            self.stats_manager.analyze_table(table, schema)
            results['actions'].append('ANALYZE completed')
        except Exception as e:
            results['errors'].append(f"ANALYZE failed: {e}")

        # 3. Vacuum if needed
        try:
            # Check if vacuum needed
            bloat = self.analyzer.get_table_bloat(schema)
            table_bloat = next((b for b in bloat if b['tablename'] == table), None)
            if table_bloat and table_bloat.get('bloat_pct', 0) > 20:
                self.stats_manager.vacuum_analyze(table, schema)
                results['actions'].append('VACUUM ANALYZE completed (bloat > 20%)')
        except Exception as e:
            results['errors'].append(f"VACUUM failed: {e}")

        # 4. Check and create missing indexes
        try:
            missing = self.analyzer.get_missing_indexes(schema)
            table_missing = [m for m in missing if m['tablename'] == table]
            for m in table_missing:
                if m['index_candidate'] == 'HIGH_CARDINALITY_LOW_CORRELATION':
                    # Could auto-create but recommending instead
                    results['actions'].append(f"Recommended index on {m['column']} (high cardinality, low correlation)")
        except Exception as e:
            results['errors'].append(f"Missing index check failed: {e}")

        return results

    def create_monthly_partitions_for_year(
        self,
        table: str,
        partition_column: str,
        year: int
    ) -> Dict[str, Any]:
        """Create monthly partitions for a full year."""
        start_date = f"{year}-01-01"
        created = self.partition_manager.create_monthly_partitions(
            table, partition_column, start_date, 12
        )

        return {
            'table': table,
            'year': year,
            'created_partitions': created,
            'count': len(created)
        }

    def maintain_partitions(
        self,
        table: str,
        retention_months: int = 24,
        partition_column: str = 'order_date'
    ) -> Dict[str, Any]:
        """Maintain partitions - create new, prune old."""
        # Create next 3 months of partitions
        from dateutil.relativedelta import relativedelta
        next_month = (datetime.utcnow() + relativedelta(months=1)).replace(day=1)
        start_date = next_month.strftime('%Y-%m-%d')

        created = self.partition_manager.create_monthly_partitions(
            table, partition_column, start_date, 3
        )

        # Prune old partitions
        dropped = self.partition_manager.prune_old_partitions(
            table, retention_months, partition_column
        )

        return {
            'table': table,
            'created_partitions': created,
            'dropped_partitions': dropped,
            'retention_months': retention_months
        }


# Convenience functions
def create_index_recommendations(
    table: str,
    columns: List[str],
    query_patterns: List[str] = None
) -> List[IndexDefinition]:
    """Generate index recommendations based on query patterns."""
    indexes = []

    # Single column indexes for equality filters
    for col in columns:
        indexes.append(IndexDefinition(
            name=f"idx_{table}_{col}",
            table=table,
            columns=[col],
            index_type=IndexType.BTREE
        ))

    # Composite indexes for common query patterns
    if query_patterns:
        # This would analyze query patterns to suggest composite indexes
        pass

    return indexes


def estimate_index_size(table_rows: int, column_width: int, fillfactor: int = 90) -> int:
    """Estimate index size in bytes."""
    # Simplified estimation
    entry_size = column_width + 8  # pointer + value
    page_size = 8192 * fillfactor / 100
    entries_per_page = page_size / entry_size
    pages = table_rows / entries_per_page
    return int(pages * 8192 * 1.2)  # 20% overhead