"""Excel de auditoría de una evaluación (``memoria eval --audit <run_id>``).

Una fila por pregunta con lo esperado, lo recuperado y la respuesta, y las puntuaciones en
blanco. Sale del detalle guardado y de las trazas: no llama al LLM.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from memoria.config import Settings, load_audit_config
from memoria.contracts import (
    AuditConfig,
    AuditField,
    EvalQuestion,
    EvalQuestionResult,
    EvalRun,
    Trace,
)
from memoria.eval.metrics import retrieved_sources, source_recall
from memoria.eval.review import load_run
from memoria.export import clean_cell, format_sheet

SCORE_FIELDS = (AuditField.correctness, AuditField.fidelity, AuditField.completeness)


def audit_value(
    name: AuditField,
    question: EvalQuestion,
    result: EvalQuestionResult,
    trace: Trace | None,
    separator: str,
) -> str | float | None:
    """Valor de una celda; ``None`` en lo que rellena quien evalúa o no se conoce."""
    match name:
        case AuditField.id:
            return result.id
        case AuditField.question:
            return result.question
        case AuditField.type:
            return question.expected_type.value
        case AuditField.expected_status:
            return result.expected_status.value
        case AuditField.bank_notes:
            return question.notes or None
        case AuditField.expected_sources:
            return separator.join(question.expected_sources) or None
        case AuditField.retrieved_sources:
            return separator.join(sorted(retrieved_sources(trace))) or None if trace else None
        case AuditField.source_recall:
            return source_recall(question, trace) if trace else result.source_recall
        case AuditField.status:
            return result.status
        case AuditField.answer:
            return result.answer or result.error
        case AuditField.trace_id:
            return result.trace_id
        case _:
            return None


def write_audit(
    run: EvalRun,
    questions: list[EvalQuestion],
    traces: dict[str, Trace],
    config: AuditConfig,
    out: Path,
) -> None:
    """Escribe el Excel. No sobrescribe: el archivo puede llevar puntuaciones a mano."""
    if out.exists():
        raise FileExistsError(f"Ya existe {out}; muévelo o bórralo si quieres rehacerlo")
    by_id = {q.id: q for q in questions}
    missing = [r.id for r in run.results if r.id not in by_id]
    if missing:
        raise ValueError(f"Preguntas que ya no están en el banco: {', '.join(missing)}")
    wb = Workbook()
    ws = wb.active
    ws.title = config.sheet
    ws.append([c.header for c in config.columns])
    for result in run.results:
        trace = traces.get(result.id)
        ws.append(
            [
                clean_cell(
                    audit_value(c.field, by_id[result.id], result, trace, config.list_separator)
                )
                for c in config.columns
            ]
        )
    format_sheet(ws, [c.width for c in config.columns], header_row=True)
    ws.freeze_panes = "A2"
    if run.results:
        scores = DataValidation(
            type="list",
            formula1='"0,1,2"',
            allow_blank=True,
            showErrorMessage=True,
            errorTitle="Puntuación",
            error="Usa 0 (incorrecto o ausente), 1 (parcial) o 2 (correcto).",
        )
        ws.add_data_validation(scores)
        for i, column in enumerate(config.columns, start=1):
            if column.field in SCORE_FIELDS:
                letter = get_column_letter(i)
                scores.add(f"{letter}2:{letter}{ws.max_row}")
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)


def audit_run(settings: Settings, run_id: str) -> Path:
    """Escribe ``eval/runs/<run_id>.xlsx`` desde el detalle y las trazas guardadas."""
    run, questions, traces = load_run(settings, run_id)
    out = settings.paths.eval / "runs" / f"{run_id}.xlsx"
    write_audit(run, questions, traces, load_audit_config(settings.root), out)
    return out
