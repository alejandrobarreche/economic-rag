"""Etapa 4 · Puerta de suficiencia: decide si hay evidencia antes de llamar al LLM."""

from __future__ import annotations

from memoria.config import Settings
from memoria.contracts import (
    Catalog,
    Evidence,
    EvidenceKind,
    EvidenceSet,
    GateDecision,
    GateStatus,
    QuestionType,
    SubQuestion,
    ValidatedPlan,
)
from memoria.pipeline.retrieve import renumber


def _period_text(period: tuple[int, int]) -> str:
    return str(period[0]) if period[0] == period[1] else f"{period[0]}–{period[1]}"


def _missing_text(sq: SubQuestion, catalog: Catalog, *, multiple: bool) -> str:
    """Describir el alcance sin exponer la consulta interna ni repetir la pregunta."""
    names = [e.name_es for e in (catalog.episode(i) for i in sq.episodes) if e]
    if multiple and not names and "(Tema anterior:" not in sq.text:
        return f"No encontré respaldo suficiente para esta parte de tu pregunta: «{sq.text}»."
    places = [t.name_es for t in (catalog.territory(i) for i in sq.territories) if t]
    scope = " sobre " + ", ".join(names) if names else ""
    if places:
        scope += " en " + ", ".join(places)
    if sq.period:
        scope += f" ({_period_text(sq.period)})"
    return f"Las fuentes consultadas{scope} no permiten responder con suficiente certeza."


def text_fallback_plan(vplan: ValidatedPlan) -> ValidatedPlan | None:
    """Plan con una subpregunta de texto por cada subpregunta de datos.

    Solo si el plan no tiene ya subpreguntas de texto: entonces nadie ha mirado los
    documentos, y una pregunta cuantitativa sin datos (la inflación de Argentina en
    1989) puede tener respaldo parcial en texto. Devuelve ``None`` si no aplica.
    """
    subquestions = vplan.plan.subquestions
    if not subquestions or any(not sq.indicators for sq in subquestions):
        return None
    extra = [
        sq.model_copy(
            update={"id": f"{sq.id}t", "type": QuestionType.qualitative, "indicators": []}
        )
        for sq in subquestions
    ]
    plan = vplan.plan.model_copy(update={"subquestions": [*subquestions, *extra]})
    return vplan.model_copy(update={"plan": plan})


def text_passes(ev: Evidence, siblings: list[Evidence], settings: Settings) -> bool:
    """¿Llega un fragmento de texto a los umbrales de la puerta?

    Sin reranker: similitud densa ≥ ``min_dense_similarity``. Con reranker:
    puntuación ≥ ``min_rerank_score`` y ≥ ``min_rerank_ratio`` × la mejor puntuación de
    los fragmentos de su subpregunta (``siblings``); con ``require_dense_with_rerank``,
    además, la similitud densa mínima (doble llave).
    """
    gate = settings.retrieval.gate
    dense_ok = ev.dense_similarity is not None and ev.dense_similarity >= gate.min_dense_similarity
    if not settings.retrieval.reranker.enabled:
        return dense_ok
    if ev.rerank_score is None or ev.rerank_score < gate.min_rerank_score:
        return False
    best = max((e.rerank_score for e in siblings if e.rerank_score is not None), default=0.0)
    if gate.min_rerank_ratio and ev.rerank_score < gate.min_rerank_ratio * best:
        return False
    return dense_ok or not gate.require_dense_with_rerank


def apply_gate(
    vplan: ValidatedPlan, evidence_set: EvidenceSet, settings: Settings, catalog: Catalog
) -> tuple[GateDecision, EvidenceSet]:
    """Filtra las evidencias por umbral y decide ``sufficient``, ``partial`` o ``insufficient``."""
    gate = settings.retrieval.gate
    per_sq: dict[str, GateStatus] = {}
    reasons: dict[str, str] = {}
    gaps = dict(evidence_set.gaps)
    keep_ids: set[str] = set()
    discarded: list[str] = []

    for sq in vplan.plan.subquestions:
        evs = [e for e in evidence_set.evidences if sq.id in e.subquestion_ids]
        if not sq.indicators:
            texts = [e for e in evs if e.kind == EvidenceKind.text]
            passing = [e for e in texts if text_passes(e, texts, settings)]
            if len(passing) >= gate.min_evidence_per_subquestion:
                per_sq[sq.id] = GateStatus.sufficient
                keep_ids |= {e.evidence_id for e in passing}
            else:
                per_sq[sq.id] = GateStatus.insufficient
                reasons[sq.id] = _missing_text(
                    sq, catalog, multiple=len(vplan.plan.subquestions) > 1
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
