"""``memoria eval``: ejecuta el banco de preguntas y registra el experimento."""

from __future__ import annotations

import csv
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from memoria.config import Settings, index_hash, load_catalog, settings_hash
from memoria.contracts import EvalQuestion, EvalQuestionResult, EvalQuestionSet, EvalRun, Trace
from memoria.data.store import WarehouseNotFoundError
from memoria.eval.metrics import ERROR, NO_INDEX, aggregate_metrics, question_result
from memoria.eval.review import save_review
from memoria.indexing.embeddings import EmbedderError
from memoria.indexing.run import IndexNotFoundError
from memoria.llm.base import LLMError
from memoria.pipeline.interpret import HeuristicInterpreter
from memoria.pipeline.rerank import RerankerError
from memoria.pipeline.run import answer_question

CSV_COLUMNS = [
    "run_id", "timestamp", "bank", "git_commit", "settings_hash", "index_hash", "overrides",
    "interpreter", "llm_provider", "llm_model", "n_questions", "status_accuracy",
    "type_accuracy", "retrieval_hit", "citation_validity", "number_verification",
    "mean_latency_s", "llm_calls", "input_tokens", "output_tokens",
    "final_citation_validity", "final_number_verification", "final_semantic_support",
    "claim_retention", "source_recall", "median_retrieval_s", "retrieval_timed",
    "median_generation_s", "generation_timed",
]  # fmt: skip


def load_questions(
    settings: Settings, subset: str | None = None, bank: str | None = None
) -> list[EvalQuestion]:
    """Preguntas de ``eval/questions.yaml`` (o ``questions_<bank>.yaml``), por etiqueta."""
    path = settings.paths.eval / (f"questions_{bank}.yaml" if bank else "questions.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    questions = EvalQuestionSet.model_validate(data).questions
    return [q for q in questions if subset is None or subset in q.tags]


def git_commit(root: Path) -> str:
    """Commit corto actual, o cadena vacía si no hay repositorio."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return ""
    return out.stdout.strip()


def run_eval(
    settings: Settings,
    *,
    subset: str | None = None,
    bank: str | None = None,
    overrides: list[str] | None = None,
) -> EvalRun:
    """Ejecuta el banco. Sin LLM (``llm.provider: none``) usa el modo solo evidencias."""
    catalog = load_catalog(settings.root)
    evidence_only = settings.llm.provider == "none"
    questions = load_questions(settings, subset, bank)
    results: list[EvalQuestionResult] = []
    traces: dict[str, Trace] = {}
    for question in questions:
        start = time.perf_counter()
        try:
            _, trace = answer_question(
                question.question, settings, evidence_only=evidence_only, catalog=catalog
            )
        except (LLMError, RerankerError, EmbedderError) as exc:
            # Cuota agotada o API caída: se anota y se sigue; la caché guarda lo ya hecho.
            results.append(
                EvalQuestionResult(
                    id=question.id,
                    question=question.question,
                    status=ERROR,
                    expected_status=question.expected_status,
                    latency_s=round(time.perf_counter() - start, 3),
                    error=f"{exc.__class__.__name__}: {exc}",
                )
            )
            continue
        except (IndexNotFoundError, WarehouseNotFoundError) as exc:
            plan = HeuristicInterpreter(settings).interpret(question.question, catalog)
            results.append(
                EvalQuestionResult(
                    id=question.id,
                    question=question.question,
                    status=NO_INDEX,
                    expected_status=question.expected_status,
                    plan_type=plan.type.value,
                    type_ok=plan.type == question.expected_type,
                    error=str(exc),
                )
            )
            continue
        if trace.answer is not None and trace.answer.fallback:
            # El respaldo sin LLM no mide el sistema: cuenta como error, igual que sin él.
            note = next((n for n in trace.notes if n.startswith("El LLM falló")), "")
            results.append(
                EvalQuestionResult(
                    id=question.id,
                    question=question.question,
                    status=ERROR,
                    expected_status=question.expected_status,
                    latency_s=round(time.perf_counter() - start, 3),
                    error=f"LLMError: {note}",
                )
            )
            continue
        results.append(question_result(question, trace, time.perf_counter() - start))
        traces[question.id] = trace

    now = datetime.now(UTC)
    run = EvalRun(
        run_id=f"{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}",
        timestamp=now.isoformat(timespec="seconds"),
        bank=bank or "",
        git_commit=git_commit(settings.root),
        settings_hash=settings_hash(settings),
        index_hash=index_hash(settings),
        overrides=list(overrides or []),
        interpreter=settings.pipeline.interpreter,
        llm_provider=settings.llm.provider,
        llm_model=settings.llm.model,
        evidence_only=evidence_only,
        n_questions=len(results),
        metrics=aggregate_metrics(results),
        results=results,
    )
    save_run(settings, run)
    save_review(settings, run, questions, traces)
    return run


def save_run(settings: Settings, run: EvalRun) -> Path:
    """Guarda el detalle en ``eval/runs/`` y añade una fila a ``eval/experiments.csv``."""
    runs_dir = settings.paths.eval / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    detail = runs_dir / f"{run.run_id}.json"
    detail.write_text(run.model_dump_json(indent=2), encoding="utf-8")

    csv_path = settings.paths.eval / "experiments.csv"
    _upgrade_header(csv_path)
    new_file = not csv_path.exists() or csv_path.stat().st_size == 0
    row = {
        **run.model_dump(include=set(CSV_COLUMNS)),
        **run.metrics.model_dump(),
        "overrides": ";".join(run.overrides),
        "llm_model": run.llm_model or "",
    }
    with csv_path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\n"
        )
        if new_file:
            writer.writeheader()
        writer.writerow({k: "" if row.get(k) is None else row[k] for k in CSV_COLUMNS})
    return detail


def _upgrade_header(csv_path: Path) -> None:
    """Si ``experiments.csv`` tiene columnas antiguas, lo reescribe con las de ahora; las
    filas anteriores dejan vacías las columnas nuevas."""
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return
    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames == CSV_COLUMNS:
            return
        rows = list(reader)
    with TemporaryDirectory(dir=csv_path.parent) as directory:
        temporary = Path(directory) / csv_path.name
        with temporary.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows({k: row.get(k) or "" for k in CSV_COLUMNS} for row in rows)
        temporary.replace(csv_path)
