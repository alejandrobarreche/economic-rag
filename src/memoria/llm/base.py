"""Interfaz del único LLM del proyecto.

Un proveedor real es una clase registrada en ``registry.llm_providers`` con un
constructor ``(settings)`` y el método :meth:`LLMClient.generate_json`. Lee su clave de la
variable de entorno ``settings.llm.api_key_env`` (cargada desde ``.env``) y nunca la
escribe en trazas ni registros.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Protocol

from pydantic import BaseModel, ValidationError

from memoria.contracts import LLMCall, LLMTask


class LLMError(RuntimeError):
    """Error de configuración o de llamada al LLM."""


class LLMOutputError(LLMError):
    """La respuesta del LLM no es un JSON válido para el esquema pedido."""


class LLMClient(Protocol):
    """Lo que el flujo necesita de un LLM."""

    model: str

    def generate_json[T: BaseModel](
        self, task: LLMTask, system: str, user: str, schema: type[T], *, attempt: int = 1
    ) -> tuple[T, LLMCall]:
        """Devuelve la respuesta validada contra ``schema`` y el registro de la llamada.

        Lanza :class:`LLMOutputError` si la respuesta no valida.
        """
        ...


def with_prompts(call: LLMCall, system: str, user: str, save: bool) -> LLMCall:
    """Añade al registro de la llamada el prompt completo, si se guardan los prompts."""
    if not save:
        return call
    return call.model_copy(update={"system_prompt": system, "user_prompt": user})


def prompt_sha256(system: str, user: str) -> str:
    """Huella del prompt completo enviado."""
    return hashlib.sha256(f"{system}\n\n{user}".encode()).hexdigest()


def estimate_tokens(text: str) -> int:
    """Estimación aproximada de tokens (≈ 4 caracteres por token)."""
    return max(1, len(text) // 4)


def parse_json_response[T: BaseModel](text: str, schema: type[T]) -> T:
    """Extrae el primer objeto JSON de ``text`` (admite bloques ```json) y lo valida."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text[text.find("{") : text.rfind("}") + 1]
    try:
        return schema.model_validate(json.loads(candidate))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise LLMOutputError(f"La respuesta no valida contra {schema.__name__}: {exc}") from exc


def schema_text(schema: type[BaseModel]) -> str:
    """JSON Schema compacto de un contrato, para adjuntarlo al prompt."""
    return json.dumps(schema.model_json_schema(), ensure_ascii=False)
