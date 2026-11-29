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
