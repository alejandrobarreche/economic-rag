"""Marcadores de valor y de estadística; formato numérico español."""

from __future__ import annotations

import pytest

from memoria.contracts import Citation, Claim, DataRow, Evidence, EvidenceSet
from memoria.data.stats import compute_series_stats
from memoria.pipeline.render import (
    MarkerError,
    format_number,
    format_value,
    marker_previews,
    markers_for,
    render_claim,
    render_text,
)


def _evidence() -> Evidence:
    rows = [
        DataRow(indicator_id="unemployment_rate", territory="ESP", period=str(y), value=v,
                unit="% de la población activa", price_basis="not_applicable", source_id="s")
        for y, v in [(2008, 12.0), (2015, 21.5)]
    ] + [
        DataRow(indicator_id="gdp_real", territory="DEU", period="2015", value=1234567.891,
                unit="millones de euros", price_basis="real", base_year=2015, source_id="s")
    ]  # fmt: skip
    stats = [compute_series_stats(rows[:2], (2008, 2015))]
    return Evidence(
        evidence_id="E3", kind="data", subquestion_ids=["q1"],
        citation=Citation(source_id="s", title="T", publisher="P"), rows=rows, stats=stats,
    )  # fmt: skip


EVIDENCE_SET = EvidenceSet(evidences=[_evidence()])


def test_format_number_spanish() -> None:
    assert format_number(1234567.891, 2) == "1.234.567,89"
    assert format_number(-0.05, 1) == "-0,1"
    assert format_value(12.0, "%") == "12,0 %"
    assert format_value(1500.6, "millones de euros") == "1.501 millones de euros"
    assert format_value(1267926.0, "millones de euros") == "1.267.926 millones de euros"
    assert format_value(-1500.4, "dólares") == "-1.500 dólares"
    assert format_value(999.5, "dólares") == "999,50 dólares"
    assert format_value(35974.9, "%") == "35.975 %"


def test_value_markers() -> None:
    assert render_text("{{E3:ESP:2008}}", EVIDENCE_SET) == "12,0 % de la población activa"
    assert render_text("{{E3:DEU:2015}}", EVIDENCE_SET) == "1.234.568 millones de euros"


def test_stat_markers() -> None:
    assert render_text("{{E3:ESP:start}} → {{E3:ESP:end}}", EVIDENCE_SET) == (
        "12,0 % de la población activa → 21,5 %"
    )
    assert render_text("{{E3:ESP:change_abs}}", EVIDENCE_SET) == "9,5 p. p."
    assert render_text("{{E3:ESP:change_pct}}", EVIDENCE_SET) == "79,2 %"


def test_invalid_markers_raise() -> None:
    for marker in ("{{E9:ESP:2008}}", "{{E3:FRA:2008}}", "{{E3:ESP:1999}}", "{{E3:DEU:max}}"):
        with pytest.raises(MarkerError):
            render_text(marker, EVIDENCE_SET)


def test_render_claim_adds_citations() -> None:
    claim = Claim(
        claim_id="c1", section="summary", subquestion_id="q1", kind="figure",
        text="El paro llegó a {{E3:ESP:max}}.", evidence_ids=["E3", "E1"],
    )  # fmt: skip
    assert (
        render_claim(claim, EVIDENCE_SET)
        == "El paro llegó a 21,5 % de la población activa [E3][E1]."
    )


def test_markers_list() -> None:
    markers = markers_for(EVIDENCE_SET.evidences[0])
    assert "{{E3:ESP:2008}}" in markers and "{{E3:ESP:cagr}}" in markers
    assert "{{E3:DEU:2015}}" in markers and "{{E3:DEU:start}}" not in markers


def test_marker_previews_show_value_and_unit() -> None:
    previews = marker_previews(_evidence())
    assert previews["{{E3:ESP:2015}}"] == "21,5 % de la población activa"
    assert previews["{{E3:ESP:change_abs}}"] == "9,5 p. p."
    assert set(previews) == set(markers_for(_evidence()))


def test_long_percent_unit_only_once_per_sentence() -> None:
    text = render_text("Pasó de {{E3:ESP:2008}} a {{E3:ESP:2015}}.", EVIDENCE_SET)
    assert text == "Pasó de 12,0 % de la población activa a 21,5 %."


def test_comparison_markers_between_territories() -> None:
    from memoria.contracts import Citation, DataRow, Evidence, EvidenceSet
    from memoria.data.stats import compute_series_stats
    from memoria.pipeline.render import MarkerError, markers_for, render_text, resolve_marker

    def rows(territory: str, unit: str, values: dict[int, float]) -> list[DataRow]:
        return [
            DataRow(indicator_id="x", territory=territory, period=str(y), value=v, unit=unit,
                    price_basis="not_applicable", source_id="s")
            for y, v in values.items()
        ]  # fmt: skip

    def evidence(*series: list[DataRow]) -> Evidence:
        all_rows = [r for s in series for r in s]
        return Evidence(
            evidence_id="E1", kind="data", subquestion_ids=["q1"], rows=all_rows,
            citation=Citation(source_id="s", title="T", publisher="P"),
            stats=[compute_series_stats(s, (2000, 2012)) for s in series],
        )  # fmt: skip

    debt = evidence(
        rows("GRC", "% del PIB", {2012: 159.6}), rows("IRL", "% del PIB", {2012: 119.5})
    )
    assert render_text("{{E1:GRC-IRL:2012}}", EvidenceSet(evidences=[debt])) == "40,1 p. p."
    assert "{{E1:GRC-IRL:end}}" in markers_for(debt)
    assert not any("/" in m for m in markers_for(debt))  # sin cocientes de tasas
    try:
        resolve_marker(debt, "GRC/IRL", "end")
        raise AssertionError("debía fallar")
    except MarkerError:
        pass

    gdp = evidence(
        rows("ESP", "dólares", {2000: 78.0, 2012: 74.0}),
        rows("EMU", "dólares", {2000: 100.0, 2012: 100.0}),
    )
    assert render_text("{{E1:ESP/EMU:end}}", EvidenceSet(evidences=[gdp])) == "74,0 %"
    assert render_text("{{E1:ESP-EMU:start}}", EvidenceSet(evidences=[gdp])) == "-22,00 dólares"
    # La diferencia se ofrece con el valor más alto delante, y el orden puede cambiar (X048).
    assert "{{E1:EMU-ESP:start}}" in markers_for(gdp)
    assert "{{E1:ESP-EMU:start}}" not in markers_for(gdp)
    crossed = evidence(
        rows("ESP", "% activa", {2009: 17.9, 2012: 22.1}),
        rows("GRC", "% activa", {2009: 9.8, 2012: 25.0}),
    )
    previews = marker_previews(crossed)
    assert previews["{{E1:ESP-GRC:start}}"] == "8,1 p. p."
    assert previews["{{E1:GRC-ESP:end}}"] == "2,9 p. p."
    assert "{{E1:ESP-GRC:end}}" not in previews
    mismatched = evidence(rows("ESP", "dólares", {2000: 78}), rows("EMU", "dólares", {2012: 100}))
    assert "{{E1:ESP/EMU:end}}" not in markers_for(mismatched)


def test_long_units_are_shortened_after_the_first_mention() -> None:
    units = {
        "E1": "euros por habitante (volúmenes encadenados, 2020)",
        "E2": "dólares constantes de 2015 por habitante",
        "E3": "dólares internacionales de 2021 (PPA) por habitante",
        "E4": "% de la población activa (15-74 años)",
    }
    evidences = EvidenceSet(
        evidences=[
            Evidence(
                evidence_id=eid, kind="data", subquestion_ids=["q1"],
                citation=Citation(source_id="s", title="T", publisher="P"),
                rows=[DataRow(indicator_id="x", territory="ESP", period=y, value=10, unit=unit,
                              price_basis="not_applicable", source_id="s")
                      for y in ("2000", "2023")],
            )
            for eid, unit in units.items()
        ]
    )  # fmt: skip
    shown: dict[str, str] = {}

    def render(eid: str) -> str:
        return render_text(f"{{{{{eid}:ESP:2000}}}} a {{{{{eid}:ESP:2023}}}}", evidences, shown)

    assert render("E1") == f"10,00 {units['E1']} a 10,00 euros por habitante"
    assert render("E1") == "10,00 euros por habitante a 10,00 euros por habitante"
    assert render("E2") == f"10,00 {units['E2']} a 10,00 dólares por habitante"
    # Otros dólares con la misma forma breve: se vuelve a decir cuáles son.
    assert render("E3") == f"10,00 {units['E3']} a 10,00 dólares por habitante"
    assert render("E2") == f"10,00 {units['E2']} a 10,00 dólares por habitante"
    # Un porcentaje conserva en cada frase sobre qué se calcula.
    assert render("E4") == f"10,0 {units['E4']} a 10,0 %"
    assert render("E4") == "10,0 % de la población activa a 10,0 %"
    # Sin estado compartido (comprobación semántica), las unidades van completas.
    assert render_text("{{E1:ESP:2000}} a {{E1:ESP:2023}}", evidences).count("2020") == 2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("una caída del {{E1:WLD:change_pct}}", "una caída del 10,0 %"),
        ("el PIB cayó un {{E1:WLD:change_pct}}", "el PIB cayó un 10,0 %"),
        ("un descenso acumulado de {{E1:WLD:change_pct}}", "un descenso acumulado de 10,0 %"),
        (
            "un descenso de {{E1:WLD:change_abs}} ({{E1:WLD:change_pct}})",
            "un descenso de 20,00 dólares (10,0 %)",
        ),
        ("una variación de {{E1:WLD:change_pct}}", "una variación de -10,0 %"),
        ("tras la caída, varió un {{E1:WLD:change_pct}}", "tras la caída, varió un -10,0 %"),
        ("la caída supuso una variación de {{E1:WLD:change_pct}}",
         "la caída supuso una variación de -10,0 %"),
        ("la caída de 2009 llevó a {{E1:WLD:end}}", "la caída de 2009 llevó a 180,00 dólares"),
    ],
)  # fmt: skip
def test_fall_words_drop_the_minus_sign(text: str, expected: str) -> None:
    rows = [
        DataRow(indicator_id="gdp_real", territory="WLD", period=str(y), value=v, unit="dólares",
                price_basis="real", base_year=2015, source_id="s")
        for y, v in [(2008, 200.0), (2009, 180.0)]
    ]  # fmt: skip
    data = Evidence(
        evidence_id="E1", kind="data", subquestion_ids=["q1"],
        citation=Citation(source_id="s", title="T", publisher="P"), rows=rows,
        stats=[compute_series_stats(rows, (2008, 2009))],
    )  # fmt: skip
    assert render_text(text, EvidenceSet(evidences=[data])) == expected
