"""Interfaz de línea de comandos ``memoria``."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from memoria.config import ConfigError, check_project, resolve_root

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
