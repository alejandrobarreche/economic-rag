"""Botín: interfaz de chat local (FastAPI) sobre el flujo RAG.

``memoria web`` la arranca en http://127.0.0.1:8770. Las conversaciones se guardan en
``data/chats/`` y cada respuesta lleva el modelo con que se generó.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from memoria.config import ConfigError, Settings, get_source, load_catalog, load_models
from memoria.contracts import (
    Chat,
    ChatAsk,
    ChatCreate,
    ChatMessage,
    ChatOptions,
    ChatRole,
    ChatSummary,
    ChatUpdate,
    EvalRun,
    Evidence,
    ModelCatalog,
    ModelOption,
    QuestionType,
    SuggestedQuestion,
    Trace,
)
from memoria.contracts.chat import ChatCitation, CitationReport, CitationReportInput
from memoria.contracts.evaluation import EvalArchiveBank
from memoria.llm.base import LLMClient
from memoria.web.chats import NEW_CHAT_TITLE, ChatNotFoundError, ChatStore, title_from

STATIC = Path(__file__).parent / "static"

LLMFactory = Callable[[Settings], LLMClient | None]


def default_options(settings: Settings) -> ChatOptions:
    """Los ajustes del chat con los valores de ``settings.yaml``."""
    llm, retrieval, pipeline = settings.llm, settings.retrieval, settings.pipeline
    return ChatOptions.model_construct(
        evidence_only=False,
        max_sources=retrieval.top_k_final,
        max_per_document=retrieval.max_per_document,
        temperature=llm.temperature,
        reasoning_effort=llm.reasoning_effort or "disabled",
        answer_language=pipeline.answer_language,
        semantic_check=pipeline.semantic_check,
        reuse_answers=llm.cache == "read_write",
    )


def settings_for(
    settings: Settings, option: ModelOption, options: ChatOptions | None = None
) -> Settings:
    """La configuración con el LLM de ``option`` y los ajustes elegidos en el chat."""
    chosen = options or ChatOptions()

    def picked(**values: object) -> dict[str, object]:
        return {key: value for key, value in values.items() if value is not None}

    update: dict[str, object] = {"provider": option.provider, "model": option.model}
    if option.base_url:
        update["base_url"] = option.base_url
    update |= picked(temperature=chosen.temperature, reasoning_effort=chosen.reasoning_effort)
    if chosen.reuse_answers is not None:
        update["cache"] = "read_write" if chosen.reuse_answers else "write"
    retrieval = picked(top_k_final=chosen.max_sources, max_per_document=chosen.max_per_document)
    pipeline = picked(answer_language=chosen.answer_language, semantic_check=chosen.semantic_check)
    return settings.model_copy(
        update={
            "llm": settings.llm.model_copy(update=update),
            "retrieval": settings.retrieval.model_copy(update=retrieval),
            "pipeline": settings.pipeline.model_copy(update=pipeline),
        }
    )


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

    run_settings = settings_for(settings, option, chat.options)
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
            options=chat.options,
            error=str(exc),
        )
    return ChatMessage(
        role=ChatRole.assistant,
        content=answer.markdown,
        created_at=datetime.now(UTC),
        model=option,
        options=chat.options,
        trace_id=trace.trace_id,
        status=answer.status,
    )


def create_app(
    settings: Settings,
    store: ChatStore | None = None,
    llm_factory: LLMFactory | None = None,
):
    """Aplicación FastAPI de Botín. ``llm_factory`` sustituye al LLM real (tests)."""
    from fastapi import FastAPI, HTTPException, Query
    from fastapi import Path as PathParam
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

    def without_llm() -> ModelOption:
        found = next((m for m in models().models if m.provider == "none"), None)
        if found is None:
            raise HTTPException(400, "Falta un modelo con provider: none en config/models.yaml")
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

    @app.get("/api/options", response_model=ChatOptions)
    def options_defaults() -> ChatOptions:
        return default_options(settings)

    @app.get("/api/suggestions", response_model=list[SuggestedQuestion])
    def suggestions(
        n: int = Query(5, ge=1, le=12), seed: int | None = None
    ) -> list[SuggestedQuestion]:
        from memoria.data.store import WarehouseNotFoundError
        from memoria.suggest import suggest_questions

        try:
            return suggest_questions(settings, n=n, seed=seed)
        except WarehouseNotFoundError:
            return []  # sin datos todavía, la portada sale sin sugerencias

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

    def trace_citation(trace_id: str, evidence_id: str) -> tuple[Trace, Evidence]:
        from memoria.pipeline.run import TraceNotFoundError, load_trace

        try:
            trace = load_trace(settings, trace_id)
        except TraceNotFoundError as exc:
            raise HTTPException(404, "La traza de esta respuesta no está disponible") from exc
        ev = trace.evidence_set.get(evidence_id) if trace.evidence_set else None
        if (
            ev is None
            or trace.answer is None
            or not any(ref.evidence_id == evidence_id for ref in trace.answer.sources)
        ):
            raise HTTPException(404, "Esta evidencia no figura entre las citas de la respuesta")
        return trace, ev

    def get_cited_evidence(chat_id: str, trace_id: str, evidence_id: str) -> tuple[Trace, Evidence]:
        chat = get_chat(chat_id)
        if not any(m.trace_id == trace_id and m.role == ChatRole.assistant for m in chat.messages):
            raise HTTPException(404, "La respuesta no pertenece a esta conversación")
        return trace_citation(trace_id, evidence_id)

    def citation_detail(ev: Evidence) -> ChatCitation:
        from memoria.pipeline.assemble import data_table

        citation = ev.citation
        author = None
        if ev.text:
            try:
                source = get_source(citation.source_id, settings.root)
            except ConfigError:
                pass  # Una traza sigue siendo legible aunque cambie el inventario.
            else:
                matches = [d for d in source.downloads if (d.title or d.filename) == citation.title]
                if len(matches) == 1:
                    author = matches[0].author
                    citation = citation.model_copy(update={"url": matches[0].url})
        return ChatCitation(
            citation=citation,
            author=author,
            period=ev.period,
            text=ev.text,
            context_before=ev.context_before,
            context_after=ev.context_after,
            table=data_table(ev, load_catalog(settings.root)) if ev.rows else None,
        )

    @app.get("/api/evaluation", response_model=list[EvalArchiveBank])
    def evaluation_archive() -> list[EvalArchiveBank]:
        from memoria.web.evaluation import archive_banks

        return archive_banks(settings)

    @app.get("/api/evaluation/runs/{run_id}", response_model=EvalRun)
    def evaluation_run(run_id: str) -> EvalRun:
        from memoria.web.evaluation import load_saved_run

        try:
            return load_saved_run(settings, run_id)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Ejecución de evaluación no encontrada") from exc
        except ValidationError as exc:
            raise HTTPException(409, "La ejecución de evaluación no se puede leer") from exc

    @app.get(
        "/api/evaluation/runs/{run_id}/questions/{question_id}/citations/{evidence_id}",
        response_model=ChatCitation,
    )
    def evaluation_citation(run_id: str, question_id: str, evidence_id: str) -> ChatCitation:
        run = evaluation_run(run_id)
        result = next((item for item in run.results if item.id == question_id), None)
        if result is None or not result.trace_id:
            raise HTTPException(404, "La pregunta no tiene una traza en esta ejecución")
        _, ev = trace_citation(result.trace_id, evidence_id)
        return citation_detail(ev)

    citation_path = "/api/chats/{chat_id}/messages/{trace_id}/citations/{evidence_id}"

    @app.get(citation_path, response_model=ChatCitation)
    def read_citation(
        chat_id: str, trace_id: str, evidence_id: str = PathParam(pattern=r"^E[1-9][0-9]*$")
    ) -> ChatCitation:
        from memoria.quality.citation_reports import cited_claims

        trace, ev = get_cited_evidence(chat_id, trace_id, evidence_id)
        detail = citation_detail(ev)
        detail.claims = cited_claims(trace, ev)
        return detail

    @app.post(citation_path + "/reports", response_model=CitationReport)
    def report_citation(
        chat_id: str, trace_id: str, evidence_id: str, body: CitationReportInput
    ) -> CitationReport:
        from memoria.quality.citation_reports import cited_claims, save_citation_report

        trace, evidence = get_cited_evidence(chat_id, trace_id, evidence_id)
        claim = next(
            (item for item in cited_claims(trace, evidence) if item.claim_id == body.claim_id), None
        )
        if claim is None:
            raise HTTPException(404, "La cita no acompaña a esa afirmación en la respuesta")
        return save_citation_report(
            settings,
            CitationReport(
                claim_id=claim.claim_id,
                text=claim.text,
                chat_id=chat_id,
                trace_id=trace_id,
                evidence_id=evidence_id,
                question=trace.question,
                citation=evidence.citation,
                chunk_id=evidence.chunk_id,
                marked_at=datetime.now(UTC),
            ),
        )

    @app.get("/api/citation-reports", response_model=list[CitationReport])
    def citation_reports() -> list[CitationReport]:
        from memoria.quality.citation_reports import read_citation_reports

        return read_citation_reports(settings)

    @app.patch("/api/chats/{chat_id}", response_model=Chat)
    def update_chat(chat_id: str, body: ChatUpdate) -> Chat:
        chat = get_chat(chat_id)
        if body.model_id is not None:
            option(body.model_id)
            chat.model_id = body.model_id
        if body.options is not None:
            chat.options = body.options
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
        if body.options is not None:
            chat.options = body.options
        if chat.options.evidence_only:
            chosen = without_llm()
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
