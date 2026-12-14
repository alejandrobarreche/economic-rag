"""Marcas de lectura de respuestas (``data/reviews/marks.jsonl``): evidencias útiles o
sobrantes y afirmaciones bien o mal redactadas, para recalibrar umbrales sin eval."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field, model_validator

from memoria.contracts.base import Contract


class MarkTarget(StrEnum):
    """Qué se marca."""

    evidence = "evidence"
    claim = "claim"


class MarkVerdict(StrEnum):
    """Juicio del lector: useful/surplus para evidencias, good/bad para afirmaciones."""

    useful = "useful"
    surplus = "surplus"
    good = "good"
    bad = "bad"


VERDICTS_BY_TARGET = {
    MarkTarget.evidence: {MarkVerdict.useful, MarkVerdict.surplus},
    MarkTarget.claim: {MarkVerdict.good, MarkVerdict.bad},
}


class MarkInput(Contract):
    """Lo que envía el panel al marcar."""

    trace_id: str = Field(description="Traza de la respuesta")
    target: MarkTarget = Field(description="evidence | claim")
    target_id: str = Field(description="E1, E2… o c1, c2…")
    verdict: MarkVerdict = Field(
        description="useful | surplus (evidencia), good | bad (afirmación)"
    )
    note: str = Field(default="", description="Nota libre")

    @model_validator(mode="after")
    def _check_verdict(self) -> MarkInput:
        if self.verdict not in VERDICTS_BY_TARGET[self.target]:
            allowed = ", ".join(sorted(VERDICTS_BY_TARGET[self.target]))
            raise ValueError(f"una marca de {self.target} admite {allowed}")
        return self


class ReadingMark(MarkInput):
    """Marca guardada, con las puntuaciones de la evidencia al marcarla."""

    question: str = Field(default="", description="Pregunta de la traza")
    chunk_id: str | None = Field(default=None, description="Fragmento de la evidencia")
    rerank_score: float | None = Field(default=None, description="Puntuación del reranker")
    dense_similarity: float | None = Field(default=None, description="Similitud densa")
    claim_text: str | None = Field(default=None, description="Texto de la afirmación marcada")
    marked_at: datetime = Field(description="Fecha y hora (UTC)")


class ScoreSpread(Contract):
    """Distribución de una puntuación en un grupo de evidencias."""

    n: int = Field(ge=0, description="Evidencias con puntuación")
    min: float | None = Field(default=None, description="Mínimo")
    p10: float | None = Field(default=None, description="Percentil 10")
    median: float | None = Field(default=None, description="Mediana")
    p90: float | None = Field(default=None, description="Percentil 90")
    max: float | None = Field(default=None, description="Máximo")


class MarkSummary(Contract):
    """Resumen de las marcas vigentes para calibrar los umbrales de la puerta."""

    traces: int = Field(ge=0, description="Respuestas con alguna marca")
    useful: int = Field(ge=0, description="Evidencias útiles")
    surplus: int = Field(ge=0, description="Evidencias sobrantes")
    good_claims: int = Field(ge=0, description="Afirmaciones bien redactadas")
    bad_claims: int = Field(ge=0, description="Afirmaciones mal redactadas")
    rerank_useful: ScoreSpread = Field(description="Reranker en las evidencias útiles")
    rerank_surplus: ScoreSpread = Field(description="Reranker en las sobrantes")
    dense_useful: ScoreSpread = Field(description="Similitud densa en las útiles")
    dense_surplus: ScoreSpread = Field(description="Similitud densa en las sobrantes")


class TraceListItem(Contract):
    """Una respuesta en la lista del panel."""

    trace_id: str = Field(description="Id de la traza")
    created_at: datetime = Field(description="Fecha y hora (UTC)")
    question: str = Field(description="Pregunta")
    status: str = Field(description="Estado de la respuesta")
    marks: int = Field(ge=0, description="Marcas ya hechas")


class EvidenceView(Contract):
    """Evidencia de una traza tal como la muestra el panel."""

    evidence_id: str = Field(description="E1, E2…")
    kind: str = Field(description="text | data")
    title: str = Field(description="Título y editor")
    text: str = Field(description="Texto del fragmento o resumen de las filas")
    rerank_score: float | None = Field(default=None, description="Puntuación del reranker")
    dense_similarity: float | None = Field(default=None, description="Similitud densa")
    mark: ReadingMark | None = Field(default=None, description="Marca vigente")


class ClaimView(Contract):
    """Afirmación de una traza tal como la muestra el panel."""

    claim_id: str = Field(description="c1, c2…")
    section: str = Field(description="Sección")
    text: str = Field(description="Texto renderizado con sus citas")
    support: str | None = Field(default=None, description="Juicio semántico")
    rescued: bool = Field(default=False, description="Reescrita por el rescate")
    mark: ReadingMark | None = Field(default=None, description="Marca vigente")


class TraceView(Contract):
    """Respuesta completa para marcarla en el panel."""

    trace_id: str = Field(description="Id de la traza")
    question: str = Field(description="Pregunta")
    status: str = Field(description="Estado de la respuesta")
    markdown: str = Field(description="Respuesta en Markdown")
    evidences: list[EvidenceView] = Field(default_factory=list, description="Evidencias")
    claims: list[ClaimView] = Field(default_factory=list, description="Afirmaciones finales")
