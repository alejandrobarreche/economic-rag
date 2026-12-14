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


def _trace_with_evidence(settings: Settings):
    from datetime import UTC, datetime

    from memoria.contracts import (
        Citation,
        Claim,
        Draft,
        Evidence,
        EvidenceSet,
        Trace,
    )  # fmt: skip

    cit = Citation(source_id="s", title="T", publisher="P")
    evs = [
        Evidence(
            evidence_id=f"E{i}",
            kind="text",
            subquestion_ids=["q1"],
            citation=cit,
            text=f"Texto {i}.",
            period=(1944, 1944),
            chunk_id=f"ch{i}",
            rerank_score=score,
            dense_similarity=dense,
        )
        for i, (score, dense) in enumerate([(0.9, 0.7), (0.8, 0.6), (0.2, 0.4)], start=1)
    ]
    claim = Claim(claim_id="c1", section="context", subquestion_id="q1", kind="fact",
                  text="Se fijaron tipos de cambio.", evidence_ids=["E1"])  # fmt: skip
    trace = Trace(
        trace_id="abc123",
        created_at=datetime.now(UTC),
        question="¿Bretton Woods?",
        settings_hash="s",
        index_hash="i",
        evidence_set=EvidenceSet(evidences=evs),
        final_draft=Draft(claims=[claim]),
    )
    settings.paths.traces.mkdir(parents=True, exist_ok=True)
    (settings.paths.traces / "20261214-120000-abc123.json").write_text(trace.model_dump_json())
    return trace


def test_reading_marks_are_saved_and_summarized(fresh_project) -> None:
    import pytest

    from memoria.config import get_settings
    from memoria.contracts import MarkInput
    from memoria.quality.marks import (
        MarkError,
        marks_lines,
        read_marks,
        save_mark,
        summarize_marks,
        trace_view,
    )  # fmt: skip

    settings = get_settings(root=fresh_project)
    _trace_with_evidence(settings)

    def mark(target: str, tid: str, verdict: str, note: str = "") -> None:
        save_mark(settings, MarkInput(trace_id="abc123", target=target, target_id=tid,
                                      verdict=verdict, note=note))  # fmt: skip

    mark("evidence", "E1", "surplus")
    mark("evidence", "E1", "useful")  # manda la última
    mark("evidence", "E2", "useful")
    mark("evidence", "E3", "surplus", "habla de otra conferencia")
    mark("claim", "c1", "bad", "demasiado vaga")
    with pytest.raises(MarkError):
        mark("evidence", "E9", "useful")
    with pytest.raises(ValueError):
        MarkInput(trace_id="abc123", target="claim", target_id="c1", verdict="useful")

    marks = read_marks(settings)
    assert len(marks) == 4
    assert (settings.paths.reviews / "marks.jsonl").exists()
    summary = summarize_marks(marks)
    assert (summary.traces, summary.useful, summary.surplus) == (1, 2, 1)
    assert (summary.good_claims, summary.bad_claims) == (0, 1)
    assert (summary.rerank_useful.min, summary.rerank_useful.max) == (0.8, 0.9)
    assert summary.rerank_surplus.median == 0.2 and summary.dense_surplus.max == 0.4
    assert "útiles 2" in marks_lines(summary)[0]

    view = trace_view(settings, "abc123")
    assert view.evidences[2].mark.note == "habla de otra conferencia"
    assert view.claims[0].mark.verdict == "bad"


def test_panel_marks_api(fresh_project) -> None:
    from fastapi.testclient import TestClient

    from memoria.config import get_settings
    from memoria.quality.panel import create_app

    settings = get_settings(root=fresh_project)
    _trace_with_evidence(settings)
    client = TestClient(create_app(settings))
    assert [t["trace_id"] for t in client.get("/api/traces").json()] == ["abc123"]
    body = {"trace_id": "abc123", "target": "evidence", "target_id": "E3", "verdict": "surplus"}
    assert client.post("/api/marks", json=body).json()["rerank_score"] == 0.2
    assert client.post("/api/marks", json=body | {"target_id": "E9"}).status_code == 404
    assert client.get("/api/marks/summary").json()["surplus"] == 1
    assert client.get("/api/traces/abc123").json()["evidences"][2]["mark"]["verdict"] == "surplus"
