"""Columnas de los Excel de entrega (``export.yaml``) y de auditoría (``audit.yaml``)."""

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


class AuditField(StrEnum):
    """Dato de una pregunta evaluada que puede ir en una columna del Excel de auditoría."""

    id = "id"
    question = "question"
    type = "type"
    reference_answer = "reference_answer"
    expected_status = "expected_status"
    bank_notes = "bank_notes"
    expected_sources = "expected_sources"
    retrieved_sources = "retrieved_sources"
    source_recall = "source_recall"
    status = "status"
    answer = "answer"
    correctness = "correctness"
    fidelity = "fidelity"
    completeness = "completeness"
    remarks = "remarks"
    trace_id = "trace_id"


class AuditColumn(Contract):
    """Una columna del Excel de auditoría."""

    header: str = Field(description="Texto de la cabecera")
    field: AuditField = Field(description="Dato que va en la columna")
    width: int = Field(default=20, gt=0, description="Ancho de la columna en caracteres")


class AuditConfig(Contract):
    """Contenido de ``config/audit.yaml``: Excel para puntuar una evaluación."""

    sheet: str = Field(description="Nombre de la hoja")
    list_separator: str = Field(
        default="\n", description="Separador entre elementos de una lista en una celda"
    )
    columns: list[AuditColumn] = Field(min_length=1, description="Columnas en orden")
