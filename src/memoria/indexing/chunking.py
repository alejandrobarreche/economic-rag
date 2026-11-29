"""Fragmentadores registrados: ``recursive`` y ``markdown_sections``."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from memoria import registry
from memoria.config import ChunkingSettings
from memoria.contracts import Chunk, Document, PageSpan

HEADERS = [("#", "h1"), ("##", "h2"), ("###", "h3"), ("####", "h4")]


def pages_for_range(spans: list[PageSpan], start: int, end: int) -> tuple[int | None, int | None]:
    """Primera y última página que se solapan con los caracteres ``[start, end)``."""
    pages = [s.page for s in spans if s.char_start < end and s.char_end > start]
    return (min(pages), max(pages)) if pages else (None, None)


def locate(text: str, piece: str, cursor: int) -> int:
    """Posición aproximada de ``piece`` en ``text`` a partir de ``cursor``."""
    for probe in (piece[:80], piece.strip().split("\n", 1)[0][:80]):
        probe = probe.strip()
        if not probe:
            continue
        pos = text.find(probe, cursor)
        if pos < 0:
            pos = text.find(probe)
        if pos >= 0:
            return pos
    return cursor


class Chunker(ABC):
    """Divide un Documento en Fragmentos."""

    name: ClassVar[str] = ""

    def __init__(self, settings: ChunkingSettings) -> None:
        self.settings = settings
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            add_start_index=True,
        )

    @abstractmethod
    def pieces(self, doc: Document) -> list[tuple[str, int, list[str]]]:
        """Trozos de texto con su posición inicial en ``text_md`` y su ruta de secciones."""

    def split(self, doc: Document) -> list[Chunk]:
        """Fragmentos del documento con páginas, episodios y periodo."""
        chunks = []
        for position, (text, start, section_path) in enumerate(self.pieces(doc)):
            page_start, page_end = pages_for_range(doc.page_spans, start, start + len(text))
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.doc_id}:{position}",
                    doc_id=doc.doc_id,
                    source_id=doc.source_id,
                    text=text,
                    section_path=section_path,
                    page_start=page_start,
                    page_end=page_end,
                    episodes=list(doc.episodes),
                    period=doc.period,
                    position=position,
                    strategy=self.name,
                    char_count=len(text),
                )
            )
        return chunks


@registry.chunkers.register("recursive")
class RecursiveChunker(Chunker):
    """``RecursiveCharacterTextSplitter`` con ``chunk_size`` y ``chunk_overlap``."""

    name: ClassVar[str] = "recursive"

    def pieces(self, doc: Document) -> list[tuple[str, int, list[str]]]:
        return [
            (d.page_content, int(d.metadata["start_index"]), [])
            for d in self.splitter.create_documents([doc.text_md])
        ]


@registry.chunkers.register("markdown_sections")
class MarkdownSectionsChunker(Chunker):
    """Primero por encabezados Markdown (rellena ``section_path``) y luego ``recursive``."""

    name: ClassVar[str] = "markdown_sections"

    def pieces(self, doc: Document) -> list[tuple[str, int, list[str]]]:
        header_splitter = MarkdownHeaderTextSplitter(HEADERS, strip_headers=False)
        result = []
        cursor = 0
        for section in header_splitter.split_text(doc.text_md):
            path = [section.metadata[key] for _, key in HEADERS if key in section.metadata]
            section_start = locate(doc.text_md, section.page_content, cursor)
            cursor = section_start
            for piece in self.splitter.create_documents([section.page_content]):
                start = locate(doc.text_md, piece.page_content, cursor)
                result.append((piece.page_content, start, path))
                cursor = start
        return result


def get_chunker(settings: ChunkingSettings) -> Chunker:
    """Fragmentador registrado con el nombre de la configuración."""
    return registry.chunkers.get(settings.strategy)(settings)
