"""Marcas de lectura de respuestas: guardado en ``data/reviews/marks.jsonl`` y resumen de
las puntuaciones de las evidencias útiles frente a las sobrantes, para recalibrar los
umbrales de la puerta sin eval (``docs/decisiones.md`` §3.3)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from memoria.config import Settings
from memoria.contracts import (
    ClaimView,
    EvidenceView,
    MarkInput,
    MarkSummary,
    MarkTarget,
    MarkVerdict,
    ReadingMark,
    ScoreSpread,
    Trace,
    TraceListItem,
    TraceView,
)
from memoria.pipeline.render import MarkerError, render_claim

MARKS_FILE = "marks.jsonl"


class MarkError(ValueError):
    """La marca no corresponde a ninguna evidencia o afirmación de la traza."""


def marks_path(settings: Settings) -> Path:
    return settings.paths.reviews / MARKS_FILE


def find_trace(settings: Settings, trace_id: str) -> Trace:
    """Traza por id (``data/traces/*-<id>.json``)."""
    matches = sorted(settings.paths.traces.glob(f"*-{trace_id}.json"))
    if not matches:
        raise MarkError(f"No hay ninguna traza con id {trace_id}")
    return Trace.model_validate_json(matches[-1].read_text(encoding="utf-8"))


def final_claims(trace: Trace):
    """Afirmaciones que llegaron a la respuesta (o las del último borrador)."""
    if trace.final_draft is not None:
        return trace.final_draft.claims
    return trace.drafts[-1].claims if trace.drafts else []


def claim_text(trace: Trace, claim) -> str:
    """Texto renderizado de una afirmación (con marcadores si no se pueden resolver)."""
    if trace.evidence_set is None:
        return claim.text
    try:
        return render_claim(claim, trace.evidence_set)
    except MarkerError:
        return claim.text


def save_mark(settings: Settings, mark: MarkInput, trace: Trace | None = None) -> ReadingMark:
    """Valida la marca contra su traza, le añade las puntuaciones y la guarda."""
    trace = trace or find_trace(settings, mark.trace_id)
    extra: dict = {"question": trace.question, "marked_at": datetime.now(UTC)}
    if mark.target == MarkTarget.evidence:
        ev = trace.evidence_set.get(mark.target_id) if trace.evidence_set else None
        if ev is None:
            raise MarkError(f"La traza {trace.trace_id} no tiene la evidencia {mark.target_id}")
        extra |= {
            "chunk_id": ev.chunk_id,
            "rerank_score": ev.rerank_score,
            "dense_similarity": ev.dense_similarity,
        }
    else:
        claim = next((c for c in final_claims(trace) if c.claim_id == mark.target_id), None)
        if claim is None:
            raise MarkError(f"La traza {trace.trace_id} no tiene la afirmación {mark.target_id}")
        extra["claim_text"] = claim_text(trace, claim)
    saved = ReadingMark(**mark.model_dump(), **extra)
    path = marks_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(saved.model_dump_json() + "\n")
    return saved


def read_marks(settings: Settings) -> list[ReadingMark]:
    """Marcas vigentes: la última de cada (traza, tipo, id)."""
    path = marks_path(settings)
    if not path.exists():
        return []
    latest: dict[tuple[str, str, str], ReadingMark] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            mark = ReadingMark.model_validate(json.loads(line))
            latest[(mark.trace_id, mark.target, mark.target_id)] = mark
    return list(latest.values())


def list_traces(settings: Settings, limit: int) -> list[TraceListItem]:
    """Las ``limit`` respuestas más recientes con su número de marcas."""
    counts: dict[str, int] = {}
    for m in read_marks(settings):
        counts[m.trace_id] = counts.get(m.trace_id, 0) + 1
    items = []
    for path in sorted(settings.paths.traces.glob("*.json"), reverse=True)[:limit]:
        try:
            trace = Trace.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        items.append(
            TraceListItem(
                trace_id=trace.trace_id,
                created_at=trace.created_at,
                question=trace.question,
                status=trace.answer.status.value if trace.answer else "—",
                marks=counts.get(trace.trace_id, 0),
            )
        )
    return items


def trace_view(settings: Settings, trace_id: str) -> TraceView:
    """Evidencias y afirmaciones de una traza, con sus marcas vigentes."""
    trace = find_trace(settings, trace_id)
    marks = {(m.target, m.target_id): m for m in read_marks(settings) if m.trace_id == trace_id}
    evidences = [
        EvidenceView(
            evidence_id=ev.evidence_id,
            kind=ev.kind.value,
            title=f"{ev.citation.title} — {ev.citation.publisher}".strip(" —"),
            text=ev.text
            or "; ".join(f"{r.territory} {r.period}: {r.value} {r.unit}" for r in ev.rows[:20]),
            rerank_score=ev.rerank_score,
            dense_similarity=ev.dense_similarity,
            mark=marks.get((MarkTarget.evidence, ev.evidence_id)),
        )
        for ev in (trace.evidence_set.evidences if trace.evidence_set else [])
    ]
    claims = [
        ClaimView(
            claim_id=c.claim_id,
            section=c.section,
            text=claim_text(trace, c),
            support=c.support.value if c.support else None,
            rescued=c.rescued,
            mark=marks.get((MarkTarget.claim, c.claim_id)),
        )
        for c in final_claims(trace)
    ]
    return TraceView(
        trace_id=trace.trace_id,
        question=trace.question,
        status=trace.answer.status.value if trace.answer else "—",
        markdown=trace.answer.markdown if trace.answer else "",
        evidences=evidences,
        claims=claims,
    )


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    low, high = int(pos), min(int(pos) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def spread(values: list[float | None]) -> ScoreSpread:
    """Mínimo, percentiles 10, 50 y 90 y máximo de las puntuaciones conocidas."""
    known = [v for v in values if v is not None]
    if not known:
        return ScoreSpread(n=0)
    return ScoreSpread(
        n=len(known),
        min=min(known),
        p10=_quantile(known, 0.1),
        median=_quantile(known, 0.5),
        p90=_quantile(known, 0.9),
        max=max(known),
    )


def _spread_text(s: ScoreSpread) -> str:
    if not s.n:
        return "sin datos"
    return (
        f"n={s.n} · mín {s.min:.3f} · p10 {s.p10:.3f} · mediana {s.median:.3f} · "
        f"p90 {s.p90:.3f} · máx {s.max:.3f}"
    )


def marks_lines(summary: MarkSummary | None) -> list[str]:
    """Resumen legible para ``memoria quality``."""
    if summary is None or not (summary.useful + summary.surplus + summary.good_claims
                               + summary.bad_claims):  # fmt: skip
        return ["Marcas de lectura: ninguna (márcalas en «Leer respuestas» de memoria panel)"]
    return [
        f"Marcas de lectura en {summary.traces} respuestas: evidencias útiles {summary.useful}, "
        f"sobrantes {summary.surplus}; afirmaciones bien {summary.good_claims}, "
        f"mal {summary.bad_claims}",
        f"  Reranker, útiles:    {_spread_text(summary.rerank_useful)}",
        f"  Reranker, sobrantes: {_spread_text(summary.rerank_surplus)}",
        f"  Densa, útiles:       {_spread_text(summary.dense_useful)}",
        f"  Densa, sobrantes:    {_spread_text(summary.dense_surplus)}",
    ]


def summarize_marks(marks: list[ReadingMark]) -> MarkSummary:
    """Puntuaciones de las evidencias útiles frente a las sobrantes y recuento de frases."""
    useful = [m for m in marks if m.verdict == MarkVerdict.useful]
    surplus = [m for m in marks if m.verdict == MarkVerdict.surplus]
    return MarkSummary(
        traces=len({m.trace_id for m in marks}),
        useful=len(useful),
        surplus=len(surplus),
        good_claims=sum(m.verdict == MarkVerdict.good for m in marks),
        bad_claims=sum(m.verdict == MarkVerdict.bad for m in marks),
        rerank_useful=spread([m.rerank_score for m in useful]),
        rerank_surplus=spread([m.rerank_score for m in surplus]),
        dense_useful=spread([m.dense_similarity for m in useful]),
        dense_surplus=spread([m.dense_similarity for m in surplus]),
    )
