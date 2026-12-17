"""Interfaz común de los adaptadores de ingesta."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

from pydantic import Field

from memoria import registry
from memoria.constants import RAW_META_FILENAME
from memoria.contracts import (
    Catalog,
    Document,
    IndicatorDef,
    Observation,
    SourceFormat,
    SourceRecord,
)
from memoria.contracts.base import Contract


class AdapterError(RuntimeError):
    """Error al convertir una fuente."""


class AdapterOutput(Contract):
    """Lo que produce un adaptador para una fuente."""

    documents: list[Document] = Field(default_factory=list, description="Documentos de texto")
    observations: list[Observation] = Field(default_factory=list, description="Observaciones")
    warnings: list[str] = Field(default_factory=list, description="Avisos para el resumen")
    indicators: list[IndicatorDef] = Field(
        default_factory=list,
        description="Indicadores propios de la fuente, creados desde sus metadatos",
    )


class BaseAdapter(ABC):
    """Convierte los archivos de ``data/raw/<id>/`` en Documentos u Observaciones."""

    formats: ClassVar[tuple[SourceFormat, ...]] = ()
    extensions: ClassVar[dict[SourceFormat, tuple[str, ...]]] = {}

    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog

    @abstractmethod
    def run(self, source: SourceRecord, raw_dir: Path) -> AdapterOutput:
        """Convierte la fuente."""

    def files(self, source: SourceRecord, raw_dir: Path) -> list[Path]:
        """Archivos de la fuente con la extensión de su formato, sin ``_meta.yaml``."""
        suffixes = self.extensions.get(source.format, (f".{source.format.value}",))
        files = sorted(
            p
            for p in raw_dir.iterdir()
            if p.is_file() and p.name != RAW_META_FILENAME and p.suffix.lower() in suffixes
        )
        if not files:
            raise AdapterError(f"{source.id}: no hay archivos {suffixes} en {raw_dir}")
        return files


def file_metadata(source: SourceRecord, path: Path) -> dict:
    """Metadatos de un archivo descargado: su entrada de ``downloads`` y la cobertura.

    Los archivos de ``data/raw/`` no se modifican, así que el título, la fecha, los
    episodios y el periodo de cada uno se declaran en ``config/sources.yaml``. Si el
    archivo no tiene entrada, se usan los episodios y el periodo de la fuente.
    """
    entry = next((d for d in source.downloads if d.filename == path.name), None)
    meta: dict = {
        "episodes": list(source.coverage.episodes),
        "period": source.coverage.period,
    }
    if entry is not None:
        fields = ("title", "published", "author", "episodes", "period")
        meta |= {k: getattr(entry, k) for k in fields if getattr(entry, k)}
    return {k: v for k, v in meta.items() if v}


def adapter_for(source_format: SourceFormat, catalog: Catalog) -> BaseAdapter:
    """Adaptador registrado que admite el formato."""
    for name in registry.adapters.names():
        cls = registry.adapters.get(name)
        if source_format in cls.formats:
            return cls(catalog)
    raise AdapterError(f"Ningún adaptador registrado admite el formato «{source_format}»")
