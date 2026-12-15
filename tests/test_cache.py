"""Caché del LLM y del reranker, y modo repetición ante fallos de la API."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from memoria.cache import CachedLLM, CachedReranker
from memoria.config import Settings, get_settings
from memoria.contracts import CallOrigin, Catalog, LLMTask, SemanticCheckResult
from memoria.llm.base import LLMError, LLMOutputError
from memoria.llm.fake import FakeLLM
from memoria.pipeline.rerank import RerankerError
from memoria.pipeline.run import answer_question

COVERED = "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?"
SYSTEM, USER = "instrucciones", '{"claims": []}'


@pytest.fixture
def project_copy(project_root: Path, tmp_path: Path) -> Path:
    target = tmp_path / "copia"
    shutil.copytree(project_root, target, ignore=shutil.ignore_patterns("traces", "cache"))
    return target


def _settings(root: Path, mode: str, replay: bool = True) -> Settings:
    return get_settings(
        [
            f"llm.cache={mode}",
            f"retrieval.reranker.cache={mode}",
            f"pipeline.replay_on_failure={str(replay).lower()}",
            "pipeline.save_traces=false",
        ],
        root=root,
    )


def _semantic(llm, attempt: int = 1):
    return llm.generate_json(
        LLMTask.semantic_check, SYSTEM, USER, SemanticCheckResult, attempt=attempt
    )


def test_llm_cache_hit_does_not_call_the_api(project_copy: Path) -> None:
    settings = _settings(project_copy, "read_write")
    inner = FakeLLM(settings)
    llm = CachedLLM(inner, settings)
    _, first = _semantic(llm)
    _, second = _semantic(llm, attempt=2)
    assert len(inner.calls) == 1
    assert first.origin == CallOrigin.live
    assert second.origin == CallOrigin.cache_hit
    assert second.attempt == 2
    assert len(list((project_copy / "data" / "cache" / "llm").glob("*.json"))) == 1


def test_llm_failure_replays_saved_answer(project_copy: Path) -> None:
    settings = _settings(project_copy, "write")
    llm = CachedLLM(FakeLLM(settings), settings)
    _semantic(llm)
    failing = FakeLLM(settings, responses={LLMTask.semantic_check: [LLMError("HTTP 429")]})
    result, call = _semantic(CachedLLM(failing, settings))
    assert call.origin == CallOrigin.replay
    assert isinstance(result, SemanticCheckResult)


def test_llm_failure_without_cache_raises(project_copy: Path) -> None:
    settings = _settings(project_copy, "write")
    failing = FakeLLM(settings, responses={LLMTask.semantic_check: [LLMError("HTTP 429")]})
    with pytest.raises(LLMError, match="429"):
        _semantic(CachedLLM(failing, settings))


def test_llm_failure_is_not_replayed_when_disabled(project_copy: Path) -> None:
    settings = _settings(project_copy, "write", replay=False)
    _semantic(CachedLLM(FakeLLM(settings), settings))
    failing = FakeLLM(settings, responses={LLMTask.semantic_check: [LLMError("timeout")]})
    with pytest.raises(LLMError):
        _semantic(CachedLLM(failing, settings))


def test_invalid_json_is_not_replayed(project_copy: Path) -> None:
    settings = _settings(project_copy, "write")
    _semantic(CachedLLM(FakeLLM(settings), settings))
    failing = FakeLLM(settings, responses={LLMTask.semantic_check: [LLMOutputError("mal")]})
    with pytest.raises(LLMOutputError):
        _semantic(CachedLLM(failing, settings))


def test_cache_off_writes_nothing(project_copy: Path) -> None:
    settings = _settings(project_copy, "off", replay=False)
    _semantic(CachedLLM(FakeLLM(settings), settings))
    assert not (project_copy / "data" / "cache").exists()


class _Reranker:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls += 1
        if self.fail:
            raise RerankerError("HTTP 429")
        return [float(len(t)) for t in texts]


def test_reranker_cache_hit_and_replay(project_copy: Path) -> None:
    settings = _settings(project_copy, "read_write")
    inner = _Reranker()
    cached = CachedReranker(inner, settings, RerankerError)
    scores, first = cached.score_logged("bretton woods", ["a", "bb"])
    again, second = cached.score_logged("bretton woods", ["a", "bb"])
    assert scores == again == [1.0, 2.0]
    assert inner.calls == 1
    assert (first.origin, second.origin) == (CallOrigin.live, CallOrigin.cache_hit)

    write = _settings(project_copy, "write")
    replayed, call = CachedReranker(_Reranker(fail=True), write, RerankerError).score_logged(
        "bretton woods", ["a", "bb"]
    )
    assert replayed == [1.0, 2.0]
    assert call.origin == CallOrigin.replay
    with pytest.raises(RerankerError):
        CachedReranker(_Reranker(fail=True), write, RerankerError).score_logged("otra", ["a"])


def test_pipeline_marks_replayed_answer(project_copy: Path, catalog: Catalog) -> None:
    settings = _settings(project_copy, "write")
    first, _ = answer_question(
        COVERED, settings, llm=CachedLLM(FakeLLM(settings, catalog=catalog), settings)
    )
    assert not first.replayed
    down = FakeLLM(
        settings,
        catalog=catalog,
        responses={
            LLMTask.draft: [LLMError("HTTP 429")],
            LLMTask.semantic_check: [LLMError("HTTP 429")],
        },
    )
    second, trace = answer_question(COVERED, settings, llm=CachedLLM(down, settings))
    assert second.replayed
    assert second.markdown == first.markdown
    assert {c.origin for c in trace.llm_calls} == {CallOrigin.replay}
    assert any("modo repetición" in n for n in trace.notes)


def test_llm_cache_separates_temperature_and_reasoning(project_copy: Path) -> None:
    settings = _settings(project_copy, "read_write")
    base = CachedLLM(FakeLLM(settings), settings)
    _semantic(base)
    for update in ({"temperature": 0.7}, {"reasoning_effort": "low"}):
        changed = settings.model_copy(update={"llm": settings.llm.model_copy(update=update)})
        _, call = _semantic(CachedLLM(FakeLLM(changed), changed))
        assert call.origin == CallOrigin.live
    assert _semantic(base)[1].origin == CallOrigin.cache_hit
