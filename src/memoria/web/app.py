"""Botín: interfaz de chat local (FastAPI) sobre el flujo RAG.

``memoria web`` la arranca en http://127.0.0.1:8770. Las conversaciones se guardan en
``data/chats/`` y cada respuesta lleva el modelo con que se generó.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from memoria.config import Settings, load_catalog, load_models
from memoria.contracts import (
    Chat,
    ChatAsk,
    ChatCreate,
    ChatMessage,
    ChatRole,
    ChatSummary,
    ChatUpdate,
    ModelCatalog,
    ModelOption,
    QuestionType,
    Trace,
)
from memoria.llm.base import LLMClient
from memoria.web.chats import NEW_CHAT_TITLE, ChatNotFoundError, ChatStore, title_from

STATIC = Path(__file__).parent / "static"

LLMFactory = Callable[[Settings], LLMClient | None]


def settings_for(settings: Settings, option: ModelOption) -> Settings:
    """La configuración con el LLM de ``option`` en lugar del de ``settings.yaml``."""
    update: dict[str, object] = {"provider": option.provider, "model": option.model}
    if option.base_url:
        update["base_url"] = option.base_url
    return settings.model_copy(update={"llm": settings.llm.model_copy(update=update)})


def _previous_trace(settings: Settings, chat: Chat) -> Trace | None:
    from memoria.pipeline.follow import refers_to_previous
    from memoria.pipeline.run import TraceNotFoundError, load_trace

    for msg in reversed(chat.messages):
        if msg.role == ChatRole.assistant and msg.trace_id:
            try:
                trace = load_trace(settings, msg.trace_id)
            except TraceNotFoundError:
                return None
            # Los chats antiguos pueden terminar en un seguimiento que perdió el tema.
            if (
                trace.follows
                and trace.plan
                and trace.plan.type == QuestionType.out_of_scope
                and refers_to_previous(trace.question)
            ):
                continue
            return trace
    return None


def answer_in_chat(
    settings: Settings,
    chat: Chat,
    text: str,
    option: ModelOption,
    llm_factory: LLMFactory | None = None,
) -> ChatMessage:
    """Responde ``text`` con el flujo RAG como seguimiento de la conversación."""
    from memoria.data.store import WarehouseNotFoundError
    from memoria.indexing.embeddings import EmbedderError
    from memoria.indexing.run import IndexNotFoundError
    from memoria.llm.base import LLMError
    from memoria.pipeline.rerank import RerankerError
    from memoria.pipeline.run import answer_question

    run_settings = settings_for(settings, option)
    evidence_only = option.provider == "none"
    llm = None if evidence_only or llm_factory is None else llm_factory(run_settings)
    now = datetime.now(UTC)
    try:
        answer, trace = answer_question(
            text,
            run_settings,
            evidence_only=evidence_only,
            llm=llm,
            follow=_previous_trace(settings, chat),
        )
    except (
        LLMError,
        RerankerError,
        IndexNotFoundError,
        WarehouseNotFoundError,
        EmbedderError,
    ) as exc:
        return ChatMessage(
            role=ChatRole.assistant,
            content="",
            created_at=now,
            model=option,
            error=str(exc),
        )
    return ChatMessage(
        role=ChatRole.assistant,
        content=answer.markdown,
        created_at=datetime.now(UTC),
        model=option,
        trace_id=trace.trace_id,
        status=answer.status,
    )


def create_app(
    settings: Settings,
    store: ChatStore | None = None,
    llm_factory: LLMFactory | None = None,
):
    """Aplicación FastAPI de Botín. ``llm_factory`` sustituye al LLM real (tests)."""
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    store = store or ChatStore(settings)
    lock = threading.Lock()
    app = FastAPI(title="Botín", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def models() -> ModelCatalog:
        return load_models(settings.root)

    def option(model_id: str) -> ModelOption:
        found = next((m for m in models().models if m.id == model_id), None)
        if found is None:
            raise HTTPException(400, f"Modelo desconocido: {model_id}")
        return found

    def get_chat(chat_id: str) -> Chat:
        try:
            return store.get(chat_id)
        except ChatNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/models", response_model=ModelCatalog)
    def list_models() -> ModelCatalog:
        return models()

    @app.get("/api/chats", response_model=list[ChatSummary])
    def list_chats(q: str = "") -> list[ChatSummary]:
        return store.list(q)

    @app.post("/api/chats", response_model=Chat)
    def create_chat(body: ChatCreate) -> Chat:
        model_id = body.model_id or models().default
        option(model_id)
        return store.create(model_id)

    def with_suggestions(chat: Chat) -> Chat:
        from memoria.pipeline.readings import readings, supporting_passages

        if not chat.messages or chat.messages[-1].role != ChatRole.assistant:
            return chat
        last = chat.messages[-1]
        if last.error or not last.trace_id:
            return chat
        trace = _previous_trace(settings, chat)
        if trace and trace.validated_plan and trace.validated_plan.answerable:
            questions = readings(trace.validated_plan.plan, settings, load_catalog(settings.root))
            questions.update(supporting_passages(trace))
            asked = {m.content for m in chat.messages if m.role == ChatRole.user}
            last.suggestions = [q for q in questions if q not in asked][:2]
        return chat

    @app.get("/api/chats/{chat_id}", response_model=Chat)
    def read_chat(chat_id: str) -> Chat:
        return with_suggestions(get_chat(chat_id))

    @app.patch("/api/chats/{chat_id}", response_model=Chat)
    def update_chat(chat_id: str, body: ChatUpdate) -> Chat:
        chat = get_chat(chat_id)
        if body.model_id is not None:
            option(body.model_id)
            chat.model_id = body.model_id
        if body.title is not None and body.title.strip():
            chat.title = title_from(body.title)
        return store.save(chat)

    @app.delete("/api/chats/{chat_id}", status_code=204)
    def delete_chat(chat_id: str) -> None:
        try:
            store.delete(chat_id)
        except ChatNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/chats/{chat_id}/messages", response_model=Chat)
    def ask(chat_id: str, body: ChatAsk) -> Chat:
        chat = get_chat(chat_id)
        model_id = body.model_id or chat.model_id
        chosen = option(model_id)
        chat.model_id = model_id
        if chat.title == NEW_CHAT_TITLE:
            chat.title = title_from(body.text)
        chat.messages.append(
            ChatMessage(role=ChatRole.user, content=body.text, created_at=datetime.now(UTC))
        )
        store.save(chat)
        with lock:  # una pregunta a la vez: el índice y el embedder no son concurrentes
            reply = answer_in_chat(settings, chat, body.text, chosen, llm_factory)
        chat.messages.append(reply)
        chat.updated_at = reply.created_at
        return with_suggestions(store.save(chat))

    return app


def serve(settings: Settings, host: str = "127.0.0.1", port: int = 8770) -> None:
    """Arranca Botín con Uvicorn."""
    import uvicorn

    uvicorn.run(create_app(settings), host=host, port=port, log_level="warning")
