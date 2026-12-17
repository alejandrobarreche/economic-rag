"""Ingesta (``memoria ingest``): ``data/raw`` → ``data/interim`` + ``data/warehouse.duckdb``."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import Field

from memoria.config import (
    ConfigError,
    Settings,
    load_catalog,
    load_sources,
    source_indicators_path,
)
from memoria.constants import RAW_META_FILENAME
from memoria.contracts import Document, Observation, SourceKind, SourceRecord, SourceStatus
from memoria.contracts.base import Contract
from memoria.data.store import rebuild_warehouse
from memoria.ingest.adapters.base import AdapterError, adapter_for
from memoria.ingest.repair import repair_documents
from memoria.textutils import file_sha256


class SourceIngestSummary(Contract):
    """Resumen de la ingesta de una fuente."""

    source_id: str = Field(description="Fuente")
    documents: int = Field(description="Documentos producidos")
    observations: int = Field(description="Observaciones producidas")
    repaired_chars: dict[str, int] = Field(
        default_factory=dict, description="Caracteres «�» sustituidos, por método"
    )
    warnings: list[str] = Field(default_factory=list, description="Avisos")


class IngestReport(Contract):
    """Resumen de una ejecución de ``memoria ingest``."""

    sources: list[SourceIngestSummary] = Field(default_factory=list, description="Por fuente")
    warnings: list[str] = Field(default_factory=list, description="Avisos generales")


def documents_path(settings: Settings, source_id: str) -> Path:
    """``data/interim/documents/<id>.jsonl``."""
    return settings.paths.interim / "documents" / f"{source_id}.jsonl"


def observations_path(settings: Settings, source_id: str) -> Path:
    """``data/interim/observations/<id>.parquet``."""
    return settings.paths.interim / "observations" / f"{source_id}.parquet"


def write_documents(path: Path, documents: list[Document]) -> None:
    """Escribe los documentos en JSONL."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for doc in documents:
            fh.write(doc.model_dump_json() + "\n")


def read_documents(path: Path) -> list[Document]:
    """Lee un JSONL de documentos."""
    with path.open(encoding="utf-8") as fh:
        return [Document.model_validate_json(line) for line in fh if line.strip()]


def write_observations(path: Path, observations: list[Observation]) -> None:
    """Escribe las observaciones en Parquet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [o.model_dump(mode="json") for o in observations]
    schema = pa.schema(
        [
            ("source_id", pa.string()),
            ("series_code", pa.string()),
            ("indicator_id", pa.string()),
            ("territory", pa.string()),
            ("period", pa.string()),
            ("frequency", pa.string()),
            ("year", pa.int32()),
            ("value", pa.float64()),
            ("unit", pa.string()),
            ("measure", pa.string()),
            ("price_basis", pa.string()),
            ("base_year", pa.int32()),
            ("currency", pa.string()),
            ("downloaded_at", pa.string()),
            ("notes", pa.string()),
        ]
    )
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)


def _inherit_coverage(source: SourceRecord, documents: list[Document]) -> list[Document]:
    result = []
    for doc in documents:
        updates = {}
        if not doc.episodes and source.coverage.episodes:
            updates["episodes"] = list(source.coverage.episodes)
        if doc.period is None and source.coverage.period:
            updates["period"] = source.coverage.period
        result.append(doc.model_copy(update=updates) if updates else doc)
    return result


def ingest(settings: Settings, source_id: str | None = None) -> IngestReport:
    """Ingiere las fuentes activas (o solo ``source_id``) y reconstruye el almacén."""
    catalog = load_catalog(settings.root)
    sources = load_sources(settings.root)
    active = [
        s for s in sources if s.status == SourceStatus.active and s.kind != SourceKind.reference
    ]
    if source_id is not None:
        selected = [s for s in sources if s.id == source_id]
        if not selected:
            raise ConfigError(f"La fuente «{source_id}» no está en config/sources.yaml")
        if selected[0].status != SourceStatus.active:
            raise ConfigError(f"La fuente «{source_id}» no está active")
        if selected[0].kind == SourceKind.reference:
            raise ConfigError(f"La fuente «{source_id}» es de referencia: no se ingiere")
    else:
        selected = active

    report = IngestReport()
    for source in selected:
        raw_dir = settings.paths.raw / source.id
        if not raw_dir.is_dir():
            report.warnings.append(f"{source.id}: no existe {raw_dir}; ejecuta `memoria fetch`")
            continue
        try:
            output = adapter_for(source.format, catalog).run(source, raw_dir)
        except AdapterError as exc:
            raise AdapterError(f"{source.id}: {exc}") from exc
        repaired = repair_documents(settings, _inherit_coverage(source, output.documents))
        documents = repaired.documents
        write_documents(documents_path(settings, source.id), documents)
        write_observations(observations_path(settings, source.id), output.observations)
        indicators_file = source_indicators_path(settings, source.id)
        if output.indicators:
            indicators_file.parent.mkdir(parents=True, exist_ok=True)
            indicators_file.write_text(
                json.dumps(
                    [i.model_dump(mode="json", exclude_none=True) for i in output.indicators],
                    ensure_ascii=False,
                    indent=1,
                ),
                encoding="utf-8",
            )
        else:
            indicators_file.unlink(missing_ok=True)
        report.sources.append(
            SourceIngestSummary(
                source_id=source.id,
                documents=len(documents),
                observations=len(output.observations),
                repaired_chars=repaired.by_method,
                warnings=output.warnings + repaired.warnings,
            )
        )

    active_ids = {s.id for s in active}
    obs_files = [
        p
        for p in sorted((settings.paths.interim / "observations").glob("*.parquet"))
        if p.stem in active_ids
    ]
    all_documents = [
        doc
        for p in sorted((settings.paths.interim / "documents").glob("*.jsonl"))
        if p.stem in active_ids
        for doc in read_documents(p)
    ]
    catalog = load_catalog(settings.root)  # con los indicadores propios recién creados
    rebuild_warehouse(settings, catalog, sources, obs_files, all_documents)
    _write_manifest(settings, active)
    return report


def repair_interim(settings: Settings, source_id: str | None = None) -> list[SourceIngestSummary]:
    """Repara los «�» de los documentos ya extraídos en ``data/interim`` sin volver a
    ejecutar los adaptadores (útil tras cambiar ``ingest.text_repair``)."""
    sources = [s for s in load_sources(settings.root) if s.status == SourceStatus.active]
    if source_id is not None:
        sources = [s for s in sources if s.id == source_id]
        if not sources:
            raise ConfigError(f"La fuente «{source_id}» no está active en config/sources.yaml")
    summaries = []
    for source in sources:
        path = documents_path(settings, source.id)
        if not path.is_file() or path.stat().st_size == 0:
            continue
        documents = read_documents(path)
        result = repair_documents(settings, documents)
        if result.by_method:
            write_documents(path, result.documents)
        summaries.append(
            SourceIngestSummary(
                source_id=source.id,
                documents=len(documents),
                observations=0,
                repaired_chars=result.by_method,
                warnings=result.warnings,
            )
        )
    return summaries


def _write_manifest(settings: Settings, active: list[SourceRecord]) -> None:
    raw_files = {}
    for source in active:
        raw_dir = settings.paths.raw / source.id
        if not raw_dir.is_dir():
            continue
        for path in sorted(raw_dir.iterdir()):
            if path.is_file() and path.name != RAW_META_FILENAME:
                rel = path.relative_to(settings.paths.raw).as_posix()
                raw_files[rel] = file_sha256(path)
    manifest = {"created_at": datetime.now(UTC).isoformat(), "raw_files": raw_files}
    path = settings.paths.interim / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
