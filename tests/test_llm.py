"""Fábrica del LLM y FakeLLM."""

from __future__ import annotations

from pathlib import Path

import pytest

from memoria.cache import CachedLLM
from memoria.config import get_settings
from memoria.contracts import Draft, LLMTask, QueryPlan
from memoria.llm.base import LLMError, LLMOutputError, parse_json_response
from memoria.llm.factory import get_llm
from memoria.llm.fake import FakeLLM

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_factory() -> None:
    assert get_llm(get_settings(["llm.provider=none"], root=REPO_ROOT)) is None
    cached = get_llm(get_settings(["llm.provider=fake", "llm.cache=read_write"], root=REPO_ROOT))
    assert isinstance(cached, CachedLLM) and isinstance(cached.inner, FakeLLM)
    plain = ["llm.provider=fake", "llm.cache=off", "pipeline.replay_on_failure=false"]
    assert isinstance(get_llm(get_settings(plain, root=REPO_ROOT)), FakeLLM)
    with pytest.raises(LLMError, match="Registrados: none, fake"):
        get_llm(get_settings(["llm.provider=otro"], root=REPO_ROOT))


def test_fake_llm_injected_responses_and_calls() -> None:
    llm = FakeLLM(responses={LLMTask.draft: [Draft(unknowns=["q1: nada"])]})
    draft, call = llm.generate_json(LLMTask.draft, "sistema", "{}", Draft)
    assert draft.unknowns == ["q1: nada"]
    assert call.task == LLMTask.draft and call.attempt == 1 and len(call.prompt_sha256) == 64
    assert llm.calls == [call]


def test_parse_json_response() -> None:
    text = 'Aquí va:\n```json\n{"unknowns": [], "claims": [], "conflicts_disclosed": []}\n```'
    assert parse_json_response(text, Draft) == Draft()
    with pytest.raises(LLMOutputError):
        parse_json_response("no es json", QueryPlan)


def test_system_prompt_precedes_every_task() -> None:
    from memoria.config import fill_prompt_slots, load_prompt, load_system_prompt

    common = fill_prompt_slots(load_prompt("system", REPO_ROOT), REPO_ROOT)
    for task in ("interpret", "draft", "semantic_check"):
        prompt = load_system_prompt(task, REPO_ROOT)
        assert prompt.startswith(common.rstrip()) and prompt.endswith(load_prompt(task, REPO_ROOT))
