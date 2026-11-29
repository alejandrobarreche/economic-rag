"""Interfaz de línea de comandos ``memoria``."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from memoria.config import ConfigError, Settings, check_project, get_settings, resolve_root

app = typer.Typer(
    help="Memoria económica: asistente RAG de historia económica.", no_args_is_help=True
)
console = Console()


@app.callback()
def main() -> None:
    """Memoria económica: asistente RAG de historia económica (1900–hoy)."""


def _fail(message: str) -> None:
    console.print(f"[bold red]Error:[/] {message}")
    raise typer.Exit(code=1)


@app.command()
def check() -> None:
    """Valida settings.yaml y todos los catálogos de config/."""
    try:
        root = resolve_root()
        problems = check_project(root)
    except ConfigError as exc:
        _fail(str(exc))
        return
    if not problems:
        console.print(f"[green]Configuración válida[/] ({root / 'config'})")
        return
    table = Table(title="Errores de configuración")
    table.add_column("Archivo")
    table.add_column("Campo")
    table.add_column("Error")
    for problem in problems:
        table.add_row(problem.file, problem.field, problem.message)
    console.print(table)
    raise typer.Exit(code=1)


SetOption = typer.Option(None, "--set", help="Sobrescribe la configuración: clave.anidada=valor")


def _settings(overrides: list[str] | None = None) -> Settings:
    try:
        return get_settings(overrides or None)
    except ConfigError as exc:
        _fail(str(exc))
        raise


@app.command()
def fetch(
    source: str = typer.Option(..., "--source", help="Id de la fuente"),
    force: bool = typer.Option(False, "--force", help="Sobrescribe si el archivo ha cambiado"),
) -> None:
    """Descarga una fuente a data/raw/<id>/ con su _meta.yaml."""
    from memoria.ingest.fetch import FetchError, fetch_source

    settings = _settings()
    try:
        result = fetch_source(source, settings, force=force)
    except (FetchError, ConfigError) as exc:
        _fail(str(exc))
        return
    state = "descargado" if result.changed else "sin cambios"
    console.print(
        f"[green]{result.path}[/] ({state}, {result.bytes} bytes, sha256 {result.sha256[:12]})"
    )
    for warning in result.warnings:
        console.print(f"[yellow]Aviso:[/] {warning}")


def _run_ingest(settings: Settings, source: str | None) -> None:
    from memoria.ingest.adapters.base import AdapterError
    from memoria.ingest.run import ingest

    try:
        report = ingest(settings, source)
    except (AdapterError, ConfigError) as exc:
        _fail(str(exc))
        return
    table = Table(title="Ingesta")
    table.add_column("Fuente")
    table.add_column("Documentos", justify="right")
    table.add_column("Observaciones", justify="right")
    for item in report.sources:
        table.add_row(item.source_id, str(item.documents), str(item.observations))
    console.print(table)
    for warning in report.warnings + [w for s in report.sources for w in s.warnings]:
        console.print(f"[yellow]Aviso:[/] {warning}")
    console.print(f"Almacén: {settings.paths.warehouse}")


@app.command(name="ingest")
def ingest_command(
    source: str | None = typer.Option(None, "--source", help="Solo esta fuente"),
) -> None:
    """data/raw → data/interim + data/warehouse.duckdb."""
    _run_ingest(_settings(), source)


def _run_index(settings: Settings, force: bool) -> None:
    from memoria.indexing.embeddings import EmbedderError
    from memoria.indexing.run import build_index

    try:
        result = build_index(settings, force=force)
    except EmbedderError as exc:
        _fail(str(exc))
        return
    if result.skipped:
        console.print(f"Índice al día: {result.path} ({result.n_chunks} fragmentos). Usa --force.")
    else:
        console.print(f"[green]Índice creado[/] en {result.path} ({result.n_chunks} fragmentos)")


@app.command()
def index(
    force: bool = typer.Option(False, "--force", help="Reconstruye aunque no haya cambios"),
    overrides: list[str] | None = SetOption,
) -> None:
    """Fragmentos, embeddings, Qdrant y BM25 en data/index/<hash>/."""
    _run_index(_settings(overrides), force)


@app.command()
def build(
    source: str | None = typer.Option(None, "--source", help="Solo esta fuente"),
    force: bool = typer.Option(False, "--force", help="Reconstruye el índice"),
    overrides: list[str] | None = SetOption,
) -> None:
    """ingest + index."""
    settings = _settings(overrides)
    _run_ingest(settings, source)
    _run_index(settings, force)


STATUS_STYLE = {
    "complete": "green",
    "partial": "yellow",
    "insufficient": "red",
    "evidence_only": "cyan",
}


@app.command()
def ask(
    question: str = typer.Argument(..., help="Pregunta en español"),
    evidence_only: bool = typer.Option(False, "--evidence-only", help="Solo evidencias, sin LLM"),
    as_json: bool = typer.Option(False, "--json", help="Imprime el Answer completo en JSON"),
    overrides: list[str] | None = SetOption,
) -> None:
    """Responde una pregunta mostrando las evidencias."""
    from memoria.data.store import WarehouseNotFoundError
    from memoria.indexing.embeddings import EmbedderError
    from memoria.indexing.run import IndexNotFoundError
    from memoria.llm.base import LLMError
    from memoria.pipeline.run import answer_question, trace_path

    settings = _settings(overrides)
    try:
        answer, trace = answer_question(question, settings, evidence_only=evidence_only)
    except (LLMError, IndexNotFoundError, WarehouseNotFoundError, EmbedderError) as exc:
        _fail(str(exc))
        return
    if as_json:
        typer.echo(answer.model_dump_json(indent=2))
        return
    style = STATUS_STYLE.get(answer.status.value, "white")
    console.print(f"[bold {style}]Estado: {answer.status.value}[/]")
    console.print(Markdown(answer.markdown))
    if settings.pipeline.save_traces:
        console.print(f"[dim]Traza: {trace_path(settings, trace)}[/]")
