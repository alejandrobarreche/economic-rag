"""Preguntas de seguimiento (``memoria ask --follow <traza>``), sin LLM.

Lo que la pregunta nueva no dice (de qué se habla, dónde o cuándo) se toma del plan de la
traza anterior y se añade a la pregunta como contexto entre paréntesis; después la
pregunta sigue el flujo normal. «¿Y el desempleo?» tras una pregunta sobre la inflación en
España entre 1960 y 2020 se interpreta como «¿Y el desempleo? (en España, entre 1960 y
2020)».
"""

from __future__ import annotations

import re

from memoria.contracts import Catalog, QueryPlan, QuestionType
from memoria.contracts.catalog import normalize_text
from memoria.pipeline.interpret import (
    DECADE_FULL_RE,
    DECADE_NUM_RE,
    DECADE_WORD_RE,
    RANGE_PATTERNS,
    SINGLE_YEAR_RE,
    analyze,
    match_terms,
)
from memoria.spanish import phrase


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} y {parts[-1]}"


# Solo añadir texto libre cuando el nuevo turno remite al anterior. Los indicadores
# y episodios del catálogo siguen teniendo prioridad.
_REFERENCE = re.compile(
    r"\b(?:este tema|ese tema|este episodio|ese episodio|este periodo|ese periodo|"
    r"lo anterior|al respecto|sobre (?:eso|ello)|esa figura|esa persona|esas fuentes|"
    r"fuentes disponibles|sus consecuencias|sus causas|esos datos)\b"
    r"|^[¿¡ ]*(?:y |por que[? ]*$|como respondieron los gobiernos|"
    r"que (?:consecuencias|factores|efectos|causas)|puedes ampliar|cuentame mas)"
)
_TOPIC = " (Tema anterior: "


def refers_to_previous(question: str) -> bool:
    return bool(_REFERENCE.search(normalize_text(question)))


def _free_topic(previous: QueryPlan, catalog: Catalog) -> str:
    """Separar el tema de las fechas y territorios, que pueden cambiar en cada turno."""
    _, marker, inherited = previous.question.rpartition(_TOPIC)
    if marker and inherited.endswith(")"):
        return inherited[:-1]

    # match_terms sustituye con espacios sin alterar las posiciones. Conservar
    # mayúsculas y tildes del original en el texto que llega a la búsqueda.
    original = " ".join(previous.question.split())
    norm = normalize_text(original)
    if len(norm) != len(original):
        original = norm
    _, masked = match_terms(norm, catalog.match_terms("territories"))
    for pattern in (*RANGE_PATTERNS, DECADE_FULL_RE, DECADE_WORD_RE, DECADE_NUM_RE, SINGLE_YEAR_RE):
        masked = pattern.sub(lambda m: " " * len(m[0]), masked)
    masked = re.sub(r"\b(?:en|de|desde|hasta) (?= )", lambda m: " " * len(m[0]), masked)
    topic = "".join(c if m != " " else " " for c, m in zip(original, masked, strict=True))
    return " ".join(topic.split()).strip("¿?., ")


def resolve_follow_up(question: str, previous: QueryPlan, catalog: Catalog) -> str:
    """La pregunta con el contexto que le falta del plan anterior (o tal cual si no falta)."""
    if previous.type == QuestionType.out_of_scope:
        return question
    feats = analyze(normalize_text(question), catalog)
    subs = previous.subquestions
    free_subject = not any(sq.indicators or sq.episodes for sq in subs)
    if free_subject and not refers_to_previous(question):
        return question
    context: list[str] = []
    topic = ""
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
        elif free_subject:
            topic = _free_topic(previous, catalog)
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
    resolved = f"{question.rstrip()} ({', '.join(context)})" if context else question
    return f"{resolved}{_TOPIC}{topic})" if topic else resolved
