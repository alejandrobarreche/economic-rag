"""Botín: conversaciones guardadas en disco y modelo por conversación."""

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
