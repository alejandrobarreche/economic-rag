"""Almacén DuckDB (``data/warehouse.duckdb``) con observaciones, documentos y catálogos."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from memoria.config import Settings
from memoria.contracts import Catalog, Document, SourceRecord

OBSERVATIONS_DDL = """
CREATE TABLE observations (
    source_id VARCHAR NOT NULL,
    series_code VARCHAR NOT NULL,
    indicator_id VARCHAR NOT NULL,
    territory VARCHAR NOT NULL,
    period VARCHAR NOT NULL,
    frequency VARCHAR NOT NULL,
    year INTEGER NOT NULL,
    value DOUBLE NOT NULL,
    unit VARCHAR NOT NULL,
    measure VARCHAR NOT NULL,
    price_basis VARCHAR NOT NULL,
    base_year INTEGER,
    currency VARCHAR,
    downloaded_at DATE NOT NULL,
    notes VARCHAR
)
"""

OBSERVATION_COLUMNS = (
    "source_id, series_code, indicator_id, territory, period, frequency, year, value, unit, "
    "measure, price_basis, base_year, currency, downloaded_at, notes"
)

DOCUMENTS_DDL = """
CREATE TABLE documents (
    doc_id VARCHAR PRIMARY KEY,
    source_id VARCHAR NOT NULL,
    title VARCHAR,
    published DATE,
    author VARCHAR,
    language VARCHAR,
    episodes VARCHAR[],
    period_start INTEGER,
    period_end INTEGER,
    pages INTEGER,
    n_chars INTEGER
)
"""

SOURCES_DDL = """
CREATE TABLE sources (
    id VARCHAR PRIMARY KEY, title VARCHAR, publisher VARCHAR, kind VARCHAR, format VARCHAR,
    origin VARCHAR, url VARCHAR, license VARCHAR, downloaded_at DATE, status VARCHAR,
    coverage JSON, notes VARCHAR
)
"""

INDICATORS_DDL = """
CREATE TABLE indicators (
    id VARCHAR PRIMARY KEY, name_es VARCHAR, measure VARCHAR, price_basis VARCHAR, unit VARCHAR,
    base_year INTEGER, aggregation VARCHAR, weight_indicator VARCHAR
)
"""

TERRITORIES_DDL = """
CREATE TABLE territories (
    code VARCHAR PRIMARY KEY, name_es VARCHAR, type VARCHAR, members VARCHAR[],
    source_codes JSON
)
"""


class WarehouseNotFoundError(FileNotFoundError):
    """No se ha construido el almacén todavía."""


def connect(settings: Settings, *, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Conexión al almacén. En lectura, error claro si no existe."""
    path = settings.paths.warehouse
    if read_only and not path.exists():
        raise WarehouseNotFoundError(f"No existe {path}: ejecuta `memoria ingest`")
    return duckdb.connect(str(path), read_only=read_only)


def rebuild_warehouse(
    settings: Settings,
    catalog: Catalog,
    sources: list[SourceRecord],
    observation_files: list[Path],
    documents: list[Document],
) -> None:
    """Reconstruye el almacén desde cero con los derivados de ``data/interim/``."""
    path = settings.paths.warehouse
    path.parent.mkdir(parents=True, exist_ok=True)
    for stale in (path, path.with_name(path.name + ".wal")):
        if stale.exists():
            stale.unlink()
    con = duckdb.connect(str(path))
    try:
        con.execute(OBSERVATIONS_DDL)
        for file in observation_files:
            con.execute(
                f"INSERT INTO observations SELECT {OBSERVATION_COLUMNS} FROM read_parquet(?)",
                [str(file)],
            )
        con.execute(DOCUMENTS_DDL)
        if documents:
            con.executemany(
                "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    [
                        d.doc_id,
                        d.source_id,
                        d.title,
                        d.published,
                        d.author,
                        d.language,
                        d.episodes,
                        d.period[0] if d.period else None,
                        d.period[1] if d.period else None,
                        d.pages,
                        len(d.text_md),
                    ]
                    for d in documents
                ],
            )
        con.execute(SOURCES_DDL)
        for s in sources:
            con.execute(
                "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    s.id,
                    s.title,
                    s.publisher,
                    s.kind.value,
                    s.format.value,
                    s.origin.value,
                    s.url,
                    s.license,
                    s.downloaded_at,
                    s.status.value,
                    s.coverage.model_dump_json(),
                    s.notes,
                ],
            )
        con.execute(INDICATORS_DDL)
        for i in catalog.indicators:
            con.execute(
                "INSERT INTO indicators VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    i.id,
                    i.name_es,
                    i.measure.value,
                    i.price_basis.value,
                    i.unit,
                    i.base_year,
                    i.aggregation.value,
                    i.weight_indicator,
                ],
            )
        con.execute(TERRITORIES_DDL)
        for t in catalog.territories:
            con.execute(
                "INSERT INTO territories VALUES (?, ?, ?, ?, ?)",
                [t.code, t.name_es, t.type.value, t.members, json.dumps(t.source_codes)],
            )
    finally:
        con.close()
