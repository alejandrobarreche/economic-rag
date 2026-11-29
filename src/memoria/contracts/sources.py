"""Inventario de fuentes (``config/sources.yaml``) y metadatos de descarga."""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import StrEnum

from pydantic import Field, field_validator, model_validator

from memoria.contracts.base import Contract

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")


class SourceFormat(StrEnum):
    """Formato del archivo original."""

    pdf = "pdf"
    txt = "txt"
    md = "md"
    html = "html"
    csv = "csv"
    xlsx = "xlsx"
    json = "json"


class SourceKind(StrEnum):
    """Tipo de fuente: texto (``document``) o datos (``dataset``)."""

    document = "document"
    dataset = "dataset"


class SourceOrigin(StrEnum):
    """Cómo llega el original a ``data/raw/<id>/``."""

    download = "download"
    manual = "manual"


class SourceStatus(StrEnum):
    """Estado de la fuente. Solo se ingieren las ``active``."""

    candidate = "candidate"
    active = "active"


class TabularLayout(StrEnum):
    """Disposición de una tabla: larga o con un año por columna."""

    long = "long"
    wide_years = "wide_years"


class Coverage(Contract):
    """Cobertura conocida de una fuente."""

    period: tuple[int, int] | None = Field(default=None, description="Primer y último año")
    territories: list[str] = Field(default_factory=list, description="Códigos de territorio")
    episodes: list[str] = Field(default_factory=list, description="Ids de episodio")


class TabularMapping(Contract):
    """Cómo convertir una tabla original en Observaciones."""

    layout: TabularLayout = Field(description="long | wide_years")
    sheet: str | None = Field(default=None, description="Hoja de Excel, si aplica")
    skip_rows: int = Field(default=0, ge=0, description="Filas iniciales que se saltan")
    columns: dict[str, str] = Field(
        description="Columnas originales para territory, indicator y, si long, period y value"
    )
    indicator_map: dict[str, str] = Field(
        description="Código original de la serie → id del catálogo de indicadores"
    )
    territory_map: dict[str, str] = Field(
        default_factory=dict, description="Código original del territorio → código del catálogo"
    )
    unit_overrides: dict[str, str] = Field(
        default_factory=dict, description="Id de indicador → unidad que sustituye a la del catálogo"
    )
    base_years: dict[str, int] = Field(
        default_factory=dict,
        description="Id de indicador → año base de la fuente (obligatorio para los reales)",
    )

    @model_validator(mode="after")
    def _check_columns(self) -> TabularMapping:
        required = {"territory", "indicator"}
        if self.layout == TabularLayout.long:
            required |= {"period", "value"}
        missing = required - set(self.columns)
        if missing:
            raise ValueError(f"columns debe incluir {sorted(missing)} para layout {self.layout}")
        unknown = set(self.columns) - {"territory", "indicator", "period", "value"}
        if unknown:
            raise ValueError(f"columns tiene claves desconocidas: {sorted(unknown)}")
        return self


class SourceRecord(Contract):
    """Una fuente del inventario."""

    id: str = Field(description="Identificador (slug en minúsculas con guiones bajos)")
    title: str = Field(description="Título de la fuente")
    publisher: str = Field(description="Organismo o autor que la publica")
    kind: SourceKind = Field(description="document | dataset")
    format: SourceFormat = Field(description="Formato del original")
    origin: SourceOrigin = Field(description="download | manual")
    url: str | None = Field(default=None, description="URL de origen")
    license: str | None = Field(default=None, description="Licencia de uso")
    downloaded_at: date | None = Field(default=None, description="Fecha de descarga")
    coverage: Coverage = Field(default_factory=Coverage, description="Cobertura conocida")
    status: SourceStatus = Field(description="candidate | active")
    tabular_mapping: TabularMapping | None = Field(
        default=None, description="Mapeo a Observaciones (obligatorio en datasets activos)"
    )
    notes: str = Field(default="", description="Notas libres")

    @field_validator("id")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        if not SLUG_RE.match(value):
            raise ValueError(f"id «{value}» no es un slug válido")
        return value

    @model_validator(mode="after")
    def _check_rules(self) -> SourceRecord:
        if self.origin == SourceOrigin.download and not self.url:
            raise ValueError("url es obligatoria si origin es download")
        if (
            self.kind == SourceKind.dataset
            and self.status == SourceStatus.active
            and self.tabular_mapping is None
        ):
            raise ValueError("tabular_mapping es obligatorio si kind es dataset y está active")
        if self.status == SourceStatus.active and self.downloaded_at is None:
            raise ValueError("una fuente active exige downloaded_at")
        return self


class RawFile(Contract):
    """Un archivo descargado con su huella."""

    name: str = Field(description="Nombre del archivo dentro de data/raw/<id>/")
    sha256: str = Field(description="Huella sha256 del contenido")
    bytes: int = Field(ge=0, description="Tamaño en bytes")


class RawFileMeta(Contract):
    """Contenido de ``data/raw/<id>/_meta.yaml``."""

    source_id: str = Field(description="Id de la fuente")
    url: str | None = Field(description="URL de origen (None si se copió a mano)")
    downloaded_at: datetime = Field(description="Fecha y hora de descarga en UTC")
    files: list[RawFile] = Field(description="Archivos descargados")
