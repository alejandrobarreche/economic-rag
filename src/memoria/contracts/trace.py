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
    text_repair = "text_repair"


class LLMCall(Contract):
    """Registro de una llamada al LLM (sin claves ni contenido sensible)."""

    task: LLMTask = Field(description="interpret | draft | semantic_check | text_repair")
    model: str = Field(description="Modelo usado")
    prompt_sha256: str = Field(description="Huella del prompt enviado")
    input_tokens: int = Field(ge=0, description="Tokens de entrada")
    output_tokens: int = Field(ge=0, description="Tokens de salida")
    latency_ms: int = Field(ge=0, description="Latencia")
    attempt: int = Field(ge=1, description="Intento (1 = primero)")
    system_prompt: str | None = Field(
        default=None, description="Instrucciones enviadas (si pipeline.save_prompts)"
    )
    user_prompt: str | None = Field(
        default=None, description="Entrada enviada (si pipeline.save_prompts)"
    )


class Trace(Contract):
    """Todo lo que ocurrió al responder una pregunta. Nunca guarda claves de API."""

    trace_id: str = Field(description="Id de la traza")
    created_at: datetime = Field(description="Fecha y hora (UTC)")
    question: str = Field(description="Pregunta")
    settings_hash: str = Field(description="Hash de la configuración")
    index_hash: str = Field(description="Hash del índice")
    plan: QueryPlan | None = Field(default=None, description="Plan de la etapa 1")
    validated_plan: ValidatedPlan | None = Field(default=None, description="Plan validado")
    evidence_set: EvidenceSet | None = Field(default=None, description="Evidencias tras la puerta")
    gate_decision: GateDecision | None = Field(default=None, description="Decisión de la puerta")
    drafts: list[Draft] = Field(default_factory=list, description="Borradores del LLM")
    verifications: list[VerificationReport] = Field(
        default_factory=list, description="Verificación de cada borrador"
    )
    answer: Answer | None = Field(default=None, description="Respuesta final")
    llm_calls: list[LLMCall] = Field(default_factory=list, description="Llamadas al LLM")
    timings_ms: dict[str, int] = Field(default_factory=dict, description="Tiempo por etapa")
    notes: list[str] = Field(default_factory=list, description="Incidencias del flujo")
