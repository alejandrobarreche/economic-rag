"""Métricas de evaluación."""

from __future__ import annotations

from memoria import constants as C
from memoria.contracts import (
    AnswerStatus,
    EvalMetrics,
    EvalQuestion,
    EvalQuestionResult,
    ExpectedStatus,
    Trace,
    VerificationReport,
)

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


def question_result(question: EvalQuestion, trace: Trace, latency_s: float) -> EvalQuestionResult:
    """Resultado de una pregunta a partir de su traza."""
    status = trace.answer.status.value if trace.answer else ERROR
    plan_type = trace.plan.type.value if trace.plan else None
    hit = None
    if question.expected_sources:
        sources = {
            e.citation.source_id
            for e in (trace.evidence_set.evidences if trace.evidence_set else [])
        }
        hit = bool(sources & set(question.expected_sources))
    citation_valid = numbers_valid = claims = 0
    if trace.verifications:
        first = trace.verifications[0]
        citation_valid, claims = claims_passing(
            first, (C.CHECK_CITATIONS_EXIST, C.CHECK_CLAIM_HAS_CITATION)
        )
        numbers_valid, _ = claims_passing(
            first, (C.CHECK_PLACEHOLDERS_RESOLVE, C.CHECK_NO_LITERAL_NUMBERS)
        )
    return EvalQuestionResult(
        id=question.id,
        question=question.question,
        status=status,
        expected_status=question.expected_status,
        status_ok=status_matches(status, question.expected_status),
        plan_type=plan_type,
        type_ok=plan_type == question.expected_type.value if plan_type else None,
        retrieval_hit=hit,
        claims=claims,
        citation_valid=citation_valid,
        numbers_valid=numbers_valid,
        latency_s=round(latency_s, 3),
        llm_calls=len(trace.llm_calls),
        input_tokens=sum(c.input_tokens for c in trace.llm_calls),
        output_tokens=sum(c.output_tokens for c in trace.llm_calls),
        trace_id=trace.trace_id,
        answer=trace.answer.markdown if trace.answer else None,
    )


def _ratio(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def aggregate_metrics(results: list[EvalQuestionResult]) -> EvalMetrics:
    """Métricas agregadas. Las preguntas sin índice no cuentan para el estado."""
    claims = sum(r.claims for r in results)
    latencies = [r.latency_s for r in results if r.status not in (NO_INDEX, ERROR)]
    return EvalMetrics(
        status_accuracy=_ratio([r.status_ok for r in results if r.status_ok is not None]),
        type_accuracy=_ratio([r.type_ok for r in results if r.type_ok is not None]),
        retrieval_hit=_ratio([r.retrieval_hit for r in results if r.retrieval_hit is not None]),
        citation_validity=round(sum(r.citation_valid for r in results) / claims, 4)
        if claims
        else None,
        number_verification=round(sum(r.numbers_valid for r in results) / claims, 4)
        if claims
        else None,
        mean_latency_s=round(sum(latencies) / len(latencies), 3) if latencies else None,
        llm_calls=sum(r.llm_calls for r in results),
        input_tokens=sum(r.input_tokens for r in results),
        output_tokens=sum(r.output_tokens for r in results),
    )
