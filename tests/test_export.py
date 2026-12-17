"""``memoria export``: trazas sintéticas → Excel con una fila por respuesta."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

from openpyxl import load_workbook
from typer.testing import CliRunner

from memoria.cli import app
from memoria.config import load_export_config
from memoria.constants import ABSTENTION_MESSAGE
from memoria.contracts import (
    Answer,
    AnswerSection,
    AnswerStatus,
    AnswerTable,
    Citation,
    ExportColumn,
    ExportConfig,
    ExportField,
    SourceRef,
    Trace,
)
from memoria.export import export_traces


def _trace(trace_id: str, minute: int, answer: Answer | None) -> Trace:
    return Trace(
        trace_id=trace_id,
        created_at=datetime(2026, 12, 14, 10, minute, tzinfo=UTC),
        question=answer.question if answer else "¿?",
        settings_hash="s",
        index_hash="i",
        answer=answer,
    )


def _complete() -> Answer:
    return Answer(
        question="¿Qué se acordó en Bretton Woods?",
        status=AnswerStatus.complete,
        sections=[
            AnswerSection(id="context", title="Contexto", paragraphs=["Se creó el FMI [E1]."]),
            AnswerSection(id="causes", title="Causas", paragraphs=[]),
        ],
        tables=[AnswerTable(title="T", columns=["a"], rows=[["1"]])],
        sources=[
            SourceRef(
                evidence_id="E1",
                citation=Citation(
                    source_id="s1",
                    title="Acta final",
                    publisher="Naciones Unidas",
                    url="https://example.org/acta.pdf",
                    downloaded_at=date(2026, 11, 2),
                    page_start=3,
                    page_end=4,
                ),
            ),
            SourceRef(
                evidence_id="E2",
                citation=Citation(
                    source_id="s2", title="WEO", publisher="FMI", series_code="NGDP_RPCH"
                ),
            ),
        ],
        markdown="## Contexto\n\nSe creó el FMI [E1].\n\n## Tablas de datos\n\n| a |",
        trace_id="aaaa1111",
    )


def _abstention() -> Answer:
    return Answer(
        question="¿Cuál fue el PIB de la Atlántida en 1950?",
        status=AnswerStatus.insufficient,
        unknowns=["La Atlántida no está entre los territorios disponibles."],
        markdown=f"{ABSTENTION_MESSAGE}\nLa Atlántida no está entre los territorios disponibles.",
        trace_id="bbbb2222",
    )


def _write(folder: Path, trace: Trace) -> Path:
    path = folder / f"{trace.trace_id}.json"
    path.write_text(trace.model_dump_json(), encoding="utf-8")
    return path


def test_export_writes_one_row_per_answer(tmp_path: Path) -> None:
    folder = tmp_path / "traces"
    folder.mkdir()
    _write(folder, _trace("bbbb2222", 5, _abstention()))
    _write(folder, _trace("aaaa1111", 1, _complete()))
    _write(folder, _trace("cccc3333", 9, None))
    out = tmp_path / "respuestas.xlsx"

    result = export_traces([folder], load_export_config(), out)

    assert result.rows == 2
    assert result.skipped == ["cccc3333.json: la traza no tiene respuesta"]
    ws = load_workbook(out)["Respuestas"]
    header = [c.value for c in ws[1]]
    assert header == [
        "Nº", "Pregunta", "Estado", "Respuesta", "Lo que no se puede afirmar", "Referencias",
        "Traza",
    ]  # fmt: skip
    first = [c.value for c in ws[2]]
    assert first[0] == 1
    assert first[1] == "¿Qué se acordó en Bretton Woods?"
    assert first[2] == "complete"
    assert first[3] == "## Contexto\n\nSe creó el FMI [E1]."
    assert "Tablas" not in first[3]
    assert first[4] is None
    assert first[5] == (
        "[E1] Acta final. Naciones Unidas. pp. 3–4. https://example.org/acta.pdf. "
        "Descargado el 2026-11-02.\n[E2] WEO. FMI. Serie NGDP_RPCH."
    )
    assert first[6] == "aaaa1111"
    second = [c.value for c in ws[3]]
    assert second[0] == 2
    assert second[2] == "insufficient"
    assert second[3] == ABSTENTION_MESSAGE
    assert second[4] == "La Atlántida no está entre los territorios disponibles."
    assert second[5] is None


def test_export_columns_come_from_config(tmp_path: Path) -> None:
    folder = tmp_path / "t"
    folder.mkdir()
    path = _write(folder, _trace("aaaa1111", 1, _complete()))
    config = ExportConfig(
        sheet="Plantilla",
        header_row=False,
        list_separator=" | ",
        columns=[
            ExportColumn(header="Id", field=ExportField.trace_id),
            ExportColumn(header="Refs", field=ExportField.references),
        ],
    )
    out = tmp_path / "o.xlsx"
    export_traces([path], config, out)
    ws = load_workbook(out)["Plantilla"]
    row = [c.value for c in ws[1]]
    assert row[0] == "aaaa1111"
    assert " | [E2]" in row[1]


def test_export_drops_control_characters(tmp_path: Path) -> None:
    answer = _complete()
    answer.sections[0].paragraphs = ["Se creó\x02 el FMI."]
    path = _write(tmp_path, _trace("aaaa1111", 1, answer))
    out = tmp_path / "o.xlsx"
    export_traces([path], load_export_config(), out)
    assert load_workbook(out).active["D2"].value == "## Contexto\n\nSe creó el FMI."


def test_export_cli(project_root: Path, tmp_path: Path) -> None:
    folder = tmp_path / "t"
    folder.mkdir()
    _write(folder, _trace("bbbb2222", 5, _abstention()))
    out = tmp_path / "x.xlsx"
    result = CliRunner().invoke(
        app,
        ["export", "--traces", str(folder), "--out", str(out)],
        env={"MEMORIA_ROOT": str(project_root)},
    )
    assert result.exit_code == 0, result.output
    assert "1 respuestas" in result.output
    assert out.is_file()
