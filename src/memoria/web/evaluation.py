"""Lectura de los bancos y resultados que ya guarda ``memoria eval``."""

from __future__ import annotations

import logging
import re
from collections import defaultdict

from pydantic import ValidationError

from memoria.config import Settings
from memoria.contracts import EvalRun
from memoria.contracts.evaluation import EvalArchiveBank, EvalArchiveRun
from memoria.eval.run import load_questions

_LOG = logging.getLogger(__name__)
_RUN_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{6}")


def load_saved_run(settings: Settings, run_id: str) -> EvalRun:
    """Abre una ejecución por id, dentro de ``eval/runs/``."""
    if not _RUN_ID.fullmatch(run_id):
        raise FileNotFoundError(run_id)
    path = settings.paths.eval / "runs" / f"{run_id}.json"
    run = EvalRun.model_validate_json(path.read_bytes())
    if run.run_id != run_id:
        raise FileNotFoundError(run_id)
    return run


def archive_banks(settings: Settings) -> list[EvalArchiveBank]:
    """Incluye bancos todavía sin ejecutar y ejecuciones de bancos antiguos."""
    eval_dir = settings.paths.eval
    bank_names = {
        path.stem.removeprefix("questions_") for path in eval_dir.glob("questions_*.yaml")
    }
    if (eval_dir / "questions.yaml").is_file():
        bank_names.add("")
    runs: dict[str, list[EvalArchiveRun]] = defaultdict(list)
    for path in sorted((eval_dir / "runs").glob("*.json"), reverse=True):
        try:
            run = load_saved_run(settings, path.stem)
        except (FileNotFoundError, ValidationError) as exc:
            _LOG.warning("No se pudo leer la ejecución %s: %s", path.name, type(exc).__name__)
            continue
        runs[run.bank].append(EvalArchiveRun.model_validate(run, from_attributes=True))
    return [
        EvalArchiveBank(
            bank=bank,
            questions=load_questions(settings, bank=bank) if bank in bank_names else [],
            runs=runs[bank],
        )
        for bank in sorted(bank_names | runs.keys())
    ]
