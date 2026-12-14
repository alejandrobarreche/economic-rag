"""Chats de la interfaz web Botín: modelos disponibles, mensajes y conversaciones."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from memoria.contracts.answer import AnswerStatus
from memoria.contracts.base import Contract


class ModelOption(Contract):
    """Modelo que se puede elegir en el chat (``config/models.yaml``)."""

    id: str = Field(description="Identificador estable de la opción")
    label: str = Field(description="Nombre visible")
    provider: str = Field(description="none | proveedor de LLM registrado")
    model: str | None = Field(default=None, description="Modelo del proveedor")
    base_url: str | None = Field(default=None, description="URL del servidor (ollama)")


class ModelCatalog(Contract):
    """Contenido de ``config/models.yaml``."""

    default: str = Field(description="Id del modelo por defecto")
    models: list[ModelOption] = Field(description="Modelos disponibles")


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


class ChatAsk(Contract):
    """Pregunta enviada a una conversación."""

    text: str = Field(min_length=1, description="Pregunta")
    model_id: str | None = Field(default=None, description="Modelo; por defecto el del chat")
