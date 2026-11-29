"""Documentos de texto y sus fragmentos."""

from __future__ import annotations

from datetime import date

from pydantic import Field

from memoria.contracts.base import Contract


class PageSpan(Contract):
    """Tramo de caracteres de ``text_md`` que corresponde a una página."""

    page: int = Field(ge=1, description="Número de página (desde 1)")
    char_start: int = Field(ge=0, description="Primer carácter (incluido)")
    char_end: int = Field(ge=0, description="Último carácter (excluido)")


class Document(Contract):
    """Documento de texto normalizado a Markdown."""

    doc_id: str = Field(description="<source_id>:<hash corto>")
    source_id: str = Field(description="Fuente registrada en config/sources.yaml")
    title: str = Field(description="Título del documento")
    text_md: str = Field(description="Texto completo en Markdown")
    published: date | None = Field(default=None, description="Fecha de publicación")
    author: str | None = Field(default=None, description="Autor")
    language: str = Field(default="es", description="Idioma (es, en…)")
    episodes: list[str] = Field(default_factory=list, description="Episodios que trata")
    period: tuple[int, int] | None = Field(default=None, description="Periodo que trata")
    pages: int | None = Field(default=None, description="Número de páginas, si aplica")
    page_spans: list[PageSpan] = Field(
        default_factory=list, description="Páginas, para localizar cada fragmento"
    )
    extra: dict[str, str] = Field(default_factory=dict, description="Metadatos adicionales")


class Chunk(Contract):
    """Fragmento de un documento, unidad de recuperación."""

    chunk_id: str = Field(description="<doc_id>:<n>")
    doc_id: str = Field(description="Documento de origen")
    source_id: str = Field(description="Fuente de origen")
    text: str = Field(description="Texto del fragmento")
    section_path: list[str] = Field(
        default_factory=list, description="Encabezados que lo contienen"
    )
    page_start: int | None = Field(default=None, description="Primera página")
    page_end: int | None = Field(default=None, description="Última página")
    episodes: list[str] = Field(default_factory=list, description="Episodios del documento")
    period: tuple[int, int] | None = Field(default=None, description="Periodo del documento")
    position: int = Field(ge=0, description="Posición dentro del documento")
    strategy: str = Field(description="Fragmentador que lo produjo")
    char_count: int = Field(ge=0, description="Número de caracteres")
