"""Rerankers: reordenan los candidatos de la búsqueda híbrida.

Cada reranker es una clase registrada en ``registry.rerankers`` con un constructor
``(settings)`` y el método ``score(query, texts)``, que devuelve una puntuación por texto
en el mismo orden. ``retrieval.reranker.provider`` elige cuál se usa.

- ``cross_encoder``: modelo local de sentence-transformers (sin red).
- ``api``: ``POST {base_url}/rerank`` con el formato de OpenRouter, Cohere y Jina
  (``model``, ``query``, ``documents`` → ``results[].index`` y ``relevance_score``).
"""

from __future__ import annotations

from typing import Protocol

import httpx

from memoria import registry
from memoria.cache import CachedReranker
from memoria.config import Settings
from memoria.indexing.embeddings import EmbedderError
from memoria.net import APIError, env_value, post_json


class RerankerError(RuntimeError):
    """Error de configuración o de llamada al reranker."""


class Reranker(Protocol):
    """Lo que la recuperación necesita de un reranker."""

    def score(self, query: str, texts: list[str]) -> list[float]:
        """Una puntuación por texto, en el orden recibido; mayor = más relevante."""
        ...


@registry.rerankers.register("cross_encoder")
class CrossEncoderReranker:
    """Cross-encoder local de sentence-transformers."""

    local = True  # warm_up carga el modelo al arrancar

    def __init__(self, settings: Settings) -> None:
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise EmbedderError(
                'El reranker necesita sentence-transformers: pip install -e ".[embeddings]"'
            ) from exc
        self.model = CrossEncoder(settings.retrieval.reranker.model)

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(query, t) for t in texts])]


@registry.rerankers.register("api")
class APIReranker:
    """Reranker por API compatible con ``/rerank`` (OpenRouter, Cohere, Jina)."""

    local = False  # nada que precargar; una llamada de prueba gastaría cuota

    def __init__(self, settings: Settings, *, client: httpx.Client | None = None) -> None:
        cfg = settings.retrieval.reranker
        self.cfg = cfg
        try:
            self.api_key = env_value(cfg.api_key_env, "la clave del reranker")
            base_url = env_value(cfg.base_url_env, "la URL del reranker")
        except APIError as exc:
            raise RerankerError(str(exc)) from exc
        self.url = f"{base_url.rstrip('/')}/rerank"
        self.client = client or httpx.Client()

    def score(self, query: str, texts: list[str]) -> list[float]:
        try:
            data = post_json(
                self.client,
                self.url,
                {"model": self.cfg.model, "query": query, "documents": texts},
                api_key=self.api_key,
                timeout_s=self.cfg.timeout_s,
                max_retries=self.cfg.max_retries,
                backoff_s=2.0,
            )
        except APIError as exc:
            raise RerankerError(f"El reranker ({self.cfg.model}) no responde: {exc}") from exc
        scores = [0.0] * len(texts)
        seen = set()
        for item in data.get("results") or []:
            index = item.get("index")
            if isinstance(index, int) and 0 <= index < len(texts):
                scores[index] = float(item.get("relevance_score") or 0.0)
                seen.add(index)
        if len(seen) != len(texts):
            raise RerankerError(
                f"El reranker devolvió {len(seen)} puntuaciones para {len(texts)} textos"
            )
        return scores


_MODELS: dict[tuple[str, str], Reranker] = {}


def get_reranker(settings: Settings) -> CachedReranker:
    """Reranker configurado con la caché de ``retrieval.reranker.cache`` y la repetición.

    El modelo se crea una vez por proveedor y modelo (precarga); la envoltura de la caché
    se crea en cada llamada porque depende de la configuración y de la carpeta de datos.
    """
    from dotenv import load_dotenv

    cfg = settings.retrieval.reranker
    key = (cfg.provider, cfg.model)
    if key not in _MODELS:
        load_dotenv(settings.root / ".env", override=False)
        _MODELS[key] = registry.rerankers.get(cfg.provider)(settings)
    return CachedReranker(_MODELS[key], settings, RerankerError)
