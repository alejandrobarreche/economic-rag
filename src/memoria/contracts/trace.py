"""Traza completa de una pregunta."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from memoria.contracts.answer import Answer, Draft, VerificationReport
from memoria.contracts.base import Contract
from memoria.contracts.evidence import EvidenceSet, GateDecision
from memoria.contracts.query import QueryPlan, ValidatedPlan


class LLMTask(StrEnum):
    """Tarea de una llamada al LLM."""

    interpret = "interpret"
    draft = "draft"
    semantic_check = "semantic_check"
    rewrite = "rewrite"
    text_repair = "text_repair"


class CallOrigin(StrEnum):
    """De dónde sale la respuesta de una llamada al LLM o al reranker."""

    live = "live"
    cache_hit = "cache_hit"
    replay = "replay"


class LLMCall(Contract):
    """Registro de una llamada al LLM (sin claves ni contenido sensible)."""

    task: LLMTask = Field(description="interpret | draft | semantic_check | rewrite | text_repair")
    model: str = Field(description="Modelo usado")
    prompt_sha256: str = Field(description="Huella del prompt enviado")
    input_tokens: int = Field(ge=0, description="Tokens de entrada")
    output_tokens: int = Field(ge=0, description="Tokens de salida")
    latency_ms: int = Field(ge=0, description="Latencia")
    attempt: int = Field(ge=1, description="Intento (1 = primero)")
    origin: CallOrigin = Field(
        default=CallOrigin.live,
        description="live (API), cache_hit (caché) o replay (caché tras un fallo de la API)",
    )
    system_prompt: str | None = Field(
        default=None, description="Instrucciones enviadas (si pipeline.save_prompts)"
    )
    user_prompt: str | None = Field(
        default=None, description="Entrada enviada (si pipeline.save_prompts)"
    )


class RerankCall(Contract):
    """Registro de una llamada al reranker."""

    model: str = Field(description="Modelo del reranker")
    query: str = Field(description="Consulta reordenada")
    n_texts: int = Field(ge=0, description="Candidatos puntuados")
    latency_ms: int = Field(ge=0, description="Latencia")
    origin: CallOrigin = Field(
        default=CallOrigin.live, description="live, cache_hit o replay (como en LLMCall)"
    )


class Trace(Contract):
    """Todo lo que ocurrió al responder una pregunta. Nunca guarda claves de API."""

    trace_id: str = Field(description="Id de la traza")
    created_at: datetime = Field(description="Fecha y hora (UTC)")
    question: str = Field(description="Pregunta")
    follows: str | None = Field(
        default=None, description="Traza de la que es pregunta de seguimiento (--follow)"
    )
    resolved_question: str | None = Field(
        default=None, description="Pregunta con el contexto heredado que se interpretó"
    )
    settings_hash: str = Field(description="Hash de la configuración")
    index_hash: str = Field(description="Hash del índice")
    plan: QueryPlan | None = Field(default=None, description="Plan de la etapa 1")
    validated_plan: ValidatedPlan | None = Field(default=None, description="Plan validado")
    retrieved_source_ids: list[str] | None = Field(
        default=None, description="Fuentes recuperadas antes de filtrar por suficiencia"
    )
    evidence_set: EvidenceSet | None = Field(default=None, description="Evidencias tras la puerta")
    gate_decision: GateDecision | None = Field(default=None, description="Decisión de la puerta")
    drafts: list[Draft] = Field(default_factory=list, description="Borradores del LLM")
    verifications: list[VerificationReport] = Field(
        default_factory=list, description="Verificación de cada borrador"
    )
    final_draft: Draft | None = Field(
        default=None,
        description="Afirmaciones que llegan a la respuesta, con su respaldo (support)",
    )
    answer: Answer | None = Field(default=None, description="Respuesta final")
    llm_calls: list[LLMCall] = Field(default_factory=list, description="Llamadas al LLM")
    rerank_calls: list[RerankCall] = Field(default_factory=list, description="Llamadas al reranker")
    timings_ms: dict[str, int] = Field(default_factory=dict, description="Tiempo por etapa")
    notes: list[str] = Field(default_factory=list, description="Incidencias del flujo")
