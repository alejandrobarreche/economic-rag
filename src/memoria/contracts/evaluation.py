"""Banco de preguntas (``eval/questions.yaml``) y resultados de ``memoria eval``."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from memoria.contracts.base import Contract
from memoria.contracts.query import QuestionType


class ExpectedStatus(StrEnum):
    """Estado esperado de la respuesta."""

    complete = "complete"
    partial = "partial"
    insufficient = "insufficient"


class EvalQuestion(Contract):
    """Pregunta del banco de evaluación."""

    id: str = Field(description="Identificador estable")
    question: str = Field(description="Pregunta")
    tags: list[str] = Field(default_factory=list, description="Etiquetas (anexo, trampa…)")
    expected_status: ExpectedStatus = Field(description="Estado esperado")
    expected_type: QuestionType = Field(description="Tipo de pregunta esperado")
    expected_indicators: list[str] = Field(default_factory=list, description="Indicadores")
    expected_territories: list[str] = Field(default_factory=list, description="Territorios")
    expected_period: tuple[int, int] | None = Field(default=None, description="Periodo")
    expected_sources: list[str] = Field(
        default_factory=list, description="Fuentes que deberían aparecer entre las evidencias"
    )
    notes: str = Field(default="", description="Notas")


class EvalQuestionSet(Contract):
    """Contenido de ``eval/questions.yaml``."""

    questions: list[EvalQuestion] = Field(description="Preguntas")


class EvalQuestionResult(Contract):
    """Resultado de una pregunta."""

    id: str = Field(description="Pregunta")
    question: str = Field(description="Texto")
    status: str = Field(description="Estado obtenido, no_index (sin índice) o error")
    expected_status: ExpectedStatus = Field(description="Estado esperado")
    status_ok: bool | None = Field(default=None, description="Estado correcto (None: sin índice)")
    plan_type: str | None = Field(default=None, description="Tipo del plan")
    type_ok: bool | None = Field(default=None, description="Tipo correcto")
    retrieval_hit: bool | None = Field(
        default=None, description="Alguna fuente esperada entre las evidencias"
    )
    source_recall: float | None = Field(
        default=None,
        description="Fuentes esperadas recuperadas / fuentes esperadas, antes de la puerta",
    )
    claims: int = Field(default=0, description="Afirmaciones del primer borrador")
    citation_valid: int = Field(default=0, description="Afirmaciones con citas válidas")
    numbers_valid: int = Field(default=0, description="Afirmaciones con cifras verificadas")
    final_claims: int = Field(default=0, description="Afirmaciones de la respuesta final")
    final_citation_valid: int = Field(
        default=0, description="Afirmaciones finales con citas válidas"
    )
    final_numbers_valid: int = Field(
        default=0, description="Afirmaciones finales con cifras verificadas"
    )
    final_supported: int = Field(
        default=0, description="Afirmaciones finales que la comprobación semántica juzga apoyadas"
    )
    latency_s: float = Field(default=0.0, description="Tiempo de respuesta")
    retrieval_s: float | None = Field(
        default=None, description="Tiempo de recuperación; None si el reranker salió de la caché"
    )
    generation_s: float | None = Field(
        default=None,
        description="Tiempo de redactar y verificar; None sin LLM o si algo salió de la caché",
    )
    llm_calls: int = Field(default=0, description="Llamadas al LLM")
    input_tokens: int = Field(default=0, description="Tokens de entrada")
    output_tokens: int = Field(default=0, description="Tokens de salida")
    trace_id: str | None = Field(default=None, description="Traza")
    answer: str | None = Field(default=None, description="Respuesta completa en Markdown")
    error: str | None = Field(default=None, description="Error, si lo hubo")


class EvalMetrics(Contract):
    """Métricas agregadas de una ejecución."""

    status_accuracy: float | None = Field(description="Estado obtenido igual al esperado")
    type_accuracy: float | None = Field(description="Tipo del plan igual al esperado")
    retrieval_hit: float | None = Field(description="Fuente esperada entre las evidencias")
    citation_validity: float | None = Field(description="Afirmaciones con citas válidas")
    number_verification: float | None = Field(description="Afirmaciones con cifras verificadas")
    final_citation_validity: float | None = Field(
        default=None, description="Afirmaciones de la respuesta final con citas válidas"
    )
    final_number_verification: float | None = Field(
        default=None, description="Afirmaciones de la respuesta final con cifras verificadas"
    )
    final_semantic_support: float | None = Field(
        default=None, description="Afirmaciones finales juzgadas «supported» (no «partial»)"
    )
    source_recall: float | None = Field(
        default=None, description="Media de Recall@K por fuente (preguntas con fuentes esperadas)"
    )
    claim_retention: float | None = Field(
        default=None, description="Afirmaciones finales / afirmaciones del primer borrador"
    )
    mean_latency_s: float | None = Field(description="Latencia media, con y sin caché")
    median_retrieval_s: float | None = Field(
        default=None, description="Mediana del tiempo de recuperación, sin lo servido por la caché"
    )
    retrieval_timed: int = Field(default=0, description="Preguntas de esa mediana")
    median_generation_s: float | None = Field(
        default=None, description="Mediana del tiempo de generación, sin lo servido por la caché"
    )
    generation_timed: int = Field(default=0, description="Preguntas de esa mediana")
    llm_calls: int = Field(description="Llamadas al LLM")
    input_tokens: int = Field(description="Tokens de entrada")
    output_tokens: int = Field(description="Tokens de salida")


class EvalRun(Contract):
    """Ejecución completa de ``memoria eval`` (``eval/runs/<run_id>.json``)."""

    run_id: str = Field(description="Identificador de la ejecución")
    timestamp: str = Field(description="Fecha y hora UTC (ISO 8601)")
    bank: str = Field(default="", description="Banco de preguntas (vacío: el principal)")
    git_commit: str = Field(description="Commit del código")
    settings_hash: str = Field(description="Hash de la configuración")
    index_hash: str = Field(description="Hash del índice")
    overrides: list[str] = Field(default_factory=list, description="Sobrescrituras --set")
    interpreter: str = Field(description="Intérprete usado")
    llm_provider: str = Field(description="Proveedor del LLM")
    llm_model: str | None = Field(default=None, description="Modelo del LLM")
    evidence_only: bool = Field(description="Ejecutado sin LLM (--evidence-only)")
    n_questions: int = Field(description="Preguntas evaluadas")
    metrics: EvalMetrics = Field(description="Métricas")
    results: list[EvalQuestionResult] = Field(description="Detalle por pregunta")


class EvalArchiveRun(Contract):
    """Ejecución disponible en el selector del archivo web."""

    run_id: str
    timestamp: str
    n_questions: int
    llm_model: str | None
    evidence_only: bool


class EvalArchiveBank(Contract):
    """Preguntas del banco y ejecuciones guardadas, de más reciente a más antigua."""

    bank: str
    questions: list[EvalQuestion]
    runs: list[EvalArchiveRun]
