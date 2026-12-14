"""Inventario de series para seguimientos que preguntan qué datos se pueden consultar."""

from __future__ import annotations

import re
from collections import defaultdict

from memoria.config import Settings
from memoria.contracts import (
    Answer,
    AnswerSection,
    AnswerStatus,
    AnswerTable,
    Catalog,
    GateDecision,
    GateStatus,
    SourceRef,
    Trace,
    ValidatedPlan,
    normalize_text,
)
from memoria.pipeline.assemble import abstention, render_markdown
from memoria.pipeline.retrieve import retrieve

_AVAILABILITY = re.compile(
    r"(?:que (?:datos|series|indicadores) (?:hay(?: disponibles)?|tienes|estan disponibles)"
    r"(?: sobre (?:este tema|ese tema|eso|ello))?|que periodo cubren las fuentes disponibles)"
)


def asks_for_data(question: str) -> bool:
    return bool(_AVAILABILITY.fullmatch(normalize_text(question).strip("¿? .")))


def inventory(trace: Trace, vplan: ValidatedPlan, settings: Settings, catalog: Catalog) -> Answer:
    """Contar años observados, sin exigir la continuidad necesaria para una tendencia."""
    [sq] = vplan.plan.subquestions
    places = [catalog.territory(code) for code in sq.territories]
    countries = [code for place in places for code in (place.coverage_countries or [place.code])]
    query = sq.model_copy(
        update={
            "territories": list(dict.fromkeys(countries)),
        }
    )
    plan = vplan.plan.model_copy(update={"subquestions": [query]})
    found = retrieve(vplan.model_copy(update={"plan": plan}), settings, catalog)
    trace.evidence_set = found
    trace.notes.append("Inventario de series por territorio y años observados.")
    scope = ", ".join(place.name_es for place in places)
    if sq.period:
        start, end = sq.period
        scope += f" ({start}–{end})" if start != end else f" ({start})"

    if not found.evidences:
        reason = f"No encontré series estadísticas para {scope} en las fuentes incorporadas."
        trace.gate_decision = GateDecision(
            status=GateStatus.insufficient,
            per_subquestion={sq.id: GateStatus.insufficient},
            reasons={sq.id: reason},
        )
        return abstention(trace.question, reason, trace.trace_id)

    trace.gate_decision = GateDecision(
        status=GateStatus.sufficient, per_subquestion={sq.id: GateStatus.sufficient}
    )
    rows = []
    refs = []
    for ev in found.evidences:
        refs.append(SourceRef(evidence_id=ev.evidence_id, citation=ev.citation))
        years = defaultdict(set)
        for row in ev.rows:
            years[row.territory, row.indicator_id].add(int(row.period[:4]))
        for (code, indicator), observed in years.items():
            first, last = min(observed), max(observed)
            span = str(first) if first == last else f"{first}–{last}"
            if len(observed) < last - first + 1:
                span += f" ({len(observed)} años con datos)"
            rows.append(
                [
                    catalog.territory(code).name_es,
                    catalog.indicator(indicator).name_es,
                    span,
                    ev.citation.source_id,
                ]
            )

    intro = f"Para {scope} encontré estas series económicas."
    if any(place.coverage_countries for place in places):
        intro += " Las cifras corresponden a países por separado."
    table = AnswerTable(
        title="Series disponibles",
        columns=["Territorio", "Indicador", "Años", "Fuente"],
        rows=sorted(rows),
    )
    answer = Answer(
        question=trace.question,
        trace_id=trace.trace_id,
        status=AnswerStatus.evidence_only,
        sections=[AnswerSection(id="coverage", title="Resumen", paragraphs=[intro])],
        tables=[table],
        sources=refs,
        markdown="",
    )
    answer.markdown = render_markdown(answer)
    return answer
