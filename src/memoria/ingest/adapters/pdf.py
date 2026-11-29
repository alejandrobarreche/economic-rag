"""Adaptador PDF con Docling (OCR para páginas escaneadas, sin LLM)."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from memoria import registry
from memoria.contracts import Document, ExtractionMethod, PageSpan, SourceFormat, SourceRecord
from memoria.ingest.adapters.base import (
    AdapterError,
    AdapterOutput,
    BaseAdapter,
    file_metadata,
)
from memoria.ingest.adapters.text import normalize_whitespace
from memoria.textutils import detect_language, short_hash

DOCLING_HINT = 'Docling no está instalado: ejecuta pip install -e ".[pdf]"'


def _converter():
    """Crea un DocumentConverter de Docling con OCR activado."""
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as exc:
        raise AdapterError(DOCLING_HINT) from exc
    options = PdfPipelineOptions(do_ocr=True)
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
    )


TEXT_LAYER_MIN_CHARS = 20


def page_extraction(path: Path) -> dict[int, ExtractionMethod]:
    """Método de extracción de cada página: ``text_layer`` si el PDF trae texto en ella
    (al menos 20 caracteres) y ``ocr`` si es solo imagen y Docling tuvo que leerla."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return {}
    pdf = pdfium.PdfDocument(path)
    methods = {}
    for i in range(len(pdf)):
        text = pdf[i].get_textpage().get_text_range()
        chars = sum(1 for c in text if not c.isspace())
        methods[i + 1] = (
            ExtractionMethod.text_layer if chars >= TEXT_LAYER_MIN_CHARS else ExtractionMethod.ocr
        )
    return methods


def annotate_extraction(doc: Document, path: Path) -> Document:
    """Añade el método de extracción a cada página de un Documento ya extraído."""
    methods = page_extraction(path)
    spans = [s.model_copy(update={"extraction": methods.get(s.page)}) for s in doc.page_spans]
    return doc.model_copy(update={"page_spans": spans})


def pages_to_document_text(
    pages: list[tuple[int, str]], methods: dict[int, ExtractionMethod] | None = None
) -> tuple[str, list[PageSpan]]:
    """Une el Markdown de cada página y registra el tramo de caracteres de cada una."""
    parts: list[str] = []
    spans: list[PageSpan] = []
    cursor = 0
    for page_no, markdown in pages:
        text = normalize_whitespace(markdown)
        if not text:
            continue
        if parts:
            parts.append("\n\n")
            cursor += 2
        spans.append(
            PageSpan(
                page=page_no,
                char_start=cursor,
                char_end=cursor + len(text),
                extraction=(methods or {}).get(page_no),
            )
        )
        parts.append(text)
        cursor += len(text)
    return "".join(parts), spans


@registry.adapters.register("pdf")
class PdfAdapter(BaseAdapter):
    """Un Documento por PDF, con el Markdown de Docling y las páginas en ``page_spans``."""

    formats: ClassVar[tuple[SourceFormat, ...]] = (SourceFormat.pdf,)
    extensions: ClassVar[dict[SourceFormat, tuple[str, ...]]] = {SourceFormat.pdf: (".pdf",)}

    def run(self, source: SourceRecord, raw_dir: Path) -> AdapterOutput:
        converter = _converter()
        documents = []
        warnings = []
        files = self.files(source, raw_dir)
        for path in files:
            result = converter.convert(path)
            doc = result.document
            n_pages = doc.num_pages()
            pages = [(p, doc.export_to_markdown(page_no=p)) for p in range(1, n_pages + 1)]
            text, spans = pages_to_document_text(pages, page_extraction(path))
            if not text:
                warnings.append(f"{source.id}/{path.name}: Docling no extrajo texto")
                continue
            meta = file_metadata(source, path)
            default_title = source.title if len(files) == 1 else path.stem
            documents.append(
                Document(
                    doc_id=f"{source.id}:{short_hash(path.name + text)}",
                    source_id=source.id,
                    title=meta.get("title", default_title),
                    text_md=text,
                    published=meta.get("published"),
                    author=meta.get("author"),
                    episodes=meta.get("episodes", []),
                    period=meta.get("period"),
                    language=detect_language(text),
                    pages=n_pages,
                    page_spans=spans,
                    extra={"file": path.name},
                )
            )
        return AdapterOutput(documents=documents, warnings=warnings)
