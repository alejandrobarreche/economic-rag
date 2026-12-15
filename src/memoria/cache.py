"""Caché de respuestas del LLM y del reranker, y modo repetición.

Cada respuesta válida se guarda en ``data/cache/<tipo>/<sha256>.json``:

- LLM: clave = tarea + modelo + ``prompt_sha256`` (el prompt ya incluye los fallos del
  borrador anterior, así que cada intento tiene su clave). La temperatura y el
  razonamiento se añaden solo si no son los de base (0 y sin razonamiento).
- Reranker: clave = modelo + consulta + huella de cada texto.

Modos (``llm.cache`` y ``retrieval.reranker.cache``):

- ``read_write``: si la entrada está guardada se usa sin llamar a la API
  (``origin = cache_hit``); si no, se llama y se guarda.
- ``write``: se llama siempre y se guarda; lo guardado solo se usa como repetición.
- ``off``: ni se lee ni se escribe.

Repetición (``pipeline.replay_on_failure``): si la API falla (429, red, timeout) y la
misma entrada está guardada, se usa (``origin = replay``). Un JSON mal formado del
modelo no es un fallo de la API y no se repite.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from memoria.config import Settings
from memoria.contracts import CallOrigin, LLMCall, LLMTask, RerankCall
from memoria.llm.base import LLMClient, LLMError, LLMOutputError, prompt_sha256


def cache_key(*parts: str) -> str:
    """Huella sha256 de las partes de una clave."""
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


class JSONCache:
    """Un archivo JSON por clave en una carpeta."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def path(self, key: str) -> Path:
        return self.folder / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.path(key)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def put(self, key: str, payload: dict[str, Any]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.path(key).with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path(key))


class CachedLLM:
    """Envuelve el LLM configurado con la caché y el modo repetición."""

    def __init__(self, inner: LLMClient, settings: Settings) -> None:
        self.inner = inner
        self.model = inner.model
        self.mode = settings.llm.cache
        self.replay = settings.pipeline.replay_on_failure
        self.store = JSONCache(settings.paths.cache / "llm")
        self.variant: list[str] = []
        if settings.llm.temperature:
            self.variant.append(f"temperature={settings.llm.temperature:g}")
        if settings.llm.reasoning_effort not in (None, "disabled"):
            self.variant.append(f"reasoning={settings.llm.reasoning_effort}")

    def _key(self, task: LLMTask, system: str, user: str) -> str:
        return cache_key(task.value, self.model, prompt_sha256(system, user), *self.variant)

    def _from_cache[T: BaseModel](
        self, key: str, schema: type[T], origin: CallOrigin, attempt: int
    ) -> tuple[T, LLMCall] | None:
        entry = self.store.get(key)
        if entry is None:
            return None
        try:
            result = schema.model_validate(entry["response"])
            call = LLMCall.model_validate(entry["call"])
        except (KeyError, ValueError):
            return None
        return result, call.model_copy(update={"origin": origin, "attempt": attempt})

    def generate_json[T: BaseModel](
        self, task: LLMTask, system: str, user: str, schema: type[T], *, attempt: int = 1
    ) -> tuple[T, LLMCall]:
        key = self._key(task, system, user)
        if self.mode == "read_write":
            hit = self._from_cache(key, schema, CallOrigin.cache_hit, attempt)
            if hit is not None:
                return hit
        try:
            result, call = self.inner.generate_json(task, system, user, schema, attempt=attempt)
        except LLMOutputError:
            raise
        except LLMError:
            replayed = self._from_cache(key, schema, CallOrigin.replay, attempt)
            if self.replay and replayed is not None:
                return replayed
            raise
        if self.mode != "off":
            self.store.put(
                key,
                {
                    "task": task.value,
                    "model": self.model,
                    "response": result.model_dump(mode="json"),
                    "call": call.model_dump(mode="json"),
                },
            )
        return result, call


def wrap_llm(llm: LLMClient, settings: Settings) -> LLMClient:
    """El LLM con caché, salvo que no haga falta (``off`` y sin repetición)."""
    if settings.llm.cache == "off" and not settings.pipeline.replay_on_failure:
        return llm
    return CachedLLM(llm, settings)


class CachedReranker:
    """Envuelve un reranker con la caché y el modo repetición."""

    def __init__(self, inner: Any, settings: Settings, error: type[Exception]) -> None:
        cfg = settings.retrieval.reranker
        self.inner = inner
        self.model = cfg.model
        self.mode = cfg.cache
        self.replay = settings.pipeline.replay_on_failure
        self.error = error
        self.store = JSONCache(settings.paths.cache / "rerank")

    def _key(self, query: str, texts: list[str]) -> str:
        hashes = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]
        return cache_key(self.model, query, *hashes)

    def _from_cache(self, key: str, n: int) -> list[float] | None:
        entry = self.store.get(key)
        scores = entry.get("scores") if entry else None
        if not isinstance(scores, list) or len(scores) != n:
            return None
        return [float(s) for s in scores]

    def score_logged(self, query: str, texts: list[str]) -> tuple[list[float], RerankCall]:
        """Puntuaciones y registro de la llamada (con su origen)."""
        start = time.perf_counter()
        key = self._key(query, texts)

        def call(origin: CallOrigin) -> RerankCall:
            return RerankCall(
                model=self.model,
                query=query,
                n_texts=len(texts),
                latency_ms=int((time.perf_counter() - start) * 1000),
                origin=origin,
            )

        if self.mode == "read_write":
            hit = self._from_cache(key, len(texts))
            if hit is not None:
                return hit, call(CallOrigin.cache_hit)
        try:
            scores = self.inner.score(query, texts)
        except self.error:
            replayed = self._from_cache(key, len(texts))
            if self.replay and replayed is not None:
                return replayed, call(CallOrigin.replay)
            raise
        if self.mode != "off":
            self.store.put(key, {"model": self.model, "query": query, "scores": scores})
        return scores, call(CallOrigin.live)

    def score(self, query: str, texts: list[str]) -> list[float]:
        return self.score_logged(query, texts)[0]
