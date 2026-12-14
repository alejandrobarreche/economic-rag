"""Proveedor ``openai_compatible``: cualquier API con el formato de chat de OpenAI.

Sirve para OpenRouter, OpenAI, DeepInfra, NVIDIA Build, Together, Fireworks y Ollama
(``/v1``) cambiando solo la URL base, el modelo y la clave. La clave y la URL se leen de
las variables ``llm.api_key_env`` y ``llm.base_url_env`` (``.env``); ``llm.base_url`` en
``settings.yaml`` solo se usa si la variable no existe.

JSON fiable: pide salida estructurada con el JSON Schema del contrato
(``llm.response_format``), valida la respuesta y, si no valida, repite la petición una vez
con el error para que el modelo la corrija.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx
from pydantic import BaseModel

from memoria import registry
from memoria.config import Settings
from memoria.contracts import LLMCall, LLMTask
from memoria.llm.base import LLMError, LLMOutputError, parse_json_response, prompt_sha256
from memoria.net import APIError, env_value, post_json

REPAIR_PROMPT = (
    "Tu respuesta anterior no es válida: {error}\n"
    "Devuelve solo el JSON corregido, que cumpla el esquema, sin texto alrededor."
)


@registry.llm_providers.register("openai_compatible")
class OpenAICompatibleLLM:
    """Cliente de ``POST {base_url}/chat/completions``."""

    def __init__(self, settings: Settings, *, client: httpx.Client | None = None) -> None:
        cfg = settings.llm
        if not cfg.model:
            raise LLMError("openai_compatible necesita llm.model en config/settings.yaml")
        self.cfg = cfg
        self.model = cfg.model
        try:
            self.api_key = env_value(cfg.api_key_env, "la clave del LLM")
        except APIError as exc:
            raise LLMError(str(exc)) from exc
        base_url = os.environ.get(cfg.base_url_env, "").strip() or cfg.base_url
        if not base_url:
            raise LLMError(f"Falta la URL del LLM: define {cfg.base_url_env} en .env")
        self.url = f"{base_url.rstrip('/')}/chat/completions"
        self.client = client or httpx.Client()

    def _body(self, messages: list[dict[str, str]], schema: type[BaseModel]) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.max_output_tokens,
        }
        if self.cfg.response_format == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": False,
                    "schema": schema.model_json_schema(),
                },
            }
        elif self.cfg.response_format == "json_object":
            body["response_format"] = {"type": "json_object"}
        effort = self.cfg.reasoning_effort
        if effort == "disabled":
            body["reasoning"] = {"enabled": False}
        elif effort:
            body["reasoning"] = {"effort": effort, "exclude": True}
        return body

    def _chat(self, messages: list[dict[str, str]], schema: type[BaseModel]) -> tuple[str, dict]:
        try:
            data = post_json(
                self.client,
                self.url,
                self._body(messages, schema),
                api_key=self.api_key,
                timeout_s=self.cfg.timeout_s,
                max_retries=self.cfg.max_retries,
                backoff_s=self.cfg.retry_backoff_s,
            )
        except APIError as exc:
            raise LLMError(f"El LLM ({self.model}) no responde: {exc}") from exc
        if "error" in data:
            raise LLMError(f"El LLM ({self.model}) devolvió un error: {data['error']}")
        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        if not content.strip() and choice.get("finish_reason") == "length":
            raise LLMOutputError(
                "El modelo agotó llm.max_output_tokens antes de escribir la respuesta"
            )
        return content, data.get("usage") or {}

    def generate_json[T: BaseModel](
        self, task: LLMTask, system: str, user: str, schema: type[T], *, attempt: int = 1
    ) -> tuple[T, LLMCall]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        start = time.perf_counter()
        tokens_in = tokens_out = 0
        result: T | None = None
        for repair in range(2):
            content, usage = self._chat(messages, schema)
            tokens_in += int(usage.get("prompt_tokens") or 0)
            tokens_out += int(usage.get("completion_tokens") or 0)
            try:
                result = parse_json_response(content, schema)
                break
            except LLMOutputError as exc:
                if repair == 1:
                    raise
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": REPAIR_PROMPT.format(error=exc)},
                ]
        assert result is not None
        call = LLMCall(
            task=task,
            model=self.model,
            prompt_sha256=prompt_sha256(system, user),
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            latency_ms=int((time.perf_counter() - start) * 1000),
            attempt=attempt,
        )
        return result, call
