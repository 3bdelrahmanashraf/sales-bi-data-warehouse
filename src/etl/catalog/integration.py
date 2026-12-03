"""
Data Catalog Integration and Metadata Management

Provides:
- Data catalog integration (OpenMetadata, DataHub, Amundsen, custom)
- Metadata harvesting from databases, dbt, Airflow
- Data lineage publishing
- Data quality metrics publishing
- Business glossary integration
- Data discovery and search
"""

import hashlib
import json
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Callable, Iterator, Union
import logging

from ..monitoring.logging_config import get_logger
from ..monitoring.metrics import get_metrics

logger = get_logger(__name__)


class CatalogProvider(Enum):
    """Supported data catalog providers."""
    OPENMETADATA = 'openmetadata'
    DATAHUB = 'datahub'
    AMUNDSEN = 'amundsen'
    ATLAS = 'atlas'
    CUSTOM = 'custom'


class EntityType(Enum):
    """Metadata entity types."""
    TABLE = 'table'
    VIEW = 'view'
    COLUMN = 'column'
    DATABASE = 'database'
    SCHEMA = 'schema'
    PIPELINE = 'pipeline'
    TASK = 'task'
    DASHBOARD = 'dashboard'
    CHART = 'chart'
    ML_MODEL = 'ml_model'
    GLOSSARY_TERM = 'glossary_term'
    TAG = 'tag'
    OWNER = 'owner'
    TIER = 'tier'


class EntityStatus(Enum):
    """Entity status."""
    ACTIVE = 'active'
    DEPRECATED = 'deprecated'
    DELETED = 'deleted'
    DRAFT = 'draft'


@dataclass
class ColumnMetadata:
    """Column-level metadata."""
    name: str
    data_type: str
    description: str = ''
    nullable: bool = True
    is_primary_key: bool = False
    is_foreign_key: bool = False
    foreign_key_table: str = ''
    foreign_key_column: str = ''
    ordinal_position: int = 0
    default_value: str = ''
    tags: List[str] = field(default_factory=list)
    pii: bool = False
    pii_type: str = ''
    constraints: List[str] = field(default_factory=list)
    statistics: Dict[str, Any] = field(default_factory=dict)  # min, max, null_count, distinct_count
    sample_values: List[str] = field(default_factory=list)
    lineage: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TableMetadata:
    """Table-level metadata."""
    name: str
    schema: str
    database: str
    description: str = ''
    table_type: str = 'TABLE'  # TABLE, VIEW, MATERIALIZED_VIEW
    owner: str = ''
    tags: List[str] = field(default_factory=list)
    tier: str = ''  # bronze, silver, gold
    columns: List[ColumnMetadata] = field(default_factory=list)
    primary_keys: List[str] = field(default_factory=list)
    foreign_keys: List[Dict[str, str]] = field(default_factory=list)
    indexes: List[Dict[str, Any]] = field(default_factory=list)
    partitions: List[Dict[str, Any]] = field(default_factory=list)
    row_count: int = 0
    size_bytes: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_analyzed: Optional[datetime] = None
    last_accessed: Optional[datetime] = None
    retention_days: int = 0
    status: EntityStatus = EntityStatus.ACTIVE
    tags_dict: Dict[str, str] = field(default_factory=dict)
    custom_properties: Dict[str, Any] = field(default_factory=dict)

    @property
    def fqn(self) -> str:
        """Fully qualified name."""
        return f"{self.database}.{self.schema}.{self.name}"

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data['columns'] = [asdict(c) for c in self.columns]
        data['fqn'] = self.fqn
        return data


@dataclass
class PipelineMetadata:
    """Pipeline/Task metadata."""
    name: str
    namespace: str
    description: str = ''
    owner: str = ''
    schedule: str = ''  # cron expression
    tags: List[str] = field(default_factory=list)
    tasks: List[Dict[str, Any]] = field(default_factory=list)
    upstream_pipelines: List[str] = field(default_factory=list)
    downstream_pipelines: List[str] = field(default_factory=list)
    source_tables: List[str] = field(default_factory=list)
    target_tables: List[str] = field(default_factory=list)
    status: str = 'active'  # active, paused, deprecated
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    average_duration: float = 0.0
    success_rate: float = 1.0
    tags_dict: Dict[str, str] = field(default_factory=dict)


@dataclass
class GlossaryTerm:
    """Business glossary term."""
    name: str
    description: str
    domain: str = ''
    owner: str = ''
    related_terms: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    synonyms: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    status: EntityStatus = EntityStatus.ACTIVE
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


class MetadataHarvester(ABC):
    """Abstract base for metadata harvesting."""

    @abstractmethod
    def harvest_databases(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def harvest_schemas(self, database: str) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def harvest_tables(self, database: str, schema: str) -> List[TableMetadata]:
        pass

    @abstractmethod
    def harvest_columns(self, table_fqn: str) -> List[ColumnMetadata]:
        pass

    @abstractmethod
    def harvest_lineage(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def harvest_pipelines(self) -> List[PipelineMetadata]:
        pass

    @abstractmethod
    def test_connection(self) -> bool:
        pass


class DatabaseMetadataHarvester(MetadataHarvester):
    """Harvest metadata from PostgreSQL database."""

    def __init__(self, connection_config: Dict[str, Any]):
        self.connection_config = connection_config
        self._conn = None

    def _get_connection(self):
        import psycopg2
        import psycopg2.extras
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self.connection_config)
        return self._conn

    def test_connection(self) -> bool:
        try:
            conn = self._get_connection()
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
            return True
        except Exception:
            return False

    def harvest_databases(self) -> List[Dict[str, Any]]:
        query = """
            SELECT datname as name,
                   pg_size_pretty(pg_database_size(datname)) as size,
                   datcollate as collation,
                   datctype as ctype
            FROM pg_database
            WHERE datistemplate = false
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query)
            return cur.fetchall()

    def harvest_schemas(self, database: str) -> List[Dict[str, Any]]:
        query = """
            SELECT schema_name as name,
                   schema_owner as owner,
                   obj_description(n.oid) as description
            FROM information_schema.schemata s
            JOIN pg_namespace n ON n.nspname = s.schema_name
            WHERE schema_name NOT IN ('information_schema', 'pg_catalog', 'pg_toast')
        """
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query)
            return cur.fetchall()

    def harvest_tables(self, database: str, schema: str) -> List[TableMetadata]:
        """Harvest table metadata from database."""
        tables_query = """
            SELECT
                t.table_name as name,
                t.table_type,
                obj_description(c.oid) as description,
                pg_size_pretty(pg_total_relation_size(c.oid)) as size,
                c.reltuples::bigint as row_count,
                c.relowner::regrole as owner,
                c.relcreated as created_at,
                c.relchanged as updated_at
            FROM information_schema.tables t
            JOIN pg_class c ON c.relname = t.table_name
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE t.table_schema = %s
            AND t.table_type IN ('BASE TABLE', 'VIEW', 'MATERIALIZED VIEW')
            AND n.nspname = %s
        """

        tables = []
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(tables_query, (schema, schema))
            for row in cur.fetchall():
                # Get columns for this table
                columns = self.harvest_columns(f"{database}.{schema}.{row['name']}")

                # Get primary keys
                pk_query = """
                    SELECT a.attname
                    FROM pg_index i
                    JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
                    WHERE i.indrelid = (SELECT oid FROM pg_class WHERE relname = %s AND relnamespace = (SELECT oid FROM pg_namespace WHERE nspname = %s))
                    AND i.indisprimary
                """
                cur.execute(pk_query, (row['name'], schema))
                pks = [r['attname'] for r in cur.fetchall()]

                # Get foreign keys
                fk_query = """
                    SELECT
                        kcu.column_name,
                        ccu.table_schema as foreign_schema,
                        ccu.table_name as foreign_table,
                        ccu.column_name as foreign_column
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu ON tc.constraint_name = kcu.constraint_name
                    JOIN information_schema.constraint_column_usage ccu ON tc.constraint_name = ccu.constraint_name
                    WHERE tc.constraint_type = 'FOREIGN KEY'
                    AND tc.table_schema = %s
                    AND tc.table_name = %s
                """
                cur.execute(fk_query, (schema, row['name']))
                fks = cur.fetchall()

                # Get indexes
                idx_query = """
                    SELECT
                        indexname,
                        indexdef
                    FROM pg_indexes
                    WHERE schemaname = %s
                    AND tablename = %s
                """
                cur.execute(idx_query, (schema, row['name']))
                indexes = cur.fetchall()

                table = TableMetadata(
                    name=row['name'],
                    schema=schema,
                    database=database,
                    description=row['description'] or '',
                    table_type=row['table_type'],
                    owner=row['owner'] or '',
                    columns=columns,
                    primary_keys=pks,
                    foreign_keys=[dict(fk) for fk in fks],
                    indexes=[dict(idx) for idx in indexes],
                    row_count=row['row_count'] or 0,
                    size_bytes=0,  # Would need parsing
                    status=EntityStatus.ACTIVE
                )
                tables.append(table)

        return tables

    def harvest_columns(self, table_fqn: str) -> List[ColumnMetadata]:
        """Harvest column metadata for a table."""
        parts = table_fqn.split('.')
        if len(parts) != 3:
            return []

        database, schema, table = parts

        query = """
            SELECT
                column_name as name,
                data_type,
                is_nullable,
                column_default,
                ordinal_position,
                character_maximum_length,
                numeric_precision,
                numeric_scale,
                col_description(pgc.oid, ordinal_position) as description
            FROM information_schema.columns c
            JOIN pg_class pgc ON pgc.relname = c.table_name
            JOIN pg_namespace pgn ON pgn.oid = pgc.relnamespace
            WHERE c.table_schema = %s
            AND c.table_name = %s
            ORDER BY ordinal_position
        """

        columns = []
        with self._get_connection().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (schema, table))
            for row in cur.fetchall():
                # Map data types
                dtype = row['data_type']
                if dtype in ('character varying', 'varchar'):
                    dtype = 'string'
                elif dtype in ('integer', 'bigint', 'smallint'):
                    dtype = 'integer'
                elif dtype in ('numeric', 'decimal'):
                    dtype = 'decimal'
                elif dtype in ('boolean',):
                    dtype = 'boolean'
                elif dtype in ('timestamp without time zone', 'timestamp with time zone'):
                    dtype = 'timestamp'
                elif dtype in ('date',):
                    dtype = 'date'

                col = ColumnMetadata(
                    name=row['name'],
                    data_type=dtype,
                    description=row['description'] or '',
                    nullable=row['is_nullable'] == 'YES',
                    default_value=row['column_default'] or '',
                    ordinal_position=row['ordinal_position'],
                    tags=[]
                )
                columns.append(col)

        return columns

    def harvest_lineage(self) -> List[Dict[str, Any]]:
        """Harvest lineage from database (views, foreign keys)."""
        # This would analyze views, foreign keys, etc.
        return []

    def harvest_pipelines(self) -> List[PipelineMetadata]:
        """Harvest pipeline metadata (would integrate with Airflow)."""
        return []


class DBTHarvester(MetadataHarvester):
    """Harvest metadata from dbt project."""

    def __init__(self, project_dir: str, profiles_dir: str = None):
        self.project_dir = project_dir
        self.profiles_dir = profiles_dir
        self._manifest = None
        self._catalog = None

    def _load_manifest(self):
        """Load dbt manifest.json"""
        import os
        manifest_path = os.path.join(self.project_dir, 'target', 'manifest.json')
        if os.path.exists(manifest_path):
            with open(manifest_path) as f:
                self._manifest = json.load(f)

    def _load_catalog(self):
        """Load dbt catalog.json"""
        import os
        catalog_path = os.path.join(self.project_dir, 'target', 'catalog.json')
        if os.path.exists(catalog_path):
            with open(catalog_path) as f:
                self._catalog = json.load(f)

    def test_connection(self) -> bool:
        import os
        return os.path.exists(os.path.join(self.project_dir, 'dbt_project.yml'))

    def harvest_databases(self) -> List[Dict[str, Any]]:
        return []

    def harvest_schemas(self, database: str) -> List[Dict[str, Any]]:
        return []

    def harvest_tables(self, database: str, schema: str) -> List[TableMetadata]:
        if not self._manifest:
            self._load_manifest()

        tables = []
        if not self._manifest:
            return tables

        nodes = self._manifest.get('nodes', {})
        for node_id, node in nodes.items():
            if node.get('resource_type') in ('model', 'seed', 'snapshot'):
                if node.get('database') == database and node.get('schema') == schema:
                    cols = []
                    for col_name, col_info in node.get('columns', {}).items():
                        columns_info = self._catalog.get('nodes', {}).get(node_id, {}).get('columns', {}) if self._catalog else {}
                        col_stats = columns_info.get(col_name, {})

                        col = ColumnMetadata(
                            name=col_name,
                            data_type=col_info.get('data_type', 'unknown'),
                            description=col_info.get('description', ''),
                            nullable=not col_info.get('not_null', False),
                            is_primary_key=col_name in node.get('primary_key', []),
                            statistics=col_stats
                        )
                        cols.append(col)

                    table = TableMetadata(
                        name=node['name'],
                        schema=node['schema'],
                        database=node['database'],
                        description=node.get('description', ''),
                        table_type='TABLE' if node['resource_type'] == 'model' else node['resource_type'].upper(),
                        owner=node.get('config', {}).get('owner', ''),
                        tags=node.get('tags', []),
                        columns=cols,
                        primary_keys=node.get('primary_key', []),
                        custom_properties={
                            'materialized': node.get('config', {}).get('materialized'),
                            'dbt_node_id': node_id,
                            'depends_on': node.get('depends_on', {}).get('nodes', [])
                        }
                    )
                    tables.append(table)

        return tables

    def harvest_columns(self, table_fqn: str) -> List[ColumnMetadata]:
        return []

    def harvest_lineage(self) -> List[Dict[str, Any]]:
        """Harvest lineage from dbt manifest."""
        if not self._manifest:
            self._load_manifest()

        lineage = []
        if self._manifest:
            nodes = self._manifest.get('nodes', {})
            for node_id, node in nodes.items():
                if node.get('resource_type') == 'model':
                    for dep in node.get('depends_on', {}).get('nodes', []):
                        lineage.append({
                            'source': dep,
                            'target': node_id,
                            'type': 'dbt_dependency',
                            'relationship_type': 'transformation'
                        })
        return lineage

    def harvest_pipelines(self) -> List[PipelineMetadata]:
        return []

    def test_connection(self) -> bool:
        import os
        return os.path.exists(os.path.join(self.project_dir, 'dbt_project.yml'))


class AirflowHarvester(MetadataHarvester):
    """Harvest metadata from Airflow."""

    def __init__(self, airflow_url: str, username: str = None, password: str = None):
        self.airflow_url = airflow_url.rstrip('/')
        self.username = username
        self.password = password
        self._session = None

    def _get_session(self):
        import requests
        if self._session is None:
            self._session = requests.Session()
            if self.username and self.password:
                self._session.auth = (self.username, self.password)
        return self._session

    def test_connection(self) -> bool:
        try:
            session = self._get_session()
            response = session.get(f"{self.airflow_url}/api/v1/health", timeout=10)
            return response.status_code == 200
        except Exception:
            return False

    def harvest_pipelines(self) -> List[PipelineMetadata]:
        """Harvest DAG metadata from Airflow."""
        session = self._get_session()
        pipelines = []

        try:
            # Get all DAGs
            response = session.get(f"{self.airflow_url}/api/v1/dags", timeout=30)
            dags = response.json().get('dags', [])

            for dag in dags:
                # Get tasks for this DAG
                tasks_resp = session.get(f"{self.airflow_url}/api/v1/dags/{dag['dag_id']}/tasks", timeout=30)
                tasks = tasks_resp.json().get('tasks', [])

                task_list = []
                for task in tasks:
                    task_list.append({
                        'task_id': task['task_id'],
                        'operator': task['operator'],
                        'description': task.get('description', ''),
                        'downstream': task.get('downstream_task_ids', []),
                        'upstream': task.get('upstream_task_ids', [])
                    })

                pipeline = PipelineMetadata(
                    name=dag['dag_id'],
                    namespace='airflow',
                    description=dag.get('description', ''),
                    owner=dag.get('owners', [{}])[0].get('username', '') if dag.get('owners') else '',
                    schedule=dag.get('timetable_description', dag.get('schedule_interval', '')),
                    tags=dag.get('tags', []),
                    tasks=task_list,
                    status='active' if not dag.get('is_paused') else 'paused',
                    last_run=dag.get('last_run_date'),
                    next_run=dag.get('next_run_date')
                )
                pipelines.append(pipeline)

        except Exception as e:
            logger.error(f"Failed to harvest Airflow pipelines: {e}")

        return pipelines

    def harvest_databases(self) -> List[Dict[str, Any]]:
        return []

    def harvest_schemas(self, database: str) -> List[Dict[str, Any]]:
        return []

    def harvest_tables(self, database: str, schema: str) -> List[TableMetadata]:
        return []

    def harvest_columns(self, table_fqn: str) -> List[ColumnMetadata]:
        return []

    def harvest_lineage(self) -> List[Dict[str, Any]]:
        return []

    def test_connection(self) -> bool:
        return self.test_connection()


class CatalogClient(ABC):
    """Abstract catalog client for publishing metadata."""

    @abstractmethod
    def create_table(self, table: TableMetadata) -> bool:
        pass

    @abstractmethod
    def update_table(self, table: TableMetadata) -> bool:
        pass

    @abstractmethod
    def delete_table(self, fqn: str) -> bool:
        pass

    @abstractmethod
    def create_pipeline(self, pipeline: PipelineMetadata) -> bool:
        pass

    @abstractmethod
    def create_glossary_term(self, term: GlossaryTerm) -> bool:
        pass

    @abstractmethod
    def add_lineage(self, lineage: List[Dict]) -> bool:
        pass

    @abstractmethod
    def add_tags(self, fqn: str, tags: List[str]) -> bool:
        pass

    @abstractmethod
    def search(self, query: str, entity_types: List[EntityType] = None) -> List[Dict]:
        pass


class OpenMetadataClient(CatalogClient):
    """OpenMetadata REST API client."""

    def __init__(self, host: str, jwt_token: str = None, username: str = None, password: str = None):
        import requests
        self.host = host.rstrip('/')
        self.session = requests.Session()
        self.session.headers.update({'Content-Type': 'application/json'})

        if jwt_token:
            self.session.headers.update({'Authorization': f'Bearer {jwt_token}'})
        elif username and password:
            # Get JWT token
            auth_resp = self.session.post(
                f"{self.host}/api/v1/users/login",
                json={"username": username, "password": password}
            )
            if auth_resp.status_code == 200:
                token = auth_resp.json().get('accessToken')
                self.session.headers.update({'Authorization': f'Bearer {token}'})

    def _post(self, endpoint: str, data: Dict) -> bool:
        try:
            resp = self.session.post(f"{self.host}/api/v1{endpoint}", json=data, timeout=30)
            return resp.status_code in (200, 201)
        except Exception as e:
            logger.error(f"OpenMetadata API error: {e}")
            return False

    def _put(self, endpoint: str, data: Dict) -> bool:
        try:
            resp = self.session.put(f"{self.host}/api/v1{endpoint}", json=data, timeout=30)
            return resp.status_code in (200, 201)
        except Exception as e:
            logger.error(f"OpenMetadata API error: {e}")
            return False

    def create_table(self, table: TableMetadata) -> bool:
        data = {
            "name": table.name,
            "displayName": table.name,
            "description": table.description,
            "tableType": table.table_type,
            "databaseSchema": {
                "name": table.schema,
                "database": {"name": table.database}
            },
            "columns": [
                {
                    "name": col.name,
                    "description": col.description,
                    "dataType": col.data_type.upper(),
                    "isPrimary": col.is_primary_key,
                    "isNullable": col.nullable,
                    "tags": [{"label": tag} for tag in col.tags]
                }
                for col in table.columns
            ],
            "tags": [{"label": tag} for tag in table.tags]
        }
        return self._post("/tables", data)

    def update_table(self, table: TableMetadata) -> bool:
        return self._put(f"/tables/{table.fqn}", {"description": table.description, "tags": [{"label": tag} for tag in table.tags]})

    def delete_table(self, fqn: str) -> bool:
        try:
            resp = self.session.delete(f"{self.host}/api/v1/tables/{fqn}", timeout=30)
            return resp.status_code in (200, 204)
        except Exception as e:
            logger.error(f"OpenMetadata delete error: {e}")
            return False

    def create_pipeline(self, pipeline: PipelineMetadata) -> bool:
        data = {
            "name": pipeline.name,
            "displayName": pipeline.name,
            "description": pipeline.description,
            "service": {"name": "airflow"},
            "tasks": [
                {
                    "name": task['task_id'],
                    "description": task.get('description', ''),
                    "downstreamTasks": task.get('downstream', [])
                }
                for task in pipeline.tasks
            ]
        }
        return self._post("/pipelines", data)

    def create_glossary_term(self, term: GlossaryTerm) -> bool:
        data = {
            "name": term.name,
            "description": term.description,
            "domain": term.domain,
            "relatedTerms": [{"name": rt} for rt in term.related_terms]
        }
        return self._post("/glossary/terms", data)

    def add_lineage(self, lineage: List[Dict]) -> bool:
        # OpenMetadata uses lineage API
        return True  # Simplified

    def add_tags(self, fqn: str, tags: List[str]) -> bool:
        return self._put(f"/tables/{fqn}/tags", {"tags": [{"label": tag} for tag in tags]})

    def search(self, query: str, entity_types: List[EntityType] = None) -> List[Dict]:
        params = {"q": query}
        if entity_types:
            params["entityTypes"] = [et.value for et in entity_types]
        try:
            resp = self.session.get(f"{self.host}/api/v1/search", params=params, timeout=30)
            return resp.json().get('data', [])
        except Exception as e:
            logger.error(f"OpenMetadata search error: {e}")
            return []


class DataHubClient(CatalogClient):
    """DataHub REST API client (simplified)."""

    def __init__(self, host: str, token: str = None):
        import requests
        self.host = host.rstrip('/')
        self.session = requests.Session()
        self.session.headers.update({'Content-Type': 'application/json'})
        if token:
            self.session.headers.update({'Authorization': f'Bearer {token}'})

    def create_table(self, table: TableMetadata) -> bool:
        # DataHub uses GraphQL or REST
        return True  # Simplified

    def update_table(self, table: TableMetadata) -> bool:
        return True

    def delete_table(self, fqn: str) -> bool:
        return True

    def create_pipeline(self, pipeline: PipelineMetadata) -> bool:
        return True

    def create_glossary_term(self, term: GlossaryTerm) -> bool:
        return True

    def add_lineage(self, lineage: List[Dict]) -> bool:
        return True

    def add_tags(self, fqn: str, tags: List[str]) -> bool:
        return True

    def search(self, query: str, entity_types: List[EntityType] = None) -> List[Dict]:
        return []


class CatalogManager:
    """Manage multiple catalog integrations."""

    def __init__(self):
        self.clients: Dict[str, CatalogClient] = {}
        self.harvesters: Dict[str, MetadataHarvester] = {}
        self._lock = threading.Lock()

    def register_client(self, name: str, client: CatalogClient):
        with self._lock:
            self.clients[name] = client

    def register_harvester(self, name: str, harvester: MetadataHarvester):
        with self._lock:
            self.harvesters[name] = harvester

    def harvest_all(self) -> Dict[str, List]:
        """Harvest metadata from all registered sources."""
        results = {
            'tables': [],
            'pipelines': [],
            'lineage': [],
            'glossary': []
        }

        for name, harvester in self.harvesters.items():
            try:
                logger.info(f"Harvesting from {name}...")
                if hasattr(harvester, 'harvest_tables'):
                    # Would need database/schema context
                    pass
                if hasattr(harvester, 'harvest_pipelines'):
                    results['pipelines'].extend(harvester.harvest_pipelines())
                if hasattr(harvester, 'harvest_lineage'):
                    results['lineage'].extend(harvester.harvest_lineage())
            except Exception as e:
                logger.error(f"Harvesting failed for {name}: {e}")

        return results

    def publish_all(self, tables: List[TableMetadata], pipelines: List[PipelineMetadata], lineage: List[Dict]) -> Dict[str, bool]:
        """Publish metadata to all registered catalogs."""
        results = {}

        for name, client in self.clients.items():
            try:
                logger.info(f"Publishing to {name}...")
                success = True

                for table in tables:
                    if not client.create_table(table):
                        success = False

                for pipeline in pipelines:
                    if not client.create_pipeline(pipeline):
                        success = False

                if lineage:
                    if not client.add_lineage(lineage):
                        success = False

                results[name] = success
            except Exception as e:
                logger.error(f"Publishing to {name} failed: {e}")
                results[name] = False

        return results

    def search_all(self, query: str, entity_types: List[EntityType] = None) -> Dict[str, List[Dict]]:
        """Search across all catalogs."""
        results = {}
        for name, client in self.clients.items():
            try:
                results[name] = client.search(query, entity_types)
            except Exception as e:
                logger.error(f"Search failed for {name}: {e}")
                results[name] = []
        return results


# Convenience functions
def create_column_metadata(
    name: str,
    data_type: str,
    description: str = '',
    nullable: bool = True,
    is_pk: bool = False,
    tags: List[str] = None
) -> ColumnMetadata:
    return ColumnMetadata(
        name=name,
        data_type=data_type,
        description=description,
        nullable=nullable,
        is_primary_key=is_pk,
        tags=tags or []
    )


def create_table_metadata(
    name: str,
    schema: str,
    database: str,
    columns: List[ColumnMetadata],
    description: str = '',
    owner: str = '',
    primary_keys: List[str] = None,
    tags: List[str] = None,
    tier: str = ''
) -> TableMetadata:
    return TableMetadata(
        name=name,
        schema=schema,
        database=database,
        description=description,
        owner=owner,
        columns=columns,
        primary_keys=primary_keys or [],
        tags=tags or [],
        tier=tier
    )


def create_glossary_term(
    name: str,
    description: str,
    domain: str = '',
    owner: str = '',
    related_terms: List[str] = None,
    synonyms: List[str] = None
) -> GlossaryTerm:
    return GlossaryTerm(
        name=name,
        description=description,
        domain=domain,
        owner=owner,
        related_terms=related_terms or [],
        synonyms=synonyms or []
    )