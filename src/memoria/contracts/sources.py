"""Inventario de fuentes (``config/sources.yaml``) y metadatos de descarga."""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field, field_validator, model_validator

from memoria.contracts.base import Contract

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
FILENAME_RE = re.compile(r"^[\w][\w.\-]*\.[A-Za-z0-9]+$")


class SourceFormat(StrEnum):
    """Formato del archivo original."""

    pdf = "pdf"
    txt = "txt"
    md = "md"
    html = "html"
    csv = "csv"
    xlsx = "xlsx"
    json = "json"


class SourceCategory(StrEnum):
    """Tipo de editor, para que el LLM atribuya y matice («según un informe del BPI…»)."""

    encyclopedia = "encyclopedia"
    central_bank = "central_bank"
    international_org = "international_org"
    government = "government"
    academic = "academic"
    statistics = "statistics"
    classic = "classic"
    press = "press"
    other = "other"


class SourceKind(StrEnum):
    """Tipo de fuente: texto (``document``), datos (``dataset``) o referencia (``reference``):
    una lista que alimenta los catálogos, como los nombres de países, y no se ingiere."""

    document = "document"
    dataset = "dataset"
    reference = "reference"


class SourceOrigin(StrEnum):
    """Cómo llega el original a ``data/raw/<id>/``."""

    download = "download"
    manual = "manual"


class SourceStatus(StrEnum):
    """Estado de la fuente. Solo se ingieren las ``active``."""

    candidate = "candidate"
    active = "active"


class TabularLayout(StrEnum):
    """Disposición de una tabla.

    ``long``: una fila por observación. ``wide_years``: un año por columna.
    ``wide_indicators``: un indicador por columna (filas territorio × periodo).
    """

    long = "long"
    wide_years = "wide_years"
    wide_indicators = "wide_indicators"


class Coverage(Contract):
    """Cobertura conocida de una fuente."""

    period: tuple[int, int] | None = Field(default=None, description="Primer y último año")
    territories: list[str] = Field(default_factory=list, description="Códigos de territorio")
    episodes: list[str] = Field(default_factory=list, description="Ids de episodio")


class Download(Contract):
    """Un archivo que ``memoria fetch`` descarga, con los metadatos que no lleva dentro."""

    url: str = Field(description="URL del archivo")
    filename: str = Field(description="Nombre con el que se guarda en data/raw/<id>/")
    title: str | None = Field(default=None, description="Título del documento")
    published: date | None = Field(default=None, description="Fecha de publicación")
    author: str | None = Field(default=None, description="Autor")
    episodes: list[str] = Field(default_factory=list, description="Ids de episodio que trata")
    period: tuple[int, int] | None = Field(default=None, description="Periodo que trata")
    same_article: str | None = Field(
        default=None,
        description="«<source_id>:<filename>» del mismo artículo en otro idioma (Wikipedia): "
        "al recuperar, se queda el mejor fragmento y el otro se anota como concordante",
    )

    @field_validator("same_article")
    @classmethod
    def _check_same_article(cls, value: str | None) -> str | None:
        if value is not None and not re.match(r"^[a-z0-9_]+:[^:]+$", value):
            raise ValueError(f"same_article «{value}» debe ser «<source_id>:<filename>»")
        return value

    @field_validator("filename")
    @classmethod
    def _check_filename(cls, value: str) -> str:
        if not FILENAME_RE.match(value):
            raise ValueError(f"filename «{value}» debe ser un nombre simple con extensión")
        return value


OPTIONAL_COLUMNS = {"territory_name", "indicator_name", "indicator_unit", "indicator_scale"}


class TabularMapping(Contract):
    """Cómo convertir una tabla original en Observaciones."""

    layout: TabularLayout = Field(description="long | wide_years | wide_indicators")
    sheet: str | None = Field(default=None, description="Hoja de Excel, si aplica")
    skip_rows: int = Field(default=0, ge=0, description="Filas iniciales que se saltan")
    columns: dict[str, str] = Field(
        description=(
            "Columnas originales: territory, indicator, period y value según el layout "
            "(wide_indicators solo usa territory y period). Opcionales: territory_name "
            "(nombre del territorio, si el código no es ISO), indicator_name, indicator_unit "
            "e indicator_scale (metadatos con los que entran las series sin indicator_map)"
        )
    )
    frequency: Literal["annual", "quarterly", "monthly"] | None = Field(
        default=None, description="Frecuencia, si los periodos vienen como fechas completas"
    )
    last_actual_column: str | None = Field(
        default=None,
        description="Columna con el último año de dato real; los posteriores son proyecciones",
    )
    annual_mean: bool = Field(
        default=False, description="Convierte series mensuales en medias anuales (años completos)"
    )
    min_year: int | None = Field(
        default=None, description="Descarta las filas anteriores a este año"
    )
    max_year: int | None = Field(
        default=None, description="Descarta las filas posteriores a este año (p. ej. proyecciones)"
    )
    fixed_territory: str | None = Field(
        default=None, description="Territorio de todas las filas si la tabla no tiene columna"
    )
    indicator_map: dict[str, str] = Field(
        default_factory=dict,
        description="Código original de la serie → id común del catálogo de indicadores. "
        "Las series que no están aquí entran como indicadores propios de la fuente si "
        "columns trae indicator_name",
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
    value_scale: dict[str, float] = Field(
        default_factory=dict,
        description="Id de indicador → factor por el que se multiplica el valor (p. ej. 100)",
    )

    @model_validator(mode="after")
    def _check_columns(self) -> TabularMapping:
        required = {
            TabularLayout.long: {"territory", "indicator", "period", "value"},
            TabularLayout.wide_years: {"territory", "indicator"},
            TabularLayout.wide_indicators: {"territory", "period"},
        }[self.layout]
        if self.fixed_territory:
            required -= {"territory"}
        missing = required - set(self.columns)
        if missing:
            raise ValueError(f"columns debe incluir {sorted(missing)} para layout {self.layout}")
        allowed = required | ({"territory"} if not self.fixed_territory else set())
        allowed |= OPTIONAL_COLUMNS
        unknown = set(self.columns) - allowed
        if unknown:
            raise ValueError(f"columns tiene claves desconocidas: {sorted(unknown)}")
        return self


class SourceRecord(Contract):
    """Una fuente del inventario."""

    id: str = Field(description="Identificador (slug en minúsculas con guiones bajos)")
    title: str = Field(description="Título de la fuente")
    publisher: str = Field(description="Organismo o autor que la publica")
    category: SourceCategory = Field(
        description="encyclopedia | central_bank | international_org | government | academic "
        "| statistics | classic | press | other"
    )
    kind: SourceKind = Field(description="document | dataset | reference")
    format: SourceFormat = Field(description="Formato del original")
    origin: SourceOrigin = Field(description="download | manual")
    url: str | None = Field(default=None, description="URL de origen o página de la fuente")
    downloads: list[Download] = Field(
        default_factory=list, description="Archivos que descarga memoria fetch (si hay varios)"
    )
    drop_patterns: list[str] = Field(
        default_factory=list,
        description="Expresiones regulares de texto a quitar al fragmentar (sellos, marcas)",
    )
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

    @field_validator("drop_patterns")
    @classmethod
    def _check_patterns(cls, value: list[str]) -> list[str]:
        for pattern in value:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"expresión regular no válida «{pattern}»: {exc}") from exc
        return value

    @model_validator(mode="after")
    def _check_rules(self) -> SourceRecord:
        if self.origin == SourceOrigin.download and not (self.url or self.downloads):
            raise ValueError("url o downloads es obligatorio si origin es download")
        names = [d.filename for d in self.downloads]
        if len(names) != len(set(names)):
            raise ValueError("los filename de downloads deben ser únicos")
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
    url: str | None = Field(default=None, description="URL de la que se descargó")
    sha256: str = Field(description="Huella sha256 del contenido")
    bytes: int = Field(ge=0, description="Tamaño en bytes")


class RawFileMeta(Contract):
    """Contenido de ``data/raw/<id>/_meta.yaml``."""

    source_id: str = Field(description="Id de la fuente")
    url: str | None = Field(description="URL de origen (None si se copió a mano)")
    downloaded_at: datetime = Field(description="Fecha y hora de descarga en UTC")
    files: list[RawFile] = Field(description="Archivos descargados")
