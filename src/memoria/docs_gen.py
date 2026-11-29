"""Documentación generada (``memoria docs``): esquemas, inventario de fuentes y cobertura."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from memoria.config import Settings, load_sources
from memoria.contracts import PUBLIC_MODELS, SourceRecord
from memoria.data.queries import coverage
from memoria.data.store import WarehouseNotFoundError, connect
from memoria.diagrams import flow_markdown, flow_mermaid

GENERATED_NOTICE = "Archivo generado por `memoria docs`; no editar a mano."


@dataclass
class DocsResult:
    """Archivos escritos."""

    schemas: list[Path]
    sources: Path
    coverage: Path
    diagrams: list[Path]


def _cell(value: object) -> str:
    text = "—" if value in (None, "", []) else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def write_schemas(settings: Settings) -> list[Path]:
    """Un JSON Schema por contrato público en ``docs/schemas/``."""
    target = settings.paths.docs / "schemas"
    target.mkdir(parents=True, exist_ok=True)
    written = []
    names = {model.__name__ for model in PUBLIC_MODELS}
    for stale in target.glob("*.json"):
        if stale.stem not in names:
            stale.unlink()
    for model in PUBLIC_MODELS:
        schema = {"$comment": GENERATED_NOTICE, **model.model_json_schema()}
        path = target / f"{model.__name__}.json"
        path.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    return written


def _coverage_text(source: SourceRecord) -> str:
    parts = []
    if source.coverage.period:
        parts.append(f"{source.coverage.period[0]}–{source.coverage.period[1]}")
    if source.coverage.territories:
        parts.append(", ".join(source.coverage.territories))
    if source.coverage.episodes:
        parts.append(", ".join(source.coverage.episodes))
    return "; ".join(parts)


def write_sources(settings: Settings) -> Path:
    """``docs/fuentes.md`` desde ``config/sources.yaml``."""
    sources = load_sources(settings.root)
    lines = [
        GENERATED_NOTICE,
        "",
        "# Inventario de fuentes",
        "",
        "Fuente de verdad: `config/sources.yaml`. Solo se ingieren las fuentes `active`.",
        "",
        "| Id | Título | Editor | Formato | Origen | URL | Licencia | Descarga | Cobertura "
        "| Estado |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in sources:
        row = [
            f"`{s.id}`", s.title, s.publisher, s.format.value, s.origin.value, s.url, s.license,
            s.downloaded_at, _coverage_text(s), s.status.value,
        ]  # fmt: skip
        lines.append("| " + " | ".join(_cell(v) for v in row) + " |")
    notes = [s for s in sources if s.notes]
    if notes:
        lines += ["", "## Notas", ""]
        lines += [f"- `{s.id}`: {s.notes}" for s in notes]
    path = settings.paths.docs / "fuentes.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_coverage(settings: Settings) -> Path:
    """``docs/cobertura.md``: la tabla de ``memoria coverage``."""
    lines = [GENERATED_NOTICE, "", "# Cobertura de datos", ""]
    rows = []
    try:
        con = connect(settings)
    except WarehouseNotFoundError:
        con = None
    if con is not None:
        try:
            rows = coverage(con)
        finally:
            con.close()
    if not rows:
        lines.append("Sin datos ingeridos todavía.")
    else:
        lines += [
            "| Indicador | Territorio | Desde | Hasta | Observaciones | Fuentes |",
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {r.indicator_id} | {r.territory} | {r.first_year} | {r.last_year} | {r.n} | "
            f"{r.sources} |"
            for r in rows
        ]
    path = settings.paths.docs / "cobertura.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_diagrams(settings: Settings) -> list[Path]:
    """``docs/diagramas/flujo-respuesta.md`` y ``.mmd`` con la configuración actual."""
    target = settings.paths.docs / "diagramas"
    target.mkdir(parents=True, exist_ok=True)
    md = target / "flujo-respuesta.md"
    md.write_text(flow_markdown(settings, GENERATED_NOTICE), encoding="utf-8")
    mmd = target / "flujo-respuesta.mmd"
    mmd.write_text(f"%% {GENERATED_NOTICE}\n{flow_mermaid(settings)}", encoding="utf-8")
    return [md, mmd]


def generate_docs(settings: Settings) -> DocsResult:
    """Regenera toda la documentación generada."""
    return DocsResult(
        schemas=write_schemas(settings),
        sources=write_sources(settings),
        coverage=write_coverage(settings),
        diagrams=write_diagrams(settings),
    )
