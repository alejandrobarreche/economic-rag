"""Países generados desde la fuente de referencia (countries_source), sin lista fija."""

from __future__ import annotations

from pathlib import Path

import yaml
from helpers import FIXTURES

from memoria.config import get_settings, load_catalog, load_sources, source_indicators_path
from memoria.contracts import TerritoryDef, TerritoryType
from memoria.countries import merge_countries, read_reference_countries
from memoria.ingest.adapters.tabular import TabularAdapter
from memoria.ingest.run import ingest
from memoria.pipeline.interpret import HeuristicInterpreter

RAW = FIXTURES / "raw" / "country_names"


def test_reads_common_names_codes_and_official_names() -> None:
    countries = {c.code: c for c in read_reference_countries(RAW)}
    assert countries["SOM"].name == "Somalia"
    assert "República Federal de Somalia" in countries["SOM"].synonyms
    assert countries["KAZ"].name == "Kazajistán" and "Kazajstán" in countries["KAZ"].synonyms
    assert countries["XKX"].name == "Kosovo"  # solo en el Banco Mundial
    assert "QUU" not in countries and "WLD" not in countries  # Unión Europea y agregados
    assert "RU" not in countries["GBR"].synonyms  # abreviatura demasiado corta
    assert {"Myanmar", "Birmania"} <= set(countries["MMR"].synonyms)


def test_missing_reference_folder_gives_no_countries(tmp_path: Path) -> None:
    assert read_reference_countries(tmp_path / "no_existe") == []


def test_manual_entries_win_and_ambiguous_synonyms_are_dropped() -> None:
    manual = [
        TerritoryDef(
            code="ESP", name_es="España", type=TerritoryType.country, synonyms_es=["espanol"]
        ),
        TerritoryDef(code="WLD", name_es="Mundo", type=TerritoryType.world),
    ]
    merged = {t.code: t for t in merge_countries(manual, read_reference_countries(RAW))}
    assert merged["ESP"].synonyms_es == ["espanol"]  # nada nuevo que añadir
    assert merged["WLD"].type == TerritoryType.world
    assert merged["SOM"].type == TerritoryType.country
    # «Congo» es el nombre común de COG: no puede ser también sinónimo de COD.
    assert merged["COG"].name_es == "Congo"
    assert "Congo" not in merged["COD"].synonyms_es
    assert merged["COD"].name_es == "República Democrática del Congo"
    assert "República del Congo" in merged["COG"].synonyms_es


def test_catalog_recognizes_any_country_of_the_reference(fresh_project: Path) -> None:
    catalog = load_catalog(fresh_project)
    assert catalog.find_territory("Kazajstán").code == "KAZ"
    assert catalog.find_territory("República Federal de Somalia").code == "SOM"
    plan = HeuristicInterpreter(get_settings(root=fresh_project)).interpret(
        "¿Cuál fue el PIB real de Somalia en 2020?", catalog
    )
    assert plan.subquestions[0].territories == ["SOM"]


def test_place_that_becomes_a_territory_leaves_the_gazetteer(fresh_project: Path) -> None:
    places = fresh_project / "config" / "places.yaml"
    content = yaml.safe_load(places.read_text(encoding="utf-8"))
    content["places"].append("Kazajistán")
    places.write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")
    catalog = load_catalog(fresh_project)
    assert "Kazajistán" not in catalog.places
    assert catalog.find_territory("Kazajistán").code == "KAZ"


def test_tabular_source_keeps_countries_of_the_reference(fresh_project: Path) -> None:
    catalog = load_catalog(fresh_project)
    source = next(s for s in load_sources(fresh_project) if s.id == "fx_gdp")
    raw = fresh_project / "extra"
    raw.mkdir()
    (raw / "gdp.csv").write_text(
        "country,code,year,value\nSOM,GDPR,2020,10\nKAZ,GDPR,2020,20\nZZZ,GDPR,2020,30\n",
        encoding="utf-8",
    )
    output = TabularAdapter(catalog).run(source, raw)
    assert {o.territory for o in output.observations} == {"SOM", "KAZ"}
    assert any("ZZZ" in w for w in output.warnings)


def test_reference_source_is_not_ingested(fresh_project: Path) -> None:
    report = ingest(get_settings(root=fresh_project))
    assert "country_names" not in {s.source_id for s in report.sources}


def test_historical_states_never_take_names_of_current_countries() -> None:
    countries = {c.code: c for c in read_reference_countries(RAW)}
    merged = {t.code: t for t in merge_countries([], list(countries.values()))}
    assert merged["SUN"].name_es == "Unión Soviética"
    assert "URSS" in merged["SUN"].synonyms_es  # siglas del nombre oficial
    assert "Yugoslavia" in merged["YUG"].synonyms_es  # nombre corto sin la forma de Estado
    assert "Serbia" in merged["YUG"].synonyms_es  # nadie más lo usa en esta lista
    assert "BUR" not in merged  # «Birmania» ya es de Myanmar
    assert "Birmania" in merged["MMR"].synonyms_es
    assert "Somalía" not in merged["SOM"].synonyms_es  # Wikidata solo añade Estados nuevos


def _long_source(fresh_project: Path, csv: str, columns: dict[str, str]):
    source = next(s for s in load_sources(fresh_project) if s.id == "fx_gdp")
    mapping = source.tabular_mapping.model_copy(update={"columns": columns})
    raw = fresh_project / "extra"
    raw.mkdir(exist_ok=True)
    (raw / "data.csv").write_text(csv, encoding="utf-8")
    return source.model_copy(update={"tabular_mapping": mapping}), raw


def test_territory_by_iso2_code_or_by_source_name(fresh_project: Path) -> None:
    catalog = load_catalog(fresh_project)
    source, raw = _long_source(
        fresh_project,
        "country,name,code,year,value\nES,Spain,GDPR,2020,1\nKOS,Kosovo,GDPR,2020,2\n"
        "G999,Nowhere,GDPR,2020,3\n",
        {
            "territory": "country",
            "territory_name": "name",
            "indicator": "code",
            "period": "year",
            "value": "value",
        },
    )
    output = TabularAdapter(catalog).run(source, raw)
    assert {o.territory for o in output.observations} == {"ESP", "XKX"}


def test_unmapped_series_become_indicators_of_the_source(fresh_project: Path) -> None:
    catalog = load_catalog(fresh_project)
    source, raw = _long_source(
        fresh_project,
        "country,code,name,unit,scale,year,value\n"
        "SOM,GDPR,GDP,Euro,Units,2020,1\n"
        "SOM,BCA,Current account balance,US dollar,Billions,2020,2\n"
        "SOM,BCA_NGDPD,Current account balance,Percent,Units,2020,3\n"
        "SOM,NGDP_RPCH,GDP constant prices percent change,Percent,Units,2020,4\n"
        "SOM,NGDP_R,GDP constant prices,Domestic currency,Billions,2020,5\n",
        {
            "territory": "country",
            "indicator": "code",
            "indicator_name": "name",
            "indicator_unit": "unit",
            "indicator_scale": "scale",
            "period": "year",
            "value": "value",
        },
    )
    output = TabularAdapter(catalog).run(source, raw)
    auto = {i.id: i for i in output.indicators}
    assert set(auto) == {"fx_gdp__bca", "fx_gdp__bca_ngdpd", "fx_gdp__ngdp_rpch"}
    assert auto["fx_gdp__bca"].unit == "miles de millones de dólares estadounidenses"
    assert auto["fx_gdp__bca"].price_basis == "nominal"
    assert auto["fx_gdp__bca_ngdpd"].name_es == "Current account balance (BCA_NGDPD)"
    assert auto["fx_gdp__bca_ngdpd"].measure == "ratio"
    assert auto["fx_gdp__ngdp_rpch"].measure == "growth_rate"
    assert auto["fx_gdp__ngdp_rpch"].price_basis == "real"
    # El PIB mapeado sigue en su indicador común; el nivel real sin año base no entra.
    by_series = {o.series_code: o.indicator_id for o in output.observations}
    assert by_series["GDPR"] == "gdp_real" and "NGDP_R" not in by_series


def test_catalog_includes_indicators_of_active_sources(fresh_project: Path) -> None:
    settings = get_settings(root=fresh_project)
    path = source_indicators_path(settings, "fx_gdp")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '[{"id": "fx_gdp__bca", "name_es": "Current account balance", '
        '"description_es": "Serie BCA", "measure": "level", "price_basis": "nominal", '
        '"unit": "dólares", "aggregation": "none", "name_en": "Current account balance", '
        '"synonyms_en": ["Current account balance"]}]',
        encoding="utf-8",
    )
    assert load_catalog(fresh_project).indicator("fx_gdp__bca") is not None
