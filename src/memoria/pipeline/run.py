"""Orquestación del flujo de 7 etapas: ``answer_question``."""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from memoria import constants as C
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
    Claim,
    Draft,
    EvidenceSet,
    GateDecision,
    GateStatus,
    SemanticVerdictKind,
    Trace,
    ValidatedPlan,
    VerificationReport,
)
from memoria.llm.base import LLMClient, LLMError, LLMOutputError
from memoria.llm.factory import get_llm
from memoria.pipeline.assemble import (
    abstention,
    evidence_only_answer,
    full_answer,
    llm_fallback_answer,
)
from memoria.pipeline.availability import asks_for_data, inventory
from memoria.pipeline.draft import (
    build_draft_input,
    request_draft,
    request_rewrite,
    request_semantic_check,
)
from memoria.pipeline.follow import resolve_follow_up
from memoria.pipeline.gate import apply_gate, text_fallback_plan
from memoria.pipeline.interpret import HeuristicInterpreter, get_interpreter
from memoria.pipeline.readings import readings, supporting_passages
from memoria.pipeline.retrieve import renumber, retrieve
from memoria.pipeline.validate import validate_plan
from memoria.pipeline.verify import (
    build_report,
    check_claim,
    failure_messages,
    semantic_results,
    verify_draft,
)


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


# Fin de la primera frase: punto tras minúscula, cifra o paréntesis y antes de mayúscula
# («EE. UU. tenía» no corta: tras «EE.» va un espacio y otra mayúscula con punto).
_SENTENCE_END_RE = re.compile(r"(?<=[a-záéíóúñ0-9)»])\.\s+(?=[A-ZÁÉÍÓÚÑ¿])")


_GENERIC_GAPS = {
    "No hay datos en las fuentes incorporadas",
    "No se encontraron fragmentos de texto en las fuentes incorporadas",
}


def brief(detail: str) -> str:
    """Primera frase y primera cláusula de un motivo, con mayúscula y punto final: la
    abstención dice qué falta; el detalle (definiciones de agregados…) va en ``unknowns``."""
    sentences = _SENTENCE_END_RE.split(" ".join(detail.split()))
    specific = [t for t in sentences if t.rstrip(" .") not in _GENERIC_GAPS] or sentences
    text = specific[0].split("; ", 1)[0].rstrip(" .")
    return f"{text[:1].upper()}{text[1:]}." if text else ""


def _abstain_details(vplan: ValidatedPlan, evidence_set: EvidenceSet | None = None) -> list[str]:
    details = [i.detail for i in vplan.issues]
    if evidence_set is not None:
        details += list(evidence_set.gaps.values())
    return list(dict.fromkeys(d for d in details if d))


def _abstention(
    question: str, vplan: ValidatedPlan, trace_id: str, evidence_set: EvidenceSet | None = None
) -> Answer:
    """Abstención con un motivo breve y, en ``unknowns``, el detalle completo."""
    details = _abstain_details(vplan, evidence_set)
    reason = " ".join(dict.fromkeys(brief(d) for d in details))
    return abstention(question, reason, trace_id, details or None)


def _semantic_only_failures(report: VerificationReport) -> set[str]:
    """Afirmaciones cuyo único fallo es la comprobación semántica."""
    failing: dict[str, set[str]] = {}
    for r in report.results:
        if not r.passed and r.claim_id:
            failing.setdefault(r.claim_id, set()).add(r.check)
    return {cid for cid, checks in failing.items() if checks == {C.CHECK_SEMANTIC_SUPPORT}}


def _rescue_claims(
    llm: LLMClient,
    settings: Settings,
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    claims: list[Claim],
    report: VerificationReport,
    trace: Trace,
    attempt: int,
) -> dict[str, Claim]:
    """Reescribe las afirmaciones rechazadas solo por la comprobación semántica y vuelve a
    verificarlas (código y comprobación semántica). Devuelve las que pasan, por id."""
    reasons = {
        r.claim_id: r.detail
        for r in report.results
        if r.check == C.CHECK_SEMANTIC_SUPPORT and not r.passed and r.claim_id
    }
    try:
        texts, call = request_rewrite(llm, settings, claims, reasons, evidence_set, attempt)
    except LLMOutputError as exc:
        trace.notes.append(f"Reescritura no válida: {exc}")
        return {}
    trace.llm_calls.append(call)
    periods = {sq.id: [sq.period] if sq.period else [] for sq in vplan.plan.subquestions}
    candidates = [
        c.model_copy(update={"text": texts[c.claim_id], "rescued": True})
        for c in claims
        if texts.get(c.claim_id)
    ]
    candidates = [
        c
        for c in candidates
        if all(r.passed for r in check_claim(c, evidence_set, periods.get(c.subquestion_id, [])))
    ]
    if not candidates:
        return {}
    try:
        verdicts, sem_call = request_semantic_check(
            llm, settings, candidates, evidence_set, attempt
        )
    except LLMOutputError as exc:
        trace.notes.append(f"Comprobación semántica de la reescritura no válida: {exc}")
        return {}
    trace.llm_calls.append(sem_call)
    rescued = {}
    for c in candidates:
        verdict = verdicts.get(c.claim_id)
        if verdict is not None and verdict.verdict != SemanticVerdictKind.unsupported:
            rescued[c.claim_id] = c.model_copy(update={"support": verdict.verdict})
    return rescued


def _latest_with_valid_claims(drafts: list[tuple[Draft, VerificationReport]]) -> int:
    """Índice del borrador más reciente con alguna afirmación válida; si no hay, el último."""
    for index in range(len(drafts) - 1, -1, -1):
        draft, report = drafts[index]
        if any(c.claim_id not in report.failed_claim_ids for c in draft.claims):
            return index
    return len(drafts) - 1


def _draft_with_verification(
    llm: LLMClient,
    settings: Settings,
    vplan: ValidatedPlan,
    evidence_set: EvidenceSet,
    trace: Trace,
) -> Draft:
    """Redacta, verifica y reintenta; al final rescata o elimina lo que no pasa.

    Si el último borrador se queda sin afirmaciones válidas, se parte del más reciente que
    sí las tenga: un reintento vacío no borra lo que ya estaba verificado.
    """
    template = load_templates(settings.root).templates[vplan.plan.template]
    glossary = load_glossary(settings.root)
    failures: list[str] = []
    checked_drafts: list[tuple[Draft, VerificationReport]] = []
    attempts = 1 + settings.pipeline.max_draft_retries
    for attempt in range(1, attempts + 1):
        draft_input = build_draft_input(
            vplan,
            evidence_set,
            template,
            failures,
            glossary,
            max_rows=settings.pipeline.max_rows_to_llm,
            language=settings.pipeline.answer_language,
        )
        try:
            draft, call = request_draft(llm, settings, draft_input, attempt)
        except LLMOutputError as exc:
            trace.notes.append(f"Borrador {attempt} no válido: {exc}")
            failures = [f"La respuesta no era un Draft válido: {exc}"]
            continue
        # support y rescued los pone la aplicación, nunca el LLM.
        for claim in draft.claims:
            claim.support, claim.rescued = None, False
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
                for claim in draft.claims:
                    if claim.claim_id in verdicts:
                        claim.support = verdicts[claim.claim_id].verdict
                report = build_report(report.results + semantic_results(verdicts))
        trace.verifications.append(report)
        if report.passed:
            return draft
        checked_drafts.append((draft, report))
        failures = failure_messages(report)

    index = _latest_with_valid_claims(checked_drafts)
    draft, report = (
        checked_drafts[index] if checked_drafts else (Draft(), VerificationReport(passed=False))
    )
    if checked_drafts and index != len(checked_drafts) - 1:
        trace.notes.append(
            "El último borrador no tenía afirmaciones válidas: se usan las de uno anterior."
        )
    failed = set(report.failed_claim_ids)
    survivors = [c for c in draft.claims if c.claim_id not in failed]
    checked = any(r.check == C.CHECK_SEMANTIC_SUPPORT for r in report.results)
    if settings.pipeline.semantic_check and survivors and not checked:
        # El último borrador no llegó a la comprobación semántica porque falló en código:
        # lo que sobrevive a las comprobaciones en código también debe pasarla.
        try:
            verdicts, sem_call = request_semantic_check(
                llm, settings, survivors, evidence_set, attempts
            )
        except LLMOutputError as exc:
            trace.notes.append(f"Comprobación semántica final no válida: {exc}")
        else:
            trace.llm_calls.append(sem_call)
            for claim in survivors:
                if claim.claim_id in verdicts:
                    claim.support = verdicts[claim.claim_id].verdict
            report = build_report(report.results + semantic_results(verdicts))
            if trace.verifications:
                trace.verifications[index] = report
            failed = set(report.failed_claim_ids)
    rescuable = _semantic_only_failures(report) & failed
    rescued: dict[str, Claim] = {}
    if settings.pipeline.rescue_claims and rescuable:
        targets = [c for c in draft.claims if c.claim_id in rescuable]
        rescued = _rescue_claims(
            llm, settings, vplan, evidence_set, targets, report, trace, attempts + 1
        )
        if rescued:
            trace.notes.append(f"Afirmaciones rescatadas al reescribirlas: {sorted(rescued)}")
        failed -= set(rescued)
    claims = [rescued.get(c.claim_id, c) for c in draft.claims if c.claim_id not in failed]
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


class TraceNotFoundError(LookupError):
    """No hay ninguna traza con ese id."""


def load_trace(settings: Settings, trace_id: str) -> Trace:
    """Traza por id (``data/traces/*-<id>.json``)."""
    matches = sorted(settings.paths.traces.glob(f"*-{trace_id}.json"))
    if not matches:
        raise TraceNotFoundError(f"No hay ninguna traza con id {trace_id}")
    return Trace.model_validate_json(matches[-1].read_text(encoding="utf-8"))


def answer_question(
    question: str,
    settings: Settings,
    *,
    evidence_only: bool = False,
    llm: LLMClient | None = None,
    catalog: Catalog | None = None,
    follow: Trace | None = None,
) -> tuple[Answer, Trace]:
    """Responde una pregunta con las 7 etapas y devuelve la respuesta y su traza.

    Con ``follow`` (traza anterior), lo que la pregunta no dice se hereda de su plan
    (:func:`memoria.pipeline.follow.resolve_follow_up`).
    """
    catalog = catalog or load_catalog(settings.root)
    trace = Trace(
        trace_id=uuid.uuid4().hex[:8],
        created_at=datetime.now(UTC),
        question=question,
        settings_hash=settings_hash(settings),
        index_hash=index_hash(settings),
    )
    llm_failed = False

    def record_llm_failure(exc: LLMError) -> None:
        if not settings.pipeline.llm_fallback:
            raise exc
        trace.notes.append(f"El LLM falló ({exc}): respuesta solo con evidencias.")

    if llm is None and not evidence_only:
        try:
            llm = get_llm(settings)
        except LLMError as exc:
            record_llm_failure(exc)
            llm_failed = True
        if llm is None and not llm_failed:
            raise LLMError(
                "llm.provider es «none»: no hay LLM para redactar. Usa --evidence-only "
                "o configura un proveedor en config/settings.yaml (sección llm)."
            )
    interpreted = question
    passage = None
    quote = False
    if follow is not None:
        previous = follow.validated_plan.plan if follow.validated_plan else follow.plan
        trace.follows = follow.trace_id
        if previous is not None:
            passage = supporting_passages(follow).get(question)
            quote = passage is not None
            if passage is None:
                passage = readings(previous, settings, catalog, selected=question).get(question)
            if passage is None:
                interpreted = resolve_follow_up(question, previous, catalog)
            trace.resolved_question = interpreted
            if interpreted != question:
                trace.notes.append(
                    f"Seguimiento de {follow.trace_id}: se interpreta «{interpreted}»."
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
        if evidence_only or llm_failed or passage is not None:
            interpreter = HeuristicInterpreter(settings)
        else:
            interpreter = get_interpreter(settings, llm)
        try:
            trace.plan = interpreter.interpret(interpreted, catalog)
        except LLMError as exc:
            record_llm_failure(exc)
            llm_failed = True
            trace.plan = HeuristicInterpreter(settings).interpret(interpreted, catalog)
        if quote:
            # La petición se refiere exactamente a una cita del turno anterior.
            trace.plan = previous.model_copy(update={"question": question})
        trace.llm_calls += interpreter.calls
        trace.notes += interpreter.notes

    with _timed(trace, "validate"):
        vplan = validate_plan(trace.plan, catalog, settings)
        trace.validated_plan = vplan
    if not vplan.answerable:
        return finish(_abstention(question, vplan, trace.trace_id))

    if (
        follow is not None
        and asks_for_data(question)
        and len(vplan.plan.subquestions) == 1
        and vplan.plan.subquestions[0].territories
        and vplan.plan.subquestions[0].indicators
    ):
        with _timed(trace, "inventory"):
            result = inventory(trace, vplan, settings, catalog)
        return finish(result)

    with _timed(trace, "retrieve"):
        if passage is None:
            evidence_set = retrieve(vplan, settings, catalog, trace.rerank_calls, trace.notes)
        else:
            evidence_set = renumber(EvidenceSet(evidences=[passage]))
            trace.notes.append(f"Lectura del pasaje verificado {passage.chunk_id}.")

    trace.retrieved_source_ids = sorted({ev.citation.source_id for ev in evidence_set.evidences})
    with _timed(trace, "gate"):
        if passage is None:
            decision, evidence_set = apply_gate(vplan, evidence_set, settings, catalog)
        else:
            # La lectura se identifica por coincidencia literal en el índice o
            # por una cita aceptada. No es una búsqueda por similitud.
            decision = GateDecision(
                status=GateStatus.sufficient,
                per_subquestion={key: GateStatus.sufficient for key in passage.subquestion_ids},
            )
        trace.gate_decision = decision
        trace.evidence_set = evidence_set
    fallback = text_fallback_plan(vplan) if passage is None else None
    if decision.status == GateStatus.insufficient and fallback is not None:
        # Sin datos y sin parte de texto: antes de abstenerse se busca en los documentos.
        with _timed(trace, "retrieve_text_fallback"):
            retried = retrieve(fallback, settings, catalog, trace.rerank_calls, trace.notes)
            trace.retrieved_source_ids = sorted(
                set(trace.retrieved_source_ids)
                | {ev.citation.source_id for ev in retried.evidences}
            )
            retried_decision, retried_set = apply_gate(fallback, retried, settings, catalog)
        trace.notes.append("Sin datos para la pregunta: se buscó también en los documentos.")
        if retried_decision.status != GateStatus.insufficient:
            vplan, decision, evidence_set = fallback, retried_decision, retried_set
            trace.validated_plan = vplan
            trace.gate_decision = decision
            trace.evidence_set = evidence_set
    if decision.status == GateStatus.insufficient:
        return finish(_abstention(question, vplan, trace.trace_id, evidence_set))

    if evidence_only or quote or llm_failed:
        with _timed(trace, "assemble"):
            assemble = llm_fallback_answer if llm_failed and not quote else evidence_only_answer
            answer = assemble(question, vplan, evidence_set, catalog, trace.trace_id)
        return finish(answer)

    with _timed(trace, "draft_verify"):
        try:
            draft = _draft_with_verification(llm, settings, vplan, evidence_set, trace)
        except LLMError as exc:
            record_llm_failure(exc)
            draft = None
    if draft is None:
        with _timed(trace, "assemble"):
            answer = llm_fallback_answer(question, vplan, evidence_set, catalog, trace.trace_id)
        return finish(answer)
    trace.final_draft = draft

    with _timed(trace, "assemble"):
        template = load_templates(settings.root).templates[vplan.plan.template]
        answer = full_answer(
            question, vplan, evidence_set, draft, template, catalog, trace.trace_id
        )
        if passage is not None and not draft.claims:
            answer = evidence_only_answer(question, vplan, evidence_set, catalog, trace.trace_id)
    return finish(answer)
