"""Plantillas SQL con parámetros enlazados (``?``). El LLM nunca escribe SQL.

Cada función devuelve las filas y el SQL exacto con sus parámetros, para que cualquier
evidencia de datos se pueda reproducir.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

import duckdb

from memoria.contracts import Aggregation, Catalog, Conflict, ConflictValue, DataRow, TerritoryDef
from memoria.pipeline.render import is_percent_unit

SERIES_SQL = """
SELECT indicator_id, territory, period, value, unit, price_basis, base_year, source_id,
       series_code
FROM observations
WHERE list_contains(CAST(? AS VARCHAR[]), indicator_id)
  AND list_contains(CAST(? AS VARCHAR[]), territory)
  AND year >= COALESCE(CAST(? AS INTEGER), year)
  AND year <= COALESCE(CAST(? AS INTEGER), year)
  AND (CAST(? AS VARCHAR[]) IS NULL OR list_contains(CAST(? AS VARCHAR[]), source_id))
ORDER BY indicator_id, territory, source_id, period
""".strip()

AVAILABLE_SOURCES_SQL = """
SELECT DISTINCT source_id
FROM observations
WHERE indicator_id = ? AND territory = ?
ORDER BY source_id
""".strip()


@dataclass
class SeriesRow:
    """Fila de ``observations`` con el código original de la serie."""

    row: DataRow
    series_code: str


@dataclass
class QueryResult:
    """Filas y SQL reproducible."""

    rows: list[SeriesRow] = field(default_factory=list)
    sql: list[str] = field(default_factory=list)
    note: str | None = None
    gap: str | None = None  # lo que falta aunque haya filas (agregado que nadie publica)


def render_sql(sql: str, params: list) -> str:
    """SQL exacto seguido de sus parámetros."""
    return f"{sql}\n-- parámetros: {json.dumps(params, ensure_ascii=False)}"


def series(
    con: duckdb.DuckDBPyConnection,
    indicators: list[str],
    territories: list[str],
    start: int | None,
    end: int | None,
    sources: list[str] | None = None,
) -> QueryResult:
    """Observaciones de los indicadores y territorios en ``[start, end]``."""
    params = [indicators, territories, start, end, sources, sources]
    records = con.execute(SERIES_SQL, params).fetchall()
    rows = [
        SeriesRow(
            row=DataRow(
                indicator_id=r[0],
                territory=r[1],
                period=r[2],
                value=r[3],
                unit=r[4],
                price_basis=r[5],
                base_year=r[6],
                source_id=r[7],
            ),
            series_code=r[8],
        )
        for r in records
    ]
    return QueryResult(rows=rows, sql=[render_sql(SERIES_SQL, params)])


def available_sources(con: duckdb.DuckDBPyConnection, indicator: str, territory: str) -> list[str]:
    """Fuentes con datos del indicador para el territorio."""
    return [r[0] for r in con.execute(AVAILABLE_SOURCES_SQL, [indicator, territory]).fetchall()]


def aggregate(
    con: duckdb.DuckDBPyConnection,
    catalog: Catalog,
    indicator: str,
    territory_code: str,
    start: int | None,
    end: int | None,
) -> QueryResult:
    """Serie de un territorio agregado.

    1. Si alguna fuente publica el agregado (``source_codes``), se usa tal cual.
    2. Si no, se calcula con ``members`` y el método del catálogo, solo para los periodos
       en que todos los miembros tienen dato en la misma fuente.
    """
    territory = catalog.territory(territory_code)
    ind = catalog.indicator(indicator)
    if territory is None or ind is None:
        return QueryResult(note=f"«{territory_code}» o «{indicator}» no están en el catálogo")
    if territory.components:
        return _components(con, catalog, indicator, territory, start, end)

    if territory.source_codes:
        published = series(
            con, [indicator], [territory_code], start, end, sources=list(territory.source_codes)
        )
        if published.rows:
            used = sorted({r.row.source_id for r in published.rows})
            codes = ", ".join(f"{s}: {territory.source_codes[s]}" for s in used)
            published.note = f"{territory.name_es}: agregado publicado por la fuente ({codes})."
            return published

    if not territory.members:
        return QueryResult(
            note=f"{territory.name_es}: ninguna fuente publica el agregado y no tiene miembros "
            "definidos para calcularlo."
        )
    if ind.aggregation in (Aggregation.source_only, Aggregation.none):
        return QueryResult(
            note=f"{ind.name_es} no se agrega entre territorios; solo vale el agregado publicado "
            f"por una fuente, y no hay ninguno para {territory.name_es}."
        )

    members = territory.members
    base = series(con, [indicator], members, start, end)
    weights: dict[tuple[str, str, str], float] = {}
    any_source_weight: dict[tuple[str, str], float] = {}
    sql = list(base.sql)
    if ind.aggregation == Aggregation.weighted_mean:
        weight_rows = series(con, [ind.weight_indicator], members, start, end)
        sql += weight_rows.sql
        for r in weight_rows.rows:
            weights[(r.row.source_id, r.row.period, r.row.territory)] = r.row.value
        for r in weight_rows.rows:
            any_source_weight.setdefault((r.row.period, r.row.territory), r.row.value)

    grouped: dict[tuple[str, str], dict[str, SeriesRow]] = defaultdict(dict)
    for r in base.rows:
        grouped[(r.row.source_id, r.row.period)][r.row.territory] = r

    rows: list[SeriesRow] = []
    for (source_id, period), by_member in sorted(grouped.items()):
        if set(by_member) != set(members):
            continue
        sample = next(iter(by_member.values())).row
        if any(
            (r.row.unit, r.row.base_year) != (sample.unit, sample.base_year)
            for r in by_member.values()
        ):
            continue
        if ind.aggregation == Aggregation.sum:
            value = sum(r.row.value for r in by_member.values())
        else:
            w = [
                weights.get((source_id, period, m), any_source_weight.get((period, m)))
                for m in members
            ]
            if any(x is None for x in w) or sum(w) == 0:
                continue
            value = sum(by_member[m].row.value * wi for m, wi in zip(members, w, strict=True))
            value /= sum(w)
        rows.append(
            SeriesRow(
                row=sample.model_copy(update={"territory": territory_code, "value": value}),
                series_code="+".join(sorted({r.series_code for r in by_member.values()})),
            )
        )
    method = {
        Aggregation.sum: "suma",
        Aggregation.weighted_mean: f"media ponderada por {ind.weight_indicator}",
    }[ind.aggregation]
    note = (
        f"{territory.name_es}: agregado calculado con {len(members)} miembros "
        f"({', '.join(members)}) por {method}; solo periodos con dato de todos los miembros "
        "en la misma fuente."
    )
    return QueryResult(rows=rows, sql=sql, note=note)


def _components(
    con: duckdb.DuckDBPyConnection,
    catalog: Catalog,
    indicator: str,
    territory: TerritoryDef,
    start: int | None,
    end: int | None,
) -> QueryResult:
    """Territorio sin agregado propio: devuelve cada componente por separado.

    Los componentes pueden ser agregados publicados o países. Con países, la cifra conjunta
    sigue faltando y se declara en ``gap``.
    """
    countries = [c for c in territory.components if not catalog.territory(c).is_aggregate]
    parts = [
        aggregate(con, catalog, indicator, c, start, end)
        for c in territory.components
        if c not in countries
    ]
    if countries:
        parts.append(series(con, [indicator], countries, start, end))
    names = [catalog.territory(c).name_es for c in territory.components]
    listed = " y ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    note = (
        f"{territory.name_es}: ninguna fuente publica este agregado; se muestran por separado, "
        f"sin combinarlos, {listed}."
    )
    if territory.notes:
        note += f" {territory.notes}"
    details = [p.note for p in parts if p.note]
    return QueryResult(
        rows=[r for p in parts for r in p.rows],
        sql=[s for p in parts for s in p.sql],
        note=" ".join([note, *details]),
        gap=(
            f"{territory.name_es}: ninguna fuente publica una cifra conjunta; "
            "solo hay datos de países por separado."
            if countries
            else None
        ),
    )


def detect_conflicts(rows: list[DataRow], rel_tolerance: float) -> list[Conflict]:
    """Discrepancias entre fuentes para el mismo indicador, territorio y periodo.

    Solo se comparan valores con la misma unidad y el mismo año base: dos fuentes que
    publican el PIB por habitante en dólares de 2011 y en euros de 2020 no discrepan,
    miden cosas distintas.
    """
    grouped: dict[tuple, dict[str, float]] = defaultdict(dict)
    for row in rows:
        key = (row.indicator_id, row.territory, row.period, row.unit, row.base_year or 0)
        grouped[key].setdefault(row.source_id, row.value)
    conflicts = []
    for (indicator_id, territory, period, unit, _base), by_source in sorted(grouped.items()):
        if len(by_source) < 2:
            continue
        values = list(by_source.values())
        decimals = 1 if is_percent_unit(unit) else 2
        if len({round(v, decimals) for v in values}) == 1:
            continue  # con la precisión que se muestra son iguales: «4,1 y 4,1» no discrepan
        mean = sum(values) / len(values)
        spread = max(values) - min(values)
        rel_diff = spread / abs(mean) if mean else (float("inf") if spread else 0.0)
        if rel_diff > rel_tolerance:
            conflicts.append(
                Conflict(
                    indicator_id=indicator_id,
                    territory=territory,
                    period=period,
                    values=[ConflictValue(source_id=s, value=v) for s, v in by_source.items()],
                    rel_diff=rel_diff,
                )
            )
    return conflicts


DOCUMENT_TITLES_SQL = "SELECT doc_id, title FROM documents"
DOCUMENT_PUBLISHED_SQL = "SELECT doc_id, published FROM documents WHERE published IS NOT NULL"


def document_published(con: duckdb.DuckDBPyConnection) -> dict[str, date]:
    """Fecha de publicación de cada documento que la tiene."""
    return dict(con.execute(DOCUMENT_PUBLISHED_SQL).fetchall())


def document_titles(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """Título de cada documento ingerido."""
    return dict(con.execute(DOCUMENT_TITLES_SQL).fetchall())


EPISODE_DOCUMENTS_SQL = """
SELECT episode, count(*) FROM (SELECT unnest(episodes) AS episode FROM documents)
GROUP BY episode ORDER BY count(*) DESC, episode
""".strip()


def episode_documents(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Documentos por episodio, de más a menos."""
    return dict(con.execute(EPISODE_DOCUMENTS_SQL).fetchall())


CORPUS_DOCUMENTS_SQL = """
SELECT language, count(*) FROM documents GROUP BY language ORDER BY count(*) DESC
""".strip()
CORPUS_DOCUMENT_EPISODES_SQL = """
SELECT count(DISTINCT episode) FROM (SELECT unnest(episodes) AS episode FROM documents)
""".strip()
CORPUS_SERIES_SQL = """
SELECT count(DISTINCT (indicator_id, territory, source_id)), min(year), max(year),
       count(DISTINCT territory)
FROM observations
""".strip()
CORPUS_TOP_TERRITORIES_SQL = """
SELECT territory FROM observations GROUP BY territory
ORDER BY count(DISTINCT (indicator_id, source_id)) DESC, territory LIMIT ?
""".strip()


@dataclass(frozen=True)
class CorpusStats:
    """Cifras del corpus ingerido para el inventario del contexto común."""

    documents_by_language: dict[str, int]
    episodes_with_documents: int
    series: int
    first_year: int | None
    last_year: int | None
    territories: int
    top_territories: list[str]


def corpus_stats(con: duckdb.DuckDBPyConnection, top_territories: int) -> CorpusStats:
    """Documentos por idioma, episodios con textos, series y territorios con más series."""
    series, first, last, territories = con.execute(CORPUS_SERIES_SQL).fetchone()
    return CorpusStats(
        documents_by_language=dict(con.execute(CORPUS_DOCUMENTS_SQL).fetchall()),
        episodes_with_documents=con.execute(CORPUS_DOCUMENT_EPISODES_SQL).fetchone()[0],
        series=series,
        first_year=first,
        last_year=last,
        territories=territories,
        top_territories=[
            r[0] for r in con.execute(CORPUS_TOP_TERRITORIES_SQL, [top_territories]).fetchall()
        ],
    )


COVERAGE_SQL = """
SELECT indicator_id, territory, min(year) AS first_year, max(year) AS last_year,
       count(*) AS n, string_agg(DISTINCT source_id, ', ' ORDER BY source_id) AS sources
FROM observations
WHERE (CAST(? AS VARCHAR) IS NULL OR indicator_id = CAST(? AS VARCHAR))
GROUP BY indicator_id, territory
ORDER BY indicator_id, territory
""".strip()


@dataclass
class CoverageRow:
    """Cobertura de un indicador en un territorio."""

    indicator_id: str
    territory: str
    first_year: int
    last_year: int
    n: int
    sources: str


def coverage(con: duckdb.DuckDBPyConnection, indicator: str | None = None) -> list[CoverageRow]:
    """Indicador × territorio con primer y último año, observaciones y fuentes."""
    return [
        CoverageRow(*row) for row in con.execute(COVERAGE_SQL, [indicator, indicator]).fetchall()
    ]


def matching_passage(
    con: duckdb.DuckDBPyConnection, path: str, source: str, title: str, anchors: list[str]
) -> tuple[str, str] | None:
    """Buscar todas las expresiones en el mismo fragmento, sin depender de su posición."""
    passages = con.execute(
        """
        SELECT chunk_id, text FROM read_parquet(?)
        WHERE source_id = ? AND doc_title = ?
        ORDER BY position
        """,
        [path, source, title],
    ).fetchall()
    return next((row for row in passages if all(term in row[1] for term in anchors)), None)
