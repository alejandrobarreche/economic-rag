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
    assert format_value(1500.5, "millones de euros") == "1.500,50 millones de euros"


def test_value_markers() -> None:
    assert render_text("{{E3:ESP:2008}}", EVIDENCE_SET) == "12,0 % de la población activa"
    assert render_text("{{E3:DEU:2015}}", EVIDENCE_SET) == "1.234.567,89 millones de euros"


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
