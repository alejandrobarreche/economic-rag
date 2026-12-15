"""Evidencias recuperadas (etapa 3) y decisión de la puerta (etapa 4)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import Field

from memoria.contracts.base import Contract
from memoria.contracts.catalog import PriceBasis
from memoria.contracts.sources import SourceCategory


class Citation(Contract):
    """Procedencia de una evidencia."""

    source_id: str = Field(description="Fuente registrada")
    title: str = Field(description="Título de la fuente o del documento")
    publisher: str = Field(description="Editor de la fuente")
    category: SourceCategory | None = Field(default=None, description="Tipo de editor")
    published: date | None = Field(default=None, description="Fecha de publicación del documento")
    language: str | None = Field(default=None, description="Idioma original del texto")
    url: str | None = Field(default=None, description="URL de origen")
    downloaded_at: date | None = Field(default=None, description="Fecha de descarga")
    page_start: int | None = Field(default=None, description="Primera página")
    page_end: int | None = Field(default=None, description="Última página")
    section_path: list[str] = Field(default_factory=list, description="Sección del documento")
    series_code: str | None = Field(default=None, description="Código(s) de la serie original")


class DataRow(Contract):
    """Una fila de datos de una evidencia."""

    indicator_id: str = Field(description="Indicador")
    territory: str = Field(description="Territorio")
    period: str = Field(description="Periodo")
    value: float = Field(description="Valor")
    unit: str = Field(description="Unidad")
    price_basis: PriceBasis = Field(description="nominal | real | not_applicable")
    base_year: int | None = Field(default=None, description="Año base")
    source_id: str = Field(description="Fuente")


class SeriesStats(Contract):
    """Estadísticas de una serie (indicador × territorio × fuente) en el periodo pedido."""

    indicator_id: str = Field(description="Indicador")
    territory: str = Field(description="Territorio")
    source_id: str = Field(description="Fuente")
    start_period: str = Field(description="Primer periodo con dato")
    end_period: str = Field(description="Último periodo con dato")
    start: float = Field(description="Valor inicial")
    end: float = Field(description="Valor final")
    min: float = Field(description="Mínimo")
    min_period: str = Field(description="Periodo del mínimo")
    max: float = Field(description="Máximo")
    max_period: str = Field(description="Periodo del máximo")
    mean: float = Field(description="Media")
    change_abs: float = Field(description="Variación absoluta (final − inicial)")
    change_pct: float | None = Field(default=None, description="Variación porcentual")
    cagr: float | None = Field(default=None, description="Tasa de crecimiento anual compuesta (%)")
    n: int = Field(ge=0, description="Número de observaciones")
    missing_periods: list[str] = Field(default_factory=list, description="Años pedidos sin dato")


class ConflictValue(Contract):
    """Valor de una fuente dentro de un conflicto."""

    source_id: str = Field(description="Fuente")
    value: float = Field(description="Valor")


class Conflict(Contract):
    """Discrepancia entre fuentes para el mismo indicador, territorio y periodo."""

    indicator_id: str = Field(description="Indicador")
    territory: str = Field(description="Territorio")
    period: str = Field(description="Periodo")
    values: list[ConflictValue] = Field(description="Valor de cada fuente (sin promediar)")
    rel_diff: float = Field(description="Diferencia relativa (máx − mín) / |media|")


class EvidenceKind(StrEnum):
    """Tipo de evidencia."""

    text = "text"
    data = "data"


class ScoreKind(StrEnum):
    """Origen de la puntuación de la evidencia."""

    dense = "dense"
    rerank = "rerank"
    rrf = "rrf"
    none = "none"


class ConcordanceReason(StrEnum):
    """Por qué un fragmento se trata como copia de otra evidencia."""

    similar = "similar"
    same_article = "same_article"


class ConcordantSource(Contract):
    """Fragmento casi idéntico a una evidencia: se cita como fuente que coincide, sin
    enviar su texto al LLM."""

    chunk_id: str = Field(description="Fragmento descartado por repetido")
    citation: Citation = Field(description="Procedencia del fragmento")
    reason: ConcordanceReason = Field(description="similar | same_article")
    similarity: float | None = Field(
        default=None, description="Similitud coseno con la evidencia que se queda"
    )


class Evidence(Contract):
    """Una evidencia numerada que el LLM puede citar."""

    evidence_id: str = Field(description="E1, E2…")
    kind: EvidenceKind = Field(description="text | data")
    subquestion_ids: list[str] = Field(description="Subpreguntas a las que responde")
    citation: Citation = Field(description="Procedencia (para data, una evidencia por fuente)")
    text: str | None = Field(default=None, description="Texto del fragmento")
    context_before: str | None = Field(
        default=None, description="Fragmento anterior del mismo documento (contexto)"
    )
    context_after: str | None = Field(
        default=None, description="Fragmento siguiente del mismo documento (contexto)"
    )
    chunk_id: str | None = Field(default=None, description="Fragmento de origen")
    period: tuple[int, int] | None = Field(default=None, description="Periodo que cubre")
    rows: list[DataRow] = Field(default_factory=list, description="Filas de datos")
    stats: list[SeriesStats] = Field(default_factory=list, description="Estadísticas por serie")
    conflicts: list[Conflict] = Field(
        default_factory=list, description="Conflictos con otras fuentes"
    )
    sql: str | None = Field(default=None, description="Consulta exacta con sus parámetros")
    score: float | None = Field(default=None, description="Puntuación de recuperación")
    score_kind: ScoreKind = Field(default=ScoreKind.none, description="Origen de la puntuación")
    dense_similarity: float | None = Field(
        default=None, description="Similitud densa (coseno) con la subpregunta"
    )
    rerank_score: float | None = Field(default=None, description="Puntuación del reranker")
    aggregation_note: str | None = Field(default=None, description="Miembros y método del agregado")
    break_notes: list[str] = Field(
        default_factory=list, description="Rupturas de serie que cruza el periodo (reunificación…)"
    )
    section_id: str | None = Field(
        default=None,
        description="Apartado de la plantilla cuya búsqueda propia la encontró; None = búsqueda "
        "general de la subpregunta. No se envía al LLM",
    )
    concordant: list[ConcordantSource] = Field(
        default_factory=list,
        description="Fragmentos casi idénticos (o el mismo artículo en otro idioma) que "
        "dicen lo mismo; no se envían al LLM",
    )

    @property
    def full_text(self) -> str:
        """Texto con su contexto anterior y siguiente: todo lo que se puede citar."""
        return "\n\n".join(t for t in (self.context_before, self.text, self.context_after) if t)

    @property
    def price_bases(self) -> set[PriceBasis]:
        """Bases de precios de las filas."""
        return {row.price_basis for row in self.rows}


class EvidenceSet(Contract):
    """Evidencias de una pregunta y cobertura por subpregunta."""

    evidences: list[Evidence] = Field(default_factory=list, description="Evidencias E1…En")
    coverage: dict[str, list[str]] = Field(
        default_factory=dict, description="subquestion_id → ids de evidencia"
    )
    gaps: dict[str, str] = Field(
        default_factory=dict, description="subquestion_id → qué falta, en español"
    )

    def get(self, evidence_id: str) -> Evidence | None:
        """Evidencia por id."""
        return next((e for e in self.evidences if e.evidence_id == evidence_id), None)


class GateStatus(StrEnum):
    """Resultado de la puerta de suficiencia."""

    sufficient = "sufficient"
    partial = "partial"
    insufficient = "insufficient"


class GateDecision(Contract):
    """Decisión de la puerta de suficiencia."""

    status: GateStatus = Field(description="sufficient | partial | insufficient")
    per_subquestion: dict[str, GateStatus] = Field(
        default_factory=dict, description="Resultado por subpregunta"
    )
    reasons: dict[str, str] = Field(default_factory=dict, description="Motivo por subpregunta")
    discarded_evidence: list[str] = Field(
        default_factory=list, description="Fragmentos descartados por no llegar al umbral"
    )
