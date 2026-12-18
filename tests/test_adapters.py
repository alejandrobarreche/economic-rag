"""Adaptadores, ingesta y descarga (con datos sintéticos y sin red)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb
import httpx
import pytest

from memoria.config import get_settings, load_sources
from memoria.contracts import Catalog, Download, PriceBasis, SourceRecord, TabularMapping
from memoria.ingest.adapters.base import AdapterError, adapter_for
from memoria.ingest.adapters.pdf import pages_to_document_text
from memoria.ingest.adapters.tabular import TabularAdapter, normalize_period
from memoria.ingest.adapters.text import TextAdapter, html_to_markdown
from memoria.ingest.fetch import FetchError, fetch_source, import_files, read_meta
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


def test_html_to_markdown_prefers_main() -> None:
    text = html_to_markdown(
        "<body><div>Menú<ul><li></li><li>Inicio</li></ul></div><main><h1>Ensayo</h1>"
        "<h5></h5><p>Contenido.</p><form>Buscar</form></main><div>Cookies</div></body>"
    )
    assert "# Ensayo" in text and "Contenido." in text
    assert "Menú" not in text and "Cookies" not in text and "Buscar" not in text
    assert not [line for line in text.splitlines() if line.strip() in {"-", "#####"}]


def test_html_to_markdown_prefers_longest_article_without_main() -> None:
    body = "La burbuja se formó por el crédito barato. " * 50
    text = html_to_markdown(
        "<body><div><ul><li>Browse by Date</li></ul></div>"
        f"<article class='post'><h1>Burbujas</h1><p>{body}</p></article>"
        "<article class='card'><p>Artículo relacionado</p></article></body>"
    )
    assert "# Burbujas" in text and "crédito barato" in text
    assert "Browse by Date" not in text and "relacionado" not in text


def test_html_to_markdown_ignores_short_article() -> None:
    text = html_to_markdown("<body><p>Texto de la página.</p><article>Resumen</article></body>")
    assert "Texto de la página." in text


def test_text_adapter_latin1(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "a.txt").write_bytes("Política económica\r\n\r\n\r\n\r\nfin".encode("latin-1"))
    source = SourceRecord(
        id="t", title="T", publisher="P",
        category="other", kind="document", format="txt", origin="manual",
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
        id="p", title="P", publisher="P",
        category="other", kind="document", format="pdf", origin="manual",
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
        assert con.execute("SELECT count(*) FROM sources").fetchone()[0] == 5
        assert con.execute("SELECT count(*) FROM indicators").fetchone()[0] == 14
        # 35 de territories.yaml + 6 países y 2 Estados históricos de la referencia sintética
        assert con.execute("SELECT count(*) FROM territories").fetchone()[0] == 35 + 6 + 2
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
    category: other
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
    [result] = fetch_source("fx_download", settings, client=_client(b"hola"))
    assert result.changed and result.path.name == "serie.csv"
    meta = read_meta(result.path.parent)
    assert meta.url == "https://example.org/data/serie.csv"
    assert meta.files[0].bytes == 4
    [again] = fetch_source("fx_download", settings, client=_client(b"hola"))
    assert not again.changed
    with pytest.raises(FetchError, match="--force"):
        fetch_source("fx_download", settings, client=_client(b"adios"))
    [forced] = fetch_source("fx_download", settings, force=True, client=_client(b"adios"))
    assert forced.changed and read_meta(forced.path.parent).files[0].bytes == 5


def test_fetch_rejects_manual_sources(fresh_project: Path) -> None:
    settings = get_settings(root=fresh_project)
    with pytest.raises(FetchError, match="origin"):
        fetch_source("fx_texts", settings)


def test_fetch_large_file_is_gitignored(fresh_project: Path, monkeypatch) -> None:
    import memoria.ingest.fetch as fetch_module

    monkeypatch.setattr(fetch_module, "MAX_VERSIONED_BYTES", 3)
    settings = _download_project(fresh_project)
    [result] = fetch_source("fx_download", settings, client=_client(b"grande"))
    assert result.warnings
    assert "data/raw/fx_download/serie.csv" in (fresh_project / ".gitignore").read_text()


def test_fetch_several_downloads(fresh_project: Path, monkeypatch) -> None:
    import memoria.ingest.fetch as fetch_module

    monkeypatch.setattr(fetch_module, "DOWNLOAD_PAUSE_S", 0)
    sources = fresh_project / "config" / "sources.yaml"
    sources.write_text(
        sources.read_text(encoding="utf-8")
        + """
  - id: fx_multi
    title: Varias descargas
    publisher: Tests
    category: other
    kind: document
    format: html
    origin: download
    url: https://example.org/
    downloads:
      - {url: "https://example.org/a?x=1", filename: a.html, title: Ensayo A}
      - {url: "https://example.org/b?x=1", filename: b.html}
    status: candidate
""",
        encoding="utf-8",
    )
    settings = get_settings(root=fresh_project)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, content=req.url.path))
    )
    results = fetch_source("fx_multi", settings, client=client)
    assert [r.path.name for r in results] == ["a.html", "b.html"]
    meta = read_meta(results[0].path.parent)
    assert meta.url == "https://example.org/"
    assert {f.name: f.url for f in meta.files} == {
        "a.html": "https://example.org/a?x=1",
        "b.html": "https://example.org/b?x=1",
    }


def test_fetch_skips_already_downloaded_files(fresh_project: Path, monkeypatch) -> None:
    import memoria.ingest.fetch as fetch_module

    monkeypatch.setattr(fetch_module, "DOWNLOAD_PAUSE_S", 0)
    test_fetch_several_downloads(fresh_project, monkeypatch)
    settings = get_settings(root=fresh_project)
    requests: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests.append(req.url.path)
        return httpx.Response(200, content=req.url.path)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    results = fetch_source("fx_multi", settings, client=client)
    assert requests == [] and all(r.skipped and not r.changed for r in results)

    (results[1].path).unlink()
    fetch_source("fx_multi", settings, client=client)
    assert requests == ["/b"]

    fetch_source("fx_multi", settings, refresh=True, client=client)
    assert requests == ["/b", "/a", "/b"]


def test_fetch_retries_on_rate_limit(fresh_project: Path, monkeypatch) -> None:
    import memoria.ingest.fetch as fetch_module

    waits: list[float] = []
    monkeypatch.setattr(fetch_module.time, "sleep", waits.append)
    settings = _download_project(fresh_project)
    replies = iter(
        [
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(503),
            httpx.Response(200, content=b"hola"),
        ]
    )
    client = httpx.Client(transport=httpx.MockTransport(lambda req: next(replies)))
    [result] = fetch_source("fx_download", settings, client=client)
    assert result.changed and waits == [7.0, fetch_module.RETRY_BASE_S * 2]
    assert not list(result.path.parent.glob("*.part"))

    always = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(429)))
    with pytest.raises(FetchError, match="reintentos"):
        fetch_source("fx_download", settings, force=True, client=always)


def test_download_contract_rules() -> None:
    base = dict(
        id="s", title="S", publisher="P",
        category="other", kind="document", format="html", origin="download",
        status="candidate",
    )  # fmt: skip
    with pytest.raises(ValueError, match="url o downloads"):
        SourceRecord(**base)
    dup = [{"url": "https://e.org/1", "filename": "a.html"}] * 2
    with pytest.raises(ValueError, match="únicos"):
        SourceRecord(**base, downloads=dup)
    with pytest.raises(ValueError, match="filename"):
        Download(url="https://e.org/1", filename="../a.html")


def _tabular_source(fmt: str, mapping: dict) -> SourceRecord:
    return SourceRecord(
        id="t", title="T", publisher="P",
        category="other", kind="dataset", format=fmt, origin="manual",
        status="active", downloaded_at=date(2026, 11, 29), tabular_mapping=mapping,
    )  # fmt: skip


def test_tabular_wide_indicators_with_scale(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "jst.csv").write_text(
        "year,iso,unemp,debtgdp,otra\n2012,ESP,24.8,0.86,1\n2013,ESP,26.1,0.95,2\n",
        encoding="utf-8",
    )
    source = _tabular_source(
        "csv",
        {
            "layout": "wide_indicators",
            "columns": {"territory": "iso", "period": "year"},
            "indicator_map": {"unemp": "unemployment_rate", "debtgdp": "public_debt_gdp"},
            "value_scale": {"public_debt_gdp": 100},
        },
    )
    obs = TabularAdapter(catalog).run(source, tmp_path).observations
    values = {(o.indicator_id, o.period): round(o.value, 6) for o in obs}
    assert values == {
        ("unemployment_rate", "2012"): 24.8,
        ("unemployment_rate", "2013"): 26.1,
        ("public_debt_gdp", "2012"): 86.0,
        ("public_debt_gdp", "2013"): 95.0,
    }
    assert {o.series_code for o in obs} == {"unemp", "debtgdp"}


def test_tabular_min_year_drops_ancient_rows(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "mpd.csv").write_text(
        "countrycode,year,pop\nESP,1,4500\nESP,730,4000\nESP,1900,18600\n", encoding="utf-8"
    )
    source = _tabular_source(
        "csv",
        {
            "layout": "wide_indicators",
            "columns": {"territory": "countrycode", "period": "year"},
            "indicator_map": {"pop": "population"},
            "min_year": 1800,
        },
    )
    obs = TabularAdapter(catalog).run(source, tmp_path).observations
    assert [o.period for o in obs] == ["1900"]


def test_tabular_fixed_territory(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "fred.csv").write_text(
        "observation_date,UNRATE\n2009-01-01,7.8\n2009-02-01,8.3\n", encoding="utf-8"
    )
    source = _tabular_source(
        "csv",
        {
            "layout": "wide_indicators",
            "columns": {"period": "observation_date"},
            "fixed_territory": "USA",
            "indicator_map": {"UNRATE": "unemployment_rate"},
        },
    )
    obs = TabularAdapter(catalog).run(source, tmp_path).observations
    assert [(o.territory, o.period) for o in obs] == [("USA", "2009-01"), ("USA", "2009-02")]


def test_normalize_full_dates_by_frequency() -> None:
    assert normalize_period("1974-07-01") == "1974-07"
    assert normalize_period("1974-07-01", "annual") == "1974"
    assert normalize_period("1974-07-01", "quarterly") == "1974-Q3"


def test_tabular_mapping_requires_columns_by_layout() -> None:
    with pytest.raises(ValueError, match="period"):
        TabularMapping(
            layout="wide_indicators", columns={"territory": "iso"}, indicator_map={"a": "b"}
        )
    TabularMapping(
        layout="wide_indicators",
        columns={"period": "date"},
        fixed_territory="USA",
        indicator_map={"a": "b"},
    )


def test_tabular_world_bank_json(tmp_path: Path, catalog: Catalog) -> None:
    payload = [
        {"page": 1, "pages": 1, "total": 3},
        [
            {"indicator": {"id": "NY.GDP.MKTP.KD.ZG"}, "countryiso3code": "ESP",
             "date": "2020", "value": -10.9},
            {"indicator": {"id": "NY.GDP.MKTP.KD.ZG"}, "countryiso3code": "WLD",
             "date": "2020", "value": -2.9},
            {"indicator": {"id": "NY.GDP.MKTP.KD.ZG"}, "countryiso3code": "ESP",
             "date": "2025", "value": None},
        ],
    ]  # fmt: skip
    (tmp_path / "growth.json").write_text(json.dumps(payload), encoding="utf-8")
    source = _tabular_source(
        "json",
        {
            "layout": "long",
            "columns": {
                "territory": "countryiso3code",
                "indicator": "indicator.id",
                "period": "date",
                "value": "value",
            },
            "indicator_map": {"NY.GDP.MKTP.KD.ZG": "gdp_real_growth"},
            "base_years": {"gdp_real_growth": 2015},
        },
    )
    obs = TabularAdapter(catalog).run(source, tmp_path).observations
    assert sorted((o.territory, o.value) for o in obs) == [("ESP", -10.9), ("WLD", -2.9)]


def test_downloaded_html_takes_metadata_from_sources(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "a.html").write_text("<h1>Oil Shock</h1><p>Texto.</p>", encoding="utf-8")
    (tmp_path / "b.html").write_text("<h1>Otro</h1><p>Texto.</p>", encoding="utf-8")
    source = SourceRecord(
        id="essays", title="Ensayos", publisher="P",
        category="other", kind="document", format="html",
        origin="download", url="https://e.org/", status="candidate",
        coverage={"period": [1900, 2020], "episodes": ["great_depression"]},
        downloads=[
            {"url": "https://e.org/a", "filename": "a.html", "title": "The Oil Shock",
             "episodes": ["oil_crises_stagflation"], "period": [1973, 1974]},
            {"url": "https://e.org/b", "filename": "b.html"},
        ],
    )  # fmt: skip
    docs = {d.extra["file"]: d for d in TextAdapter(catalog).run(source, tmp_path).documents}
    assert docs["a.html"].title == "The Oil Shock"
    assert docs["a.html"].episodes == ["oil_crises_stagflation"]
    assert docs["a.html"].period == (1973, 1974)
    assert docs["b.html"].title == "Otro"
    assert docs["b.html"].episodes == ["great_depression"]
    assert docs["b.html"].period == (1900, 2020)


def test_fetch_failure_leaves_no_partial_file(fresh_project: Path) -> None:
    settings = _download_project(fresh_project)
    failing = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(500)))
    with pytest.raises(FetchError, match="No se pudo descargar"):
        fetch_source("fx_download", settings, client=failing)
    assert not list((settings.paths.raw / "fx_download").glob("*.part"))


def test_import_manual_file(fresh_project: Path, tmp_path: Path) -> None:
    settings = get_settings(root=fresh_project)
    downloaded = tmp_path / "nuevo.txt"
    downloaded.write_text("Texto descargado a mano", encoding="utf-8")
    [result] = import_files("fx_texts", settings, [downloaded])
    assert result.changed and result.path == settings.paths.raw / "fx_texts" / "nuevo.txt"
    meta = read_meta(result.path.parent)
    entry = next(f for f in meta.files if f.name == "nuevo.txt")
    assert entry.bytes == downloaded.stat().st_size
    assert not list(result.path.parent.glob("*.part"))
    [again] = import_files("fx_texts", settings, [downloaded])
    assert not again.changed


def test_import_rejects_download_sources(fresh_project: Path, tmp_path: Path) -> None:
    settings = _download_project(fresh_project)
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    with pytest.raises(FetchError, match="memoria fetch"):
        import_files("fx_download", settings, [tmp_path / "a.txt"])


def test_tabular_drops_projections(tmp_path: Path, catalog: Catalog) -> None:
    (tmp_path / "weo.csv").write_text(
        "COUNTRY.ID,INDICATOR.ID,LATEST_ACTUAL_ANNUAL_DATA,2024,2025,2026\n"
        "ESP,LUR,2025,11.4,10.5,10.2\nG001,LUR,,5.0,5.1,5.2\n",
        encoding="utf-8",
    )
    source = _tabular_source(
        "csv",
        {
            "layout": "wide_years",
            "columns": {"territory": "COUNTRY.ID", "indicator": "INDICATOR.ID"},
            "last_actual_column": "LATEST_ACTUAL_ANNUAL_DATA",
            "indicator_map": {"LUR": "unemployment_rate"},
            "territory_map": {"G001": "WLD"},
        },
    )
    obs = TabularAdapter(catalog).run(source, tmp_path).observations
    periods = sorted((o.territory, o.period) for o in obs)
    assert ("ESP", "2026") not in periods and ("ESP", "2025") in periods
    assert ("WLD", "2026") in periods  # sin año de corte: se conserva
    capped = source.model_copy(
        update={"tabular_mapping": source.tabular_mapping.model_copy(update={"max_year": 2025})}
    )
    obs = TabularAdapter(catalog).run(capped, tmp_path).observations
    assert max(o.period for o in obs if o.territory == "WLD") == "2025"


def test_tabular_annual_mean_of_monthly(tmp_path: Path, catalog: Catalog) -> None:
    rows = [f"1974-{m:02d}-01,{10 + m}" for m in range(1, 13)] + ["1975-01-01,30"]
    (tmp_path / "fred.csv").write_text(
        "observation_date,CPIAUCNS\n" + "\n".join(rows) + "\n", encoding="utf-8"
    )
    source = _tabular_source(
        "csv",
        {
            "layout": "wide_indicators",
            "columns": {"period": "observation_date"},
            "fixed_territory": "USA",
            "annual_mean": True,
            "indicator_map": {"CPIAUCNS": "cpi_index"},
        },
    )
    obs = TabularAdapter(catalog).run(source, tmp_path).observations
    assert [(o.period, o.value, o.frequency) for o in obs] == [("1974", 16.5, "A")]
