"""Fragmentadores: tamaño, solapamiento, secciones y páginas."""

import itertools

from memoria.config import ChunkingSettings
from memoria.contracts import Document, PageSpan
from memoria.indexing.chunking import MarkdownSectionsChunker, RecursiveChunker, get_chunker

TEXT = (
    "# Capítulo uno\n\n"
    + " ".join(f"palabra{i}" for i in range(60))
    + "\n\n## Sección A\n\n"
    + " ".join(f"termino{i}" for i in range(60))
    + "\n\n# Capítulo dos\n\nTexto final del documento."
)


def _doc() -> Document:
    half = len(TEXT) // 2
    return Document(
        doc_id="src:abc",
        source_id="src",
        title="Doc",
        text_md=TEXT,
        episodes=["covid19"],
        period=(2020, 2023),
        page_spans=[
            PageSpan(page=1, char_start=0, char_end=half),
            PageSpan(page=2, char_start=half + 1, char_end=len(TEXT)),
        ],
    )


def test_recursive_respects_size_and_overlap() -> None:
    settings = ChunkingSettings(strategy="recursive", chunk_size=200, chunk_overlap=50)
    chunks = RecursiveChunker(settings).split(_doc())
    assert len(chunks) > 3
    assert all(c.char_count <= 200 for c in chunks)
    assert [c.position for c in chunks] == list(range(len(chunks)))
    assert chunks[0].chunk_id == "src:abc:0"
    # Solapamiento: el final de un fragmento reaparece al principio del siguiente.
    overlaps = [
        any(w in b.text.split() for w in a.text.split()[-3:]) for a, b in itertools.pairwise(chunks)
    ]
    assert any(overlaps)
    assert all(c.episodes == ["covid19"] and c.period == (2020, 2023) for c in chunks)
    assert all(c.strategy == "recursive" for c in chunks)


def test_pages_from_spans() -> None:
    settings = ChunkingSettings(strategy="recursive", chunk_size=200, chunk_overlap=0)
    chunks = RecursiveChunker(settings).split(_doc())
    assert chunks[0].page_start == 1 and chunks[0].page_end == 1
    assert chunks[-1].page_start == 2 and chunks[-1].page_end == 2
    starts = [c.page_start for c in chunks]
    assert starts == sorted(starts)


def test_markdown_sections_fill_section_path() -> None:
    settings = ChunkingSettings(strategy="markdown_sections", chunk_size=300, chunk_overlap=30)
    chunker = get_chunker(settings)
    assert isinstance(chunker, MarkdownSectionsChunker)
    chunks = chunker.split(_doc())
    paths = [c.section_path for c in chunks]
    assert ["Capítulo uno"] in paths
    assert ["Capítulo uno", "Sección A"] in paths
    assert ["Capítulo dos"] in paths
    last = chunks[-1]
    assert "Texto final" in last.text and last.page_start == 2
    assert all(c.char_count <= 300 for c in chunks)


# ── structured ─────────────────────────────────────────────────────────────


def _structured(**kw) -> ChunkingSettings:
    base = {"strategy": "structured", "chunk_size": 300, "chunk_overlap": 30,
            "min_section_chars": 40, "table_max_chars": 200}  # fmt: skip
    return ChunkingSettings(**(base | kw))


def _paged(pages: list[str], **kw) -> Document:
    text, spans, cursor = "", [], 0
    for i, page in enumerate(pages, 1):
        if text:
            text += "\n\n"
            cursor += 2
        spans.append(PageSpan(page=i, char_start=cursor, char_end=cursor + len(page)))
        text += page
        cursor += len(page)
    return Document(doc_id="s:1", source_id="s", title="Informe", text_md=text,
                    page_spans=spans, **kw)  # fmt: skip


def test_structured_sections_tables_and_metadata() -> None:
    from datetime import date

    table = "| País | 2008 | 2009 |\n|---|---|---|\n| España | 11,3 | 17,9 |"
    doc = _paged(
        [
            "# Crisis\n\n## Origen\n\nEn 2007 empezó la crisis y en 2008 se agravó mucho "
            "con la quiebra de bancos en todo el mundo.",
            f"## Paro\n\nEl paro subió con fuerza en estos años de recesión.\n\n{table}",
        ],
        published=date(2017, 5, 1),
        language="es",
    )
    chunks = get_chunker(_structured()).split(doc)
    tables = [c for c in chunks if c.kind == "table"]
    assert len(tables) == 1 and tables[0].text == table
    assert tables[0].section_path == ["Crisis", "Paro"] and tables[0].page_start == 2
    origin = next(c for c in chunks if "quiebra" in c.text)
    assert origin.section_path == ["Crisis", "Origen"]
    assert origin.years_mentioned == [2007, 2008]
    assert origin.embed_text.startswith("Informe (2017) · Crisis > Origen · pág. 1\n\n")
    assert origin.doc_title == "Informe" and origin.language == "es"
    assert origin.extraction == ["text_layer"]


def test_structured_merges_short_sections() -> None:
    doc = _paged(["# Sumario\n\n## Uno\n\n" + "Texto largo de la sección uno. " * 5])
    chunks = get_chunker(_structured()).split(doc)
    assert len(chunks) == 1
    assert chunks[0].section_path == ["Sumario", "Uno"]
    assert "# Sumario" in chunks[0].text


def test_structured_splits_long_tables_repeating_header() -> None:
    rows = "\n".join(f"| País {i} | {i},0 | {i},5 |" for i in range(20))
    table = f"| País | 2008 | 2009 |\n|---|---|---|\n{rows}"
    chunks = get_chunker(_structured()).split(_paged([f"# Tabla\n\n{table}"]))
    tables = [c for c in chunks if c.kind == "table"]
    assert len(tables) > 1
    assert all(c.text.startswith("| País | 2008 | 2009 |\n|---|---|---|") for c in tables)
    assert all(c.char_count <= 200 for c in tables)
    body = [r for c in tables for r in c.text.split("\n")[2:]]
    assert body == rows.split("\n")  # ninguna fila perdida ni repetida


def test_structured_drops_boilerplate_and_patterns() -> None:
    pages = [
        f"Página {i} con contenido propio sobre la economía del año {1977 + i}. "
        "Fundación TRANSICIÓN Española\n\nPie de página repetido"
        for i in range(4)
    ]
    doc = _paged(pages)
    patterns = {"s": [r"Fundaci[oó]n\s+TRANSICI[OÓ]N\s+Espa[nñ]ola"]}
    chunks = get_chunker(_structured(chunk_size=120, chunk_overlap=0), patterns).split(doc)
    joined = " ".join(c.text for c in chunks)
    assert "Pie de página repetido" not in joined
    assert "Fundación" not in joined
    assert "contenido propio" in joined
    assert [c.page_start for c in chunks] == [1, 2, 3, 4]  # las posiciones no se mueven


def test_structured_counts_repairs_and_extraction() -> None:
    from memoria.contracts import CharRepair

    doc = _paged(["# A\n\nTexto de la primera página con 1973–74 dentro, bien largo."])
    pos = doc.text_md.index("–")
    spans = [doc.page_spans[0].model_copy(update={"extraction": "ocr"})]
    doc = doc.model_copy(
        update={
            "page_spans": spans,
            "text_repairs": [CharRepair(position=pos, char="–", method="rules")],
        }
    )
    chunk = get_chunker(_structured()).split(doc)[0]
    assert chunk.repaired_chars == 1
    assert chunk.extraction == ["ocr"]


def test_no_context_header() -> None:
    chunk = get_chunker(_structured(context_header=False)).split(
        _paged(["# A\n\nUn texto suficientemente largo para ser un fragmento."])
    )[0]
    assert chunk.embed_text == chunk.text
