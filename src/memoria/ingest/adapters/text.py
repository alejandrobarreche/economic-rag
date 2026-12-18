"""Adaptador de texto: TXT, Markdown y HTML."""

from __future__ import annotations

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar

import yaml

from memoria import registry
from memoria.contracts import Document, SourceFormat, SourceRecord
from memoria.ingest.adapters.base import (
    AdapterError,
    AdapterOutput,
    BaseAdapter,
    file_metadata,
)
from memoria.textutils import detect_language, short_hash

FRONT_MATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
FRONT_MATTER_KEYS = {"title", "author", "published", "language", "period", "episodes"}


def read_text(path: Path) -> str:
    """Lee en UTF-8 y, si falla, en latin-1."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def normalize_whitespace(text: str) -> str:
    """Saltos de línea Unix, sin espacios finales y como mucho una línea en blanco seguida."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    lines = [re.sub(r"[  ]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


class _HTMLToMarkdown(HTMLParser):
    """Convierte HTML a texto plano conservando los títulos como encabezados Markdown.

    Guarda aparte lo que está dentro de ``<main>``: en las páginas web es el contenido
    sin menús, buscadores ni avisos de cookies. Si no hay ``<main>``, guarda cada
    ``<article>`` de primer nivel para quedarse con el más largo (el resto suelen ser
    tarjetas de artículos relacionados).
    """

    BLOCK: ClassVar[set[str]] = {
        "p",
        "div",
        "section",
        "article",
        "br",
        "tr",
        "table",
        "ul",
        "ol",
        "blockquote",
    }
    SKIP: ClassVar[set[str]] = {
        "script",
        "style",
        "head",
        "nav",
        "footer",
        "noscript",
        "aside",
        "form",
        "button",
        "svg",
        "select",
        "template",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.main_parts: list[str] = []
        self.articles: list[list[str]] = []
        self._skip = 0
        self._main = 0
        self._article = 0

    def _emit(self, text: str) -> None:
        self.parts.append(text)
        if self._main:
            self.main_parts.append(text)
        if self._article:
            self.articles[-1].append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "main":
            self._main += 1
        if tag == "article":
            if not self._article:
                self.articles.append([])
            self._article += 1
        if tag in self.SKIP:
            self._skip += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self._emit("\n\n" + "#" * int(tag[1]) + " ")
        elif tag == "li":
            self._emit("\n- ")
        elif tag in self.BLOCK:
            self._emit("\n\n" if tag != "br" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif re.fullmatch(r"h[1-6]", tag) or tag in self.BLOCK:
            self._emit("\n\n")
        if tag == "main":
            self._main = max(0, self._main - 1)
        if tag == "article":
            self._article = max(0, self._article - 1)

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._emit(re.sub(r"\s+", " ", data))

    def text(self) -> str:
        main = "".join(self.main_parts)
        if main.strip():
            return main
        article = max(("".join(a) for a in self.articles), key=len, default="")
        if len(article.strip()) >= ARTICLE_MIN_CHARS:
            return article
        return "".join(self.parts)


# Un <article> más corto no se toma por el contenido de la página (puede ser un resumen).
ARTICLE_MIN_CHARS = 1500


# Líneas que quedan vacías al quitar menús: viñetas o encabezados sin texto.
EMPTY_LINE_RE = re.compile(r"^\s*(?:-|#{1,6}|×)\s*$")


def html_to_markdown(html: str) -> str:
    """HTML → texto con encabezados Markdown; solo el ``<main>`` si la página lo tiene."""
    parser = _HTMLToMarkdown()
    parser.feed(html)
    parser.close()
    lines = [line for line in parser.text().split("\n") if not EMPTY_LINE_RE.match(line)]
    return "\n".join(lines)


def split_front_matter(text: str) -> tuple[dict, str]:
    """Separa un bloque YAML inicial opcional (``---`` … ``---``) con metadatos."""
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return {}, text
    meta = yaml.safe_load(match.group(1)) or {}
    if not isinstance(meta, dict):
        return {}, text
    unknown = set(meta) - FRONT_MATTER_KEYS
    if unknown:
        raise AdapterError(f"claves desconocidas en la cabecera: {sorted(unknown)}")
    return meta, text[match.end() :]


@registry.adapters.register("text")
class TextAdapter(BaseAdapter):
    """Un Documento por archivo TXT, MD o HTML.

    Un archivo puede empezar con una cabecera YAML opcional con ``title``, ``author``,
    ``published``, ``language``, ``period`` y ``episodes``.
    """

    formats: ClassVar[tuple[SourceFormat, ...]] = (
        SourceFormat.txt,
        SourceFormat.md,
        SourceFormat.html,
    )
    extensions: ClassVar[dict[SourceFormat, tuple[str, ...]]] = {
        SourceFormat.txt: (".txt",),
        SourceFormat.md: (".md", ".markdown"),
        SourceFormat.html: (".html", ".htm"),
    }

    def run(self, source: SourceRecord, raw_dir: Path) -> AdapterOutput:
        documents = []
        for path in self.files(source, raw_dir):
            raw = read_text(path)
            try:
                meta, body = split_front_matter(raw)
            except AdapterError as exc:
                raise AdapterError(f"{path.name}: {exc}") from exc
            if source.format == SourceFormat.html:
                body = html_to_markdown(body)
            text = normalize_whitespace(body)
            if not text:
                continue
            meta = file_metadata(source, path) | {k: v for k, v in meta.items() if v}
            documents.append(self._document(source, path, text, meta))
        return AdapterOutput(documents=documents)

    def _document(self, source: SourceRecord, path: Path, text: str, meta: dict) -> Document:
        heading = re.search(r"^#{1,6}\s+(.+)$", text, re.MULTILINE)
        title = meta.get("title") or (heading.group(1).strip() if heading else path.stem)
        published = meta.get("published")
        if isinstance(published, str):
            published = date.fromisoformat(published)
        period = meta.get("period")
        return Document(
            doc_id=f"{source.id}:{short_hash(path.name + text)}",
            source_id=source.id,
            title=str(title),
            text_md=text,
            published=published,
            author=meta.get("author"),
            language=meta.get("language") or detect_language(text),
            episodes=list(meta.get("episodes") or []),
            period=tuple(period) if period else None,
            extra={"file": path.name},
        )
