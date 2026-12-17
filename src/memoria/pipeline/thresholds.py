"""Umbrales de una evidencia de texto, comunes a la puerta y a la búsqueda por apartados."""

from __future__ import annotations

from memoria.config import Settings
from memoria.contracts import Evidence


def text_passes(ev: Evidence, siblings: list[Evidence], settings: Settings) -> bool:
    """¿Llega un fragmento de texto a los umbrales de la puerta?

    Sin reranker: similitud densa ≥ ``min_dense_similarity``. Con reranker:
    puntuación ≥ ``min_rerank_score`` y ≥ ``min_rerank_ratio`` × la mejor puntuación de
    los fragmentos de su subpregunta (``siblings``), salvo que por sí sola llegue a
    ``strong_rerank_score``; con ``require_dense_with_rerank``,
    además, la similitud densa mínima (doble llave).
    """
    gate = settings.retrieval.gate
    dense_ok = ev.dense_similarity is not None and ev.dense_similarity >= gate.min_dense_similarity
    if not settings.retrieval.reranker.enabled:
        return dense_ok
    if ev.rerank_score is None or ev.rerank_score < gate.min_rerank_score:
        return False
    best = max((e.rerank_score for e in siblings if e.rerank_score is not None), default=0.0)
    strong = gate.strong_rerank_score is not None and ev.rerank_score >= gate.strong_rerank_score
    if gate.min_rerank_ratio and not strong and ev.rerank_score < gate.min_rerank_ratio * best:
        return False
    return dense_ok or not gate.require_dense_with_rerank
