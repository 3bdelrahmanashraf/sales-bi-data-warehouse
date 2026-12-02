-- Query Monitoring Views
-- Provides real-time query performance monitoring

-- Enable pg_stat_statements extension if not already enabled
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- View: Slow queries with detailed stats
CREATE OR REPLACE VIEW monitoring.slow_queries AS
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
    blk_read_time,
    blk_write_time,
    wal_records,
    wal_fpi,
    wal_bytes,
    -- Calculate hit ratio
    CASE
        WHEN (shared_blks_hit + shared_blks_read) > 0
        THEN round(shared_blks_hit::numeric / (shared_blks_hit + shared_blks_read) * 100, 2)
        ELSE 0
    END as cache_hit_ratio_pct,
    -- Calculate I/O time ratio
    CASE
        WHEN (blk_read_time + blk_write_time) > 0
        THEN round(blk_read_time::numeric / (blk_read_time + blk_write_time) * 100, 2)
        ELSE 0
    END as read_io_pct,
    now() as snapshot_time
FROM pg_stat_statements
WHERE mean_exec_time > 100  -- Only queries averaging >100ms
ORDER BY mean_exec_time DESC;

-- View: Table bloat monitoring
CREATE OR REPLACE VIEW monitoring.table_bloat AS
SELECT
    schemaname,
    relname as table_name,
    n_live_tup as live_rows,
    n_dead_tup as dead_rows,
    round(n_dead_tup::numeric / nullif(n_live_tup + n_dead_tup, 0) * 100, 2) as dead_tuple_pct,
    pg_size_pretty(pg_total_relation_size(relid)) as total_size,
    pg_size_pretty(pg_relation_size(relid)) as table_size,
    pg_size_pretty(pg_total_relation_size(relid) - pg_relation_size(relid)) as index_size,
    last_vacuum,
    last_autovacuum,
    last_analyze,
    last_autoanalyze,
    now() as snapshot_time
FROM pg_stat_user_tables
WHERE schemaname IN ('warehouse', 'marts', 'analytics', 'staging')
ORDER BY dead_tuple_pct DESC;

-- View: Index usage monitoring
CREATE OR REPLACE VIEW monitoring.index_usage AS
SELECT
    schemaname,
    relname as table_name,
    indexrelname as index_name,
    idx_scan as total_scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched,
    pg_size_pretty(pg_relation_size(indexrelid)) as index_size,
    CASE
        WHEN idx_scan = 0 THEN 'UNUSED'
        WHEN idx_scan < 100 THEN 'LOW_USAGE'
        WHEN idx_scan < 1000 THEN 'MODERATE'
        ELSE 'HIGH_USAGE'
    END as usage_category,
    now() as snapshot_time
FROM pg_stat_user_indexes
WHERE schemaname IN ('warehouse', 'marts', 'analytics', 'staging')
ORDER BY idx_scan ASC;

-- View: Cache hit ratios
CREATE OR REPLACE VIEW monitoring.cache_hit_ratios AS
SELECT
    'heap' as cache_type,
    sum(heap_blks_hit) as hits,
    sum(heap_blks_read) as reads,
    round(sum(heap_blks_hit)::numeric / nullif(sum(heap_blks_hit) + sum(heap_blks_read), 0) * 100, 2) as hit_ratio_pct
FROM pg_statio_user_tables
WHERE schemaname IN ('warehouse', 'marts', 'analytics', 'staging')

UNION ALL

SELECT
    'index' as cache_type,
    sum(idx_blks_hit) as hits,
    sum(idx_blks_read) as reads,
    round(sum(idx_blks_hit)::numeric / nullif(sum(idx_blks_hit) + sum(idx_blks_read), 0) * 100, 2) as hit_ratio_pct
FROM pg_statio_user_indexes
WHERE schemaname IN ('warehouse', 'marts', 'analytics', 'staging')

UNION ALL

SELECT
    'toast' as cache_type,
    sum(toast_blks_hit) as hits,
    sum(toast_blks_read) as reads,
    round(sum(toast_blks_hit)::numeric / nullif(sum(toast_blks_hit) + sum(toast_blks_read), 0) * 100, 2) as hit_ratio_pct
FROM pg_statio_user_tables
WHERE schemaname IN ('warehouse', 'marts', 'analytics', 'staging');

-- View: Long-running queries
CREATE OR REPLACE VIEW monitoring.long_running_queries AS
SELECT
    pid,
    usename,
    application_name,
    client_addr,
    state,
    query_start,
    now() - query_start as duration,
    wait_event_type,
    wait_event,
    query
FROM pg_stat_activity
WHERE state = 'active'
    AND now() - query_start > interval '30 seconds'
    AND pid <> pg_backend_pid()
ORDER BY query_start ASC;

-- View: Blocking queries
CREATE OR REPLACE VIEW monitoring.blocking_queries AS
SELECT
    blocked_locks.pid AS blocked_pid,
    blocked_activity.usename AS blocked_user,
    blocked_activity.query AS blocked_query,
    blocked_activity.query_start AS blocked_start,
    blocking_locks.pid AS blocking_pid,
    blocking_activity.usename AS blocking_user,
    blocking_activity.query AS blocking_query,
    blocking_activity.query_start AS blocking_start,
    now() - blocked_activity.query_start AS blocked_duration
FROM pg_catalog.pg_locks blocked_locks
JOIN pg_catalog.pg_stat_activity blocked_activity
    ON blocked_activity.pid = blocked_locks.pid
JOIN pg_catalog.pg_locks blocking_locks
    ON blocking_locks.locktype = blocked_locks.locktype
    AND blocking_locks.database IS NOT DISTINCT FROM blocked_locks.database
    AND blocking_locks.relation IS NOT DISTINCT FROM blocked_locks.relation
    AND blocking_locks.page IS NOT DISTINCT FROM blocked_locks.page
    AND blocking_locks.tuple IS NOT DISTINCT FROM blocked_locks.tuple
    AND blocking_locks.virtualxid IS NOT DISTINCT FROM blocked_locks.virtualxid
    AND blocking_locks.transactionid IS NOT DISTINCT FROM blocked_locks.transactionid
    AND blocking_locks.classid IS NOT DISTINCT FROM blocked_locks.classid
    AND blocking_locks.objid IS NOT DISTINCT FROM blocked_locks.objid
    AND blocking_locks.objsubid IS NOT DISTINCT FROM blocked_locks.objsubid
    AND blocking_locks.pid != blocked_locks.pid
JOIN pg_catalog.pg_stat_activity blocking_activity
    ON blocking_activity.pid = blocking_locks.pid
WHERE NOT blocked_locks.granted
ORDER BY blocked_duration DESC;

-- View: Replication lag (if using replication)
CREATE OR REPLACE VIEW monitoring.replication_status AS
SELECT
    pid,
    usename,
    application_name,
    client_addr,
    state,
    sync_state,
    write_lag,
    flush_lag,
    replay_lag,
    now() - pg_last_xact_replay_timestamp() as replay_lag_time
FROM pg_stat_replication;

-- View: Connection pool status (if using PgBouncer)
-- Requires PgBouncer admin access
-- CREATE OR REPLACE VIEW monitoring.pool_status AS
-- SELECT * FROM pgbouncer_pool_status();

-- Function: Reset query statistics
CREATE OR REPLACE FUNCTION monitoring.reset_query_stats()
RETURNS void AS $$
BEGIN
    PERFORM pg_stat_statements_reset();
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Function: Get query plan for a query ID
CREATE OR REPLACE FUNCTION monitoring.get_query_plan(p_queryid bigint)
RETURNS jsonb AS $$
DECLARE
    v_query text;
    v_plan jsonb;
BEGIN
    SELECT query INTO v_query FROM pg_stat_statements WHERE queryid = p_queryid;

    IF v_query IS NOT NULL THEN
        EXECUTE 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' || v_query INTO v_plan;
    END IF;

    RETURN v_plan;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Grant permissions
GRANT SELECT ON monitoring.slow_queries TO PUBLIC;
GRANT SELECT ON monitoring.table_bloat TO PUBLIC;
GRANT SELECT ON monitoring.index_usage TO PUBLIC;
GRANT SELECT ON monitoring.cache_hit_ratios TO PUBLIC;
GRANT SELECT ON monitoring.long_running_queries TO PUBLIC;
GRANT SELECT ON monitoring.blocking_queries TO PUBLIC;
GRANT SELECT ON monitoring.replication_status TO PUBLIC;
GRANT EXECUTE ON FUNCTION monitoring.reset_query_stats() TO PUBLIC;
GRANT EXECUTE ON FUNCTION monitoring.get_query_plan(bigint) TO PUBLIC;