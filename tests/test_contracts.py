"""Validaciones de los contratos y generación de JSON Schema."""

from datetime import date

import pytest
from pydantic import ValidationError

from memoria.contracts import (
    PUBLIC_MODELS,
    Catalog,
    EpisodeDef,
    IndicatorDef,
    Observation,
    SourceRecord,
    TabularMapping,
    TerritoryDef,
    parse_period,
)

BASE_SOURCE = {
    "id": "fuente_x",
    "title": "Fuente X",
    "publisher": "Editor",
    "category": "other",
    "kind": "document",
    "format": "txt",
    "origin": "manual",
    "status": "candidate",
}

BASE_OBS = {
    "source_id": "fuente_x",
    "series_code": "S1",
    "indicator_id": "gdp_real",
    "territory": "ESP",
    "period": "2015",
    "frequency": "A",
    "year": 2015,
    "value": 1.0,
    "unit": "u",
    "measure": "level",
    "price_basis": "real",
    "base_year": 2015,
    "downloaded_at": date(2026, 1, 1),
}


def test_source_minimal_is_valid() -> None:
    assert SourceRecord.model_validate(BASE_SOURCE).id == "fuente_x"


def test_source_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        SourceRecord.model_validate({**BASE_SOURCE, "extra_field": 1})


def test_source_download_requires_url() -> None:
    with pytest.raises(ValidationError, match="url o downloads"):
        SourceRecord.model_validate({**BASE_SOURCE, "origin": "download"})


def test_source_dataset_requires_mapping() -> None:
    with pytest.raises(ValidationError, match="tabular_mapping"):
        SourceRecord.model_validate(
            {
                **BASE_SOURCE,
                "kind": "dataset",
                "format": "csv",
                "status": "active",
                "downloaded_at": "2026-01-01",
            }
        )
    # Una candidata puede no tener mapeo todavía.
    SourceRecord.model_validate({**BASE_SOURCE, "kind": "dataset", "format": "csv"})


def test_source_active_requires_downloaded_at() -> None:
    with pytest.raises(ValidationError, match="downloaded_at"):
        SourceRecord.model_validate({**BASE_SOURCE, "status": "active"})


def test_source_slug() -> None:
    with pytest.raises(ValidationError, match="slug"):
        SourceRecord.model_validate({**BASE_SOURCE, "id": "Fuente X"})


def test_tabular_mapping_long_requires_period_and_value() -> None:
    with pytest.raises(ValidationError, match="period"):
        TabularMapping.model_validate(
            {
                "layout": "long",
                "columns": {"territory": "a", "indicator": "b"},
                "indicator_map": {},
            }
        )
    TabularMapping.model_validate(
        {
            "layout": "wide_years",
            "columns": {"territory": "a", "indicator": "b"},
            "indicator_map": {},
        }
    )


def test_observation_real_requires_base_year() -> None:
    Observation.model_validate(BASE_OBS)
    with pytest.raises(ValidationError, match="base_year"):
        Observation.model_validate({**BASE_OBS, "base_year": None})


def test_observation_year_matches_period() -> None:
    with pytest.raises(ValidationError, match="year"):
        Observation.model_validate({**BASE_OBS, "year": 2016})
    with pytest.raises(ValidationError, match="frequency"):
        Observation.model_validate({**BASE_OBS, "period": "2015-Q2"})
    quarterly = {**BASE_OBS, "period": "2015-Q2", "frequency": "Q"}
    assert Observation.model_validate(quarterly).year == 2015


def test_parse_period() -> None:
    assert parse_period("2015-03") == ("M", 2015)
    with pytest.raises(ValueError):
        parse_period("2015/03")


def _indicator(i: str, synonyms: list[str]) -> IndicatorDef:
    return IndicatorDef(
        id=i,
        name_es=i,
        description_es="",
        measure="level",
        price_basis="nominal",
        unit="u",
        aggregation="sum",
        synonyms_es=synonyms,
    )


def test_weighted_mean_requires_weight() -> None:
    with pytest.raises(ValidationError, match="weight_indicator"):
        IndicatorDef(
            id="x",
            name_es="x",
            description_es="",
            measure="ratio",
            price_basis="not_applicable",
            unit="%",
            aggregation="weighted_mean",
        )


def test_catalog_synonym_search_and_duplicates() -> None:
    catalog = Catalog(
        indicators=[_indicator("a", ["Índice Uno"])],
        territories=[TerritoryDef(code="ESP", name_es="España", type="country")],
        episodes=[EpisodeDef(id="e", name_es="Episodio", period=(1929, 1939), description_es="")],
    )
    assert catalog.find_indicator("indice uno").id == "a"
    assert catalog.find_territory("ESPAÑA").code == "ESP"
    assert catalog.find_episode("episodio").period == (1929, 1939)
    assert catalog.find_indicator("nada") is None
    with pytest.raises(ValidationError, match="sinónimo"):
        Catalog(
            indicators=[_indicator("a", ["igual"]), _indicator("b", ["Igual"])],
            territories=[],
            episodes=[],
        )


def test_all_public_models_have_json_schema_with_descriptions() -> None:
    for model in PUBLIC_MODELS:
        schema = model.model_json_schema()
        assert schema["type"] == "object"
        assert model.__doc__
        for name, prop in schema["properties"].items():
            assert "description" in prop, f"{model.__name__}.{name} sin description"


def test_real_growth_rate_does_not_need_base_year() -> None:
    common = dict(
        source_id="s", series_code="x", territory="ESP", period="2020", frequency="A",
        year=2020, value=-10.9, price_basis="real", downloaded_at="2026-11-29",
    )  # fmt: skip
    Observation(**common, indicator_id="gdp_real_growth", unit="%", measure="growth_rate")
    with pytest.raises(ValidationError, match="base_year"):
        Observation(**common, indicator_id="gdp_real", unit="M€", measure="level")


def test_drop_patterns_must_be_valid_regex() -> None:
    import pytest
    from pydantic import ValidationError

    from memoria.contracts import SourceRecord

    base = {"id": "x", "title": "T", "publisher": "P", "category": "other",
            "kind": "document", "format": "pdf",
            "origin": "manual", "url": "https://e.org", "coverage": {"period": [2000, 2001],
            "territories": [], "episodes": []}, "status": "candidate"}  # fmt: skip
    assert SourceRecord.model_validate(base | {"drop_patterns": [r"Fundaci[oó]n"]})
    with pytest.raises(ValidationError, match="expresión regular"):
        SourceRecord.model_validate(base | {"drop_patterns": ["(sin cerrar"]})
