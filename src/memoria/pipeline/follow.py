"""Preguntas de seguimiento (``memoria ask --follow <traza>``), sin LLM.

Lo que la pregunta nueva no dice (de qué se habla, dónde o cuándo) se toma del plan de la
traza anterior y se añade a la pregunta como contexto entre paréntesis; después la
pregunta sigue el flujo normal. «¿Y el desempleo?» tras una pregunta sobre la inflación en
España entre 1960 y 2020 se interpreta como «¿Y el desempleo? (en España, entre 1960 y
2020)».
"""

from __future__ import annotations

from memoria.contracts import Catalog, QueryPlan
from memoria.contracts.catalog import normalize_text
from memoria.pipeline.interpret import analyze
from memoria.spanish import phrase


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} y {parts[-1]}"


def resolve_follow_up(question: str, previous: QueryPlan, catalog: Catalog) -> str:
    """La pregunta con el contexto que le falta del plan anterior (o tal cual si no falta)."""
    feats = analyze(normalize_text(question), catalog)
    subs = previous.subquestions
    context: list[str] = []
    if not feats.indicators and not feats.episodes:
        subjects = [
            phrase(ind.name_es, common=True)
            for i in _unique([i for sq in subs for i in sq.indicators])
            if (ind := catalog.indicator(i)) is not None
        ] or [
            phrase(ep.name_es, ep.article_es)
            for e in _unique([e for sq in subs for e in sq.episodes])
            if (ep := catalog.episode(e)) is not None
        ]
        if subjects:
            context.append(_join(subjects))
    if not feats.territories:
        names = [
            ter.name_es
            for t in _unique([t for sq in subs for t in sq.territories])
            if (ter := catalog.territory(t)) is not None
        ]
        if names:
            context.append(f"en {_join(names)}")
    periods = [sq.period for sq in subs if sq.period]
    if feats.period() is None and periods:
        start, end = min(p[0] for p in periods), max(p[1] for p in periods)
        context.append(f"en {start}" if start == end else f"entre {start} y {end}")
    if not context:
        return question
    return f"{question.rstrip()} ({', '.join(context)})"
