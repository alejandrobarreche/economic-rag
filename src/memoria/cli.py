"""Interfaz de línea de comandos ``memoria``."""

from __future__ import annotations

from pathlib import Path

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
    refresh: bool = typer.Option(
        False, "--refresh", help="Vuelve a pedir también los archivos ya descargados"
    ),
) -> None:
    """Descarga una fuente a data/raw/<id>/ con su _meta.yaml."""
    from memoria.ingest.fetch import FetchError, fetch_source

    settings = _settings()
    try:
        results = fetch_source(source, settings, force=force, refresh=refresh)
    except (FetchError, ConfigError) as exc:
        _fail(str(exc))
        return
    for result in results:
        state = (
            "ya estaba" if result.skipped else ("descargado" if result.changed else "sin cambios")
        )
        console.print(
            f"[green]{result.path}[/] ({state}, {result.bytes} bytes, sha256 {result.sha256[:12]})"
        )
        for warning in result.warnings:
            console.print(f"[yellow]Aviso:[/] {warning}")


@app.command("import")
def import_cmd(
    files: list[Path] = typer.Argument(..., help="Archivos descargados a mano"),
    source: str = typer.Option(..., "--source", help="Id de la fuente (origin: manual)"),
    force: bool = typer.Option(False, "--force", help="Sobrescribe si el archivo ha cambiado"),
) -> None:
    """Copia archivos descargados a mano a data/raw/<id>/ con su _meta.yaml."""
    from memoria.ingest.fetch import FetchError, import_files

    settings = _settings()
    try:
        results = import_files(source, settings, files, force=force)
    except (FetchError, ConfigError) as exc:
        _fail(str(exc))
        return
    for result in results:
        state = "importado" if result.changed else "sin cambios"
        console.print(f"[green]{result.path}[/] ({state}, {result.bytes} bytes)")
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
    table.add_column("«�» reparados", justify="right")
    for item in report.sources:
        table.add_row(
            item.source_id,
            str(item.documents),
            str(item.observations),
            _repaired_text(item.repaired_chars),
        )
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


def _repaired_text(by_method: dict[str, int]) -> str:
    return ", ".join(f"{n} ({method})" for method, n in sorted(by_method.items())) or "0"


@app.command()
def repair(
    source: str | None = typer.Option(None, "--source", help="Solo esta fuente"),
    overrides: list[str] | None = SetOption,
) -> None:
    """Sustituye los «�» del texto ya extraído en data/interim, sin repetir la extracción."""
    from memoria.ingest.run import repair_interim

    settings = _settings(overrides)
    try:
        summaries = repair_interim(settings, source)
    except ConfigError as exc:
        _fail(str(exc))
        return
    method = settings.ingest.text_repair
    model = f", modelo {method.model}" if method.method == "llm" else ""
    table = Table(title=f"Reparación de caracteres (método {method.method}{model})")
    table.add_column("Fuente")
    table.add_column("Documentos", justify="right")
    table.add_column("«�» reparados", justify="right")
    for item in summaries:
        table.add_row(item.source_id, str(item.documents), _repaired_text(item.repaired_chars))
    console.print(table)
    for warning in dict.fromkeys(w for s in summaries for w in s.warnings):
        console.print(f"[yellow]Aviso:[/] {warning}")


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
    follow: str | None = typer.Option(
        None, "--follow", help="Id de una traza anterior: hereda lo que la pregunta no dice"
    ),
    overrides: list[str] | None = SetOption,
) -> None:
    """Responde una pregunta mostrando las evidencias."""
    from memoria.data.store import WarehouseNotFoundError
    from memoria.indexing.embeddings import EmbedderError
    from memoria.indexing.run import IndexNotFoundError
    from memoria.llm.base import LLMError
    from memoria.pipeline.rerank import RerankerError
    from memoria.pipeline.run import TraceNotFoundError, answer_question, load_trace, trace_path

    settings = _settings(overrides)
    try:
        previous = load_trace(settings, follow) if follow else None
    except TraceNotFoundError as exc:
        _fail(str(exc))
        return
    try:
        answer, trace = answer_question(
            question, settings, evidence_only=evidence_only, follow=previous
        )
    except (
        LLMError,
        RerankerError,
        IndexNotFoundError,
        WarehouseNotFoundError,
        EmbedderError,
    ) as exc:
        _fail(str(exc))
        return
    if as_json:
        typer.echo(answer.model_dump_json(indent=2))
        return
    if trace.resolved_question and trace.resolved_question != question:
        console.print(f"[dim]Seguimiento de {trace.follows}: «{trace.resolved_question}»[/]")
    style = STATUS_STYLE.get(answer.status.value, "white")
    console.print(f"[bold {style}]Estado: {answer.status.value}[/]")
    if answer.replayed:
        console.print(
            "[bold yellow]Repetición:[/] el LLM o el reranker fallaron y se ha usado la "
            "respuesta guardada para la misma entrada (data/cache/)."
        )
    if answer.status.value == "insufficient":
        console.print(answer.markdown, markup=False, highlight=False)
    else:
        console.print(Markdown(answer.markdown))
    calls = [*trace.llm_calls, *trace.rerank_calls]
    live = sum(1 for c in calls if c.origin == "live")
    cached = len(calls) - live
    console.print(f"[dim]Llamadas a la API: {live} · desde la caché: {cached}[/]")
    if settings.pipeline.save_traces:
        console.print(f"[dim]Traza: {trace_path(settings, trace)}[/]")


@app.command()
def export(
    traces: list[Path] = typer.Option(
        ..., "--traces", help="Archivos de traza o carpetas con trazas (data/traces/)"
    ),
    out: Path = typer.Option(..., "--out", help="Excel de salida (.xlsx)"),
) -> None:
    """Escribe un Excel con una fila por respuesta (columnas en config/export.yaml)."""
    from memoria.config import load_export_config
    from memoria.export import export_traces

    settings = _settings()
    try:
        config = load_export_config(settings.root)
        result = export_traces(traces, config, out)
    except (ConfigError, FileNotFoundError) as exc:
        _fail(str(exc))
        return
    console.print(f"[green]{result.rows} respuestas[/] en {result.path}")
    for item in result.skipped:
        console.print(f"[yellow]Saltada:[/] {item}")


@app.command()
def warmup(overrides: list[str] | None = SetOption) -> None:
    """Precarga el índice, el embedder y el reranker local, y muestra cuánto tarda cada uno."""
    from memoria.indexing.embeddings import EmbedderError
    from memoria.indexing.run import IndexNotFoundError
    from memoria.pipeline.warmup import warm_up

    try:
        report = warm_up(_settings(overrides))
    except (IndexNotFoundError, EmbedderError) as exc:
        _fail(str(exc))
        return
    for name, ms in report.timings_ms.items():
        console.print(f"{name}: {ms / 1000:.1f} s")


@app.command(name="eval")
def eval_command(
    subset: str | None = typer.Option(None, "--subset", help="Solo preguntas con esta etiqueta"),
    bank: str | None = typer.Option(None, "--bank", help="Banco eval/questions_<bank>.yaml"),
    review: str | None = typer.Option(
        None, "--review", help="Solo rehace eval/runs/<run_id>.md desde las trazas (sin LLM)"
    ),
    audit: str | None = typer.Option(
        None, "--audit", help="Solo escribe eval/runs/<run_id>.xlsx para puntuar a mano (sin LLM)"
    ),
    overrides: list[str] | None = SetOption,
) -> None:
    """Banco de preguntas; añade una fila a eval/experiments.csv."""
    from memoria.eval.audit import audit_run
    from memoria.eval.review import rebuild_review
    from memoria.eval.run import run_eval

    settings = _settings(overrides)
    if audit:
        try:
            path = audit_run(settings, audit)
        except (ConfigError, FileNotFoundError, FileExistsError, ValueError) as exc:
            _fail(str(exc))
            return
        console.print(f"Excel de auditoría: {path}")
        return
    if review:
        try:
            path = rebuild_review(settings, review)
        except FileNotFoundError as exc:
            _fail(str(exc))
            return
        console.print(f"Informe para revisar: {path}")
        return
    run = run_eval(settings, subset=subset, bank=bank, overrides=overrides)
    metrics = Table(title=f"Evaluación {run.run_id} ({run.n_questions} preguntas)")
    metrics.add_column("Métrica")
    metrics.add_column("Valor", justify="right")
    for name, value in run.metrics.model_dump().items():
        metrics.add_row(name, "—" if value is None else str(value))
    console.print(metrics)
    if run.evidence_only:
        console.print("[yellow]Sin LLM: ejecutado en modo --evidence-only.[/]")
    failing = [r for r in run.results if r.status_ok is False or r.type_ok is False]
    pending = [r for r in run.results if r.status == "no_index"]
    if failing:
        table = Table(title="Preguntas que fallan")
        for col in ("Id", "Estado", "Esperado", "Tipo", "Tipo OK"):
            table.add_column(col)
        for r in failing:
            table.add_row(
                r.id, r.status, r.expected_status.value, r.plan_type or "—", str(r.type_ok)
            )
        console.print(table)
    if pending:
        console.print(f"[yellow]Sin índice:[/] {', '.join(r.id for r in pending)}")
    errors = [r for r in run.results if r.status == "error"]
    if errors:
        console.print(f"[red]Con error:[/] {', '.join(r.id for r in errors)}")
        console.print(f"[dim]{errors[0].error}[/]")
    runs = settings.paths.eval / "runs"
    console.print(f"[dim]Detalle: {runs / f'{run.run_id}.json'}[/]")
    console.print(f"[dim]Informe para revisar: {runs / f'{run.run_id}.md'}[/]")


@app.command()
def coverage(
    indicator: str | None = typer.Option(None, "--indicator", help="Solo este indicador"),
    text: bool = typer.Option(False, "--text", help="Fragmentos indexados por episodio"),
) -> None:
    """Cobertura de datos por indicador y territorio, o de texto por episodio."""
    from memoria.data.queries import coverage as coverage_rows
    from memoria.data.store import WarehouseNotFoundError, connect

    settings = _settings()
    if text:
        if indicator is not None:
            _fail("--indicator solo se aplica a la cobertura de datos.")
            return
        _text_coverage(settings)
        return
    try:
        con = connect(settings)
    except WarehouseNotFoundError:
        console.print("Sin datos ingeridos todavía (ejecuta `memoria ingest`).")
        return
    try:
        rows = coverage_rows(con, indicator)
    finally:
        con.close()
    if not rows:
        console.print("Sin datos ingeridos todavía.")
        return
    table = Table(title="Cobertura")
    for col in ("Indicador", "Territorio", "Desde", "Hasta", "Obs.", "Fuentes"):
        table.add_column(col)
    for r in rows:
        table.add_row(
            r.indicator_id, r.territory, str(r.first_year), str(r.last_year), str(r.n), r.sources
        )
    console.print(table)


def _text_coverage(settings: Settings) -> None:
    from collections import Counter

    import pyarrow.parquet as pq

    from memoria.config import index_dir, load_catalog
    from memoria.indexing.run import CHUNKS_FILE

    path = index_dir(settings) / CHUNKS_FILE
    if not path.exists():
        console.print("Sin índice de texto (ejecuta `memoria index`).")
        return
    counts: Counter[str] = Counter()
    untagged = 0
    for batch in pq.ParquetFile(path).iter_batches(columns=["episodes"]):
        for episodes in batch.column(0).to_pylist():
            counts.update(set(episodes or []))
            untagged += not episodes
    table = Table(title="Cobertura de texto por episodio (menor a mayor)")
    table.add_column("ID")
    table.add_column("Episodio")
    table.add_column("Fragmentos", justify="right")
    for ep in sorted(load_catalog(settings.root).episodes, key=lambda e: (counts[e.id], e.id)):
        table.add_row(ep.id, ep.name_es, str(counts[ep.id]))
    console.print(table)
    console.print(f"Fragmentos sin etiqueta de episodio: {untagged}")


@app.command()
def suggest(
    n: int = typer.Option(9, "--n", help="Cuántas preguntas"),
    seed: int | None = typer.Option(None, "--seed", help="Muestra al azar reproducible"),
) -> None:
    """Preguntas que el corpus puede responder, sacadas de la cobertura (sin LLM)."""
    from memoria.data.store import WarehouseNotFoundError
    from memoria.suggest import suggest_questions

    try:
        questions = suggest_questions(_settings(), n=n, seed=seed)
    except WarehouseNotFoundError:
        _fail("Sin datos ingeridos todavía (ejecuta `memoria ingest`).")
        return
    for i, q in enumerate(questions, start=1):
        console.print(f"{i}. {q.question}  [dim]({q.type.value} · {q.reason})[/]")


@app.command()
def docs() -> None:
    """Regenera docs/fuentes.md, docs/cobertura.md, docs/schemas/ y docs/diagramas/."""
    from memoria.docs_gen import generate_docs

    result = generate_docs(_settings())
    console.print(f"[green]{len(result.schemas)} esquemas[/] en {result.schemas[0].parent}")
    for path in (result.sources, result.coverage, *result.diagrams):
        console.print(f"[green]{path}[/]")


@app.command()
def diagram(overrides: list[str] | None = SetOption) -> None:
    """Imprime el diagrama Mermaid del flujo con la configuración (y los --set) dados."""
    from memoria.diagrams import flow_mermaid, llm_calls

    settings = _settings(overrides)
    typer.echo(flow_mermaid(settings), nl=False)
    typical, maximum = llm_calls(settings)
    typer.echo(f"%% Llamadas al LLM: {typical} en el caso normal, hasta {maximum} con reintentos")


@app.command()
def quality() -> None:
    """Informe de calidad por etapas: bandeja, fuentes, textos, datos, fragmentos e índice."""
    from memoria.quality.marks import marks_lines
    from memoria.quality.report import build_report

    report = build_report(_settings())
    colors = {"ok": "green", "info": "blue", "warn": "yellow", "error": "red"}
    for stage in report.stages:
        metrics = " · ".join(f"{m.label}: {m.value}" for m in stage.metrics)
        console.print(f"\n[bold]{stage.title}[/]  {metrics}")
        for c in stage.checks:
            if c.severity != "ok":
                console.print(f"  [{colors[c.severity]}]{c.severity:5}[/] {c.title}: {c.message}")
    r = report.reviews
    console.print(f"\nPáginas revisadas a mano: {r.reviewed} de {r.population}")
    for line in marks_lines(report.marks):
        console.print(line)


@app.command()
def panel(port: int = typer.Option(8765, "--port", help="Puerto local")) -> None:
    """Abre el panel de calidad en http://127.0.0.1:<puerto> (requiere el grupo web)."""
    try:
        from memoria.quality.panel import serve
    except ImportError:
        _fail('Instala la interfaz web: pip install -e ".[dev,web]"')
        return
    console.print(f"Panel de calidad en [bold]http://127.0.0.1:{port}[/] (Ctrl+C para salir)")
    serve(_settings(), port=port)


@app.command()
def web(port: int = typer.Option(8770, "--port", help="Puerto local")) -> None:
    """Abre Botín, el chat sobre el flujo RAG, en http://127.0.0.1:<puerto> (grupo web)."""
    try:
        from memoria.web.app import serve
    except ImportError:
        _fail('Instala la interfaz web: pip install -e ".[dev,web]"')
        return
    console.print(f"Botín en [bold]http://127.0.0.1:{port}[/] (Ctrl+C para salir)")
    serve(_settings(), port=port)
