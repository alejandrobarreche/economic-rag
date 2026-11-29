"""Etapa 5 · Redactar: lo que se envía al LLM y la llamada."""

from __future__ import annotations

from memoria.config import Settings, load_prompt
from memoria.contracts import (
    AnswerTemplate,
    Claim,
    Draft,
    DraftInput,
    EvidenceForLLM,
    EvidenceKind,
    EvidenceSet,
    LLMCall,
    LLMTask,
    SemanticCheckInput,
    SemanticCheckResult,
    SemanticClaimInput,
    SemanticVerdictKind,
    ValidatedPlan,
)
from memoria.llm.base import LLMClient, schema_text
from memoria.pipeline.render import markers_for, render_claim


def build_draft_input(
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    template: AnswerTemplate,
    previous_failures: list[str] | None = None,
) -> DraftInput:
    """Pregunta, plan, plantilla, evidencias con sus marcadores y huecos."""
    evidences = [
        EvidenceForLLM(
            evidence_id=ev.evidence_id,
            kind=ev.kind,
            subquestion_ids=ev.subquestion_ids,
            source=f"{ev.citation.title} — {ev.citation.publisher}".strip(" —"),
            period=ev.period,
            text=ev.text if ev.kind == EvidenceKind.text else None,
            rows=ev.rows,
            stats=ev.stats,
            markers=markers_for(ev),
            conflicts=ev.conflicts,
            aggregation_note=ev.aggregation_note,
        )
        for ev in evidence_set.evidences
    ]
    return DraftInput(
        question=vplan.plan.question,
        question_type=vplan.plan.type,
        sections=template.sections,
        subquestions=vplan.plan.subquestions,
        evidences=evidences,
        gaps=evidence_set.gaps,
        previous_failures=previous_failures or [],
    )


def draft_system_prompt(settings: Settings) -> str:
    """Instrucciones de redacción y esquema de ``Draft``."""
    return (
        f"{load_prompt('draft', settings.root)}\n\n## Esquema JSON de Draft\n{schema_text(Draft)}"
    )


def request_draft(
    llm: LLMClient, settings: Settings, draft_input: DraftInput, attempt: int
) -> tuple[Draft, LLMCall]:
    """Llama al LLM con la tarea ``draft``."""
    return llm.generate_json(
        LLMTask.draft,
        draft_system_prompt(settings),
        draft_input.model_dump_json(),
        Draft,
        attempt=attempt,
    )


SEMANTIC_SYSTEM = (
    "Eres un verificador. Para cada afirmación, decide si su evidencia la respalda: "
    "supported (totalmente), partial (en parte) o unsupported (no). No uses conocimiento "
    "propio. Devuelve solo JSON con el esquema adjunto."
)


def request_semantic_check(
    llm: LLMClient, claims: list[Claim], evidence_set: EvidenceSet, attempt: int = 1
) -> tuple[dict[str, SemanticVerdictKind], LLMCall]:
    """Tercera llamada (``pipeline.semantic_check``); ``attempt`` es el borrador que revisa."""
    payload = SemanticCheckInput(
        claims=[
            SemanticClaimInput(
                claim_id=c.claim_id,
                text=render_claim(c, evidence_set),
                evidence=[
                    ev.text
                    or "; ".join(f"{r.territory} {r.period}: {r.value} {r.unit}" for r in ev.rows)
                    for eid in c.evidence_ids
                    if (ev := evidence_set.get(eid)) is not None
                ],
            )
            for c in claims
        ]
    )
    result, call = llm.generate_json(
        LLMTask.semantic_check,
        f"{SEMANTIC_SYSTEM}\n\n{schema_text(SemanticCheckResult)}",
        payload.model_dump_json(),
        SemanticCheckResult,
        attempt=attempt,
    )
    return {v.claim_id: v.verdict for v in result.verdicts}, call
