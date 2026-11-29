"""Reciprocal Rank Fusion (RRF) de varias listas ordenadas."""

from __future__ import annotations


def rrf_fuse(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fusiona listas de ids ordenadas: ``score(d) = Σ 1 / (k + rango)``, rango desde 1.

    Devuelve ``(id, score)`` de mayor a menor; los empates se resuelven por la primera
    aparición para que el resultado sea determinista.
    """
    scores: dict[str, float] = {}
    first_seen: dict[str, int] = {}
    order = 0
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
            if item not in first_seen:
                first_seen[item] = order
                order += 1
    return sorted(scores.items(), key=lambda kv: (-kv[1], first_seen[kv[0]]))
