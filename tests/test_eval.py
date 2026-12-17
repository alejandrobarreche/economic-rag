"""``memoria eval`` sobre el proyecto de test."""

from __future__ import annotations

import csv
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from memoria.config import get_settings, load_sources
from memoria.constants import ABSTENTION_MESSAGE
from memoria.contracts import EvalQuestion, EvalRun, RerankCall, Trace
from memoria.eval.metrics import source_recall, stage_seconds, status_matches
from memoria.eval.review import rebuild_review
from memoria.eval.run import load_questions, run_eval
from memoria.llm.base import LLMError


def _copy_project(project_root: Path, tmp_path: Path) -> Path:
    target = tmp_path / "copia"
    shutil.copytree(project_root, target, ignore=shutil.ignore_patterns("traces"))
    return target


def test_eval_appends_row(project_root: Path, tmp_path: Path) -> None:
    root = _copy_project(project_root, tmp_path)
    settings = get_settings(["pipeline.save_traces=false"], root=root)
    run = run_eval(settings, overrides=["pipeline.save_traces=false"])
    assert run.n_questions == 18
    assert run.metrics.type_accuracy == 1.0
    traps = {r.id: r for r in run.results if r.id.startswith("trampa")}
    assert traps["trampa_01"].status == "insufficient" and traps["trampa_01"].llm_calls == 0
    assert traps["trampa_09"].status == "partial"
    assert traps["trampa_10"].status == "partial"
    assert run.metrics.citation_validity == 1.0 and run.metrics.number_verification == 1.0
    assert run.metrics.final_citation_validity == 1.0
    assert run.metrics.final_number_verification == 1.0
    assert run.metrics.claim_retention is not None and 0 < run.metrics.claim_retention <= 1
    answered = [r for r in run.results if r.status in ("complete", "partial")]
    assert all(r.final_claims for r in answered)

    rows = list(csv.DictReader((root / "eval" / "experiments.csv").open(encoding="utf-8")))
    assert len(rows) == 1
    assert rows[0]["run_id"] == run.run_id
    assert rows[0]["overrides"] == "pipeline.save_traces=false"
    assert rows[0]["llm_provider"] == "fake"
    detail = root / "eval" / "runs" / f"{run.run_id}.json"
    saved = EvalRun.model_validate_json(detail.read_text(encoding="utf-8"))
    assert saved.run_id == run.run_id
    assert all(r.answer for r in saved.results)
    assert {r.id: r for r in saved.results}["trampa_01"].answer.startswith(ABSTENTION_MESSAGE)

    review = (root / "eval" / "runs" / f"{run.run_id}.md").read_text(encoding="utf-8")
    assert review.count("### Puntuación") == 18
    assert "### Pasajes que cita" in review and "### Evidencias recuperadas" in review
    assert "## 1. anexo_01 ·" in review

    run_eval(settings, subset="trampa")
    rows = list(csv.DictReader((root / "eval" / "experiments.csv").open(encoding="utf-8")))
    assert len(rows) == 2 and rows[1]["n_questions"] == "10"


def test_eval_without_index(fresh_project: Path) -> None:
    settings = get_settings(["llm.provider=none", "pipeline.save_traces=false"], root=fresh_project)
    run = run_eval(settings)
    by_id = {r.id: r for r in run.results}
    assert by_id["trampa_01"].status == "insufficient"
    assert by_id["trampa_01"].status_ok
    assert by_id["anexo_04"].status == "no_index"
    assert by_id["anexo_04"].type_ok
    assert run.evidence_only


def test_review_rebuilds_from_traces(project_root: Path, tmp_path: Path) -> None:
    root = _copy_project(project_root, tmp_path)
    settings = get_settings(["pipeline.save_traces=true"], root=root)
    run = run_eval(settings, subset="trampa")
    path = root / "eval" / "runs" / f"{run.run_id}.md"
    original = path.read_text(encoding="utf-8")
    path.unlink()
    assert rebuild_review(settings, run.run_id) == path
    assert path.read_text(encoding="utf-8") == original
    with pytest.raises(FileNotFoundError):
        rebuild_review(settings, "no-existe")


def test_eval_keeps_going_on_llm_error(
    project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _copy_project(project_root, tmp_path)
    settings = get_settings(["pipeline.save_traces=false"], root=root)

    def quota_exhausted(*args: object, **kwargs: object) -> None:
        raise LLMError("429: cuota agotada")

    monkeypatch.setattr("memoria.eval.run.answer_question", quota_exhausted)
    run = run_eval(settings, subset="trampa")
    assert run.n_questions == 10
    assert all(r.status == "error" and "cuota" in (r.error or "") for r in run.results)
    assert run.metrics.status_accuracy is None
    review = (root / "eval" / "runs" / f"{run.run_id}.md").read_text(encoding="utf-8")
    assert review.count("### Error") == 10


def test_status_matches_evidence_only() -> None:
    assert status_matches("evidence_only", "complete")
    assert status_matches("evidence_only", "partial")
    assert not status_matches("evidence_only", "insufficient")


def test_second_bank_loads() -> None:
    settings = get_settings()
    questions = load_questions(settings, bank="v2")
    assert len(questions) == 30
    assert len({q.id for q in questions}) == 30
    assert load_questions(settings, "trampa", bank="v2")


@pytest.mark.parametrize("bank", [None, "v2", "v3", "guia"])
def test_expected_sources_are_registered(bank: str | None) -> None:
    settings = get_settings()
    registered = {s.id for s in load_sources(settings.root)}
    for q in load_questions(settings, bank=bank):
        assert set(q.expected_sources) <= registered, q.id
        if q.expected_status != "insufficient":
            assert q.expected_sources, f"{q.id} sin expected_sources"


def test_retrieval_hit_from_expected_sources(project_root: Path, tmp_path: Path) -> None:
    root = _copy_project(project_root, tmp_path)
    settings = get_settings(["pipeline.save_traces=false"], root=root)
    run = run_eval(settings, subset="anexo")
    assert run.metrics.retrieval_hit is not None


def test_retrieval_hit_counts_sources_rejected_by_gate() -> None:
    from memoria.contracts import EvidenceSet
    from memoria.eval.metrics import question_result

    question = EvalQuestion(
        id="X008", question="¿Cómo actuó la Reserva Federal?", expected_type="qualitative",
        expected_status="complete", expected_sources=["fed_history_essays"],
    )  # fmt: skip
    trace = Trace(
        trace_id="a", question=question.question, created_at=datetime.now(UTC), settings_hash="h",
        index_hash="i", retrieved_source_ids=["fed_history_essays"], evidence_set=EvidenceSet(),
    )  # fmt: skip
    assert question_result(question, trace, latency_s=0).retrieval_hit is True


def test_third_bank_loads() -> None:
    settings = get_settings()
    questions = load_questions(settings, bank="v3")
    assert len({q.id for q in questions}) == len(questions) == 22
    assert len(load_questions(settings, "trampa_cualitativa", bank="v3")) == 5


def test_csv_header_upgrade_keeps_old_rows(project_root: Path, tmp_path: Path) -> None:
    root = _copy_project(project_root, tmp_path)
    old = root / "eval" / "experiments.csv"
    old.write_text("run_id,timestamp,status_accuracy\nviejo,2026-01-01,0.5\n", encoding="utf-8")
    settings = get_settings(["pipeline.save_traces=false"], root=root)
    run = run_eval(settings, subset="trampa")
    rows = list(csv.DictReader(old.open(encoding="utf-8")))
    assert [r["run_id"] for r in rows] == ["viejo", run.run_id]
    assert rows[0]["status_accuracy"] == "0.5" and rows[0]["claim_retention"] == ""
    assert "final_citation_validity" in rows[1]


def test_final_metrics_recheck_rescued_claims() -> None:
    from memoria.contracts import Claim, Draft
    from memoria.eval.metrics import final_counts

    trace = _trace_with_final(
        Draft(
            claims=[
                Claim(claim_id="c1", section="s", subquestion_id="sq1", text="Sin cita.",
                      evidence_ids=[], kind="fact", support="supported"),
                Claim(claim_id="c2", section="s", subquestion_id="sq1", text="Con cita.",
                      evidence_ids=["E1"], kind="fact", support="partial"),
            ]
        )
    )  # fmt: skip
    total, citations, numbers, supported = final_counts(trace)
    assert (total, citations, numbers, supported) == (2, 1, 2, 1)


def _trace_with_final(draft: object) -> object:
    from memoria.contracts import (
        Citation,
        Evidence,
        EvidenceSet,
        QueryPlan,
        SubQuestion,
        Trace,
        ValidatedPlan,
    )

    text = Evidence(
        evidence_id="E1", kind="text", subquestion_ids=["sq1"], period=(1944, 1971),
        citation=Citation(source_id="s", title="T", publisher="P"), text="Hubo acuerdo.",
    )  # fmt: skip
    plan = QueryPlan(
        question="?", type="qualitative", template="qualitative",
        subquestions=[SubQuestion(id="sq1", text="?", type="qualitative")],
    )  # fmt: skip
    return Trace(
        trace_id="t", created_at=datetime.now(UTC), question="?", settings_hash="h",
        index_hash="h", validated_plan=ValidatedPlan(plan=plan),
        evidence_set=EvidenceSet(evidences=[text]), final_draft=draft,
    )  # fmt: skip


def test_eval_counts_llm_fallback_as_error(
    project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memoria.llm.fake import FakeLLM

    root = _copy_project(project_root, tmp_path)
    settings = get_settings(["pipeline.save_traces=false"], root=root)

    def broken(self: FakeLLM, *args: object, **kwargs: object) -> None:
        raise LLMError("429: cuota agotada")

    monkeypatch.setattr(FakeLLM, "generate_json", broken)
    run = run_eval(settings, subset="anexo")
    answered = [r for r in run.results if r.id == "anexo_04"]
    assert answered[0].status == "error" and "cuota" in (answered[0].error or "")


def _question(sources: list[str]) -> EvalQuestion:
    return EvalQuestion(
        id="q", question="¿?", expected_type="qualitative", expected_status="complete",
        expected_sources=sources,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("expected", "recall"), [(["a", "b"], 0.5), (["a"], 1.0), (["z"], 0.0), ([], None)]
)
def test_source_recall(expected: list[str], recall: float | None) -> None:
    trace = Trace(
        trace_id="t", created_at=datetime.now(UTC), question="¿?", settings_hash="s",
        index_hash="i", retrieved_source_ids=["a", "c"],
    )  # fmt: skip
    assert source_recall(_question(expected), trace) == recall


def test_stage_seconds_skips_cached_calls() -> None:
    trace = Trace(
        trace_id="t", created_at=datetime.now(UTC), question="q", settings_hash="s",
        index_hash="i", timings_ms={"retrieve": 1200, "gate": 300, "draft_verify": 9000},
    )  # fmt: skip

    def call(origin: str) -> RerankCall:
        return RerankCall(model="m", query="q", n_texts=1, latency_ms=1, origin=origin)

    stages = ("retrieve", "gate", "retrieve_text_fallback")
    assert stage_seconds(trace, stages, []) == 1.5
    assert stage_seconds(trace, stages, [call("live")]) == 1.5
    assert stage_seconds(trace, stages, [call("live"), call("cache_hit")]) is None
    assert stage_seconds(trace, ("no_ejecutada",), []) is None
