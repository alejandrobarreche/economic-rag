"""``memoria eval --audit``: Excel para puntuar una evaluación."""

from __future__ import annotations

import shutil
from pathlib import Path

from openpyxl import load_workbook
from typer.testing import CliRunner

from memoria.cli import app
from memoria.config import get_settings
from memoria.eval.run import run_eval


def test_audit_workbook(project_root: Path, tmp_path: Path) -> None:
    root = tmp_path / "copia"
    shutil.copytree(project_root, root, ignore=shutil.ignore_patterns("traces"))
    run = run_eval(get_settings(["pipeline.save_traces=true"], root=root), subset="trampa")
    command = ["eval", "--audit", run.run_id]
    env = {"MEMORIA_ROOT": str(root)}

    result = CliRunner().invoke(app, command, env=env)
    assert result.exit_code == 0, result.output

    out = root / "eval" / "runs" / f"{run.run_id}.xlsx"
    ws = load_workbook(out)["Auditoría"]
    header = [c.value for c in ws[1]]
    rows = [dict(zip(header, (c.value for c in row), strict=True)) for row in ws.iter_rows(2)]
    assert [r["ID"] for r in rows] == [r.id for r in run.results]
    assert all(r["Respuesta obtenida"] for r in rows)
    for blank in ("Respuesta esperada", "Corrección (0–2)", "Fidelidad (0–2)", "Observaciones"):
        assert all(r[blank] is None for r in rows)
    [validation] = ws.data_validations.dataValidation
    assert validation.formula1 == '"0,1,2"' and len(validation.sqref.ranges) == 3

    # Puede llevar ya puntuaciones a mano: nunca se sobrescribe.
    before = out.read_bytes()
    assert CliRunner().invoke(app, command, env=env).exit_code != 0
    assert out.read_bytes() == before
