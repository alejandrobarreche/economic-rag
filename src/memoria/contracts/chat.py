"""Chats de la interfaz web Botín: modelos disponibles, mensajes y conversaciones."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field

from memoria.contracts.answer import AnswerLanguage, AnswerStatus, AnswerTable
from memoria.contracts.base import Contract
from memoria.contracts.evidence import Citation


class ModelOption(Contract):
    """Modelo que se puede elegir en el chat (``config/models.yaml``)."""

    id: str = Field(description="Identificador estable de la opción")
    label: str = Field(description="Nombre visible")
    provider: str = Field(description="none | proveedor de LLM registrado")
    model: str | None = Field(default=None, description="Modelo del proveedor")
    base_url: str | None = Field(default=None, description="URL del servidor (ollama)")
    description: str | None = Field(default=None, description="Una línea para el menú")
    icon: str | None = Field(
        default=None, pattern=r"^[a-z0-9-]+$", description="SVG de web/static/icons/, sin extensión"
    )
    free: bool = Field(default=False, description="Usarlo no cuesta dinero: se muestra «0 €»")


class ModelCatalog(Contract):
    """Contenido de ``config/models.yaml``."""

    default: str = Field(description="Id del modelo por defecto")
    models: list[ModelOption] = Field(description="Modelos disponibles")


class ChatOptions(Contract):
    """Ajustes de una conversación. ``None`` = el valor de ``config/settings.yaml``."""

    evidence_only: bool = Field(default=False, description="Responder sin LLM, solo con fuentes")
    max_sources: int | None = Field(
        default=None, ge=1, le=20, description="Textos por subpregunta (retrieval.top_k_final)"
    )
    max_per_document: int | None = Field(
        default=None, ge=1, le=10, description="Textos de un mismo documento"
    )
    temperature: float | None = Field(default=None, ge=0, le=1, description="llm.temperature")
    reasoning_effort: Literal["disabled", "low", "medium", "high"] | None = Field(
        default=None, description="llm.reasoning_effort (solo openai_compatible)"
    )
    answer_language: AnswerLanguage | None = Field(
        default=None, description="Idioma de la redacción"
    )
    semantic_check: bool | None = Field(
        default=None, description="Comprobar con el LLM que la evidencia respalda cada afirmación"
    )
    reuse_answers: bool | None = Field(
        default=None, description="Usar la respuesta del LLM guardada para el mismo prompt"
    )


class ChatRole(StrEnum):
    """Quién escribe el mensaje."""

    user = "user"
    assistant = "assistant"


class ChatMessage(Contract):
    """Mensaje de una conversación."""

    role: ChatRole = Field(description="user | assistant")
    content: str = Field(description="Texto en Markdown")
    created_at: datetime = Field(description="Fecha del mensaje")
    model: ModelOption | None = Field(
        default=None, description="Modelo con que se respondió (solo assistant)"
    )
    options: ChatOptions | None = Field(
        default=None, description="Ajustes con que se respondió (solo assistant)"
    )
    trace_id: str | None = Field(default=None, description="Traza del flujo RAG")
    status: AnswerStatus | None = Field(default=None, description="Estado de la respuesta")
    suggestions: list[str] = Field(default_factory=list, description="Seguimientos con respaldo")
    error: str | None = Field(default=None, description="Error si el flujo falló")


class Chat(Contract):
    """Conversación guardada en ``data/chats/<chat_id>.json``."""

    chat_id: str = Field(description="Id de la conversación")
    title: str = Field(description="Título (la primera pregunta, recortada)")
    created_at: datetime = Field(description="Creación")
    updated_at: datetime = Field(description="Último mensaje")
    model_id: str = Field(description="Modelo elegido ahora en la conversación")
    options: ChatOptions = Field(default_factory=ChatOptions, description="Ajustes elegidos")
    messages: list[ChatMessage] = Field(default_factory=list, description="Mensajes")


class ChatSummary(Contract):
    """Entrada de la barra lateral."""

    chat_id: str = Field(description="Id de la conversación")
    title: str = Field(description="Título")
    updated_at: datetime = Field(description="Último mensaje")
    model_id: str = Field(description="Modelo elegido")


class ChatCreate(Contract):
    """Petición de conversación nueva."""

    model_id: str | None = Field(default=None, description="Modelo; por defecto el del catálogo")


class ChatUpdate(Contract):
    """Cambios de una conversación."""

    model_id: str | None = Field(default=None, description="Modelo nuevo")
    title: str | None = Field(default=None, description="Título nuevo")
    options: ChatOptions | None = Field(default=None, description="Ajustes nuevos")


class ChatAsk(Contract):
    """Pregunta enviada a una conversación."""

    text: str = Field(min_length=1, description="Pregunta")
    model_id: str | None = Field(default=None, description="Modelo; por defecto el del chat")
    options: ChatOptions | None = Field(
        default=None, description="Ajustes; por defecto los del chat"
    )


class CitationClaim(Contract):
    """Afirmación renderizada a la que acompaña una cita."""

    claim_id: str
    text: str


class ChatCitation(Contract):
    """Pasaje o datos que respaldan una cita de una respuesta guardada."""

    citation: Citation
    author: str | None = None
    period: tuple[int, int] | None = None
    text: str | None = None
    context_before: str | None = None
    context_after: str | None = None
    table: AnswerTable | None = None
    claims: list[CitationClaim] = Field(default_factory=list)


class CitationReportInput(Contract):
    """Afirmación marcada por el lector en la ficha de una cita."""

    claim_id: str = Field(min_length=1, max_length=100)


class CitationReport(CitationClaim):
    """Aviso de que una evidencia no respalda una afirmación concreta."""

    chat_id: str
    trace_id: str
    evidence_id: str
    question: str
    citation: Citation
    chunk_id: str | None = None
    marked_at: datetime
