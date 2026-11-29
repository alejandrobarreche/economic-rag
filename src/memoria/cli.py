"""Interfaz de línea de comandos ``memoria``."""

from __future__ import annotations

import typer
from rich.console import Console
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
