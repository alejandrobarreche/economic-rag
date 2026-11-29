"""Fragmentadores registrados: ``structured``, ``markdown_sections`` y ``recursive``.

Todos devuelven ``Chunk`` con páginas, episodios, periodo, años citados, método de
extracción y ``embed_text`` (el texto que se indexa). ``structured`` es el recomendado:

1. Quita las líneas que se repiten en muchas páginas (sellos, cabeceras, pies) sin mover
   las posiciones del texto, para que las páginas sigan cuadrando.
2. Corta por los títulos Markdown y une las secciones demasiado cortas a la siguiente.
3. Deja cada tabla en su propio fragmento (``kind: table``); si es muy larga, la parte por
   filas repitiendo la cabecera.
4. El resto del texto de la sección se parte con ``RecursiveCharacterTextSplitter``.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import ClassVar

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from memoria import registry
from memoria.config import ChunkingSettings
from memoria.contracts import Chunk, ChunkKind, Document, ExtractionMethod, PageSpan

HEADERS = [("#", "h1"), ("##", "h2"), ("###", "h3"), ("####", "h4")]
HEADER_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
YEAR_RE = re.compile(r"(?<![\d.,])(1[89]\d\d|20\d\d)(?![\d.,]\d)")
IMAGE_RE = re.compile(r"^\s*<!-- image -->\s*$")
MIN_CHUNK_CHARS = 30
BOILERPLATE_MIN_PAGES = 3
BOILERPLATE_SHARE = 0.3
BOILERPLATE_MAX_LEN = 120


@dataclass
class Piece:
    """Trozo de texto con su tramo en ``text_md``, su ruta de secciones y su tipo."""

    text: str
    start: int
    end: int
    path: list[str] = field(default_factory=list)
    kind: ChunkKind = ChunkKind.text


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


def tidy(text: str) -> str:
    """Quita espacios sobrantes (relleno de tablas, líneas borradas) sin tocar el contenido."""
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def years_mentioned(text: str) -> list[int]:
    """Años entre 1800 y el actual citados en el texto."""
    current = date.today().year
    return sorted({int(y) for y in YEAR_RE.findall(text) if 1800 <= int(y) <= current})


def blank_boilerplate(doc: Document, patterns: list[str] | None = None) -> str:
    """``text_md`` con las líneas repetidas en muchas páginas, las marcas de imagen y lo que
    casa con ``patterns`` (``drop_patterns`` de la fuente) sustituidos por espacios: la
    longitud no cambia y ``page_spans`` sigue valiendo."""
    text = doc.text_md
    lines = list(re.finditer(r"[^\n]+", text))
    repeated: set[str] = set()
    if len(doc.page_spans) >= BOILERPLATE_MIN_PAGES:
        pages_with: Counter[str] = Counter()
        for span in doc.page_spans:
            page_lines = {
                m.group(0).strip()
                for m in re.finditer(r"[^\n]+", text[span.char_start : span.char_end])
            }
            pages_with.update(ln for ln in page_lines if 3 <= len(ln) <= BOILERPLATE_MAX_LEN)
        needed = max(BOILERPLATE_MIN_PAGES, BOILERPLATE_SHARE * len(doc.page_spans))
        repeated = {ln for ln, n in pages_with.items() if n >= needed and not HEADER_RE.match(ln)}
    chars = list(text)
    for m in lines:
        if m.group(0).strip() in repeated or IMAGE_RE.match(m.group(0)):
            chars[m.start() : m.end()] = " " * (m.end() - m.start())
    for pattern in patterns or []:
        for m in re.finditer(pattern, text):
            chars[m.start() : m.end()] = " " * (m.end() - m.start())
    return "".join(chars)


def context_header(doc: Document, path: list[str], pages: tuple[int | None, int | None]) -> str:
    """«Título (año) · Sección > Subsección · págs. 4–5»."""
    parts = [f"{doc.title} ({doc.published.year})" if doc.published else doc.title]
    if path:
        parts.append(" > ".join(path))
    first, last = pages
    if first is not None:
        parts.append(f"pág. {first}" if first == last else f"págs. {first}–{last}")
    return " · ".join(parts)


class Chunker(ABC):
    """Divide un Documento en Fragmentos."""

    name: ClassVar[str] = ""

    def __init__(
        self, settings: ChunkingSettings, drop_patterns: dict[str, list[str]] | None = None
    ) -> None:
        self.settings = settings
        self.drop_patterns = drop_patterns or {}
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            add_start_index=True,
        )

    @abstractmethod
    def pieces(self, doc: Document) -> list[Piece]:
        """Trozos del documento."""

    def split(self, doc: Document) -> list[Chunk]:
        """Fragmentos del documento con todos sus metadatos."""
        chunks: list[Chunk] = []
        for piece in self.pieces(doc):
            text = tidy(piece.text)
            if len(text) < MIN_CHUNK_CHARS:
                continue
            pages = pages_for_range(doc.page_spans, piece.start, piece.end)
            methods = sorted(
                {
                    s.extraction
                    for s in doc.page_spans
                    if s.extraction and s.char_start < piece.end and s.char_end > piece.start
                }
            )
            header = context_header(doc, piece.path, pages)
            position = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.doc_id}:{position}",
                    doc_id=doc.doc_id,
                    source_id=doc.source_id,
                    text=text,
                    embed_text=f"{header}\n\n{text}" if self.settings.context_header else text,
                    doc_title=doc.title,
                    kind=piece.kind,
                    language=doc.language,
                    years_mentioned=years_mentioned(text),
                    extraction=methods or [ExtractionMethod.text_layer],
                    repaired_chars=sum(
                        1 for r in doc.text_repairs if piece.start <= r.position < piece.end
                    ),
                    section_path=piece.path,
                    page_start=pages[0],
                    page_end=pages[1],
                    episodes=list(doc.episodes),
                    period=doc.period,
                    position=position,
                    strategy=self.name,
                    char_count=len(text),
                )
            )
        return chunks

    def _split_text(self, text: str, offset: int, path: list[str]) -> list[Piece]:
        return [
            Piece(
                d.page_content,
                offset + int(d.metadata["start_index"]),
                offset + int(d.metadata["start_index"]) + len(d.page_content),
                path,
            )
            for d in self.splitter.create_documents([text])
        ]


@registry.chunkers.register("recursive")
class RecursiveChunker(Chunker):
    """``RecursiveCharacterTextSplitter`` con ``chunk_size`` y ``chunk_overlap``."""

    name: ClassVar[str] = "recursive"

    def pieces(self, doc: Document) -> list[Piece]:
        return self._split_text(doc.text_md, 0, [])


@registry.chunkers.register("markdown_sections")
class MarkdownSectionsChunker(Chunker):
    """Primero por encabezados Markdown (rellena ``section_path``) y luego ``recursive``."""

    name: ClassVar[str] = "markdown_sections"

    def pieces(self, doc: Document) -> list[Piece]:
        header_splitter = MarkdownHeaderTextSplitter(HEADERS, strip_headers=False)
        result = []
        cursor = 0
        for section in header_splitter.split_text(doc.text_md):
            path = [section.metadata[key] for _, key in HEADERS if key in section.metadata]
            cursor = locate(doc.text_md, section.page_content, cursor)
            for piece in self.splitter.create_documents([section.page_content]):
                start = locate(doc.text_md, piece.page_content, cursor)
                result.append(
                    Piece(piece.page_content, start, start + len(piece.page_content), path)
                )
                cursor = start
        return result


@registry.chunkers.register("structured")
class StructuredChunker(Chunker):
    """Secciones por títulos, tablas enteras y sin líneas repetidas (ver el módulo)."""

    name: ClassVar[str] = "structured"

    def _sections(self, text: str) -> list[tuple[int, int, list[str]]]:
        """Tramos ``[inicio, fin)`` de cada sección con su ruta de títulos."""
        sections: list[tuple[int, int, list[str]]] = []
        stack: list[tuple[int, str]] = []
        start, path = 0, []
        for m in re.finditer(r"[^\n]+", text):
            header = HEADER_RE.match(m.group(0))
            if not header:
                continue
            if m.start() > start:
                sections.append((start, m.start(), path))
            level, title = len(header.group(1)), header.group(2).strip("# ").strip()
            stack = [(lv, t) for lv, t in stack if lv < level] + [(level, title)]
            start, path = m.start(), [t for _, t in stack]
        sections.append((start, len(text), path))
        merged: list[tuple[int, int, list[str]]] = []
        pending: int | None = None
        for s_start, s_end, s_path in sections:
            begin = pending if pending is not None else s_start
            if len(text[begin:s_end].strip()) < self.settings.min_section_chars:
                pending = begin
                continue
            merged.append((begin, s_end, s_path))
            pending = None
        if pending is not None:
            if merged:
                last = merged.pop()
                merged.append((last[0], len(text), last[2]))
            else:
                merged.append((pending, len(text), sections[-1][2]))
        return merged

    def _table_pieces(self, table: str, start: int, path: list[str]) -> list[Piece]:
        limit = self.settings.table_max_chars
        if len(table) <= limit:
            return [Piece(table, start, start + len(table), path, ChunkKind.table)]
        rows = table.split("\n")
        head = rows[:2] if len(rows) > 2 and set(rows[1].strip()) <= set("|-: ") else rows[:1]
        if len("\n".join(head)) > limit // 3:
            head = []  # cabecera desmesurada: no se repite en cada trozo
        pieces, group, group_start, cursor = [], [], start, start + len("\n".join(head)) + 1
        for row in rows[len(head) :]:
            if group and len("\n".join(head + group + [row])) > limit:
                body = "\n".join(head + group)
                pieces.append(Piece(body, group_start, cursor, path, ChunkKind.table))
                group, group_start = [], cursor
            group.append(row)
            cursor += len(row) + 1
        if group:
            pieces.append(
                Piece("\n".join(head + group), group_start, cursor, path, ChunkKind.table)
            )
        return pieces

    def pieces(self, doc: Document) -> list[Piece]:
        patterns = self.drop_patterns.get(doc.source_id, [])
        text = blank_boilerplate(doc, patterns) if self.settings.drop_boilerplate else doc.text_md
        result: list[Piece] = []
        for s_start, s_end, path in self._sections(text):
            section = text[s_start:s_end]
            block_start = 0
            for table in re.finditer(r"(?:^[ \t]*\|[^\n]*(?:\n|$))+", section, re.MULTILINE):
                result += self._split_text(
                    section[block_start : table.start()], s_start + block_start, path
                )
                body = table.group(0).rstrip("\n")
                result += self._table_pieces(body, s_start + table.start(), path)
                block_start = table.end()
            result += self._split_text(section[block_start:], s_start + block_start, path)
        return [p for p in result if p.text.strip()]


def get_chunker(
    settings: ChunkingSettings, drop_patterns: dict[str, list[str]] | None = None
) -> Chunker:
    """Fragmentador registrado con el nombre de la configuración.

    ``drop_patterns``: source_id → expresiones de texto a quitar (de ``config/sources.yaml``).
    """
    return registry.chunkers.get(settings.strategy)(settings, drop_patterns)
