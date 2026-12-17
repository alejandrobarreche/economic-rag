"""Series, estadísticas, conflictos, agregados con miembros y SQL guardado."""

from __future__ import annotations

import math
from pathlib import Path

import duckdb
import pytest

from memoria.config import Settings
from memoria.contracts import Catalog, DataRow, SubQuestion
from memoria.data import queries
from memoria.data.stats import compute_series_stats
from memoria.data.store import connect
from memoria.pipeline.data_tool import collect_data_evidence


@pytest.fixture
def con(settings: Settings):
    connection = connect(settings)
    yield connection
    connection.close()


def test_series_with_bound_parameters(con: duckdb.DuckDBPyConnection) -> None:
    result = queries.series(con, ["unemployment_rate"], ["ESP"], 2008, 2015)
    assert [r.row.period for r in result.rows] == [str(y) for y in range(2008, 2016)]
    assert result.rows[0].series_code == "UNEMP"
    assert "?" in result.sql[0] and "-- parámetros:" in result.sql[0]
    assert '["unemployment_rate"]' in result.sql[0]


def test_saved_sql_reproduces_rows(con: duckdb.DuckDBPyConnection) -> None:
    result = queries.series(con, ["gdp_real"], ["ESP"], 2019, 2021)
    sql, params_line = result.sql[0].split("\n-- parámetros: ")
    import json

    again = con.execute(sql, json.loads(params_line)).fetchall()
    assert len(again) == len(result.rows) == 6  # dos fuentes × tres años


def test_available_sources(con: duckdb.DuckDBPyConnection) -> None:
    assert queries.available_sources(con, "gdp_real", "ESP") == ["fx_gdp", "fx_gdp_alt"]


def test_stats() -> None:
    rows = [
        DataRow(indicator_id="x", territory="ESP", period=str(y), value=v, unit="u",
                price_basis="nominal", source_id="s")
        for y, v in [(2000, 100.0), (2001, 50.0), (2003, 121.0)]
    ]  # fmt: skip
    stats = compute_series_stats(rows, (2000, 2003))
    assert (stats.start, stats.end, stats.min, stats.max) == (100.0, 121.0, 50.0, 121.0)
    assert (stats.min_period, stats.max_period) == ("2001", "2003")
    assert math.isclose(stats.change_abs, 21.0)
    assert math.isclose(stats.change_pct, 21.0)
    assert math.isclose(stats.cagr, (1.21 ** (1 / 3) - 1) * 100)
    assert stats.missing_periods == ["2002"]
    assert stats.n == 3


def test_conflicts_respect_tolerance(con: duckdb.DuckDBPyConnection) -> None:
    rows = [r.row for r in queries.series(con, ["gdp_real"], ["ESP"], 2019, 2021).rows]
    conflicts = queries.detect_conflicts(rows, rel_tolerance=0.01)
    assert [c.period for c in conflicts] == ["2020"]  # 2019 igual; 2021 difiere un 0,5 %
    assert {v.source_id for v in conflicts[0].values} == {"fx_gdp", "fx_gdp_alt"}
    assert conflicts[0].rel_diff > 0.01


def test_conflicts_ignore_different_units() -> None:
    def row(source: str, value: float, unit: str, base: int) -> DataRow:
        return DataRow(
            indicator_id="gdp_real_pc", territory="ESP", period="2020", value=value,
            unit=unit, price_basis="real", base_year=base, source_id=source,
        )  # fmt: skip

    rows = [
        row("maddison", 16390.0, "dólares internacionales de 2011", 2011),
        row("eurostat", 23640.0, "euros de 2020", 2020),
        row("eurostat_bis", 25000.0, "euros de 2020", 2020),
    ]
    conflicts = queries.detect_conflicts(rows, rel_tolerance=0.01)
    assert [{v.source_id for v in c.values} for c in conflicts] == [{"eurostat", "eurostat_bis"}]


def test_conflicts_invisible_after_rounding_are_ignored() -> None:
    """X080: 4,13 % y 4,08 % difieren más del 1 %, pero ambos se muestran como «4,1 %»."""

    def row(source: str, value: float) -> DataRow:
        return DataRow(
            indicator_id="inflation_cpi", territory="ESP", period="2008", value=value,
            unit="%", price_basis="not_applicable", source_id=source,
        )  # fmt: skip

    assert queries.detect_conflicts([row("imf_weo", 4.13), row("wb_wdi", 4.08)], 0.01) == []
    [conflict] = queries.detect_conflicts([row("imf_weo", 4.13), row("wb_wdi", 4.24)], 0.01)
    assert conflict.period == "2008"


def test_territory_with_components(con: duckdb.DuckDBPyConnection, catalog: Catalog) -> None:
    assert catalog.expand("EUROPE") == ["EMU", "EMDE_EUROPE"]
    assert catalog.expand("ESP") == ["ESP"]
    result = queries.aggregate(con, catalog, "gdp_real", "EUROPE", 2015, 2016)
    assert {r.row.territory for r in result.rows} == {"EMU"}  # se muestra, no se combina
    assert "Europa: ninguna fuente publica este agregado" in result.note
    assert "Zona euro y Europa emergente y en desarrollo" in result.note
    assert "Reino Unido" in result.note  # lo que queda fuera
    assert "Europa emergente y en desarrollo: ninguna fuente publica" in result.note


def test_region_shown_by_country(
    con: duckdb.DuckDBPyConnection, catalog: Catalog, settings: Settings
) -> None:
    """X085: Europa Occidental se desglosa por países, sin media, y declara lo que falta."""
    sq = SubQuestion(
        id="q1", text="PIB", type="aggregate", period=(2015, 2016),
        territories=["WEU"], indicators=["gdp_real"],
    )  # fmt: skip
    result = collect_data_evidence(sq, con, catalog, {}, settings)
    found = {r.territory for e in result.evidences for r in e.rows}
    assert found == {"ESP", "DEU", "FRA"}  # los que tienen datos en el proyecto de test
    assert "Suecia" in result.evidences[0].aggregation_note
    assert result.notes == [
        "Europa Occidental: ninguna fuente publica una cifra conjunta; "
        "solo hay datos de países por separado."
    ]


def test_missing_local_currency_is_a_gap(
    con: duckdb.DuckDBPyConnection, catalog: Catalog, settings: Settings, monkeypatch
) -> None:
    """X086: se pide moneda local y solo hay dólares; con inflación alta, se avisa."""

    def row(indicator: str, territory: str, year: int, value: float, unit: str):
        basis = "not_applicable" if unit == "%" else "nominal"
        return queries.SeriesRow(
            row=DataRow(indicator_id=indicator, territory=territory, period=str(year),
                        value=value, unit=unit, price_basis=basis, source_id="s"),
            series_code="X",
        )  # fmt: skip

    table = [
        row("gdp_nominal", "BRA", 1980, 1.0, "millones de dólares corrientes"),
        row("gdp_nominal", "ESP", 1980, 1.0, "millones de euros corrientes"),
        row("gdp_nominal", "USA", 1980, 1.0, "millones de dólares corrientes"),
        row("gdp_nominal", "GBR", 1980, 1.0, "millones de dólares corrientes"),
        row("inflation_cpi", "BRA", 1980, 90.2, "%"),
        row("inflation_cpi", "BRA", 1990, 2947.7, "%"),
        row("inflation_cpi", "GBR", 1980, 18.0, "%"),
    ]

    def fake_series(_con, indicators, territories, *_args, **_kwargs):
        rows = [
            r for r in table if r.row.indicator_id in indicators and r.row.territory in territories
        ]
        return queries.QueryResult(rows=rows)

    monkeypatch.setattr(queries, "series", fake_series)
    sq = SubQuestion(
        id="q1", text="PIB en moneda local corriente", type="quantitative", period=(1980, 1990),
        territories=["BRA", "ESP", "USA", "GBR"], indicators=["gdp_nominal"],
    )  # fmt: skip
    brazil, uk = collect_data_evidence(sq, con, catalog, {}, settings).notes
    assert brazil.startswith("Brasil:") and "2.947,7 % en 1990" in brazil
    assert uk.startswith("Reino Unido:") and "inflación" not in uk
    other = sq.model_copy(update={"text": "PIB en dólares"})
    assert collect_data_evidence(other, con, catalog, {}, settings).notes == []


def test_aggregate_with_members(con: duckdb.DuckDBPyConnection, catalog: Catalog) -> None:
    result = queries.aggregate(con, catalog, "gdp_real", "EMU", 2015, 2016)
    by_period = {r.row.period: r.row.value for r in result.rows}
    assert math.isclose(by_period["2015"], 1000.0 + 3000.0 + 2200.0)
    assert all(r.row.territory == "EMU" for r in result.rows)
    assert "ESP, DEU, FRA" in result.note and "suma" in result.note
    # Agregado sin miembros ni fuente: no se inventa.
    empty = queries.aggregate(con, catalog, "gdp_real", "ASIA", 2015, 2016)
    assert empty.rows == [] and "miembros" in empty.note
    # Indicadores source_only no se calculan.
    only = queries.aggregate(con, catalog, "unemployment_rate", "EMU", 2015, 2016)
    assert only.rows == [] and "no se agrega" in only.note


def test_collect_data_evidence(
    con: duckdb.DuckDBPyConnection, catalog: Catalog, settings: Settings
) -> None:
    sq = SubQuestion(
        id="q1", text="PIB", type="aggregate", period=(2019, 2021),
        territories=["ESP", "EMU"], indicators=["gdp_real"],
    )  # fmt: skip
    result = collect_data_evidence(sq, con, catalog, {}, settings)
    by_source = {e.citation.source_id: e for e in result.evidences}
    assert set(by_source) == {"fx_gdp", "fx_gdp_alt"}
    main = by_source["fx_gdp"]
    assert {s.territory for s in main.stats} == {"ESP", "EMU"}
    assert main.conflicts and main.conflicts[0].period == "2020"
    assert main.sql.count("-- parámetros:") == 2  # serie de ESP + agregado de EMU
    assert "agregado calculado" in main.aggregation_note
    assert main.citation.series_code == "GDPR"
    assert by_source["fx_gdp_alt"].conflicts


def test_inflation_table_says_annual_average(catalog: Catalog) -> None:
    from memoria.contracts import Citation, DataRow, Evidence
    from memoria.pipeline.assemble import data_table

    def notes(indicator_id: str) -> str:
        row = DataRow(
            indicator_id=indicator_id, territory="ESP", period="2022", value=8.0, unit="%",
            price_basis="not_applicable", source_id="s",
        )  # fmt: skip
        evidence = Evidence(
            evidence_id="E1", kind="data", subquestion_ids=["q1"], rows=[row],
            citation=Citation(source_id="s", title="T", publisher="P"),
        )  # fmt: skip
        return " ".join(data_table(evidence, catalog).notes)

    assert "Inflación media anual" in notes("inflation_cpi")
    assert "Inflación media anual" not in notes("unemployment_rate")


def test_series_break_notes(project_root: Path) -> None:
    """B2: un periodo que cruza la reunificación alemana lleva el aviso (X084)."""
    from memoria.config import load_catalog
    from memoria.contracts import DataRow
    from memoria.pipeline.data_tool import break_notes

    catalog = load_catalog(project_root)

    def rows(territory: str, years: range) -> list[DataRow]:
        return [
            DataRow(indicator_id="gdp_real", territory=territory, period=str(y), value=1.0,
                    unit="u", price_basis="real", base_year=2015, source_id="s")
            for y in years
        ]  # fmt: skip

    [note] = break_notes(rows("DEU", range(1985, 1996)), catalog)
    assert note.startswith("Alemania: Alemania se reunificó")
    assert break_notes(rows("DEU", range(1991, 1996)), catalog) == []
    assert break_notes(rows("ESP", range(1985, 1996)), catalog) == []
