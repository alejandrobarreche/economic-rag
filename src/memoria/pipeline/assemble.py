"""Etapa 7 · Ensamblar: ``Answer`` con secciones, tablas, huecos y fuentes."""

from __future__ import annotations

from memoria.constants import (
    ABSTENTION_MESSAGE,
    LLM_FALLBACK_NOTICE,
    SOURCES_SECTION_TITLE,
    UNKNOWNS_SECTION_TITLE,
)
from memoria.contracts import (
    Answer,
    AnswerSection,
    AnswerStatus,
    AnswerTable,
    AnswerTemplate,
    Catalog,
    Citation,
    Conflict,
    Draft,
    Evidence,
    EvidenceKind,
    EvidenceSet,
    PriceBasis,
    SourceRef,
    ValidatedPlan,
)
from memoria.pipeline.render import format_number, format_value, is_percent_unit, render_claim

PRICE_BASIS_ES = {
    PriceBasis.nominal: "Nominal",
    PriceBasis.real: "Real",
    PriceBasis.not_applicable: "No aplica",
}
TABLE_COLUMNS = [
    "Indicador", "Territorio", "Periodo", "Valor", "Unidad", "Nominal/real", "Año base", "Fuente",
]  # fmt: skip


def _citation_text(citation: Citation) -> str:
    parts = [citation.title]
    if citation.publisher:
        parts.append(citation.publisher)
    if citation.page_start:
        pages = (
            f"p. {citation.page_start}"
            if citation.page_start == citation.page_end or citation.page_end is None
            else f"pp. {citation.page_start}–{citation.page_end}"
        )
        parts.append(pages)
    if citation.section_path:
        parts.append(" › ".join(citation.section_path))
    if citation.series_code:
        parts.append(f"serie {citation.series_code}")
    if citation.url:
        parts.append(citation.url)
    if citation.downloaded_at:
        parts.append(f"descargado el {citation.downloaded_at.isoformat()}")
    return ". ".join(parts) + "."


def conflict_notes(evidence: Evidence) -> list[str]:
    """Una nota por territorio y fuentes en discrepancia: los años y un ejemplo, en vez de
    una línea por año (los valores de cada fuente ya están en sus tablas)."""
    unit = evidence.rows[0].unit if evidence.rows else ""
    groups: dict[tuple[str, tuple[str, ...]], list[Conflict]] = {}
    for conflict in evidence.conflicts:
        key = (conflict.territory, tuple(sorted(v.source_id for v in conflict.values)))
        groups.setdefault(key, []).append(conflict)
    notes = []
    for (territory, sources), conflicts in groups.items():
        first = conflicts[0]
        values = "; ".join(f"{v.source_id}: {format_value(v.value, unit)}" for v in first.values)
        if len(conflicts) == 1:
            when = f"{first.period} ({values})"
        else:
            periods = sorted(c.period for c in conflicts)
            when = (
                f"{len(conflicts)} periodos entre {periods[0]} y {periods[-1]}; "
                f"p. ej., {first.period}: {values}"
            )
        notes.append(
            f"Discrepancia entre fuentes ({', '.join(sources)}) en {territory}: {when}. "
            "Se muestran todas, sin promediar."
        )
    return notes


def data_table(evidence: Evidence, catalog: Catalog) -> AnswerTable:
    """Tabla de una evidencia de datos con todas las columnas obligatorias."""
    rows = []
    for r in evidence.rows:
        ind = catalog.indicator(r.indicator_id)
        ter = catalog.territory(r.territory)
        decimals = 1 if is_percent_unit(r.unit) else 2
        rows.append(
            [
                ind.name_es if ind else r.indicator_id,
                ter.name_es if ter else r.territory,
                r.period,
                format_number(r.value, decimals),
                r.unit,
                PRICE_BASIS_ES[r.price_basis],
                str(r.base_year) if r.base_year else "—",
                r.source_id,
            ]
        )
    notes = []
    if evidence.citation.series_code:
        notes.append(f"Serie original: {evidence.citation.series_code}.")
    if evidence.aggregation_note:
        notes.append(evidence.aggregation_note)
    for indicator_id in dict.fromkeys(r.indicator_id for r in evidence.rows):
        indicator = catalog.indicator(indicator_id)
        if indicator and indicator.note_es:
            notes.append(indicator.note_es)
    notes += evidence.break_notes
    notes += conflict_notes(evidence)
    ind_names = sorted(
        {
            ind.name_es if (ind := catalog.indicator(r.indicator_id)) else r.indicator_id
            for r in evidence.rows
        }
    )
    return AnswerTable(
        title=f"[{evidence.evidence_id}] {', '.join(ind_names)} — {evidence.citation.title}",
        columns=TABLE_COLUMNS,
        rows=rows,
        notes=notes,
    )


def _sources(evidences: list[Evidence]) -> list[SourceRef]:
    return [
        SourceRef(
            evidence_id=e.evidence_id,
            citation=e.citation,
            concordant=list({c.citation.title: c.citation for c in e.concordant}.values()),
        )
        for e in evidences
    ]


def _source_line(ref: SourceRef) -> str:
    line = f"- [{ref.evidence_id}] {_citation_text(ref.citation)}"
    if ref.concordant:
        others = "; ".join(f"{c.title} — {c.publisher}".strip(" —") for c in ref.concordant)
        line += f" Coincide con: {others}."
    return line


def _table_markdown(table: AnswerTable) -> str:
    lines = [f"**{table.title}**", "", "| " + " | ".join(table.columns) + " |"]
    lines.append("|" + "---|" * len(table.columns))
    lines += ["| " + " | ".join(row) + " |" for row in table.rows]
    if table.notes:
        lines.append("")
        lines += [f"- {note}" for note in table.notes]
    return "\n".join(lines)


def render_markdown(answer: Answer) -> str:
    """Respuesta completa en Markdown."""
    parts: list[str] = []
    for section in answer.sections:
        parts.append(f"## {section.title}\n\n" + "\n\n".join(section.paragraphs))
    if answer.tables:
        parts.append(
            "## Tablas de datos\n\n" + "\n\n".join(_table_markdown(t) for t in answer.tables)
        )
    if answer.unknowns:
        parts.append(
            f"## {UNKNOWNS_SECTION_TITLE}\n\n" + "\n".join(f"- {u}" for u in answer.unknowns)
        )
    if answer.sources:
        lines = [_source_line(s) for s in answer.sources]
        parts.append(f"## {SOURCES_SECTION_TITLE}\n\n" + "\n".join(lines))
    return "\n\n".join(parts)


def abstention(
    question: str, reason: str, trace_id: str, unknowns: list[str] | None = None
) -> Answer:
    """Respuesta ``insufficient``: empieza exactamente con ``ABSTENTION_MESSAGE``."""
    reason = " ".join(reason.split()) or "No hay evidencia en las fuentes incorporadas."
    return Answer(
        question=question,
        status=AnswerStatus.insufficient,
        unknowns=unknowns or [reason],
        markdown=f"{ABSTENTION_MESSAGE}\n{reason}",
        trace_id=trace_id,
    )


def issue_unknowns(vplan: ValidatedPlan) -> list[str]:
    """Problemas de validación expresados como lo que no se puede afirmar."""
    return [issue.detail for issue in vplan.issues]


def _dedupe(items: list[str]) -> list[str]:
    """Sin repetidos ni textos que otro más largo ya empieza diciendo igual."""
    unique = list(dict.fromkeys(i for i in items if i))
    return [i for i in unique if not any(o != i and o.startswith(i) for o in unique)]


def evidence_only_answer(
    question: str,
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    catalog: Catalog,
    trace_id: str,
) -> Answer:
    """Evidencias con citas y tablas, sin redacción (sin LLM)."""
    paragraphs = []
    for ev in evidence_set.evidences:
        if ev.kind == EvidenceKind.text:
            paragraphs.append(f"**[{ev.evidence_id}]** {ev.text}")
    sections = [AnswerSection(id="evidence", title="Evidencias de texto", paragraphs=paragraphs)]
    unknowns = _dedupe(issue_unknowns(vplan) + list(evidence_set.gaps.values()))
    answer = Answer(
        question=question,
        status=AnswerStatus.evidence_only,
        sections=[s for s in sections if s.paragraphs],
        tables=[data_table(e, catalog) for e in evidence_set.evidences if e.kind == "data"],
        unknowns=unknowns,
        sources=_sources(evidence_set.evidences),
        markdown="",
        trace_id=trace_id,
    )
    answer.markdown = render_markdown(answer)
    return answer


def llm_fallback_answer(
    question: str,
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    catalog: Catalog,
    trace_id: str,
) -> Answer:
    """Respaldo cuando el LLM falla: las evidencias sin redactar, con un aviso delante."""
    answer = evidence_only_answer(question, vplan, evidence_set, catalog, trace_id)
    answer.fallback = True
    answer.markdown = f"{LLM_FALLBACK_NOTICE}\n\n{answer.markdown}"
    return answer


def full_answer(
    question: str,
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    draft: Draft,
    template: AnswerTemplate,
    catalog: Catalog,
    trace_id: str,
) -> Answer:
    """Respuesta redactada con afirmaciones ya verificadas."""
    by_section: dict[str, list[str]] = {}
    shown_units: dict[str, dict[str, str]] = {}  # unidades ya dichas en cada sección
    section_ids = [s.id for s in template.sections]
    for claim in draft.claims:
        target = claim.section if claim.section in section_ids else section_ids[0]
        by_section.setdefault(target, []).append(
            render_claim(claim, evidence_set, shown_units.setdefault(target, {}))
        )
    sections = [
        AnswerSection(id=s.id, title=s.title, paragraphs=[" ".join(by_section[s.id])])
        for s in template.sections
        if by_section.get(s.id)
    ]
    cited_ids = {eid for c in draft.claims for eid in c.evidence_ids}
    cited = [e for e in evidence_set.evidences if e.evidence_id in cited_ids]
    unknowns = _dedupe(
        [u.split(":", 1)[1].strip() if ":" in u else u for u in draft.unknowns]
        + issue_unknowns(vplan)
        + list(evidence_set.gaps.values())
    )
    if not draft.claims:
        return abstention(question, " ".join(unknowns), trace_id, unknowns)
    answer = Answer(
        question=question,
        status=AnswerStatus.partial if unknowns else AnswerStatus.complete,
        sections=sections,
        tables=[data_table(e, catalog) for e in cited if e.kind == EvidenceKind.data],
        unknowns=unknowns,
        sources=_sources(cited),
        markdown="",
        trace_id=trace_id,
    )
    answer.markdown = render_markdown(answer)
    return answer
