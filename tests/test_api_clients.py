"""Proveedor openai_compatible y reranker por API, con respuestas HTTP simuladas."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from memoria import net
from memoria.config import Settings, get_settings
from memoria.contracts import Draft, LLMTask
from memoria.llm.base import LLMError, LLMOutputError
from memoria.llm.openai_compatible import OpenAICompatibleLLM
from memoria.pipeline.rerank import APIReranker, RerankerError

REPO_ROOT = Path(__file__).resolve().parents[1]
DRAFT = {"claims": [], "unknowns": ["q1: nada"], "conflicts_disclosed": []}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_KEY", "secreta")
    monkeypatch.setenv("TEST_URL", "https://api.example/v1/")
    monkeypatch.setattr(net.time, "sleep", lambda _s: None)


def _settings(*extra: str) -> Settings:
    return get_settings(
        [
            "llm.provider=openai_compatible",
            "llm.model=modelo-x",
            "llm.api_key_env=TEST_KEY",
            "llm.base_url_env=TEST_URL",
            "llm.reasoning_effort=low",
            "retrieval.reranker.provider=api",
            "retrieval.reranker.model=rerank-x",
            "retrieval.reranker.api_key_env=TEST_KEY",
            "retrieval.reranker.base_url_env=TEST_URL",
            *extra,
        ],
        root=REPO_ROOT,
    )


def _chat(content: str | None, finish: str = "stop") -> dict:
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def _client(responses: list[httpx.Response], seen: list[httpx.Request]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return responses.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_llm_request_and_parse() -> None:
    seen: list[httpx.Request] = []
    client = _client([httpx.Response(200, json=_chat(json.dumps(DRAFT)))], seen)
    llm = OpenAICompatibleLLM(_settings(), client=client)
    draft, call = llm.generate_json(LLMTask.draft, "sistema", "usuario", Draft)
    assert draft.unknowns == ["q1: nada"]
    assert (call.input_tokens, call.output_tokens, call.model) == (10, 5, "modelo-x")
    request = seen[0]
    assert str(request.url) == "https://api.example/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer secreta"
    body = json.loads(request.content)
    assert body["response_format"]["json_schema"]["name"] == "Draft"
    assert body["reasoning"] == {"effort": "low", "exclude": True}
    assert body["messages"][0] == {"role": "system", "content": "sistema"}


def test_llm_reasoning_disabled() -> None:
    seen: list[httpx.Request] = []
    client = _client([httpx.Response(200, json=_chat(json.dumps(DRAFT)))], seen)
    llm = OpenAICompatibleLLM(_settings("llm.reasoning_effort=disabled"), client=client)
    llm.generate_json(LLMTask.draft, "s", "u", Draft)
    assert json.loads(seen[0].content)["reasoning"] == {"enabled": False}


def test_llm_repairs_invalid_json_once() -> None:
    seen: list[httpx.Request] = []
    responses = [
        httpx.Response(200, json=_chat("no es json")),
        httpx.Response(200, json=_chat(json.dumps(DRAFT))),
    ]
    llm = OpenAICompatibleLLM(_settings(), client=_client(responses, seen))
    draft, call = llm.generate_json(LLMTask.draft, "s", "u", Draft)
    assert draft.unknowns == ["q1: nada"] and call.input_tokens == 20
    second = json.loads(seen[1].content)["messages"]
    assert second[2] == {"role": "assistant", "content": "no es json"}
    assert "no es válida" in second[3]["content"]


def test_llm_gives_up_after_one_repair() -> None:
    responses = [httpx.Response(200, json=_chat("mal")), httpx.Response(200, json=_chat("mal"))]
    llm = OpenAICompatibleLLM(_settings(), client=_client(responses, []))
    with pytest.raises(LLMOutputError):
        llm.generate_json(LLMTask.draft, "s", "u", Draft)


def test_llm_retries_rate_limit_then_succeeds() -> None:
    responses = [
        httpx.Response(429, headers={"retry-after": "1"}, text="límite"),
        httpx.Response(200, json=_chat(json.dumps(DRAFT))),
    ]
    llm = OpenAICompatibleLLM(_settings(), client=_client(responses, []))
    assert llm.generate_json(LLMTask.draft, "s", "u", Draft)[0].unknowns


def test_llm_errors_do_not_leak_key() -> None:
    responses = [httpx.Response(401, text="no autorizado")]
    llm = OpenAICompatibleLLM(_settings(), client=_client(responses, []))
    with pytest.raises(LLMError, match="HTTP 401") as info:
        llm.generate_json(LLMTask.draft, "s", "u", Draft)
    assert "secreta" not in str(info.value)


def test_llm_reasoning_exhausts_tokens() -> None:
    responses = [httpx.Response(200, json=_chat(None, finish="length"))]
    llm = OpenAICompatibleLLM(_settings(), client=_client(responses, []))
    with pytest.raises(LLMOutputError, match="max_output_tokens"):
        llm.generate_json(LLMTask.draft, "s", "u", Draft)


def test_llm_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_KEY")
    with pytest.raises(LLMError, match="TEST_KEY"):
        OpenAICompatibleLLM(_settings())


def test_api_reranker_scores_in_input_order() -> None:
    seen: list[httpx.Request] = []
    results = {
        "results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1}]
    }
    reranker = APIReranker(_settings(), client=_client([httpx.Response(200, json=results)], seen))
    assert reranker.score("pregunta", ["a", "b"]) == [0.1, 0.9]
    body = json.loads(seen[0].content)
    assert body == {"model": "rerank-x", "query": "pregunta", "documents": ["a", "b"]}
    assert str(seen[0].url) == "https://api.example/v1/rerank"


def test_api_reranker_rejects_incomplete_results() -> None:
    results = {"results": [{"index": 0, "relevance_score": 0.5}]}
    reranker = APIReranker(_settings(), client=_client([httpx.Response(200, json=results)], []))
    with pytest.raises(RerankerError, match="1 puntuaciones para 2"):
        reranker.score("p", ["a", "b"])
