"""Proveedor ``ollama``: un modelo local servido por Ollama (``ollama serve``).

No necesita clave de API. Pide la salida con el JSON Schema del contrato (``format``) y
la valida igual que cualquier otro proveedor.
"""

from __future__ import annotations

import json
import time

import httpx
from pydantic import BaseModel

from memoria import registry
from memoria.config import Settings
from memoria.contracts import LLMCall, LLMTask
from memoria.llm.base import LLMError, parse_json_response, prompt_sha256

DEFAULT_BASE_URL = "http://localhost:11434"


@registry.llm_providers.register("ollama")
class OllamaLLM:
    """Cliente de la API de chat de Ollama."""

    def __init__(self, settings: Settings) -> None:
        if not settings.llm.model:
            raise LLMError("ollama necesita llm.model (por ejemplo, gemma3:4b)")
        self.model = settings.llm.model
        self.base_url = (settings.llm.base_url or DEFAULT_BASE_URL).rstrip("/")
        self.temperature = settings.llm.temperature
        self.max_output_tokens = settings.llm.max_output_tokens
        self.timeout_s = settings.llm.timeout_s

    def generate_json[T: BaseModel](
        self, task: LLMTask, system: str, user: str, schema: type[T], *, attempt: int = 1
    ) -> tuple[T, LLMCall]:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": schema.model_json_schema(),
            "options": {"temperature": self.temperature, "num_predict": self.max_output_tokens},
        }
        start = time.perf_counter()
        try:
            response = httpx.post(f"{self.base_url}/api/chat", json=body, timeout=self.timeout_s)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise LLMError(f"Ollama ({self.base_url}) no responde: {exc}") from exc
        result = parse_json_response(data.get("message", {}).get("content", ""), schema)
        call = LLMCall(
            task=task,
            model=self.model,
            prompt_sha256=prompt_sha256(system, user),
            input_tokens=int(data.get("prompt_eval_count") or 0),
            output_tokens=int(data.get("eval_count") or 0),
            latency_ms=int((time.perf_counter() - start) * 1000),
            attempt=attempt,
        )
        return result, call
