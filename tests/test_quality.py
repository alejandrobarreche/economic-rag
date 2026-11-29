"""Informe de calidad y panel web sobre el proyecto sintético."""

from memoria.config import Settings
from memoria.quality.reviews import wilson_upper


def test_report_covers_every_stage(settings: Settings) -> None:
    from memoria.quality.report import build_report

    report = build_report(settings)
    assert [s.id for s in report.stages] == [
        "inbox", "sources", "documents", "observations", "chunks", "index", "eval"
    ]  # fmt: skip
    assert all(c.severity != "error" for s in report.stages[:3] for c in s.checks)
    assert any(s.documents for s in report.sources)
    assert any(s.observations for s in report.sources)


def test_wilson_upper_bound() -> None:
    assert round(wilson_upper(0, 30), 3) == 0.114
    assert wilson_upper(0, 0) == 1.0


def test_panel_review_roundtrip(fresh_project) -> None:
    from fastapi.testclient import TestClient

    from memoria.config import get_settings
    from memoria.ingest.run import ingest
    from memoria.quality.panel import create_app

    settings = get_settings(root=fresh_project)
    ingest(settings)
    client = TestClient(create_app(settings))
    assert client.get("/api/report").status_code == 200
    assert client.get("/api/series/options").json()
    assert (
        client.get("/api/pages/random").status_code == 404
    )  # los textos de prueba no tienen páginas


def test_reviews_estimate_and_go_stale(fresh_project) -> None:
    from memoria.config import get_settings
    from memoria.contracts import Document, PageSpan, ReviewVerdict
    from memoria.quality.reviews import read_reviews, save_review, summarize

    settings = get_settings(root=fresh_project)
    text = "Página uno con texto.\n\nPágina dos con texto."
    spans = [
        PageSpan(page=1, char_start=0, char_end=21),
        PageSpan(page=2, char_start=23, char_end=len(text)),
    ]
    doc = Document(doc_id="s:1", source_id="s", title="T", text_md=text, page_spans=spans)
    save_review(settings, doc, 1, ReviewVerdict.ok)
    save_review(settings, doc, 2, ReviewVerdict.bad, "faltan cifras")
    summary = summarize(read_reviews(settings), [doc])
    assert (summary.reviewed, summary.ok, summary.bad, summary.population) == (2, 1, 1, 2)
    changed = doc.model_copy(update={"text_md": text.replace("dos", "DOS")})
    assert summarize(read_reviews(settings), [changed]).stale == 1
