"""CLI con CliRunner: check, ask --evidence-only --json, docs y coverage."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from memoria.cli import app
from memoria.constants import ABSTENTION_MESSAGE
from memoria.docs_gen import GENERATED_NOTICE

runner = CliRunner()


@pytest.fixture
def project_copy(project_root: Path, tmp_path: Path) -> Path:
    target = tmp_path / "copia"
    shutil.copytree(project_root, target, ignore=shutil.ignore_patterns("traces"))
    return target


def _env(root: Path) -> dict[str, str]:
    return {"MEMORIA_ROOT": str(root)}


def test_check_ok(project_copy: Path) -> None:
    result = runner.invoke(app, ["check"], env=_env(project_copy))
    assert result.exit_code == 0, result.output
    assert "Configuración válida" in result.output


def test_check_fails_with_exit_code(project_copy: Path) -> None:
    path = project_copy / "config" / "indicators.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("measure: level", "measure: nivel", 1))
    result = runner.invoke(app, ["check"], env=_env(project_copy))
    assert result.exit_code == 1
    assert "indicators.yaml" in result.output


def test_ask_evidence_only_json(project_copy: Path) -> None:
    result = runner.invoke(
        app,
        ["ask", "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?", "--evidence-only",
         "--json", "--set", "pipeline.save_traces=false"],
        env=_env(project_copy),
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    answer = json.loads(result.output)
    assert answer["status"] == "evidence_only"
    assert answer["tables"][0]["rows"][0][2] == "2008"


def test_ask_trap_prints_abstention(project_copy: Path) -> None:
    result = runner.invoke(
        app, ["ask", "¿Cuál fue la inflación en España en 1850?", "--json"], env=_env(project_copy)
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["markdown"].startswith(ABSTENTION_MESSAGE)


def test_ask_without_llm_fails_cleanly(project_copy: Path) -> None:
    result = runner.invoke(
        app, ["ask", "¿Qué pasó?", "--set", "llm.provider=none"], env=_env(project_copy)
    )
    assert result.exit_code == 1
    assert "--evidence-only" in result.output


def test_unknown_override_fails(project_copy: Path) -> None:
    result = runner.invoke(app, ["index", "--set", "nada.de.nada=1"], env=_env(project_copy))
    assert result.exit_code == 1
    assert "inexistente" in result.output


def test_docs(project_copy: Path) -> None:
    result = runner.invoke(app, ["docs"], env=_env(project_copy))
    assert result.exit_code == 0, result.output
    docs = project_copy / "docs"
    schema = json.loads((docs / "schemas" / "Answer.json").read_text(encoding="utf-8"))
    assert schema["$comment"] == GENERATED_NOTICE
    sources = (docs / "fuentes.md").read_text(encoding="utf-8")
    assert sources.startswith(GENERATED_NOTICE) and "`fx_gdp`" in sources
    coverage = (docs / "cobertura.md").read_text(encoding="utf-8")
    assert "| unemployment_rate | ESP | 2005 | 2016 | 12 |" in coverage


def test_docs_diagram_follows_settings(project_copy: Path) -> None:
    runner.invoke(app, ["docs"], env=_env(project_copy))
    page = (project_copy / "docs" / "diagramas" / "flujo-respuesta.md").read_text()
    assert page.startswith(GENERATED_NOTICE)
    assert "class VS llm" in page and "class IL off" in page
    assert "**2** en el caso normal" in page
    assert (project_copy / "docs" / "diagramas" / "flujo-respuesta.mmd").exists()


def test_diagram_command_with_override(project_copy: Path) -> None:
    result = runner.invoke(
        app, ["diagram", "--set", "pipeline.semantic_check=false"], env=_env(project_copy)
    )
    assert result.exit_code == 0, result.output
    assert result.output.startswith("flowchart TD")
    assert "class VS off" in result.output
    assert "apagado: pipeline.semantic_check: false" in result.output
    assert "1 en el caso normal, hasta 2" in result.output


def test_docs_without_data(fresh_project: Path) -> None:
    result = runner.invoke(app, ["docs"], env=_env(fresh_project))
    assert result.exit_code == 0, result.output
    assert "Sin datos ingeridos todavía." in (fresh_project / "docs" / "cobertura.md").read_text()


def test_coverage_without_data(fresh_project: Path) -> None:
    result = runner.invoke(app, ["coverage"], env=_env(fresh_project))
    assert result.exit_code == 0
    assert "Sin datos ingeridos todavía" in result.output


def test_ask_abstention_keeps_two_lines(project_copy: Path) -> None:
    result = runner.invoke(
        app, ["ask", "¿Cuál fue la inflación en España en 1850?"], env=_env(project_copy)
    )
    assert result.exit_code == 0
    assert f"{ABSTENTION_MESSAGE}\n" in result.output


def test_coverage_command(project_copy: Path) -> None:
    result = runner.invoke(app, ["coverage", "--indicator", "gdp_real"], env=_env(project_copy))
    assert result.exit_code == 0, result.output
    assert "fx_gdp_alt" in result.output and "unemployment_rate" not in result.output


def test_text_coverage_includes_episodes_without_fragments(project_copy: Path) -> None:
    result = runner.invoke(
        app, ["coverage", "--text"], env={**_env(project_copy), "COLUMNS": "160"}
    )
    assert result.exit_code == 0, result.output
    empty = next(line for line in result.output.splitlines() if "great_depression" in line)
    covered = next(line for line in result.output.splitlines() if "bretton_woods_postwar" in line)
    assert int(empty.split("│")[-2]) == 0
    assert int(covered.split("│")[-2]) > 0


def test_build_and_ingest_commands(fresh_project: Path) -> None:
    result = runner.invoke(app, ["build"], env=_env(fresh_project))
    assert result.exit_code == 0, result.output
    assert "Índice creado" in result.output
    again = runner.invoke(app, ["index"], env=_env(fresh_project))
    assert "Índice al día" in again.output
