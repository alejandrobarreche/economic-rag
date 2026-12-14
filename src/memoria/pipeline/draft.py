"""Etapa 5 · Redactar: lo que se envía al LLM y la llamada."""

from __future__ import annotations

import re

from memoria.config import Settings, load_system_prompt
from memoria.contracts import (
    AnswerTemplate,
    Citation,
    Claim,
    Draft,
    DraftInput,
    EvidenceForLLM,
    EvidenceKind,
    EvidenceSet,
    Glossary,
    LLMCall,
    LLMTask,
    SemanticCheckInput,
    SemanticCheckResult,
    SemanticClaimInput,
    SemanticVerdictKind,
    ValidatedPlan,
)
from memoria.llm.base import LLMClient, schema_text, with_prompts
from memoria.pipeline.render import marker_previews, render_claim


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


def build_draft_input(
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    template: AnswerTemplate,
    previous_failures: list[str] | None = None,
    glossary: Glossary | None = None,
) -> DraftInput:
    """Pregunta, plan, plantilla, evidencias con sus marcadores y huecos."""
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
            rows=ev.rows,
            stats=ev.stats,
            markers=marker_previews(ev),
            conflicts=ev.conflicts,
            aggregation_note=ev.aggregation_note,
        )
        for ev in evidence_set.evidences
    ]
    return DraftInput(
        question=vplan.plan.question,
        question_type=vplan.plan.type,
        type_guidance=template.type_guidance,
        sections=template.sections,
        subquestions=vplan.plan.subquestions,
        evidences=evidences,
        gaps=evidence_set.gaps,
        glossary=select_glossary(
            glossary or Glossary(),
            [e.full_text for e in evidence_set.evidences if e.kind == EvidenceKind.text],
        ),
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


def request_semantic_check(
    llm: LLMClient,
    settings: Settings,
    claims: list[Claim],
    evidence_set: EvidenceSet,
    attempt: int = 1,
) -> tuple[dict[str, SemanticVerdictKind], LLMCall]:
    """Tercera llamada (``pipeline.semantic_check``); ``attempt`` es el borrador que revisa."""
    payload = SemanticCheckInput(
        claims=[
            SemanticClaimInput(
                claim_id=c.claim_id,
                text=render_claim(c, evidence_set),
                evidence=[
                    ev.full_text
                    or "; ".join(f"{r.territory} {r.period}: {r.value} {r.unit}" for r in ev.rows)
                    for eid in c.evidence_ids
                    if (ev := evidence_set.get(eid)) is not None
                ],
            )
            for c in claims
        ]
    )
    system, user = semantic_system_prompt(settings), payload.model_dump_json()
    result, call = llm.generate_json(
        LLMTask.semantic_check, system, user, SemanticCheckResult, attempt=attempt
    )
    call = with_prompts(call, system, user, settings.pipeline.save_prompts)
    return {v.claim_id: v.verdict for v in result.verdicts}, call
