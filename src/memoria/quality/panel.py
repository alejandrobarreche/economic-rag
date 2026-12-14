"""Panel de calidad: aplicación web local (FastAPI) sobre el informe de calidad.

``memoria panel`` la arranca en http://127.0.0.1:8765. Solo lee el proyecto; lo único que
escribe son las revisiones manuales de páginas en ``eval/page_reviews.jsonl``.
"""

from __future__ import annotations

import io
import random
import threading
from pathlib import Path

from memoria.config import Settings
from memoria.contracts import (
    Document,
    DocumentInfo,
    MarkInput,
    MarkSummary,
    PageReview,
    PageView,
    QualityReport,
    ReadingMark,
    ReviewInput,
    SeriesLine,
    SeriesOption,
    SeriesPoint,
    TraceListItem,
    TraceView,
)
from memoria.quality.marks import (
    MarkError,
    list_traces,
    read_marks,
    save_mark,
    summarize_marks,
    trace_view,
)
from memoria.quality.report import Snapshot, build_report, load_snapshot
from memoria.quality.reviews import latest_reviews, page_text, read_reviews, save_review

STATIC = Path(__file__).parent / "static"
PAGE_SCALE = 1.6


class PanelState:
    """Instantánea del proyecto e informe, recalculados al pedir «Actualizar»."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.lock = threading.Lock()
        self.snapshot: Snapshot | None = None
        self.report: QualityReport | None = None

    def refresh(self) -> None:
        with self.lock:
            self.snapshot = load_snapshot(self.settings)
            self.report = build_report(self.settings, self.snapshot)

    def ensure(self) -> tuple[Snapshot, QualityReport]:
        if self.snapshot is None or self.report is None:
            self.refresh()
        return self.snapshot, self.report  # type: ignore[return-value]

    def document(self, doc_id: str) -> Document | None:
        snap, _ = self.ensure()
        return next((d for d in snap.documents if d.doc_id == doc_id), None)

    def pdf_path(self, doc: Document) -> Path | None:
        name = doc.extra.get("file")
        if not name or not name.lower().endswith(".pdf"):
            return None
        path = self.settings.paths.raw / doc.source_id / name
        return path if path.exists() else None


def create_app(settings: Settings):
    """Aplicación FastAPI del panel."""
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse, Response

    state = PanelState(settings)
    app = FastAPI(title="Memoria económica · Calidad", docs_url=None, redoc_url=None)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "panel.html")

    @app.get("/api/report", response_model=QualityReport)
    def report(refresh: bool = False) -> QualityReport:
        if refresh:
            state.refresh()
        return state.ensure()[1]

    @app.get("/api/sources/{source_id}/documents", response_model=list[DocumentInfo])
    def documents(source_id: str) -> list[DocumentInfo]:
        snap, _ = state.ensure()
        reviewed = latest_reviews(read_reviews(settings))
        chunks_by: dict[str, int] = {}
        for c in snap.chunks or []:
            chunks_by[c.doc_id] = chunks_by.get(c.doc_id, 0) + 1
        return [
            DocumentInfo(
                doc_id=d.doc_id,
                source_id=d.source_id,
                title=d.title,
                pages=len(d.page_spans),
                chars=len(d.text_md),
                ocr_pages=[s.page for s in d.page_spans if s.extraction == "ocr"],
                repaired=len(d.text_repairs),
                chunks=chunks_by.get(d.doc_id, 0),
                has_pdf=state.pdf_path(d) is not None,
                reviewed=sum(1 for k in reviewed if k[0] == d.doc_id),
            )
            for d in snap.documents
            if d.source_id == source_id
        ]

    @app.get("/api/pages/random")
    def random_page(unreviewed: bool = True, ocr: bool = False) -> dict[str, str | int]:
        snap, _ = state.ensure()
        done = set(latest_reviews(read_reviews(settings)))
        pool = [
            (d.doc_id, s.page)
            for d in snap.documents
            for s in d.page_spans
            if (not unreviewed or (d.doc_id, s.page) not in done)
            and (not ocr or s.extraction == "ocr")
        ]
        if not pool:
            raise HTTPException(404, "No quedan páginas que cumplan el filtro")
        doc_id, page = random.choice(pool)
        return {"doc_id": doc_id, "page": page}

    @app.get("/api/documents/{doc_id}/pages/{page}", response_model=PageView)
    def page_view(doc_id: str, page: int) -> PageView:
        snap, _ = state.ensure()
        doc = state.document(doc_id)
        if doc is None:
            raise HTTPException(404, "Documento no encontrado")
        span = next((s for s in doc.page_spans if s.page == page), None)
        if span is None:
            raise HTTPException(404, "Página sin texto extraído")
        chunks = [
            c
            for c in snap.chunks or []
            if c.doc_id == doc_id
            and c.page_start is not None
            and c.page_start <= page <= (c.page_end or c.page_start)
        ]
        return PageView(
            doc_id=doc.doc_id,
            source_id=doc.source_id,
            title=doc.title,
            page=page,
            pages=[s.page for s in doc.page_spans],
            extraction=span.extraction.value if span.extraction else None,
            text=page_text(doc, page),
            chunks=chunks,
            has_pdf=state.pdf_path(doc) is not None,
            review=latest_reviews(read_reviews(settings)).get((doc_id, page)),
        )

    @app.get("/api/documents/{doc_id}/pages/{page}/image")
    def page_image(doc_id: str, page: int) -> Response:
        doc = state.document(doc_id)
        path = state.pdf_path(doc) if doc else None
        if path is None:
            raise HTTPException(404, "No hay PDF original")
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise HTTPException(501, 'Instala el grupo pdf: pip install -e ".[pdf]"') from exc
        pdf = pdfium.PdfDocument(path)
        if not 1 <= page <= len(pdf):
            raise HTTPException(404, "Página fuera del PDF")
        image = pdf[page - 1].render(scale=PAGE_SCALE).to_pil()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        return Response(buffer.getvalue(), media_type="image/png")

    @app.post("/api/reviews", response_model=PageReview)
    def review(body: ReviewInput) -> PageReview:
        doc = state.document(body.doc_id)
        if doc is None or not any(s.page == body.page for s in doc.page_spans):
            raise HTTPException(404, "Página no encontrada")
        saved = save_review(settings, doc, body.page, body.verdict, body.note)
        snap, _ = state.ensure()
        state.report = build_report(settings, snap)
        return saved

    @app.get("/api/traces", response_model=list[TraceListItem])
    def traces(limit: int = 100) -> list[TraceListItem]:
        return list_traces(settings, limit)

    @app.get("/api/traces/{trace_id}", response_model=TraceView)
    def trace(trace_id: str) -> TraceView:
        try:
            return trace_view(settings, trace_id)
        except MarkError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/marks", response_model=ReadingMark)
    def mark(body: MarkInput) -> ReadingMark:
        try:
            return save_mark(settings, body)
        except MarkError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/marks/summary", response_model=MarkSummary)
    def marks_summary() -> MarkSummary:
        return summarize_marks(read_marks(settings))

    @app.get("/api/series/options", response_model=list[SeriesOption])
    def series_options() -> list[SeriesOption]:
        snap, _ = state.ensure()
        groups: dict[tuple[str, str], tuple[set[str], int]] = {}
        for r in snap.observations or []:
            sources, n = groups.get((r[2], r[3]), (set(), 0))
            sources.add(r[0])
            groups[(r[2], r[3])] = (sources, n + 1)
        return [
            SeriesOption(indicator_id=i, territory=t, sources=len(s), n=n)
            for (i, t), (s, n) in sorted(groups.items())
        ]

    @app.get("/api/series", response_model=list[SeriesLine])
    def series(indicator: str, territory: str) -> list[SeriesLine]:
        snap, _ = state.ensure()
        lines: dict[tuple, list[SeriesPoint]] = {}
        for r in snap.observations or []:
            if r[2] == indicator and r[3] == territory:
                lines.setdefault((r[0], r[7], r[9]), []).append(
                    SeriesPoint(year=r[5], period=r[4], value=r[6])
                )
        return [
            SeriesLine(source_id=s, unit=u, base_year=b, points=sorted(p, key=lambda x: x.year))
            for (s, u, b), p in sorted(lines.items(), key=lambda kv: kv[0][0])
        ]

    return app


def serve(settings: Settings, host: str = "127.0.0.1", port: int = 8765) -> None:
    """Arranca el panel con Uvicorn."""
    import uvicorn

    uvicorn.run(create_app(settings), host=host, port=port, log_level="warning")
