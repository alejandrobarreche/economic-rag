"""Seguimientos de lectura con un pasaje concreto del corpus local."""

from __future__ import annotations

import re

import duckdb
from pydantic import TypeAdapter

from memoria.config import Settings, index_dir, load_sources, read_yaml
from memoria.contracts import (
    Catalog,
    Citation,
    Evidence,
    QueryPlan,
    QuestionType,
    Trace,
    normalize_text,
)
from memoria.contracts.query import ReadingQuestion
from memoria.data.queries import matching_passage
from memoria.indexing.run import CHUNKS_FILE


def _applicable(plan: QueryPlan, catalog: Catalog, item: ReadingQuestion) -> bool:
    text = normalize_text(plan.question)
    named = re.search(rf"\b{re.escape(normalize_text(item.surname))}\b", text)
    broad = re.search(
        r"\b(figuras?|personajes?|personas?|lideres?|economistas?|dirigentes?|"
        r"quien(?:es)? (?:tuvo|tuvieron) (?:mas|mayor) influencia)\b",
        text,
    )
    if not named and not broad:
        return False
    for sq in plan.subquestions:
        places = [catalog.territory(code) for code in sq.territories]
        if places and not any(
            t and (t.code == item.territory or item.territory in t.coverage_countries)
            for t in places
        ):
            continue
        if not named and (not places or sq.indicators or sq.episodes):
            continue
        if sq.period and not (sq.period[0] <= item.period[0] and item.period[1] <= sq.period[1]):
            continue
        return True
    return False


def readings(
    plan: QueryPlan, settings: Settings, catalog: Catalog, *, selected: str | None = None
) -> dict[str, Evidence]:
    """Comprobar el respaldo al mostrar la pregunta y otra vez al seleccionarla."""
    config = settings.paths.config / "follow_ups.yaml"
    path = index_dir(settings) / CHUNKS_FILE
    if not config.is_file() or not path.is_file() or plan.type == QuestionType.out_of_scope:
        return {}
    items = TypeAdapter(list[ReadingQuestion]).validate_python(read_yaml(config))
    text = normalize_text(plan.question)
    named = [item for item in items if normalize_text(item.surname) in text]
    candidates = [
        item
        for item in (named or items)
        if (selected is None or item.question == selected)
        and item.question != plan.question
        and _applicable(plan, catalog, item)
    ]
    if not candidates:
        return {}
    sources = {s.id: s for s in load_sources(settings.root) if s.status == "active"}
    matches = {}
    with duckdb.connect() as con:
        for item in candidates:
            source = sources.get(item.source)
            if not source:
                continue
            doc = next((d for d in source.downloads if d.title == item.title), None)
            if not doc:
                continue
            hit = matching_passage(con, str(path), item.source, item.title, item.anchors)
            if not hit or item.person not in hit[1]:
                continue
            matches[item.question] = Evidence(
                evidence_id="E1",
                kind="text",
                subquestion_ids=["q1"],
                chunk_id=hit[0],
                text=hit[1],
                period=doc.period,
                citation=Citation(
                    source_id=source.id,
                    title=item.title,
                    publisher=source.publisher,
                    category=source.category,
                    url=doc.url,
                    downloaded_at=source.downloaded_at,
                ),
            )
    return matches


def supporting_passages(trace: Trace) -> dict[str, Evidence]:
    """Ofrecer solo fragmentos citados en la respuesta anterior."""
    if not trace.answer or not trace.evidence_set or trace.answer.status == "evidence_only":
        return {}
    result = {}
    for ref in trace.answer.sources:
        ev = trace.evidence_set.get(ref.evidence_id)
        if ev and ev.text and ev.chunk_id:
            question = f"¿Qué pasaje de «{ev.citation.title}» respalda la respuesta?"
            result.setdefault(question, ev)
    return result
