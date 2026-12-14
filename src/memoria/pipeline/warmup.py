"""Precarga de lo que tarda en cargarse la primera vez: índice, embedder y reranker local.

``warm_up(settings)`` deja en memoria del proceso el índice de la configuración actual
(fragmentos, Qdrant, BM25 y el modelo de embeddings, con una consulta de prueba para
inicializarlo) y, si el reranker está activo y su clase declara ``local = True``, también
su modelo. El reranker por API no se precarga: no hay nada que cargar y una llamada
gastaría cuota. La interfaz lo llama al arrancar.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from memoria import registry
from memoria.config import Settings
from memoria.indexing.run import load_index
from memoria.pipeline.rerank import get_reranker

WARMUP_QUERY = "precarga"


@dataclass
class WarmupReport:
    """Milisegundos de cada parte precargada."""

    timings_ms: dict[str, int] = field(default_factory=dict)


def warm_up(settings: Settings) -> WarmupReport:
    """Carga el índice, el embedder y el reranker local de la configuración actual."""
    report = WarmupReport()

    def timed(name: str, action) -> None:
        start = time.perf_counter()
        action()
        report.timings_ms[name] = int((time.perf_counter() - start) * 1000)

    index = None

    def load() -> None:
        nonlocal index
        index = load_index(settings)

    timed("index", load)
    timed("embedder", lambda: index.embedder.embed_query(WARMUP_QUERY))
    reranker = settings.retrieval.reranker
    if reranker.enabled and getattr(registry.rerankers.get(reranker.provider), "local", False):
        timed("reranker", lambda: get_reranker(settings).inner.score(WARMUP_QUERY, ["precarga"]))
    return report
