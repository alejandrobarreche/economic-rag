"""Documentación generada (``memoria docs``): esquemas, inventario de fuentes y cobertura."""

from __future__ import annotations

import json
from dataclasses import dataclass
from html import escape
from itertools import groupby
from pathlib import Path

from memoria.config import Settings, load_catalog, load_sources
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


def _header(title: str) -> list[str]:
    return [
        GENERATED_NOTICE,
        "",
        '<div align="center">',
        "",
        f"# {title}",
        "",
        "[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../README.md)",
        "[![Fuentes](https://img.shields.io/badge/Fuentes-b08800?style=for-the-badge)](fuentes.md)",
        "[![Series](https://img.shields.io/badge/Series-008575?style=for-the-badge)](cobertura.md)",
        "",
        "</div>",
        "",
    ]


def write_sources(settings: Settings) -> Path:
    """Inventario desplegable con procedencia y licencia por fuente."""
    sources = load_sources(settings.root)
    lines = _header("Inventario de fuentes")
    lines += [
        "Solo se incorporan las fuentes activas del [catálogo](../config/sources.yaml). "
        "Abre cada ficha para ver su procedencia, licencia y cobertura.",
        "",
    ]
    groups = {"Series estadísticas": [], "Documentos": [], "Candidatas fuera del corpus": []}
    for source in sources:
        if source.status.value != "active":
            groups["Candidatas fuera del corpus"].append(source)
        elif source.kind.value == "dataset":
            groups["Series estadísticas"].append(source)
        else:
            groups["Documentos"].append(source)
    for title, items in groups.items():
        if not items:
            continue
        lines += [f"## {title} · {len(items)}", ""]
        for s in items:
            url = f"[Página de origen](<{s.url}>)" if s.url else "—"
            lines += [
                "<details>",
                f"<summary><b>{s.format.value.upper()}</b> · {escape(s.title)}</summary>",
                "",
                f"`{s.id}` · {s.publisher}",
                "",
                f"- {url} · `{s.origin.value}` · {_cell(s.downloaded_at)}",
                f"- **Licencia** · {_cell(s.license)}",
                f"- **Cobertura** · {_cell(_coverage_text(s))}",
            ]
            if s.notes:
                lines += ["", s.notes.strip()]
            lines += ["", "</details>", ""]
    path = settings.paths.docs / "fuentes.md"
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path


def write_coverage(settings: Settings) -> Path:
    """``docs/cobertura.md``: la tabla de ``memoria coverage``."""
    lines = _header("Cobertura de las series")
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
        names = {i.id: i.name_es for i in load_catalog(settings.root).indicators}
        lines += [
            "Abre un indicador para consultar los territorios y sus [fuentes](fuentes.md). "
            "Los años extremos pueden ocultar huecos o datos de varias fuentes para un mismo año.",
            "",
        ]
        for key, group in groupby(rows, key=lambda row: row.indicator_id):
            series = list(group)
            first = min(r.first_year for r in series)
            label = "territorio" if len(series) == 1 else "territorios"
            last = max(r.last_year for r in series)
            lines += [
                "<details>",
                f"<summary><b>{escape(names.get(key, key))}</b> · {first}–{last} "
                f"· {len(series)} {label}</summary>",
                "",
                "| Indicador | Territorio | Desde | Hasta | Observaciones | Fuentes |",
                "|---|---|---:|---:|---:|---|",
            ]
            lines += [
                f"| {r.indicator_id} | {r.territory} | {r.first_year} | {r.last_year} | "
                f"{r.n} | {r.sources} |"
                for r in series
            ]
            lines += ["", "</details>", ""]
    path = settings.paths.docs / "cobertura.md"
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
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
