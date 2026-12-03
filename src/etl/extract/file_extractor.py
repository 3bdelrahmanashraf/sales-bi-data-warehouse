"""
File Extractor - Extracts data from flat files (CSV, Parquet, Excel)
"""

import os
import glob
import logging
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Any, Iterator
from dataclasses import dataclass

import pandas as pd

from .base_extractor import BaseExtractor, ExtractionResult

logger = logging.getLogger(__name__)


@dataclass
class FileSpec:
    """Specification for a flat file to extract."""
    name: str
    pattern: str
    format: str  # csv, parquet, excel
    delimiter: str = ','
    encoding: str = 'utf-8'
    has_header: bool = True
    sheet_name: Optional[str] = None  # For Excel
    refresh_frequency: str = 'daily'
    sla_hours: int = 1


class FileExtractor(BaseExtractor):
    """Extractor for flat files (CSV, Parquet, Excel)."""

    def __init__(self, config: Dict[str, Any], **kwargs):
        super().__init__("flat_files", config, **kwargs)
        self.base_path = config.get('base_path', './data/raw')
        self.file_specs = [FileSpec(**f) for f in config.get('files', [])]

    def get_connection_config(self) -> Dict[str, Any]:
        return {
            'type': 'file_system',
            'base_path': self.base_path
        }

    def get_tables_to_extract(self) -> List[str]:
        return [spec.name for spec in self.file_specs]

    def get_incremental_column(self, table_name: str) -> Optional[str]:
        # File extracts typically don't have incremental columns
        # We track by file modification time
        return None

    def get_file_spec(self, table_name: str) -> Optional[FileSpec]:
        """Get file specification by name."""
        for spec in self.file_specs:
            if spec.name == table_name:
                return spec
        return None

    def get_latest_file(self, pattern: str) -> Optional[str]:
        """Find the latest file matching pattern."""
        search_path = os.path.join(self.base_path, pattern)
        files = glob.glob(search_path)
        if not files:
            return None
        return max(files, key=os.path.getmtime)

    def get_file_hash(self, file_path: str) -> str:
        """Calculate MD5 hash of file for change detection."""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def read_file(self, file_path: str, spec: FileSpec) -> pd.DataFrame:
        """Read file based on format."""
        fmt = spec.format.lower()

        if fmt == 'csv':
            return pd.read_csv(
                file_path,
                delimiter=spec.delimiter,
                encoding=spec.encoding,
                header=0 if spec.has_header else None,
                dtype=str  # Read all as string initially
            )
        elif fmt == 'parquet':
            return pd.read_parquet(file_path)
        elif fmt in ('excel', 'xlsx', 'xls'):
            return pd.read_excel(
                file_path,
                sheet_name=spec.sheet_name or 0,
                header=0 if spec.has_header else None,
                dtype=str
            )
        else:
            raise ValueError(f"Unsupported format: {spec.format}")

    def extract_table(
        self,
        table_name: str,
        incremental: bool = False,
        last_max_value: Optional[Any] = None
    ) -> Iterator[pd.DataFrame]:
        """
        Extract a file-based table.

        For files, incremental means only process files modified since last run.
        """
        spec = self.get_file_spec(table_name)
        if not spec:
            raise ValueError(f"No file spec found for {table_name}")

        latest_file = self.get_latest_file(spec.pattern)
        if not latest_file:
            logger.warning(f"No file found matching pattern: {spec.pattern}")
            return

        logger.info(f"Processing file: {latest_file}")

        # Check if file has changed (for incremental)
        if incremental:
            file_hash = self.get_file_hash(latest_file)
            last_hash = self.config.get('_file_hashes', {}).get(table_name)
            if file_hash == last_hash:
                logger.info(f"File {latest_file} unchanged, skipping")
                return

        # Read file
        df = self.read_file(latest_file, spec)

        # Add metadata
        df['_loaded_at'] = datetime.utcnow()
        df['_source_system'] = self.source_name
        df['_batch_id'] = self.batch_id
        df['_source_file'] = os.path.basename(latest_file)
        df['_file_hash'] = self.get_file_hash(latest_file)

        # Store hash for incremental tracking
        if '_file_hashes' not in self.config:
            self.config['_file_hashes'] = {}
        self.config['_file_hashes'][table_name] = self.get_file_hash(latest_file)

        logger.info(f"Read {len(df)} records from {latest_file}")

        # Yield in batches
        for i in range(0, len(df), self.batch_size):
            yield df.iloc[i:i + self.batch_size]

    def extract_all(
        self,
        incremental: bool = False,
        last_max_values: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Extract all configured files."""
        results = {}
        tables = self.get_tables_to_extract()
        last_max_values = last_max_values or {}

        for table_name in tables:
            started_at = datetime.utcnow()
            self.new_batch()
            total_records = 0
            success = True
            error_message = None

            try:
                for batch_df in self.extract_table(table_name, incremental, last_max_values.get(table_name)):
                    total_records += len(batch_df)
                    # Batch yielded for downstream processing

            except Exception as e:
                success = False
                error_message = str(e)
                logger.error(f"Extraction failed for {table_name}: {e}")

            from .base_extractor import ExtractionResult
            from datetime import datetime

            completed_at = datetime.utcnow()
            results[table_name] = ExtractionResult(
                source_name=self.source_name,
                table_name=table_name,
                records_extracted=total_records,
                batch_id=self.batch_id,
                started_at=started_at,
                completed_at=completed_at,
                success=success,
                error_message=error_message,
                metadata={'incremental': incremental}
            )

        return results


class FileExtractorFactory:
    """Factory for creating file extractor instances."""

    @staticmethod
    def create(config: Dict[str, Any], **kwargs) -> 'FileExtractor':
        return FileExtractor(config, **kwargs)