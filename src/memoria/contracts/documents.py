"""Documentos de texto y sus fragmentos."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import Field

from memoria.contracts.base import Contract


class ExtractionMethod(StrEnum):
    """Cómo se obtuvo el texto de una página."""

    text_layer = "text_layer"
    ocr = "ocr"
    vlm = "vlm"


class ChunkKind(StrEnum):
    """Tipo de fragmento."""

    text = "text"
    table = "table"


class PageSpan(Contract):
    """Tramo de caracteres de ``text_md`` que corresponde a una página."""

    page: int = Field(ge=1, description="Número de página (desde 1)")
    char_start: int = Field(ge=0, description="Primer carácter (incluido)")
    char_end: int = Field(ge=0, description="Último carácter (excluido)")
    extraction: ExtractionMethod | None = Field(
        default=None,
        description="text_layer (texto del PDF) | ocr | vlm (modelo de visión, retirable)",
    )


REPAIR_CHARS = (
    "’", "‘", "“", "”", "–", "—", "•", "…", "·", "°",
    "á", "à", "â", "ä", "é", "è", "ê", "ë", "í", "ì", "î", "ï",
    "ó", "ò", "ô", "ö", "ú", "ù", "û", "ü", "ñ", "ç",
    "Á", "É", "Í", "Ó", "Ú", "Ñ", "Ç", "ß", "€", "£",
)  # fmt: skip


class RepairMethod(StrEnum):
    """Cómo se eligió el carácter que sustituye a un ``\ufffd``."""

    llm = "llm"
    rules = "rules"


class CharRepair(Contract):
    """Sustitución de un carácter que la extracción no reconoció (``\ufffd``).

    La sustitución conserva la longitud del texto, así que ``position`` y ``page_spans``
    siguen valiendo y basta poner ``\ufffd`` en ``position`` para deshacerla.
    """

    position: int = Field(ge=0, description="Posición del carácter en text_md")
    char: str = Field(min_length=1, max_length=1, description="Carácter puesto")
    method: RepairMethod = Field(description="llm | rules")
    model: str | None = Field(default=None, description="Modelo, si method es llm")


class CharRepairRequest(Contract):
    """Lo que recibe el LLM para reparar un carácter."""

    context: str = Field(description="Texto alrededor, con el carácter marcado como ⟦?⟧")
    allowed: list[str] = Field(description="Caracteres entre los que elegir")


class CharRepairAnswer(Contract):
    """Respuesta del LLM: un único carácter de la lista permitida."""

    char: Literal[REPAIR_CHARS] = Field(description="Carácter elegido de la lista permitida")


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
    text_repairs: list[CharRepair] = Field(
        default_factory=list,
        description="Caracteres no reconocidos que se han sustituido, con método y modelo",
    )


class Chunk(Contract):
    """Fragmento de un documento, unidad de recuperación."""

    chunk_id: str = Field(description="<doc_id>:<n>")
    doc_id: str = Field(description="Documento de origen")
    source_id: str = Field(description="Fuente de origen")
    text: str = Field(description="Texto del fragmento, el que se cita")
    embed_text: str = Field(
        default="", description="Texto que se indexa: cabecera de contexto + text"
    )
    doc_title: str = Field(default="", description="Título del documento")
    kind: ChunkKind = Field(default=ChunkKind.text, description="text | table")
    language: str = Field(default="es", description="Idioma del documento")
    years_mentioned: list[int] = Field(
        default_factory=list, description="Años citados dentro del fragmento"
    )
    extraction: list[ExtractionMethod] = Field(
        default_factory=list, description="Métodos de extracción de sus páginas"
    )
    repaired_chars: int = Field(default=0, ge=0, description="Caracteres «�» reparados dentro")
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
