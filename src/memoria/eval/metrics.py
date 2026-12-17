"""Métricas de evaluación."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import median

from memoria import constants as C
from memoria.contracts import (
    AnswerStatus,
    CallOrigin,
    EvalMetrics,
    EvalQuestion,
    EvalQuestionResult,
    ExpectedStatus,
    LLMCall,
    LLMTask,
    RerankCall,
    SemanticVerdictKind,
    Trace,
    VerificationReport,
)
from memoria.pipeline.verify import verify_draft

CITATION_CHECKS = (C.CHECK_CITATIONS_EXIST, C.CHECK_CLAIM_HAS_CITATION)
NUMBER_CHECKS = (C.CHECK_PLACEHOLDERS_RESOLVE, C.CHECK_NO_LITERAL_NUMBERS)

RETRIEVAL_STAGES = ("retrieve", "gate", "retrieve_text_fallback")
GENERATION_STAGES = ("draft_verify",)

NO_INDEX = "no_index"
ERROR = "error"


def status_matches(obtained: str, expected: ExpectedStatus) -> bool:
    """Compara estados; sin LLM, ``evidence_only`` equivale a ``complete`` o ``partial``."""
    if obtained == AnswerStatus.evidence_only:
        return expected in (ExpectedStatus.complete, ExpectedStatus.partial)
    return obtained == expected.value


def claims_passing(report: VerificationReport, checks: tuple[str, ...]) -> tuple[int, int]:
    """(afirmaciones que pasan todas las ``checks``, total de afirmaciones)."""
    by_claim: dict[str, bool] = {}
    for r in report.results:
        if r.claim_id is None:
            continue
        ok = by_claim.get(r.claim_id, True)
        if r.check in checks:
            ok = ok and r.passed
        by_claim[r.claim_id] = ok
    return sum(by_claim.values()), len(by_claim)


def final_counts(trace: Trace) -> tuple[int, int, int, int]:
    """(afirmaciones, con citas válidas, con cifras verificadas, juzgadas «supported») de la
    respuesta que ve el usuario: el borrador final, tras reintentos, rescates y eliminaciones.

    Se vuelven a pasar las comprobaciones en código porque las afirmaciones rescatadas
    cambian de texto después del último informe de verificación."""
    draft = trace.final_draft
    vplan = trace.validated_plan
    if draft is None or vplan is None or trace.evidence_set is None or not draft.claims:
        return 0, 0, 0, 0
    report = verify_draft(draft, vplan, trace.evidence_set)
    citation_valid, total = claims_passing(report, CITATION_CHECKS)
    numbers_valid, _ = claims_passing(report, NUMBER_CHECKS)
    supported = sum(c.support == SemanticVerdictKind.supported for c in draft.claims)
    return total, citation_valid, numbers_valid, supported


def retrieved_sources(trace: Trace) -> set[str]:
    """Fuentes recuperadas antes de la puerta; en trazas antiguas, las que la superaron."""
    if trace.retrieved_source_ids is not None:
        return set(trace.retrieved_source_ids)
    if trace.evidence_set is None:
        return set()
    return {ev.citation.source_id for ev in trace.evidence_set.evidences}


def source_recall(question: EvalQuestion, trace: Trace) -> float | None:
    """Recall@K por fuente, con K = todas las evidencias recuperadas para la pregunta.

    ``expected_sources`` son alternativas: un valor bajo no implica una mala respuesta.
    Tampoco es exhaustiva, y por eso no se calcula la precisión."""
    expected = set(question.expected_sources)
    if not expected:
        return None
    return round(len(expected & retrieved_sources(trace)) / len(expected), 4)


def stage_seconds(
    trace: Trace, stages: tuple[str, ...], calls: Sequence[LLMCall | RerankCall]
) -> float | None:
    """Tiempo de esas etapas; None si no se ejecutaron o si alguna llamada salió de la caché."""
    timings = [trace.timings_ms[s] for s in stages if s in trace.timings_ms]
    if not timings or any(c.origin != CallOrigin.live for c in calls):
        return None
    return round(sum(timings) / 1000, 3)


def question_result(question: EvalQuestion, trace: Trace, latency_s: float) -> EvalQuestionResult:
    """Resultado de una pregunta a partir de su traza."""
    status = trace.answer.status.value if trace.answer else ERROR
    plan_type = trace.plan.type.value if trace.plan else None
    hit = None
    if question.expected_sources:
        hit = bool(retrieved_sources(trace) & set(question.expected_sources))
    citation_valid = numbers_valid = claims = 0
    if trace.verifications:
        first = trace.verifications[0]
        citation_valid, claims = claims_passing(first, CITATION_CHECKS)
        numbers_valid, _ = claims_passing(first, NUMBER_CHECKS)
    final = final_counts(trace)
    return EvalQuestionResult(
        id=question.id,
        question=question.question,
        status=status,
        expected_status=question.expected_status,
        status_ok=status_matches(status, question.expected_status),
        plan_type=plan_type,
        type_ok=plan_type == question.expected_type.value if plan_type else None,
        retrieval_hit=hit,
        source_recall=source_recall(question, trace),
        claims=claims,
        citation_valid=citation_valid,
        numbers_valid=numbers_valid,
        final_claims=final[0],
        final_citation_valid=final[1],
        final_numbers_valid=final[2],
        final_supported=final[3],
        latency_s=round(latency_s, 3),
        retrieval_s=stage_seconds(trace, RETRIEVAL_STAGES, trace.rerank_calls),
        generation_s=stage_seconds(
            trace,
            GENERATION_STAGES,
            [c for c in trace.llm_calls if c.task != LLMTask.interpret],
        ),
        llm_calls=len(trace.llm_calls),
        input_tokens=sum(c.input_tokens for c in trace.llm_calls),
        output_tokens=sum(c.output_tokens for c in trace.llm_calls),
        trace_id=trace.trace_id,
        answer=trace.answer.markdown if trace.answer else None,
    )


def _ratio(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def _share(part: int, total: int) -> float | None:
    return round(part / total, 4) if total else None


def aggregate_metrics(results: list[EvalQuestionResult]) -> EvalMetrics:
    """Métricas agregadas. Las preguntas sin índice no cuentan para el estado."""
    claims = sum(r.claims for r in results)
    final = sum(r.final_claims for r in results)
    latencies = [r.latency_s for r in results if r.status not in (NO_INDEX, ERROR)]
    # Mediana: la primera pregunta carga los modelos y los reintentos por cuota pesan mucho.
    retrieval = [r.retrieval_s for r in results if r.retrieval_s is not None]
    generation = [r.generation_s for r in results if r.generation_s is not None]
    return EvalMetrics(
        status_accuracy=_ratio([r.status_ok for r in results if r.status_ok is not None]),
        type_accuracy=_ratio([r.type_ok for r in results if r.type_ok is not None]),
        retrieval_hit=_ratio([r.retrieval_hit for r in results if r.retrieval_hit is not None]),
        source_recall=_mean([r.source_recall for r in results if r.source_recall is not None]),
        citation_validity=round(sum(r.citation_valid for r in results) / claims, 4)
        if claims
        else None,
        number_verification=round(sum(r.numbers_valid for r in results) / claims, 4)
        if claims
        else None,
        final_citation_validity=_share(sum(r.final_citation_valid for r in results), final),
        final_number_verification=_share(sum(r.final_numbers_valid for r in results), final),
        final_semantic_support=_share(sum(r.final_supported for r in results), final),
        claim_retention=_share(final, claims),
        mean_latency_s=round(sum(latencies) / len(latencies), 3) if latencies else None,
        median_retrieval_s=round(median(retrieval), 3) if retrieval else None,
        retrieval_timed=len(retrieval),
        median_generation_s=round(median(generation), 3) if generation else None,
        generation_timed=len(generation),
        llm_calls=sum(r.llm_calls for r in results),
        input_tokens=sum(r.input_tokens for r in results),
        output_tokens=sum(r.output_tokens for r in results),
    )
