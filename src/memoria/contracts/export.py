"""Mapeo de columnas del Excel de entrega (``config/export.yaml``)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from memoria.contracts.base import Contract


class ExportField(StrEnum):
    """Dato de una respuesta que puede ir en una columna del Excel."""

    number = "number"
    question = "question"
    status = "status"
    answer = "answer"
    unknowns = "unknowns"
    references = "references"
    trace_id = "trace_id"
    created_at = "created_at"


class ExportColumn(Contract):
    """Una columna del Excel."""

    header: str = Field(description="Texto de la cabecera")
    field: ExportField = Field(description="Dato de la respuesta que va en la columna")
    width: int = Field(default=20, gt=0, description="Ancho de la columna en caracteres")


class ExportConfig(Contract):
    """Contenido de ``config/export.yaml``: cómo se escribe el Excel de respuestas."""

    sheet: str = Field(description="Nombre de la hoja")
    header_row: bool = Field(default=True, description="Escribir la fila de cabeceras")
    list_separator: str = Field(
        default="\n", description="Separador entre elementos de una lista en una celda"
    )
    columns: list[ExportColumn] = Field(min_length=1, description="Columnas en orden")
