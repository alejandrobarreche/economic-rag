"""Puerta de suficiencia: sufficient, partial e insufficient."""

from __future__ import annotations

from pathlib import Path

from memoria import registry
from memoria.config import Settings, get_settings
from memoria.contracts import (
    Catalog,
    Citation,
    DataRow,
    Evidence,
    EvidenceSet,
    GateStatus,
    QueryPlan,
    ScoreKind,
    SubQuestion,
    ValidatedPlan,
)
from memoria.pipeline.gate import apply_gate
from memoria.pipeline.retrieve import retrieve

CITATION = Citation(source_id="s", title="T", publisher="P")


def _text(eid: str, sq: str, sim: float) -> Evidence:
    return Evidence(
        evidence_id=eid, kind="text", subquestion_ids=[sq], citation=CITATION, text="x",
        chunk_id=f"c{eid}", dense_similarity=sim,
    )  # fmt: skip


def _data(eid: str, sq: str, years: range) -> Evidence:
    rows = [
        DataRow(indicator_id="unemployment_rate", territory="ESP", period=str(y), value=1.0,
                unit="%", price_basis="not_applicable", source_id="s")
        for y in years
    ]  # fmt: skip
    return Evidence(
        evidence_id=eid, kind="data", subquestion_ids=[sq], citation=CITATION, rows=rows
    )


def _plan(*subquestions: SubQuestion) -> ValidatedPlan:
    return ValidatedPlan(
        plan=QueryPlan(
            question="?", type="mixed", template="mixed", subquestions=list(subquestions)
        )
    )


SQ_TEXT = SubQuestion(id="q1", text="t", type="qualitative")
SQ_DATA = SubQuestion(
    id="q2", text="d", type="quantitative", period=(2008, 2015),
    territories=["ESP"], indicators=["unemployment_rate"],
)  # fmt: skip


def test_sufficient(settings: Settings, catalog: Catalog) -> None:
    evidence = EvidenceSet(evidences=[_text("E1", "q1", 0.9), _data("E2", "q2", range(2008, 2016))])
    decision, kept = apply_gate(_plan(SQ_TEXT, SQ_DATA), evidence, settings, catalog)
    assert decision.status == GateStatus.sufficient
    assert [e.evidence_id for e in kept.evidences] == ["E1", "E2"]
    assert kept.gaps == {}


def test_partial_discards_weak_text(settings: Settings, catalog: Catalog) -> None:
    evidence = EvidenceSet(
        evidences=[_text("E1", "q1", 0.05), _data("E2", "q2", range(2008, 2016))]
    )
    decision, kept = apply_gate(_plan(SQ_TEXT, SQ_DATA), evidence, settings, catalog)
    assert decision.status == GateStatus.partial
    assert decision.per_subquestion == {"q1": GateStatus.insufficient, "q2": GateStatus.sufficient}
    assert decision.discarded_evidence == ["cE1"]
    assert [e.evidence_id for e in kept.evidences] == ["E1"]  # renumerada
    assert kept.evidences[0].kind == "data"
    assert "q1" in kept.gaps


def test_insufficient_low_period_coverage(settings: Settings, catalog: Catalog) -> None:
    evidence = EvidenceSet(evidences=[_data("E1", "q2", range(2008, 2010))])  # 2 de 8 años
    decision, kept = apply_gate(_plan(SQ_DATA), evidence, settings, catalog)
    assert decision.status == GateStatus.insufficient
    assert "Tasa de desempleo de España en 2008–2015" in decision.reasons["q2"]
    assert kept.evidences == []


def test_gate_on_real_retrieval(settings: Settings, catalog: Catalog) -> None:
    plan = _plan(
        SubQuestion(
            id="q1", text="¿Cómo cambió el sistema monetario internacional tras Bretton Woods?",
            type="qualitative", episodes=["bretton_woods_postwar"], period=(1944, 1971),
        ),
        SubQuestion(
            id="q2", text="qué opinaban los sindicatos de cada reforma laboral",
            type="qualitative", period=(2008, 2015),
        ),
    )  # fmt: skip
    evidence = retrieve(plan, settings, catalog)
    assert evidence.coverage["q1"]
    assert all(e.dense_similarity is not None for e in evidence.evidences)
    decision, kept = apply_gate(plan, evidence, settings, catalog)
    assert decision.per_subquestion["q1"] == GateStatus.sufficient
    assert decision.per_subquestion["q2"] == GateStatus.insufficient
    assert decision.status == GateStatus.partial
    assert all("q1" in e.subquestion_ids for e in kept.evidences)


def _rows(territory: str, years: range) -> list[DataRow]:
    return [
        DataRow(indicator_id="gdp_real_growth", territory=territory, period=str(y), value=1.0,
                unit="%", price_basis="real", source_id="s")
        for y in years
    ]  # fmt: skip


def test_region_is_covered_by_its_components(settings: Settings, catalog: Catalog) -> None:
    sq = SubQuestion(
        id="q1", text="d", type="quantitative", period=(2019, 2023),
        territories=["EUROPE"], indicators=["gdp_real_growth"],
    )  # fmt: skip
    both = _rows("EMU", range(2019, 2024)) + _rows("EMDE_EUROPE", range(2019, 2024))
    evidence = EvidenceSet(
        evidences=[Evidence(evidence_id="E1", kind="data", subquestion_ids=["q1"],
                            citation=CITATION, rows=both)]
    )  # fmt: skip
    decision, _ = apply_gate(_plan(sq), evidence, settings, catalog)
    assert decision.status == GateStatus.sufficient
    only_emu = evidence.model_copy(
        update={"evidences": [evidence.evidences[0].model_copy(update={"rows": both[:5]})]}
    )
    decision, _ = apply_gate(_plan(sq), only_emu, settings, catalog)
    assert decision.status == GateStatus.partial


@registry.rerankers.register("test_length")
class _LengthReranker:
    """Reranker de test: puntúa por longitud del texto (los más largos, primero)."""

    def __init__(self, settings: Settings) -> None:
        pass

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [len(t) / 10_000 for t in texts]


def test_reranker_reorders_candidates_and_drives_gate(project_root: Path, catalog: Catalog) -> None:
    settings = get_settings(
        [
            "retrieval.reranker.enabled=true",
            "retrieval.reranker.provider=test_length",
            "retrieval.reranker.model=test",
            "retrieval.reranker.candidates=6",
            "retrieval.top_k_final=2",
            "retrieval.gate.min_rerank_score=0",
        ],
        root=project_root,
    )
    plan = _plan(
        SubQuestion(
            id="q1", text="¿Cómo cambió el sistema monetario internacional tras Bretton Woods?",
            type="qualitative", episodes=["bretton_woods_postwar"], period=(1944, 1971),
        ),
    )  # fmt: skip
    evidence = retrieve(plan, settings, catalog)
    scores = [e.rerank_score for e in evidence.evidences]
    assert len(scores) == 2 and None not in scores
    assert scores == sorted(scores, reverse=True)
    assert all(e.score_kind == ScoreKind.rerank for e in evidence.evidences)
    decision, _ = apply_gate(plan, evidence, settings, catalog)
    assert decision.per_subquestion["q1"] == GateStatus.sufficient
    strict = settings.model_copy(deep=True)
    strict.retrieval.gate.min_rerank_score = 1.0
    decision, _ = apply_gate(plan, evidence, strict, catalog)
    assert decision.per_subquestion["q1"] == GateStatus.insufficient


def _reranked(eid: str, rerank: float, dense: float) -> Evidence:
    return _text(eid, "q1", dense).model_copy(
        update={"rerank_score": rerank, "score_kind": ScoreKind.rerank}
    )


def _gate(project_root: Path, catalog: Catalog, evidences: list[Evidence], *overrides: str):
    settings = get_settings(
        [
            "retrieval.reranker.enabled=true",
            "retrieval.gate.min_rerank_score=0.08",
            "retrieval.gate.min_dense_similarity=0.5",
            *overrides,
        ],
        root=project_root,
    )
    decision, kept = apply_gate(_plan(SQ_TEXT), EvidenceSet(evidences=evidences), settings, catalog)
    return decision, [e.chunk_id for e in kept.evidences]


def test_gate_relative_rerank_threshold(project_root: Path, catalog: Catalog) -> None:
    evs = [_reranked("E1", 0.20, 0.7), _reranked("E2", 0.09, 0.7), _reranked("E3", 0.12, 0.7)]
    _, kept = _gate(project_root, catalog, evs, "retrieval.gate.min_rerank_ratio=0.5")
    assert kept == ["cE1", "cE3"]  # 0,09 < 0,5 × 0,20 aunque supere 0,08
    _, kept = _gate(project_root, catalog, evs, "retrieval.gate.min_rerank_ratio=null")
    assert kept == ["cE1", "cE2", "cE3"]


def test_strong_score_survives_an_exceptional_sibling(
    project_root: Path, catalog: Catalog
) -> None:
    """Crisis de 1973: un fragmento con 0,27 no debe dejar fuera otros buenos con 0,12."""
    evs = [_reranked("E1", 0.27, 0.8), _reranked("E2", 0.12, 0.8), _reranked("E3", 0.09, 0.8)]
    ratio = "retrieval.gate.min_rerank_ratio=0.5"
    _, kept = _gate(project_root, catalog, evs, ratio, "retrieval.gate.strong_rerank_score=0.11")
    assert kept == ["cE1", "cE2"]
    _, kept = _gate(project_root, catalog, evs, ratio, "retrieval.gate.strong_rerank_score=null")
    assert kept == ["cE1"]


def test_gate_double_key(project_root: Path, catalog: Catalog) -> None:
    evs = [_reranked("E1", 0.20, 0.7), _reranked("E2", 0.19, 0.3)]
    on = ("retrieval.gate.require_dense_with_rerank=true", "retrieval.gate.min_rerank_ratio=0.5")
    _, kept = _gate(project_root, catalog, evs, *on)
    assert kept == ["cE1"]  # E2: el reranker la acepta, pero la similitud densa no llega
    off = ("retrieval.gate.require_dense_with_rerank=false", "retrieval.gate.min_rerank_ratio=0.5")
    _, kept = _gate(project_root, catalog, evs, *off)
    assert kept == ["cE1", "cE2"]


def test_gate_double_key_insufficient(project_root: Path, catalog: Catalog) -> None:
    evs = [_reranked("E1", 0.20, 0.3)]
    decision, kept = _gate(
        project_root, catalog, evs, "retrieval.gate.require_dense_with_rerank=true"
    )
    assert decision.status == GateStatus.insufficient and kept == []
