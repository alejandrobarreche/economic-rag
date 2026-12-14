"""``memoria eval`` sobre el proyecto de test."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest

from memoria.config import get_settings, load_sources
from memoria.constants import ABSTENTION_MESSAGE
from memoria.contracts import EvalRun
from memoria.eval.metrics import status_matches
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


@pytest.mark.parametrize("bank", [None, "v2", "v3"])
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


def test_third_bank_loads() -> None:
    settings = get_settings()
    questions = load_questions(settings, bank="v3")
    assert len({q.id for q in questions}) == len(questions) == 22
    assert len(load_questions(settings, "trampa_cualitativa", bank="v3")) == 5
