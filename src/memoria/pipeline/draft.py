"""Etapa 5 · Redactar: lo que se envía al LLM y la llamada."""

from __future__ import annotations

import re

from memoria.config import Settings, load_system_prompt
from memoria.constants import MARKER_STATS
from memoria.contracts import (
    AnswerLanguage,
    AnswerTemplate,
    Citation,
    Claim,
    DataRow,
    Draft,
    DraftInput,
    Evidence,
    EvidenceForLLM,
    EvidenceKind,
    EvidenceSet,
    Glossary,
    LLMCall,
    LLMTask,
    RewriteClaimInput,
    RewriteInput,
    RewriteResult,
    SemanticCheckInput,
    SemanticCheckResult,
    SemanticClaimInput,
    SemanticVerdict,
    TemplateSection,
    ValidatedPlan,
)
from memoria.llm.base import LLMClient, schema_text, with_prompts
from memoria.pipeline.render import MARKER_RE, format_value, marker_previews, render_claim


def page_text(citation: Citation) -> str | None:
    """«p. 3» o «pp. 3–5»; ``None`` sin páginas."""
    if citation.page_start is None:
        return None
    if citation.page_end in (None, citation.page_start):
        return f"p. {citation.page_start}"
    return f"pp. {citation.page_start}–{citation.page_end}"


def select_glossary(glossary: Glossary, texts: list[str]) -> dict[str, str]:
    """Términos del glosario que aparecen (palabra completa, sin mayúsculas) en ``texts``."""
    corpus = "\n".join(texts).lower()
    return {
        t.en: t.es
        for t in glossary.terms
        if re.search(rf"(?<![\w-]){re.escape(t.en.lower())}(?![\w-])", corpus)
    }


YEAR_IN_QUESTION_RE = re.compile(r"\b(1[89]\d{2}|20\d{2})\b")


def rows_for_llm(ev: Evidence, max_rows: int | None, wanted_years: set[str]) -> list[DataRow]:
    """Filas que se envían al LLM.

    Con más de ``max_rows`` filas, solo las de los periodos de inicio, fin, máximo y mínimo
    de cada serie y las de los años que nombra la pregunta; el resto lo resumen las
    estadísticas. Los marcadores de todos los años siguen siendo válidos.
    """
    if max_rows is None or len(ev.rows) <= max_rows:
        return ev.rows
    keep = {
        (s.territory, p)
        for s in ev.stats
        for p in (s.start_period, s.end_period, s.max_period, s.min_period)
    }
    return [r for r in ev.rows if (r.territory, r.period) in keep or r.period[:4] in wanted_years]


def _markers_for_rows(ev: Evidence, rows: list[DataRow]) -> dict[str, str]:
    """Vista previa de los marcadores de las filas enviadas y de todas las estadísticas."""
    sent = {(r.territory, r.period) for r in rows}
    previews = marker_previews(ev)
    return {
        marker: text
        for marker, text in previews.items()
        if (key := MARKER_RE.fullmatch(marker).groups())[2] in MARKER_STATS
        or (key[1], key[2]) in sent
    }


def build_draft_input(
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    template: AnswerTemplate,
    previous_failures: list[str] | None = None,
    glossary: Glossary | None = None,
    max_rows: int | None = None,
    language: AnswerLanguage = AnswerLanguage.es,
) -> DraftInput:
    """Pregunta, plan, plantilla, evidencias con sus marcadores y huecos.

    ``max_rows``: con más filas, una evidencia de datos se envía recortada
    (:func:`rows_for_llm`); ``rows_omitted`` dice cuántas faltan.
    """
    wanted = set(YEAR_IN_QUESTION_RE.findall(vplan.plan.question))
    sent_rows = {
        ev.evidence_id: rows_for_llm(ev, max_rows, wanted) for ev in evidence_set.evidences
    }
    evidences = [
        EvidenceForLLM(
            evidence_id=ev.evidence_id,
            kind=ev.kind,
            subquestion_ids=ev.subquestion_ids,
            source=f"{ev.citation.title} — {ev.citation.publisher}".strip(" —"),
            category=ev.citation.category,
            published_year=ev.citation.published.year if ev.citation.published else None,
            language=ev.citation.language,
            section_path=ev.citation.section_path,
            pages=page_text(ev.citation),
            period=ev.period,
            text=ev.text if ev.kind == EvidenceKind.text else None,
            context_before=ev.context_before,
            context_after=ev.context_after,
            rows=sent_rows[ev.evidence_id],
            rows_omitted=len(ev.rows) - len(sent_rows[ev.evidence_id]),
            stats=ev.stats,
            markers=_markers_for_rows(ev, sent_rows[ev.evidence_id]),
            conflicts=ev.conflicts,
            aggregation_note=ev.aggregation_note,
            break_notes=ev.break_notes,
        )
        for ev in evidence_set.evidences
    ]
    return DraftInput(
        question=vplan.plan.question,
        question_type=vplan.plan.type,
        type_guidance=template.type_guidance,
        sections=[
            TemplateSection(id=s.id, title=s.title, guidance=s.guidance) for s in template.sections
        ],
        subquestions=vplan.plan.subquestions,
        evidences=evidences,
        gaps=evidence_set.gaps,
        glossary=select_glossary(
            glossary or Glossary(),
            [e.full_text for e in evidence_set.evidences if e.kind == EvidenceKind.text],
        )
        if language == AnswerLanguage.es
        else {},
        language=language,
        previous_failures=previous_failures or [],
    )


def draft_system_prompt(settings: Settings) -> str:
    """Instrucciones de redacción y esquema de ``Draft``."""
    return (
        f"{load_system_prompt('draft', settings.root)}\n\n"
        f"## Esquema JSON de Draft\n{schema_text(Draft)}"
    )


def request_draft(
    llm: LLMClient, settings: Settings, draft_input: DraftInput, attempt: int
) -> tuple[Draft, LLMCall]:
    """Llama al LLM con la tarea ``draft``."""
    system, user = draft_system_prompt(settings), draft_input.model_dump_json()
    draft, call = llm.generate_json(LLMTask.draft, system, user, Draft, attempt=attempt)
    return draft, with_prompts(call, system, user, settings.pipeline.save_prompts)


def semantic_system_prompt(settings: Settings) -> str:
    """Instrucciones de la comprobación semántica y esquema de ``SemanticCheckResult``."""
    return (
        f"{load_system_prompt('semantic_check', settings.root)}\n\n"
        f"## Esquema JSON de SemanticCheckResult\n{schema_text(SemanticCheckResult)}"
    )


PRICE_BASIS_TEXT = {"real": "precios constantes", "nominal": "precios corrientes"}


def data_summary(ev: Evidence) -> str:
    """Evidencia de datos tal como la ve el lector: fuente, unidad, base de precios y año
    base, nota de agregación, valores redondeados como en la respuesta y estadísticas."""
    parts = [f"Fuente: {ev.citation.title} — {ev.citation.publisher}".strip(" —")]
    first = ev.rows[0] if ev.rows else None
    if first is not None:
        meta = f"Indicador {first.indicator_id}, en {first.unit}"
        if basis := PRICE_BASIS_TEXT.get(first.price_basis.value):
            meta += f", a {basis}"
        if first.base_year:
            meta += f" (año base {first.base_year})"
        parts.append(meta)
    if ev.aggregation_note:
        parts.append(f"Agregado: {ev.aggregation_note}")
    parts += [f"Ruptura de la serie: {note}" for note in ev.break_notes]
    parts.append(
        "Valores: "
        + "; ".join(f"{r.territory} {r.period}: {format_value(r.value, r.unit)}" for r in ev.rows)
    )
    previews = marker_previews(ev)
    stats = [
        f"{territory} {key}: {text}"
        for marker, text in previews.items()
        if (groups := MARKER_RE.fullmatch(marker).groups())[2] in MARKER_STATS
        for territory, key in [(groups[1], groups[2])]
    ]
    if stats:
        parts.append("Estadísticas calculadas del periodo: " + "; ".join(stats))
    return ". ".join(parts)


def evidence_summary(claim: Claim, evidence_set: EvidenceSet) -> list[str]:
    """Texto (con su contexto) o resumen de datos (:func:`data_summary`) de cada evidencia
    citada por la afirmación."""
    return [
        ev.full_text or data_summary(ev)
        for eid in claim.evidence_ids
        if (ev := evidence_set.get(eid)) is not None
    ]


def request_semantic_check(
    llm: LLMClient,
    settings: Settings,
    claims: list[Claim],
    evidence_set: EvidenceSet,
    attempt: int = 1,
) -> tuple[dict[str, SemanticVerdict], LLMCall]:
    """Tercera llamada (``pipeline.semantic_check``); ``attempt`` es el borrador que revisa."""
    payload = SemanticCheckInput(
        claims=[
            SemanticClaimInput(
                claim_id=c.claim_id,
                text=render_claim(c, evidence_set),
                evidence=evidence_summary(c, evidence_set),
            )
            for c in claims
        ]
    )
    system, user = semantic_system_prompt(settings), payload.model_dump_json()
    result, call = llm.generate_json(
        LLMTask.semantic_check, system, user, SemanticCheckResult, attempt=attempt
    )
    call = with_prompts(call, system, user, settings.pipeline.save_prompts)
    return {v.claim_id: v for v in result.verdicts}, call


def rewrite_system_prompt(settings: Settings) -> str:
    """Instrucciones de la tarea ``rewrite`` y esquema de ``RewriteResult``."""
    return (
        f"{load_system_prompt('rewrite', settings.root)}\n\n"
        f"## Esquema JSON de RewriteResult\n{schema_text(RewriteResult)}"
    )


def request_rewrite(
    llm: LLMClient,
    settings: Settings,
    claims: list[Claim],
    reasons: dict[str, str],
    evidence_set: EvidenceSet,
    attempt: int,
) -> tuple[dict[str, str], LLMCall]:
    """Pide reescribir ``claims`` limitándolas a su evidencia; devuelve id → texto nuevo."""
    payload = RewriteInput(
        claims=[
            RewriteClaimInput(
                claim_id=c.claim_id,
                text=c.text,
                kind=c.kind,
                evidence=evidence_summary(c, evidence_set),
                markers={
                    m: t
                    for eid in c.evidence_ids
                    if (ev := evidence_set.get(eid)) is not None
                    for m, t in marker_previews(ev).items()
                },
                reason=reasons.get(c.claim_id, ""),
            )
            for c in claims
        ]
    )
    system, user = rewrite_system_prompt(settings), payload.model_dump_json()
    result, call = llm.generate_json(LLMTask.rewrite, system, user, RewriteResult, attempt=attempt)
    call = with_prompts(call, system, user, settings.pipeline.save_prompts)
    wanted = {c.claim_id for c in claims}
    return {r.claim_id: r.text.strip() for r in result.claims if r.claim_id in wanted}, call
