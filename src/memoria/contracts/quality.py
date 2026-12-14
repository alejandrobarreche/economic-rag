"""Control de calidad: estado de cada etapa, comprobaciones y revisión manual de páginas."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from memoria.contracts.base import Contract
from memoria.contracts.documents import Chunk
from memoria.contracts.marks import MarkSummary


class Severity(StrEnum):
    """Gravedad de una comprobación."""

    ok = "ok"
    info = "info"
    warn = "warn"
    error = "error"


class Metric(Contract):
    """Cifra de una etapa."""

    label: str = Field(description="Qué se cuenta")
    value: int | float | str = Field(description="Valor")
    hint: str = Field(default="", description="Aclaración breve")


class QualityCheck(Contract):
    """Una comprobación automática con sus ejemplos."""

    id: str = Field(description="Identificador estable")
    stage: str = Field(description="Etapa: inbox, sources, documents, observations, chunks…")
    title: str = Field(description="Qué se comprueba")
    severity: Severity = Field(description="ok | info | warn | error")
    count: int = Field(default=0, description="Elementos afectados")
    message: str = Field(description="Resultado en una frase")
    how_to_fix: str = Field(default="", description="Qué hacer si falla")
    examples: list[str] = Field(default_factory=list, description="Hasta 20 casos")


class Stage(Contract):
    """Una etapa del flujo con sus cifras y comprobaciones."""

    id: str = Field(description="Identificador de la etapa")
    title: str = Field(description="Nombre en español")
    metrics: list[Metric] = Field(default_factory=list, description="Cifras")
    checks: list[QualityCheck] = Field(default_factory=list, description="Comprobaciones")

    @property
    def severity(self) -> Severity:
        order = [Severity.ok, Severity.info, Severity.warn, Severity.error]
        return max((c.severity for c in self.checks), key=order.index, default=Severity.ok)


class InboxFile(Contract):
    """Archivo de la bandeja de entrada."""

    name: str = Field(description="Nombre del archivo")
    bytes: int = Field(description="Tamaño")
    registered_as: str | None = Field(
        default=None, description="Fuente cuyo data/raw tiene el mismo archivo (sha256)"
    )


class SourceProgress(Contract):
    """Estado de una fuente a lo largo del flujo."""

    source_id: str = Field(description="Id de la fuente")
    title: str = Field(description="Título")
    kind: str = Field(description="document | dataset")
    format: str = Field(description="Formato")
    status: str = Field(description="active | candidate | …")
    files: int = Field(default=0, description="Archivos en data/raw")
    raw_bytes: int = Field(default=0, description="Bytes en data/raw")
    checksum_ok: bool | None = Field(default=None, description="sha256 de _meta.yaml correcto")
    documents: int = Field(default=0, description="Documentos ingeridos")
    pages: int = Field(default=0, description="Páginas")
    ocr_pages: int = Field(default=0, description="Páginas leídas con OCR")
    observations: int = Field(default=0, description="Observaciones en el almacén")
    indicators: int = Field(default=0, description="Indicadores distintos")
    territories: int = Field(default=0, description="Territorios distintos")
    years: tuple[int, int] | None = Field(default=None, description="Primer y último año")
    chunks: int = Field(default=0, description="Fragmentos en el índice actual")
    issues: int = Field(default=0, description="Avisos y errores que la mencionan")

    @property
    def step(self) -> str:
        """Hasta dónde ha llegado: registered, downloaded, ingested o indexed."""
        if self.kind == "dataset":
            return (
                "ingested" if self.observations else ("downloaded" if self.files else "registered")
            )
        if self.chunks:
            return "indexed"
        if self.documents:
            return "ingested"
        return "downloaded" if self.files else "registered"


class ReviewVerdict(StrEnum):
    """Resultado de revisar a mano una página frente al original."""

    ok = "ok"
    minor = "minor"
    bad = "bad"


class PageReview(Contract):
    """Revisión manual de una página extraída (``eval/page_reviews.jsonl``)."""

    source_id: str = Field(description="Fuente")
    doc_id: str = Field(description="Documento")
    page: int = Field(description="Página")
    verdict: ReviewVerdict = Field(description="ok | minor (errores sin importancia) | bad")
    note: str = Field(default="", description="Qué falla")
    text_sha: str = Field(description="sha256 del texto revisado, para saber si cambió")
    reviewed_at: datetime = Field(description="Cuándo")


class ReviewSummary(Contract):
    """Tasa de error estimada a partir de las páginas revisadas."""

    reviewed: int = Field(description="Páginas revisadas (vigentes)")
    ok: int = Field(description="Correctas")
    minor: int = Field(description="Con errores menores")
    bad: int = Field(description="Mal extraídas")
    stale: int = Field(default=0, description="Revisiones cuyo texto ya cambió")
    bad_rate: float | None = Field(default=None, description="Proporción mal extraída")
    bad_rate_upper: float | None = Field(
        default=None, description="Cota superior al 95 % (Wilson) de la proporción mal extraída"
    )
    population: int = Field(default=0, description="Páginas que se podrían revisar")


class QualityReport(Contract):
    """Informe completo de calidad."""

    generated_at: datetime = Field(description="Cuándo se generó")
    index_hash: str = Field(description="Hash del índice de la configuración actual")
    stages: list[Stage] = Field(description="Etapas en orden")
    sources: list[SourceProgress] = Field(description="Estado por fuente")
    inbox: list[InboxFile] = Field(description="Archivos de la bandeja")
    reviews: ReviewSummary = Field(description="Revisión manual de páginas")
    marks: MarkSummary | None = Field(
        default=None, description="Marcas de lectura de respuestas (data/reviews/)"
    )


# ── panel de calidad ────────────────────────────────────────────────────────


class DocumentInfo(Contract):
    """Documento en la lista de una fuente."""

    doc_id: str = Field(description="Id")
    source_id: str = Field(description="Fuente")
    title: str = Field(description="Título")
    pages: int = Field(description="Páginas con texto")
    chars: int = Field(description="Caracteres")
    ocr_pages: list[int] = Field(description="Páginas leídas con OCR")
    repaired: int = Field(description="«�» reparados")
    chunks: int = Field(description="Fragmentos")
    has_pdf: bool = Field(description="Se puede ver el original")
    reviewed: int = Field(description="Páginas revisadas a mano")


class PageView(Contract):
    """Una página: texto extraído, fragmentos que la tocan y revisión."""

    doc_id: str = Field(description="Documento")
    source_id: str = Field(description="Fuente")
    title: str = Field(description="Título")
    page: int = Field(description="Página")
    pages: list[int] = Field(description="Páginas del documento")
    extraction: str | None = Field(description="text_layer | ocr | vlm")
    text: str = Field(description="Texto extraído de la página")
    chunks: list[Chunk] = Field(description="Fragmentos que incluyen la página")
    has_pdf: bool = Field(description="Hay imagen del original")
    review: PageReview | None = Field(default=None, description="Última revisión")


class ReviewInput(Contract):
    """Revisión enviada desde el panel."""

    doc_id: str = Field(description="Documento")
    page: int = Field(description="Página")
    verdict: ReviewVerdict = Field(description="ok | minor | bad")
    note: str = Field(default="", description="Comentario")


class SeriesPoint(Contract):
    """Punto de una serie."""

    year: int = Field(description="Año")
    period: str = Field(description="Periodo")
    value: float = Field(description="Valor")


class SeriesLine(Contract):
    """Serie de una fuente para un indicador y territorio."""

    source_id: str = Field(description="Fuente")
    unit: str = Field(description="Unidad")
    base_year: int | None = Field(description="Año base")
    points: list[SeriesPoint] = Field(description="Puntos")


class SeriesOption(Contract):
    """Indicador × territorio con datos."""

    indicator_id: str = Field(description="Indicador")
    territory: str = Field(description="Territorio")
    sources: int = Field(description="Fuentes")
    n: int = Field(description="Observaciones")
