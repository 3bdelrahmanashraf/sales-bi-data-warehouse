"""
Data Lineage Tracking for ETL Pipeline

Provides:
- Column-level lineage tracking
- Transformation mapping
- Impact analysis
- Lineage visualization data export
- OpenLineage compatible format
"""

import hashlib
import json
import uuid
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from typing import TYPE_CHECKING
import networkx as nx

if TYPE_CHECKING:
    import pandas as pd


class LineageEventType(Enum):
    """Types of lineage events."""
    SOURCE_READ = 'source_read'
    TRANSFORMATION = 'transformation'
    TARGET_WRITE = 'target_write'
    AGGREGATION = 'aggregation'
    JOIN = 'join'
    FILTER = 'filter'
    DEDUPLICATION = 'deduplication'
    ENRICHMENT = 'enrichment'
    SCD2_UPDATE = 'scd2_update'


@dataclass
class ColumnLineage:
    """Column-level lineage information."""
    source_column: str
    target_column: str
    transformation: str = 'direct'  # direct, rename, cast, expression, aggregation, lookup
    expression: Optional[str] = None
    source_table: str = ''
    target_table: str = ''
    confidence: float = 1.0  # 0-1 confidence in lineage


@dataclass
class TableLineage:
    """Table-level lineage information."""
    source_tables: List[str] = field(default_factory=list)
    target_table: str = ''
    transformation_type: LineageEventType = LineageEventType.TRANSFORMATION
    column_mappings: List[ColumnLineage] = field(default_factory=list)
    filters: List[str] = field(default_factory=list)
    join_conditions: List[str] = field(default_factory=list)
    aggregation: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)
    batch_id: str = ''
    pipeline_name: str = ''
    run_id: str = ''
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LineageEvent:
    """Individual lineage event for OpenLineage format."""
    event_type: LineageEventType
    event_time: datetime
    producer: str
    job_name: str
    job_namespace: str
    run_id: str
    inputs: List[Dict[str, Any]] = field(default_factory=list)
    outputs: List[Dict[str, Any]] = field(default_factory=list)
    facets: Dict[str, Any] = field(default_factory=dict)

    def to_openlineage(self) -> Dict[str, Any]:
        """Convert to OpenLineage JSON format."""
        return {
            'eventType': self.event_type.value,
            'eventTime': self.event_time.isoformat() + 'Z',
            'producer': self.producer,
            'job': {
                'namespace': self.job_namespace,
                'name': self.job_name
            },
            'run': {
                'runId': self.run_id
            },
            'inputs': self.inputs,
            'outputs': self.outputs,
            'facets': self.facets
        }


class LineageTracker:
    """Track data lineage across ETL pipeline."""

    def __init__(self, pipeline_name: str, namespace: str = 'etl'):
        self.pipeline_name = pipeline_name
        self.namespace = namespace
        self.run_id = str(uuid.uuid4())
        self.events: List[LineageEvent] = []
        self.table_lineage: List[TableLineage] = []
        self.column_graph = nx.DiGraph()
        self._current_batch_id: Optional[str] = None
        self._current_phase: Optional[str] = None
        self._source_schemas: Dict[str, Dict[str, str]] = {}  # table -> {col: type}
        self._target_schemas: Dict[str, Dict[str, str]] = {}

    def set_batch_context(self, batch_id: str, phase: str) -> None:
        """Set current batch and phase context."""
        self._current_batch_id = batch_id
        self._current_phase = phase

    def register_source_schema(self, table: str, schema: Dict[str, str]) -> None:
        """Register source table schema."""
        self._source_schemas[table] = schema
        for col, dtype in schema.items():
            node_id = f"{table}.{col}"
            self.column_graph.add_node(node_id, table=table, column=col, dtype=dtype, layer='source')

    def register_target_schema(self, table: str, schema: Dict[str, str]) -> None:
        """Register target table schema."""
        self._target_schemas[table] = schema
        for col, dtype in schema.items():
            node_id = f"{table}.{col}"
            self.column_graph.add_node(node_id, table=table, column=col, dtype=dtype, layer='target')

    def track_read(
        self,
        source_table: str,
        source_system: str,
        columns: List[str] = None,
        filter_condition: str = None,
        row_count: int = 0
    ) -> LineageEvent:
        """Track source data read."""
        event = LineageEvent(
            event_type=LineageEventType.SOURCE_READ,
            event_time=datetime.utcnow(),
            producer=f'{self.namespace}.{self.pipeline_name}',
            job_name=f'read_{source_table}',
            job_namespace=self.namespace,
            run_id=self.run_id,
            inputs=[{
                'namespace': source_system,
                'name': source_table,
                'facets': {
                    'schema': {
                        '_producer': f'{self.namespace}.{self.pipeline_name}',
                        '_schemaURL': f'urn:schema:{source_system}:{source_table}',
                        'fields': [
                            {'name': c, 'type': self._source_schemas.get(source_table, {}).get(c, 'unknown')}
                            for c in (columns or self._source_schemas.get(source_table, {}).keys())
                        ]
                    }
                }
            }],
            outputs=[],
            facets={
                'dataSource': {
                    '_producer': f'{self.namespace}.{self.pipeline_name}',
                    'name': source_system,
                    'uri': f'{source_system}://{source_table}'
                }
            }
        )

        if filter_condition:
            event.facets['filter'] = {'_producer': self.namespace, 'condition': filter_condition}

        self.events.append(event)
        return event

    def track_transformation(
        self,
        source_tables: List[str],
        target_table: str,
        column_mappings: List[ColumnLineage],
        transformation_type: LineageEventType = LineageEventType.TRANSFORMATION,
        filters: List[str] = None,
        join_conditions: List[str] = None,
        aggregation: str = None,
        row_count_in: int = 0,
        row_count_out: int = 0
    ) -> TableLineage:
        """Track data transformation."""
        # Create table lineage
        lineage = TableLineage(
            source_tables=source_tables,
            target_table=target_table,
            transformation_type=transformation_type,
            column_mappings=column_mappings,
            filters=filters or [],
            join_conditions=join_conditions or [],
            aggregation=aggregation,
            batch_id=self._current_batch_id or '',
            pipeline_name=self.pipeline_name,
            run_id=self.run_id,
            metadata={
                'row_count_in': row_count_in,
                'row_count_out': row_count_out,
                'phase': self._current_phase
            }
        )
        self.table_lineage.append(lineage)

        # Build column graph edges
        for mapping in column_mappings:
            source_node = f"{mapping.source_table}.{mapping.source_column}"
            target_node = f"{mapping.target_table}.{mapping.target_column}"
            self.column_graph.add_edge(
                source_node,
                target_node,
                transformation=mapping.transformation,
                expression=mapping.expression,
                confidence=mapping.confidence,
                batch_id=self._current_batch_id,
                phase=self._current_phase
            )

        # Create OpenLineage event
        inputs = []
        for src in source_tables:
            inputs.append({
                'namespace': self.namespace,
                'name': src,
                'facets': {
                    'schema': {
                        '_producer': self.namespace,
                        'fields': [
                            {'name': c, 'type': 'unknown'}
                            for c in self._source_schemas.get(src, {}).keys()
                        ]
                    }
                }
            })

        outputs = [{
            'namespace': self.namespace,
            'name': target_table,
            'facets': {
                'schema': {
                    '_producer': self.namespace,
                    'fields': [
                        {'name': c, 'type': 'unknown'}
                        for c in self._target_schemas.get(target_table, {}).keys()
                    ]
                },
                'columnLineage': {
                    '_producer': self.namespace,
                    'fields': {
                        m.target_column: {
                            'inputFields': [
                                {'namespace': self.namespace, 'name': m.source_table, 'field': m.source_column}
                            ],
                            'transformationType': m.transformation.upper(),
                            'transformationDescription': m.expression or f'{m.transformation} from {m.source_table}.{m.source_column}'
                        }
                        for m in column_mappings
                    }
                }
            }
        }]

        event = LineageEvent(
            event_type=transformation_type,
            event_time=datetime.utcnow(),
            producer=self.namespace,
            job_name=f'{transformation_type.value}_{target_table}',
            job_namespace=self.namespace,
            run_id=self.run_id,
            inputs=inputs,
            outputs=outputs,
            facets={
                'processing': {
                    '_producer': self.namespace,
                    'rowCountIn': row_count_in,
                    'rowCountOut': row_count_out
                }
            }
        )

        if filters:
            event.facets['filter'] = {'_producer': self.namespace, 'conditions': filters}
        if join_conditions:
            event.facets['join'] = {'_producer': self.namespace, 'conditions': join_conditions}
        if aggregation:
            event.facets['aggregation'] = {'_producer': self.namespace, 'expression': aggregation}

        self.events.append(event)
        return lineage

    def track_write(
        self,
        target_table: str,
        target_system: str,
        columns: List[str] = None,
        mode: str = 'append',
        row_count: int = 0
    ) -> LineageEvent:
        """Track target data write."""
        event = LineageEvent(
            event_type=LineageEventType.TARGET_WRITE,
            event_time=datetime.utcnow(),
            producer=self.namespace,
            job_name=f'write_{target_table}',
            job_namespace=self.namespace,
            run_id=self.run_id,
            inputs=[],
            outputs=[{
                'namespace': target_system,
                'name': target_table,
                'facets': {
                    'schema': {
                        '_producer': self.namespace,
                        'fields': [
                            {'name': c, 'type': self._target_schemas.get(target_table, {}).get(c, 'unknown')}
                            for c in (columns or self._target_schemas.get(target_table, {}).keys())
                        ]
                    },
                    'dataSink': {
                        '_producer': self.namespace,
                        'mode': mode
                    }
                }
            }],
            facets={
                'dataSink': {
                    '_producer': self.namespace,
                    'name': target_system,
                    'uri': f'{target_system}://{target_table}'
                }
            }
        )
        self.events.append(event)
        return event

    def get_column_lineage(
        self,
        target_table: str,
        target_column: str,
        upstream: bool = True,
        downstream: bool = True
    ) -> Dict[str, Any]:
        """Get column lineage graph."""
        node = f"{target_table}.{target_column}"
        if node not in self.column_graph:
            return {'error': f'Column {node} not found in lineage graph'}

        result = {
            'target': node,
            'upstream': [],
            'downstream': []
        }

        if upstream:
            # Get all ancestors
            ancestors = nx.ancestors(self.column_graph, node)
            for anc in ancestors:
                edge_data = self.column_graph.get_edge_data(anc, node) or {}
                result['upstream'].append({
                    'column': anc,
                    'transformation': edge_data.get('transformation', 'unknown'),
                    'expression': edge_data.get('expression'),
                    'confidence': edge_data.get('confidence', 1.0)
                })

        if downstream:
            # Get all descendants
            descendants = nx.descendants(self.column_graph, node)
            for desc in descendants:
                edge_data = self.column_graph.get_edge_data(node, desc) or {}
                result['downstream'].append({
                    'column': desc,
                    'transformation': edge_data.get('transformation', 'unknown'),
                    'expression': edge_data.get('expression'),
                    'confidence': edge_data.get('confidence', 1.0)
                })

        return result

    def get_table_lineage(self, table: str) -> Dict[str, Any]:
        """Get table-level lineage."""
        upstream_tables = set()
        downstream_tables = set()

        for lineage in self.table_lineage:
            if lineage.target_table == table:
                upstream_tables.update(lineage.source_tables)
            if table in lineage.source_tables:
                downstream_tables.add(lineage.target_table)

        return {
            'table': table,
            'upstream': list(upstream_tables),
            'downstream': list(downstream_tables),
            'transformations': [
                {
                    'type': l.transformation_type.value,
                    'source_tables': l.source_tables,
                    'filters': l.filters,
                    'joins': l.join_conditions,
                    'aggregation': l.aggregation,
                    'batch_id': l.batch_id,
                    'phase': l.metadata.get('phase')
                }
                for l in self.table_lineage
                if l.target_table == table or table in l.source_tables
            ]
        }

    def get_impact_analysis(self, source_table: str, source_column: str = None) -> Dict[str, Any]:
        """Analyze impact of changes to a source table/column."""
        if source_column:
            node = f"{source_table}.{source_column}"
            if node not in self.column_graph:
                return {'error': 'Column not found'}

            affected = list(nx.descendants(self.column_graph, node))
            return {
                'source': f'{source_table}.{source_column}',
                'affected_columns': affected,
                'affected_tables': list(set(c.split('.')[0] for c in affected)),
                'impact_count': len(affected)
            }
        else:
            # Table-level impact
            affected_tables = set()
            for lineage in self.table_lineage:
                if source_table in lineage.source_tables:
                    affected_tables.add(lineage.target_table)

            # Transitive closure
            all_affected = set(affected_tables)
            for t in affected_tables:
                sub_impact = self.get_impact_analysis(t)
                all_affected.update(sub_impact.get('affected_tables', []))

            return {
                'source_table': source_table,
                'directly_affected': list(affected_tables),
                'all_affected_tables': list(all_affected),
                'total_impact': len(all_affected)
            }

    def export_openlineage(self) -> List[Dict[str, Any]]:
        """Export all events in OpenLineage format."""
        return [event.to_openlineage() for event in self.events]

    def export_json(self) -> str:
        """Export lineage as JSON."""
        data = {
            'pipeline': self.pipeline_name,
            'namespace': self.namespace,
            'run_id': self.run_id,
            'events': [asdict(e) for e in self.events],
            'table_lineage': [asdict(l) for l in self.table_lineage],
            'exported_at': datetime.utcnow().isoformat()
        }
        return json.dumps(data, indent=2, default=str)

    def export_graphml(self, filepath: str) -> None:
        """Export column lineage graph as GraphML for visualization."""
        nx.write_graphml(self.column_graph, filepath)

    def get_statistics(self) -> Dict[str, Any]:
        """Get lineage statistics."""
        return {
            'pipeline': self.pipeline_name,
            'run_id': self.run_id,
            'total_events': len(self.events),
            'total_table_lineage': len(self.table_lineage),
            'column_graph_nodes': self.column_graph.number_of_nodes(),
            'column_graph_edges': self.column_graph.number_of_edges(),
            'source_tables': len(self._source_schemas),
            'target_tables': len(self._target_schemas),
            'events_by_type': {
                et.value: sum(1 for e in self.events if e.event_type == et)
                for et in LineageEventType
            }
        }


class LineageContextManager:
    """Context manager for lineage tracking."""

    def __init__(self, tracker: LineageTracker):
        self.tracker = tracker

    def track_read(self, **kwargs):
        return self.tracker.track_read(**kwargs)

    def track_transformation(self, **kwargs):
        return self.tracker.track_transformation(**kwargs)

    def track_write(self, **kwargs):
        return self.tracker.track_write(**kwargs)


@contextmanager
def lineage_context(pipeline_name: str, namespace: str = 'etl') -> LineageContextManager:
    """Create a lineage tracking context."""
    tracker = LineageTracker(pipeline_name, namespace)
    try:
        yield LineageContextManager(tracker)
    finally:
        pass  # Tracker available for export


def create_column_mapping(
    source_table: str,
    source_column: str,
    target_table: str,
    target_column: str,
    transformation: str = 'direct',
    expression: str = None
) -> ColumnLineage:
    """Helper to create column lineage mapping."""
    return ColumnLineage(
        source_table=source_table,
        source_column=source_column,
        target_table=target_table,
        target_column=target_column,
        transformation=transformation,
        expression=expression
    )


# Common transformation types
TRANSFORMATION_TYPES = {
    'direct': 'Direct copy',
    'rename': 'Column rename',
    'cast': 'Type cast',
    'expression': 'SQL expression',
    'aggregation': 'Aggregation (sum, avg, etc.)',
    'lookup': 'Lookup/join',
    'derivation': 'Derived column',
    'masking': 'Data masking',
    'hashing': 'Hashing/anonymization'
}