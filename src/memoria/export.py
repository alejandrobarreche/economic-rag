"""``memoria export``: una fila por respuesta en un Excel, leída de las trazas.

Las columnas, su orden y la hoja salen de ``config/export.yaml``; el código solo sabe
calcular cada dato (``ExportField``) a partir de una :class:`Trace`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from memoria.constants import ABSTENTION_MESSAGE
from memoria.contracts import (
    Answer,
    AnswerStatus,
    Citation,
    ExportConfig,
    ExportField,
    SourceRef,
    Trace,
)


@dataclass
class ExportResult:
    """Lo que se ha escrito y lo que se ha saltado."""

    path: Path
    rows: int
    skipped: list[str] = field(default_factory=list)


def trace_files(paths: Iterable[Path]) -> list[Path]:
    """Archivos ``*.json`` de trazas: los dados y los de las carpetas dadas, en orden."""
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found += sorted(path.glob("*.json"))
        elif path.is_file():
            found.append(path)
        else:
            raise FileNotFoundError(f"No existe {path}")
    return list(dict.fromkeys(found))


def load_traces(files: Iterable[Path]) -> tuple[list[Trace], list[str]]:
    """Trazas con respuesta, ordenadas por fecha; y los archivos saltados con su motivo."""
    traces: list[Trace] = []
    skipped: list[str] = []
    for path in files:
        try:
            trace = Trace.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            skipped.append(f"{path.name}: no es una traza válida ({exc.__class__.__name__})")
            continue
        if trace.answer is None:
            skipped.append(f"{path.name}: la traza no tiene respuesta")
            continue
        traces.append(trace)
    return sorted(traces, key=lambda t: t.created_at), skipped


def answer_text(answer: Answer) -> str:
    """Texto de la respuesta en Markdown, sin tablas, fuentes ni huecos.

    En una abstención es exactamente ``ABSTENTION_MESSAGE``; el motivo va en la columna
    de lo que no se puede afirmar.
    """
    if answer.status == AnswerStatus.insufficient:
        return ABSTENTION_MESSAGE
    return "\n\n".join(
        f"## {s.title}\n\n" + "\n\n".join(s.paragraphs) for s in answer.sections if s.paragraphs
    )


def _pages(citation: Citation) -> str | None:
    if citation.page_start is None:
        return None
    if citation.page_end in (None, citation.page_start):
        return f"p. {citation.page_start}"
    return f"pp. {citation.page_start}–{citation.page_end}"


def reference_text(ref: SourceRef) -> str:
    """«[E1] Título. Editor. pp. 3–4 (o serie X). URL. Descargado el AAAA-MM-DD.»"""
    c = ref.citation
    parts = [c.title, c.publisher, _pages(c), f"Serie {c.series_code}" if c.series_code else None]
    parts += [c.url, f"Descargado el {c.downloaded_at.isoformat()}" if c.downloaded_at else None]
    return f"[{ref.evidence_id}] " + ". ".join(p for p in parts if p) + "."


def field_value(trace: Trace, number: int, name: ExportField, separator: str) -> str | int:
    """Valor de una celda."""
    answer = trace.answer
    assert answer is not None
    match name:
        case ExportField.number:
            return number
        case ExportField.question:
            return answer.question
        case ExportField.status:
            return answer.status.value
        case ExportField.answer:
            return answer_text(answer)
        case ExportField.unknowns:
            return separator.join(answer.unknowns)
        case ExportField.references:
            return separator.join(reference_text(s) for s in answer.sources)
        case ExportField.trace_id:
            return trace.trace_id
        case ExportField.created_at:
            return trace.created_at.strftime("%Y-%m-%d %H:%M:%S")


def clean_cell[T](value: T) -> T | str:
    """Quita los caracteres de control que deja algún PDF: Excel no los admite."""
    return ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value


def format_sheet(ws: Worksheet, widths: list[int], *, header_row: bool) -> None:
    """Cabecera en negrita, anchos de columna y texto ajustado."""
    if header_row:
        for cell in ws[1]:
            cell.font = Font(bold=True)
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def write_workbook(traces: list[Trace], config: ExportConfig, out: Path) -> int:
    """Escribe el Excel y devuelve el número de filas de respuestas."""
    wb = Workbook()
    ws = wb.active
    ws.title = config.sheet
    if config.header_row:
        ws.append([c.header for c in config.columns])
    for number, trace in enumerate(traces, start=1):
        ws.append(
            [
                clean_cell(field_value(trace, number, c.field, config.list_separator))
                for c in config.columns
            ]
        )
    format_sheet(ws, [c.width for c in config.columns], header_row=config.header_row)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return len(traces)


def export_traces(paths: Iterable[Path], config: ExportConfig, out: Path) -> ExportResult:
    """Trazas (archivos o carpetas) → Excel con una fila por respuesta."""
    traces, skipped = load_traces(trace_files(paths))
    rows = write_workbook(traces, config, out)
    return ExportResult(path=out, rows=rows, skipped=skipped)
