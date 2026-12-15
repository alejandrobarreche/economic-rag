"""Botín: conversaciones guardadas en disco y modelo por conversación."""

import shutil
from pathlib import Path

import pytest

from memoria.config import Settings, load_models
from memoria.contracts import Catalog, ModelOption
from memoria.llm.fake import FakeLLM
from memoria.web.chats import ChatNotFoundError, ChatStore, title_from

COVERED = "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?"


@pytest.fixture
def client(settings: Settings, catalog: Catalog, tmp_path: Path):
    from fastapi.testclient import TestClient

    from memoria.web.app import create_app

    store = ChatStore(settings)
    store.dir = tmp_path / "chats"
    app = create_app(settings, store=store, llm_factory=lambda s: FakeLLM(s, catalog=catalog))
    return TestClient(app)


def test_models_catalog_loads() -> None:
    catalog = load_models()
    assert catalog.default in {m.id for m in catalog.models}
    assert any(m.provider == "none" for m in catalog.models)


def test_settings_for_swaps_only_the_llm(settings: Settings) -> None:
    from memoria.web.app import settings_for

    option = ModelOption(id="x", label="X", provider="ollama", model="gemma3:4b")
    swapped = settings_for(settings, option)
    assert (swapped.llm.provider, swapped.llm.model) == ("ollama", "gemma3:4b")
    assert swapped.root == settings.root
    assert swapped.retrieval == settings.retrieval


def test_chat_store_roundtrip(settings: Settings, tmp_path: Path) -> None:
    store = ChatStore(settings)
    store.dir = tmp_path
    chat = store.create("evidence-only")
    assert store.get(chat.chat_id).model_id == "evidence-only"
    assert [c.chat_id for c in store.list()] == [chat.chat_id]
    store.delete(chat.chat_id)
    with pytest.raises(ChatNotFoundError):
        store.get(chat.chat_id)
    with pytest.raises(ChatNotFoundError):
        store.get("../secreto")
    assert title_from("x" * 200).endswith("…")


def test_chat_keeps_model_per_answer(client, monkeypatch: pytest.MonkeyPatch) -> None:
    models = client.get("/api/models").json()
    assert models["default"]

    chat = client.post("/api/chats", json={"model_id": "evidence-only"}).json()
    first = client.post(f"/api/chats/{chat['chat_id']}/messages", json={"text": COVERED}).json()
    assert first["title"].startswith("¿Cómo evolucionó el desempleo")
    reply = first["messages"][-1]
    assert reply["model"]["id"] == "evidence-only"
    assert reply["status"] == "evidence_only"
    assert reply["trace_id"]

    # Cambiar de modelo a mitad de conversación: el seguimiento usa la traza anterior.
    fake = ModelOption(id="fake", label="Fake", provider="fake")
    from memoria.web import app as web_app

    original = web_app.load_models

    def with_fake(root):
        catalog = original(root)
        return catalog.model_copy(update={"models": [*catalog.models, fake]})

    monkeypatch.setattr(web_app, "load_models", with_fake)
    second = client.post(
        f"/api/chats/{chat['chat_id']}/messages",
        json={"text": "¿Y en Francia?", "model_id": "fake"},
    ).json()
    assert second["model_id"] == "fake"
    assert [m["model"]["id"] for m in second["messages"] if m["role"] == "assistant"] == [
        "evidence-only",
        "fake",
    ]
    assert client.get("/api/chats").json()[0]["chat_id"] == chat["chat_id"]
    assert client.delete(f"/api/chats/{chat['chat_id']}").status_code == 204
    assert client.get(f"/api/chats/{chat['chat_id']}").status_code == 404


def test_unknown_model_is_rejected(client) -> None:
    assert client.post("/api/chats", json={"model_id": "no-existe"}).status_code == 400


def test_search_chat_title_and_messages(client) -> None:
    chat = client.post("/api/chats", json={"model_id": "evidence-only"}).json()
    path = f"/api/chats/{chat['chat_id']}"
    client.post(f"{path}/messages", json={"text": COVERED}).raise_for_status()
    client.patch(path, json={"title": "Economía europea"}).raise_for_status()
    client.post("/api/chats", json={}).raise_for_status()

    def matches(term):
        return [c["chat_id"] for c in client.get("/api/chats", params={"q": term}).json()]

    assert matches("ECONOMIA") == [chat["chat_id"]]
    assert matches("desempleo en espana") == [chat["chat_id"]]
    assert matches("Fuentes") == [chat["chat_id"]]
    assert matches("mercado asiático") == []
    assert len(matches("  ")) == 2


@pytest.mark.parametrize(
    ("question", "field"),
    [(COVERED, "rows"), ("¿Qué fue el sistema de Bretton Woods?", "text")],
)
def test_chat_citation_recovers_saved_evidence(client, settings, question, field) -> None:
    from memoria.pipeline.run import load_trace

    chat_id = client.post("/api/chats", json={"model_id": "evidence-only"}).json()["chat_id"]
    path = f"/api/chats/{chat_id}/messages"
    response = client.post(path, json={"text": question}).raise_for_status().json()
    trace_id = response["messages"][-1]["trace_id"]
    trace = load_trace(settings, trace_id)
    evidence_id = trace.answer.sources[0].evidence_id
    expected = trace.evidence_set.get(evidence_id)
    citations = f"{path}/{trace_id}/citations"

    detail = client.get(f"{citations}/{evidence_id}").raise_for_status().json()
    assert detail["claims"] == []
    assert detail["citation"]["title"] == expected.citation.title
    assert detail["period"] == (list(expected.period) if expected.period else None)
    if field == "rows":
        assert len(detail["table"]["rows"]) == len(expected.rows) > 0
        assert "Nominal/real" in detail["table"]["columns"]
    else:
        assert detail["text"] == expected.text
        assert detail["context_before"] == expected.context_before
        assert detail["context_after"] == expected.context_after

    assert client.get(f"{citations}/E999").status_code == 404
    other = client.post("/api/chats", json={}).json()["chat_id"]
    assert (
        client.get(f"/api/chats/{other}/messages/{trace_id}/citations/{evidence_id}").status_code
        == 404
    )


def test_report_citation_saves_only_a_published_claim_and_its_citation(client, settings) -> None:
    from memoria.pipeline.run import load_trace
    from memoria.quality.citation_reports import REPORTS_FILE

    chat_id = client.post("/api/chats", json={}).json()["chat_id"]
    path = f"/api/chats/{chat_id}/messages"
    response = client.post(path, json={"text": COVERED}).raise_for_status().json()
    reply = response["messages"][-1]
    trace_id = reply["trace_id"]
    trace = load_trace(settings, trace_id)
    evidence_id = trace.answer.sources[0].evidence_id
    citation = f"{path}/{trace_id}/citations/{evidence_id}"
    claim = client.get(citation).raise_for_status().json()["claims"][0]
    report_url = f"{citation}/reports"
    payload = {"claim_id": claim["claim_id"]}

    assert client.post(report_url, json={"claim_id": "c999"}).status_code == 404
    other_chat_id = client.post("/api/chats", json={}).json()["chat_id"]
    other_url = report_url.replace(chat_id, other_chat_id)
    assert client.post(other_url, json=payload).status_code == 404
    saved = client.post(report_url, json=payload).raise_for_status().json()
    assert saved["text"] == claim["text"]
    assert saved["text"] in reply["content"]
    assert saved["trace_id"] == trace_id
    assert saved["evidence_id"] == evidence_id
    assert saved["question"] == COVERED
    assert client.post(report_url, json=payload).raise_for_status().json() == saved
    assert client.get("/api/citation-reports").raise_for_status().json() == [saved]
    assert len((settings.paths.reviews / REPORTS_FILE).read_text().splitlines()) == 1


def test_evaluation_archive_reads_saved_runs_outside_chat_history(settings, tmp_path) -> None:
    from fastapi.testclient import TestClient

    from memoria.config import get_settings
    from memoria.eval.run import run_eval
    from memoria.web.app import create_app

    root = tmp_path / "archive"
    shutil.copytree(settings.root, root, ignore=shutil.ignore_patterns("traces", "chats"))
    archive_settings = get_settings(root=root)
    questions = root / "eval" / "questions.yaml"
    shutil.copyfile(questions, questions.with_name("questions_extra.yaml"))
    run = run_eval(archive_settings, subset="anexo")
    client = TestClient(create_app(archive_settings))
    normal_chat = client.post("/api/chats", json={}).raise_for_status().json()
    before = client.get("/api/chats").raise_for_status().json()

    banks = client.get("/api/evaluation").raise_for_status().json()
    assert [bank["bank"] for bank in banks] == ["", "extra"]
    assert len(banks[0]["questions"]) == len(banks[1]["questions"]) == 18
    assert banks[0]["runs"][0]["run_id"] == run.run_id
    assert banks[1]["runs"] == []

    path = f"/api/evaluation/runs/{run.run_id}"
    saved = client.get(path).raise_for_status().json()
    assert len(saved["results"]) < len(banks[0]["questions"])
    result = next(item for item in saved["results"] if item["question"] == COVERED)
    assert result["trace_id"] and result["answer"]
    path += f"/questions/{result['id']}/citations"
    citation = client.get(f"{path}/E1").raise_for_status().json()
    assert citation["table"]["rows"]
    assert client.get(f"{path}/E999").status_code == 404
    assert client.get("/api/evaluation/runs/not-a-run").status_code == 404
    assert client.get("/api/chats").raise_for_status().json() == before
    assert [chat["chat_id"] for chat in before] == [normal_chat["chat_id"]]


def test_recover_topic_after_rejected_follow_up(client, settings: Settings, monkeypatch) -> None:
    from memoria.pipeline import run

    chat = client.post("/api/chats", json={"model_id": "evidence-only"}).json()
    path = f"/api/chats/{chat['chat_id']}/messages"
    first = client.post(path, json={"text": "¿Quién impulsó la economía de Asia en 1930?"}).json()
    original = first["messages"][-1]["trace_id"]
    # Reproducir un turno de una versión que solo heredaba región y año.
    with monkeypatch.context() as patch:
        patch.setattr(run, "resolve_follow_up", lambda q, *_: f"{q} (en Asia, en 1930)")
        client.post(
            path, json={"text": "¿Qué datos hay disponibles sobre este tema?"}
        ).raise_for_status()
    reply = client.post(path, json={"text": "¿Qué periodo cubren las fuentes disponibles?"}).json()
    trace = run.load_trace(settings, reply["messages"][-1]["trace_id"])
    assert trace.follows == original
    assert trace.validated_plan.answerable
    assert "economía" in trace.resolved_question


def test_catalog_icons_exist() -> None:
    from memoria.web.app import STATIC

    icons = {m.icon for m in load_models().models if m.icon}
    assert icons
    assert all((STATIC / "icons" / f"{icon}.svg").is_file() for icon in icons)


def test_settings_for_applies_chat_options(settings: Settings) -> None:
    from memoria.contracts import ChatOptions
    from memoria.web.app import default_options, settings_for

    option = ModelOption(id="x", label="X", provider="fake")
    options = ChatOptions(
        max_sources=3,
        max_per_document=1,
        temperature=0.7,
        reasoning_effort="low",
        answer_language="en",
        semantic_check=False,
        reuse_answers=False,
    )
    changed = settings_for(settings, option, options)
    assert default_options(changed) == options
    assert changed.llm.cache == "write"
    # Sin ajustes, la configuración del proyecto no cambia.
    assert default_options(settings_for(settings, option)) == default_options(settings)


def test_chat_options_are_saved_and_used(client, monkeypatch: pytest.MonkeyPatch) -> None:
    from memoria.pipeline import run

    used: list[Settings] = []
    original = run.answer_question

    def spy(text, run_settings, **kwargs):
        used.append(run_settings)
        return original(text, run_settings, **kwargs)

    monkeypatch.setattr(run, "answer_question", spy)

    chat = client.post("/api/chats", json={}).json()
    path = f"/api/chats/{chat['chat_id']}"
    options = {"evidence_only": True, "max_sources": 1}
    reply = client.post(
        f"{path}/messages",
        json={"text": COVERED, "options": options},
    ).json()
    last = reply["messages"][-1]
    assert last["model"]["provider"] == "none"
    assert last["options"]["max_sources"] == 1
    assert reply["model_id"] == chat["model_id"]  # el modelo elegido se conserva
    assert used[0].retrieval.top_k_final == 1
    assert client.get(path).json()["options"]["evidence_only"] is True
    assert (
        client.patch(path, json={"options": {"temperature": 0.5}}).json()["options"]
        == (client.get(path).json()["options"])
    )
    assert client.patch(path, json={"options": {"temperature": 9}}).status_code == 422


def test_home_suggestions_change_with_seed(client) -> None:
    def questions(seed: int) -> list[str]:
        response = client.get("/api/suggestions", params={"n": 2, "seed": seed})
        return [q["question"] for q in response.json()]

    assert len(questions(1)) == 2
    assert questions(1) == questions(1)
    assert len({tuple(questions(seed)) for seed in range(8)}) > 1
