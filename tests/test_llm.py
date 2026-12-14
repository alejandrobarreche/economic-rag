"""Fábrica del LLM y FakeLLM."""

from __future__ import annotations

from pathlib import Path

import pytest

from memoria.config import get_settings
from memoria.contracts import Draft, LLMTask, QueryPlan
from memoria.llm.base import LLMError, LLMOutputError, parse_json_response
from memoria.llm.factory import get_llm
from memoria.llm.fake import FakeLLM

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_factory() -> None:
    assert get_llm(get_settings(["llm.provider=none"], root=REPO_ROOT)) is None
    assert isinstance(get_llm(get_settings(["llm.provider=fake"], root=REPO_ROOT)), FakeLLM)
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
