"""Recuperación de datos: plantillas SQL de ``data/queries.py``, estadísticas y conflictos.

Nunca se escribe SQL libre: las funciones reciben ids del catálogo validados.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

import duckdb

from memoria.config import Settings
from memoria.contracts import (
    Catalog,
    Citation,
    DataRow,
    Evidence,
    EvidenceKind,
    SourceRecord,
    SubQuestion,
    normalize_text,
)
from memoria.data import queries
from memoria.data.stats import compute_series_stats
from memoria.pipeline.render import format_number

LOCAL_CURRENCY_RE = re.compile(r"\bmoneda (?:local|nacional)\b")


@dataclass
class DataEvidenceResult:
    """Evidencias de datos de una subpregunta y notas de lo que no se encontró."""

    evidences: list[Evidence] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def citation_for(source: SourceRecord | None, source_id: str, series_codes: list[str]) -> Citation:
    """Cita de una fuente de datos."""
    return Citation(
        source_id=source_id,
        title=source.title if source else source_id,
        publisher=source.publisher if source else "",
        category=source.category if source else None,
        url=source.url if source else None,
        downloaded_at=source.downloaded_at if source else None,
        series_code=", ".join(sorted(set(series_codes))) or None,
    )


def collect_data_evidence(
    sq: SubQuestion,
    con: duckdb.DuckDBPyConnection,
    catalog: Catalog,
    sources: dict[str, SourceRecord],
    settings: Settings,
) -> DataEvidenceResult:
    """Una evidencia por indicador y fuente, con filas, estadísticas, conflictos y SQL."""
    start, end = sq.period if sq.period else (None, None)
    result = DataEvidenceResult()
    for indicator in sq.indicators:
        query_results: list[queries.QueryResult] = []
        plain = [t for t in sq.territories if not catalog.territory(t).is_aggregate]
        if plain:
            query_results.append(queries.series(con, [indicator], plain, start, end))
        for code in (t for t in sq.territories if catalog.territory(t).is_aggregate):
            agg = queries.aggregate(con, catalog, indicator, code, start, end)
            query_results.append(agg)
            if not agg.rows and agg.note:
                result.notes.append(agg.note)
            elif agg.gap:
                result.notes.append(agg.gap)

        all_rows = [r.row for qr in query_results for r in qr.rows]
        conflicts = queries.detect_conflicts(all_rows, settings.retrieval.conflicts.rel_tolerance)
        by_source: dict[str, list[queries.SeriesRow]] = defaultdict(list)
        for qr in query_results:
            for r in qr.rows:
                by_source[r.row.source_id].append(r)
        for source_id, series_rows in sorted(by_source.items()):
            rows = [r.row for r in series_rows]
            used = [
                qr for qr in query_results if any(r.row.source_id == source_id for r in qr.rows)
            ]
            by_territory: dict[str, list] = defaultdict(list)
            for row in rows:
                by_territory[row.territory].append(row)
            expanded = [t for code in sq.territories for t in catalog.expand(code)]
            stats = [
                compute_series_stats(by_territory[t], sq.period)
                for t in dict.fromkeys(expanded)
                if t in by_territory
            ]
            years = [int(r.period[:4]) for r in rows]
            notes = [qr.note for qr in used if qr.note]
            result.evidences.append(
                Evidence(
                    evidence_id="E?",
                    kind=EvidenceKind.data,
                    subquestion_ids=[sq.id],
                    citation=citation_for(
                        sources.get(source_id), source_id, [r.series_code for r in series_rows]
                    ),
                    period=(min(years), max(years)),
                    rows=rows,
                    stats=stats,
                    conflicts=[
                        c for c in conflicts if any(v.source_id == source_id for v in c.values)
                    ],
                    sql="\n\n".join(sql for qr in used for sql in qr.sql),
                    aggregation_note=" ".join(notes) or None,
                    break_notes=break_notes(rows, catalog),
                )
            )
    if LOCAL_CURRENCY_RE.search(normalize_text(sq.text)):
        result.notes += local_currency_gaps(sq, result.evidences, con, catalog, settings)
    return result


def _in_local_currency(row: DataRow) -> bool:
    """Las series en euros son de países del euro; el dólar solo es moneda local en EE. UU."""
    unit = normalize_text(row.unit)
    return "euros" in unit or (row.territory == "USA" and "dolares" in unit)


def local_currency_gaps(
    sq: SubQuestion,
    evidences: list[Evidence],
    con: duckdb.DuckDBPyConnection,
    catalog: Catalog,
    settings: Settings,
) -> list[str]:
    """Países de los que se pide una serie en moneda local y solo la hay en dólares (X086).

    Si además la inflación del periodo fue muy alta, avisa de que las cifras nominales no
    miden el crecimiento.
    """
    by_country: dict[str, list[DataRow]] = defaultdict(list)
    for ev in evidences:
        for row in ev.rows:
            if re.search(r"\b(?:dolares|euros)\b", normalize_text(row.unit)):
                by_country[row.territory].append(row)
    start, end = sq.period if sq.period else (None, None)
    gaps = []
    for code, rows in by_country.items():
        territory = catalog.territory(code)
        if territory.is_aggregate or any(_in_local_currency(r) for r in rows):
            continue
        gap = (
            f"{territory.name_es}: las fuentes incorporadas no tienen la serie en moneda local, "
            "solo en dólares."
        )
        prices = queries.series(con, ["inflation_cpi"], [code], start, end).rows
        peak = max((p.row for p in prices), key=lambda r: r.value, default=None)
        if peak and peak.value >= settings.retrieval.high_inflation_pct:
            gap += (
                f" La inflación anual llegó al {format_number(peak.value, 1)} % en {peak.period} "
                f"({peak.source_id}): las cifras nominales en moneda local no medirían el "
                "crecimiento; la referencia es la variación real."
            )
        gaps.append(gap)
    return gaps


def break_notes(rows: list[DataRow], catalog: Catalog) -> list[str]:
    """Avisos de las rupturas de serie (``territories.yaml``: ``breaks``) que cruza el
    periodo de las filas: hay datos antes y a partir del año de la ruptura."""
    years: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        years[row.territory].append(int(row.period[:4]))
    notes = []
    for code, values in years.items():
        territory = catalog.territory(code)
        for brk in territory.breaks if territory else []:
            if min(values) < brk.year <= max(values):
                notes.append(f"{territory.name_es}: {brk.note_es}")
    return notes
