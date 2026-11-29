"""Etapa 4 · Puerta de suficiencia: decide si hay evidencia antes de llamar al LLM."""

from __future__ import annotations

from memoria.config import Settings
from memoria.contracts import (
    Catalog,
    EvidenceKind,
    EvidenceSet,
    GateDecision,
    GateStatus,
    SubQuestion,
    ValidatedPlan,
)
from memoria.pipeline.retrieve import renumber


def _period_text(period: tuple[int, int]) -> str:
    return str(period[0]) if period[0] == period[1] else f"{period[0]}–{period[1]}"


def _topic(sq: SubQuestion, catalog: Catalog) -> str:
    names = [e.name_es for e in (catalog.episode(i) for i in sq.episodes) if e]
    return ", ".join(names) if names else sq.text.strip("¿?")


def apply_gate(
    vplan: ValidatedPlan, evidence_set: EvidenceSet, settings: Settings, catalog: Catalog
) -> tuple[GateDecision, EvidenceSet]:
    """Filtra las evidencias por umbral y decide ``sufficient``, ``partial`` o ``insufficient``."""
    gate = settings.retrieval.gate
    use_rerank = settings.retrieval.reranker.enabled
    per_sq: dict[str, GateStatus] = {}
    reasons: dict[str, str] = {}
    gaps = dict(evidence_set.gaps)
    keep_ids: set[str] = set()
    discarded: list[str] = []

    for sq in vplan.plan.subquestions:
        evs = [e for e in evidence_set.evidences if sq.id in e.subquestion_ids]
        if not sq.indicators:
            threshold = gate.min_rerank_score if use_rerank else gate.min_dense_similarity
            passing = []
            for ev in (e for e in evs if e.kind == EvidenceKind.text):
                score = ev.rerank_score if use_rerank else ev.dense_similarity
                if score is not None and score >= threshold:
                    passing.append(ev)
            if len(passing) >= gate.min_evidence_per_subquestion:
                per_sq[sq.id] = GateStatus.sufficient
                keep_ids |= {e.evidence_id for e in passing}
            else:
                per_sq[sq.id] = GateStatus.insufficient
                reasons[sq.id] = (
                    f"No hay fragmentos de texto suficientemente relevantes sobre "
                    f"«{_topic(sq, catalog)}» en las fuentes incorporadas."
                )
                gaps.pop(sq.id, None)
            continue

        data = [e for e in evs if e.kind == EvidenceKind.data]
        pairs_ok, pairs_missing = [], []
        territories = [t for code in sq.territories for t in catalog.expand(code)]
        for indicator in sq.indicators:
            for territory in territories:
                years = {
                    int(r.period[:4])
                    for e in data
                    for r in e.rows
                    if r.indicator_id == indicator and r.territory == territory
                }
                if sq.period:
                    requested = range(sq.period[0], sq.period[1] + 1)
                    coverage = sum(1 for y in requested if y in years) / len(requested)
                else:
                    coverage = 1.0 if years else 0.0
                ind = catalog.indicator(indicator)
                ter = catalog.territory(territory)
                label = (
                    f"{ind.name_es if ind else indicator} de {ter.name_es if ter else territory}"
                )
                if coverage >= gate.min_period_coverage:
                    pairs_ok.append(label)
                else:
                    when = f" en {_period_text(sq.period)}" if sq.period else ""
                    pairs_missing.append(f"No hay datos suficientes de {label}{when}")
        if pairs_ok and not pairs_missing:
            per_sq[sq.id] = GateStatus.sufficient
        elif pairs_ok:
            per_sq[sq.id] = GateStatus.partial
            reasons[sq.id] = "; ".join(pairs_missing) + " en las fuentes incorporadas."
        else:
            per_sq[sq.id] = GateStatus.insufficient
            reasons[sq.id] = "; ".join(pairs_missing) + " en las fuentes incorporadas."
        if per_sq[sq.id] != GateStatus.insufficient:
            keep_ids |= {e.evidence_id for e in data}

    for ev in evidence_set.evidences:
        if ev.evidence_id not in keep_ids:
            discarded.append(ev.chunk_id or ev.evidence_id)
    for sq_id, reason in reasons.items():
        gaps[sq_id] = f"{gaps[sq_id]} {reason}".strip() if sq_id in gaps else reason

    statuses = list(per_sq.values())
    if statuses and all(s == GateStatus.sufficient for s in statuses):
        status = GateStatus.sufficient
    elif any(s != GateStatus.insufficient for s in statuses):
        status = GateStatus.partial
    else:
        status = GateStatus.insufficient
    kept = EvidenceSet(
        evidences=[e for e in evidence_set.evidences if e.evidence_id in keep_ids], gaps=gaps
    )
    decision = GateDecision(
        status=status, per_subquestion=per_sq, reasons=reasons, discarded_evidence=discarded
    )
    return decision, renumber(kept)
