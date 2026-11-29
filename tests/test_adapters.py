"""Adaptadores, ingesta y descarga (con datos sintéticos y sin red)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb
import httpx
import pytest

from memoria.config import get_settings, load_sources
from memoria.contracts import Catalog, PriceBasis, SourceRecord
from memoria.ingest.adapters.base import AdapterError, adapter_for
from memoria.ingest.adapters.pdf import pages_to_document_text
from memoria.ingest.adapters.tabular import TabularAdapter
from memoria.ingest.adapters.text import TextAdapter, html_to_markdown
from memoria.ingest.fetch import FetchError, fetch_source, read_meta
from memoria.ingest.run import read_documents

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _source(project_root: Path, source_id: str) -> SourceRecord:
    return next(s for s in load_sources(project_root) if s.id == source_id)


def test_text_adapter_reads_front_matter(project_root: Path, catalog: Catalog) -> None:
    source = _source(project_root, "fx_texts")
    output = TextAdapter(catalog).run(source, FIXTURES / "raw" / "fx_texts")
    docs = {d.extra["file"]: d for d in output.documents}
    bw = docs["bretton_woods.txt"]
    assert bw.title == "El sistema de Bretton Woods (texto sintético)"
    assert bw.period == (1944, 1971)
    assert bw.episodes == ["bretton_woods_postwar"]
    assert bw.language == "es"
    assert bw.doc_id.startswith("fx_texts:")
    assert not bw.text_md.startswith("---")
    assert "## Instituciones" in bw.text_md


def test_html_to_markdown_keeps_headings() -> None:
    text = html_to_markdown(
        "<html><head><style>x{}</style></head><body><h1>Título</h1><p>Uno <b>dos</b></p>"
        "<h2>Sub</h2><ul><li>a</li></ul><script>alert(1)</script></body></html>"
    )
    assert "# Título" in text and "## Sub" in text and "Uno dos" in text
    assert "alert" not in text and "x{}" not in text


def test_text_adapter_latin1(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "a.txt").write_bytes("Política económica\r\n\r\n\r\n\r\nfin".encode("latin-1"))
    source = SourceRecord(
        id="t", title="T", publisher="P", kind="document", format="txt", origin="manual",
        status="candidate",
    )  # fmt: skip
    doc = TextAdapter(catalog).run(source, tmp_path).documents[0]
    assert doc.text_md == "Política económica\n\nfin"


def test_tabular_wide(project_root: Path, catalog: Catalog) -> None:
    source = _source(project_root, "fx_unemployment")
    output = TabularAdapter(catalog).run(source, FIXTURES / "raw" / "fx_unemployment")
    obs = output.observations
    assert len(obs) == 12
    assert {o.territory for o in obs} == {"ESP"}
    first = min(obs, key=lambda o: o.year)
    assert (first.period, first.value, first.frequency) == ("2005", 10.0, "A")
    assert first.price_basis == PriceBasis.not_applicable
    assert first.unit == "% de la población activa"
    assert first.downloaded_at == date(2026, 1, 15)
    assert any("1 series sin indicator_map" in w for w in output.warnings)


def test_tabular_long_with_base_year(project_root: Path, catalog: Catalog) -> None:
    source = _source(project_root, "fx_gdp")
    obs = TabularAdapter(catalog).run(source, FIXTURES / "raw" / "fx_gdp").observations
    assert len(obs) == 27
    assert {o.territory for o in obs} == {"ESP", "DEU", "FRA"}
    assert all(o.price_basis == PriceBasis.real and o.base_year == 2015 for o in obs)
    assert all(o.unit == "millones de euros de 2015" for o in obs)


def test_tabular_missing_column(tmp_path: Path, project_root: Path, catalog: Catalog) -> None:
    (tmp_path / "x.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    source = _source(project_root, "fx_gdp")
    with pytest.raises(AdapterError, match="faltan columnas"):
        TabularAdapter(catalog).run(source, tmp_path)


def test_adapter_for_format(catalog: Catalog) -> None:
    assert isinstance(adapter_for("csv", catalog), TabularAdapter)
    assert isinstance(adapter_for("md", catalog), TextAdapter)


def test_pdf_page_spans() -> None:
    text, spans = pages_to_document_text([(1, "Página uno"), (2, ""), (3, "Página tres")])
    assert text == "Página uno\n\nPágina tres"
    assert [(s.page, text[s.char_start : s.char_end]) for s in spans] == [
        (1, "Página uno"),
        (3, "Página tres"),
    ]


def test_pdf_adapter_with_docling(tmp_path: Path, catalog: Catalog) -> None:
    pytest.importorskip("docling")
    from memoria.ingest.adapters.pdf import PdfAdapter

    source = SourceRecord(
        id="p", title="P", publisher="P", kind="document", format="pdf", origin="manual",
        status="candidate",
    )  # fmt: skip
    with pytest.raises(AdapterError, match="no hay archivos"):
        PdfAdapter(catalog).run(source, tmp_path)


def test_ingest_writes_interim_and_warehouse(project_root: Path) -> None:
    interim = project_root / "data" / "interim"
    docs = read_documents(interim / "documents" / "fx_texts.jsonl")
    assert len(docs) == 2
    assert (interim / "observations" / "fx_gdp.parquet").exists()
    manifest = json.loads((interim / "manifest.json").read_text(encoding="utf-8"))
    assert "fx_texts/bretton_woods.txt" in manifest["raw_files"]
    con = duckdb.connect(str(project_root / "data" / "warehouse.duckdb"), read_only=True)
    try:
        assert con.execute("SELECT count(*) FROM observations").fetchone()[0] == 12 + 27 + 3
        assert con.execute("SELECT count(*) FROM documents").fetchone()[0] == 2
        assert con.execute("SELECT count(*) FROM sources").fetchone()[0] == 4
        assert con.execute("SELECT count(*) FROM indicators").fetchone()[0] == 10
        assert con.execute("SELECT count(*) FROM territories").fetchone()[0] == 20
    finally:
        con.close()


def _download_project(fresh_project: Path, url: str = "https://example.org/data/serie.csv"):
    sources = fresh_project / "config" / "sources.yaml"
    sources.write_text(
        sources.read_text(encoding="utf-8")
        + f"""
  - id: fx_download
    title: Descarga sintética
    publisher: Tests
    kind: document
    format: txt
    origin: download
    url: {url}
    status: candidate
""",
        encoding="utf-8",
    )
    return get_settings(root=fresh_project)


def _client(content: bytes) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, content=content))
    )


def test_fetch_writes_meta_and_is_idempotent(fresh_project: Path) -> None:
    settings = _download_project(fresh_project)
    result = fetch_source("fx_download", settings, client=_client(b"hola"))
    assert result.changed and result.path.name == "serie.csv"
    meta = read_meta(result.path.parent)
    assert meta.url == "https://example.org/data/serie.csv"
    assert meta.files[0].bytes == 4
    again = fetch_source("fx_download", settings, client=_client(b"hola"))
    assert not again.changed
    with pytest.raises(FetchError, match="--force"):
        fetch_source("fx_download", settings, client=_client(b"adios"))
    forced = fetch_source("fx_download", settings, force=True, client=_client(b"adios"))
    assert forced.changed and read_meta(forced.path.parent).files[0].bytes == 5


def test_fetch_rejects_manual_sources(fresh_project: Path) -> None:
    settings = get_settings(root=fresh_project)
    with pytest.raises(FetchError, match="origin"):
        fetch_source("fx_texts", settings)


def test_fetch_large_file_is_gitignored(fresh_project: Path, monkeypatch) -> None:
    import memoria.ingest.fetch as fetch_module

    monkeypatch.setattr(fetch_module, "MAX_VERSIONED_BYTES", 3)
    settings = _download_project(fresh_project)
    result = fetch_source("fx_download", settings, client=_client(b"grande"))
    assert result.warnings
    assert "data/raw/fx_download/serie.csv" in (fresh_project / ".gitignore").read_text()
