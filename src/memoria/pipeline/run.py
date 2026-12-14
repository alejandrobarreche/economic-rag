"""Orquestación del flujo de 7 etapas: ``answer_question``."""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from memoria.config import (
    Settings,
    index_hash,
    load_catalog,
    load_glossary,
    load_templates,
    settings_hash,
)
from memoria.contracts import (
    Answer,
    Catalog,
    Draft,
    EvidenceSet,
    GateStatus,
    Trace,
    ValidatedPlan,
    VerificationReport,
)
from memoria.llm.base import LLMClient, LLMError, LLMOutputError
from memoria.llm.factory import get_llm
from memoria.pipeline.assemble import abstention, evidence_only_answer, full_answer
from memoria.pipeline.draft import build_draft_input, request_draft, request_semantic_check
from memoria.pipeline.gate import apply_gate
from memoria.pipeline.interpret import HeuristicInterpreter, get_interpreter
from memoria.pipeline.retrieve import retrieve
from memoria.pipeline.validate import validate_plan
from memoria.pipeline.verify import build_report, failure_messages, semantic_results, verify_draft


@contextmanager
def _timed(trace: Trace, stage: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        trace.timings_ms[stage] = int((time.perf_counter() - start) * 1000)


def trace_path(settings: Settings, trace: Trace) -> Path:
    """``data/traces/<AAAAMMDD-HHMMSS>-<id>.json``."""
    return settings.paths.traces / f"{trace.created_at:%Y%m%d-%H%M%S}-{trace.trace_id}.json"


def save_trace(settings: Settings, trace: Trace) -> Path:
    """Guarda la traza (nunca contiene claves de API)."""
    path = trace_path(settings, trace)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(trace.model_dump_json(indent=2), encoding="utf-8")
    return path


def _abstain_reason(vplan: ValidatedPlan, evidence_set: EvidenceSet | None = None) -> str:
    details = [i.detail for i in vplan.issues]
    if evidence_set is not None:
        details += list(evidence_set.gaps.values())
    return " ".join(dict.fromkeys(details))


def _draft_with_verification(
    llm: LLMClient,
    settings: Settings,
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    trace: Trace,
) -> Draft:
    """Redacta, verifica y reintenta; al final elimina lo que no pasa."""
    template = load_templates(settings.root).templates[vplan.plan.template]
    glossary = load_glossary(settings.root)
    failures: list[str] = []
    draft = Draft()
    report = VerificationReport(passed=False)
    attempts = 1 + settings.pipeline.max_draft_retries
    for attempt in range(1, attempts + 1):
        draft_input = build_draft_input(
            vplan,
            evidence_set,
            template,
            failures,
            glossary,
            max_rows=settings.pipeline.max_rows_to_llm,
        )
        try:
            draft, call = request_draft(llm, settings, draft_input, attempt)
        except LLMOutputError as exc:
            trace.notes.append(f"Borrador {attempt} no válido: {exc}")
            failures = [f"La respuesta no era un Draft válido: {exc}"]
            draft = Draft()
            continue
        trace.llm_calls.append(call)
        trace.drafts.append(draft)
        report = verify_draft(draft, vplan, evidence_set)
        if report.passed and settings.pipeline.semantic_check and draft.claims:
            try:
                verdicts, sem_call = request_semantic_check(
                    llm, settings, draft.claims, evidence_set, attempt
                )
            except LLMOutputError as exc:
                trace.notes.append(f"Comprobación semántica {attempt} no válida: {exc}")
            else:
                trace.llm_calls.append(sem_call)
                report = build_report(report.results + semantic_results(verdicts))
        trace.verifications.append(report)
        if report.passed:
            return draft
        failures = failure_messages(report)

    failed = set(report.failed_claim_ids)
    claims = [c for c in draft.claims if c.claim_id not in failed]
    unknowns = list(draft.unknowns)
    for sq in vplan.plan.subquestions:
        covered = any(c.subquestion_id == sq.id for c in claims)
        listed = any(u.split(":", 1)[0].strip() == sq.id for u in unknowns)
        if not covered and not listed:
            unknowns.append(
                f"{sq.id}: No he podido verificar ninguna afirmación sobre «{sq.text}»."
            )
    if failed:
        trace.notes.append(
            f"Afirmaciones eliminadas por no pasar la verificación: {sorted(failed)}"
        )
    return Draft(
        claims=claims,
        unknowns=unknowns,
        conflicts_disclosed=[
            eid for eid in draft.conflicts_disclosed if any(eid in c.evidence_ids for c in claims)
        ],
    )


def answer_question(
    question: str,
    settings: Settings,
    *,
    evidence_only: bool = False,
    llm: LLMClient | None = None,
    catalog: Catalog | None = None,
) -> tuple[Answer, Trace]:
    """Responde una pregunta con las 7 etapas y devuelve la respuesta y su traza."""
    if llm is None and not evidence_only:
        llm = get_llm(settings)
        if llm is None:
            raise LLMError(
                "llm.provider es «none»: no hay LLM para redactar. Usa --evidence-only "
                "o configura un proveedor en config/settings.yaml (sección llm)."
            )
    catalog = catalog or load_catalog(settings.root)
    trace = Trace(
        trace_id=uuid.uuid4().hex[:8],
        created_at=datetime.now(UTC),
        question=question,
        settings_hash=settings_hash(settings),
        index_hash=index_hash(settings),
    )

    def finish(answer: Answer) -> tuple[Answer, Trace]:
        replayed = [c for c in [*trace.llm_calls, *trace.rerank_calls] if c.origin == "replay"]
        if replayed:
            answer.replayed = True
            trace.notes.append(
                f"{len(replayed)} llamada(s) fallaron y se usó la respuesta guardada en "
                "data/cache/ (modo repetición)."
            )
        trace.answer = answer
        if settings.pipeline.save_traces:
            save_trace(settings, trace)
        return answer, trace

    with _timed(trace, "interpret"):
        if evidence_only:
            interpreter = HeuristicInterpreter(settings)
        else:
            interpreter = get_interpreter(settings, llm)
        trace.plan = interpreter.interpret(question, catalog)
        trace.llm_calls += interpreter.calls
        trace.notes += interpreter.notes

    with _timed(trace, "validate"):
        vplan = validate_plan(trace.plan, catalog, settings)
        trace.validated_plan = vplan
    if not vplan.answerable:
        return finish(abstention(question, _abstain_reason(vplan), trace.trace_id))

    with _timed(trace, "retrieve"):
        evidence_set = retrieve(vplan, settings, catalog, trace.rerank_calls)

    with _timed(trace, "gate"):
        decision, evidence_set = apply_gate(vplan, evidence_set, settings, catalog)
        trace.gate_decision = decision
        trace.evidence_set = evidence_set
    if decision.status == GateStatus.insufficient:
        return finish(abstention(question, _abstain_reason(vplan, evidence_set), trace.trace_id))

    if evidence_only:
        with _timed(trace, "assemble"):
            answer = evidence_only_answer(question, vplan, evidence_set, catalog, trace.trace_id)
        return finish(answer)

    with _timed(trace, "draft_verify"):
        draft = _draft_with_verification(llm, settings, vplan, evidence_set, trace)

    with _timed(trace, "assemble"):
        template = load_templates(settings.root).templates[vplan.plan.template]
        answer = full_answer(
            question, vplan, evidence_set, draft, template, catalog, trace.trace_id
        )
    return finish(answer)
