"""Avisos de lectores sobre parejas de afirmación y evidencia."""

from __future__ import annotations

from threading import Lock

from memoria.config import Settings
from memoria.contracts import AnswerStatus, Evidence, Trace
from memoria.contracts.chat import CitationClaim, CitationReport
from memoria.quality.marks import claim_text, final_claims

REPORTS_FILE = "citation_reports.jsonl"
_lock = Lock()


def cited_claims(trace: Trace, evidence: Evidence) -> list[CitationClaim]:
    """Afirmaciones publicadas que citan esta evidencia, con sus cifras resueltas."""
    if not trace.answer or trace.answer.status not in {AnswerStatus.complete, AnswerStatus.partial}:
        return []
    paragraphs = [p for section in trace.answer.sections for p in section.paragraphs]
    return [
        CitationClaim(claim_id=claim.claim_id, text=text)
        for claim in final_claims(trace)
        if evidence.evidence_id in claim.evidence_ids
        and (text := claim_text(trace, claim))
        and any(text in paragraph for paragraph in paragraphs)
    ]


def _read_reports(settings: Settings) -> list[CitationReport]:
    path = settings.paths.reviews / REPORTS_FILE
    if not path.exists():
        return []
    return [
        CitationReport.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def read_citation_reports(settings: Settings) -> list[CitationReport]:
    """Avisos más recientes primero."""
    with _lock:
        return list(reversed(_read_reports(settings)))


def save_citation_report(settings: Settings, report: CitationReport) -> CitationReport:
    """Guarda un aviso por cada pareja de afirmación y cita de una respuesta."""
    with _lock:
        for previous in _read_reports(settings):
            if (
                previous.chat_id == report.chat_id
                and previous.trace_id == report.trace_id
                and previous.claim_id == report.claim_id
                and previous.evidence_id == report.evidence_id
            ):
                return previous
        path = settings.paths.reviews / REPORTS_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(report.model_dump_json() + "\n")
    return report
