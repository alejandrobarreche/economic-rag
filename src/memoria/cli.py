import typer

app = typer.Typer(help="Memoria económica")


@app.callback()
def main() -> None:
    """Memoria económica."""
