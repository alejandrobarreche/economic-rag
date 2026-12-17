"""Países generados desde la fuente de referencia (countries_source), sin lista fija."""

from __future__ import annotations

from pathlib import Path

import yaml
from helpers import FIXTURES

from memoria.config import get_settings, load_catalog, load_sources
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
