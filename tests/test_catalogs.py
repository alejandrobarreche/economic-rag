"""Los catálogos reales de config/ validan."""

from pathlib import Path

from memoria.config import check_project, load_catalog, load_sources, load_templates
from memoria.contracts import QuestionType, SourceStatus

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_real_catalog_loads() -> None:
    catalog = load_catalog(REPO_ROOT)
    assert len(catalog.indicators) == 12
    assert {"ESP", "WLD", "EMU", "EUU", "EUROPE", "ASIA"} <= {t.code for t in catalog.territories}
    assert len(catalog.episodes) == 9
    assert catalog.find_indicator("renta por habitante").id == "gdp_real_pc"
    assert catalog.find_territory("EEUU").code == "USA"
    assert catalog.find_episode("crac del 29").id == "great_depression"


def test_synonyms_not_repeated_within_kind() -> None:
    catalog = load_catalog(REPO_ROOT)
    for kind in ("indicators", "territories", "episodes"):
        terms = catalog.match_terms(kind)
        assert terms  # el validador de Catalog ya impide repetidos


def test_real_sources_are_candidates_without_url() -> None:
    sources = load_sources(REPO_ROOT)
    ids = {s.id for s in sources}
    assert {"maddison_project", "jst_macrohistory", "wb_wdi", "imf_weo", "eurostat", "fred"} <= ids
    for source in sources:
        assert source.status == SourceStatus.candidate
        assert source.url is None


def test_templates_cover_answerable_types() -> None:
    templates = load_templates(REPO_ROOT).templates
    for qtype in QuestionType:
        if qtype != QuestionType.out_of_scope:
            assert qtype.value in templates


def test_check_project_has_no_problems() -> None:
    assert check_project(REPO_ROOT) == []


def test_check_reports_file_and_field(tmp_path: Path) -> None:
    import shutil

    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    path = tmp_path / "config" / "indicators.yaml"
    text = path.read_text(encoding="utf-8").replace(
        "weight_indicator: population", "weight_indicator: nada"
    )
    path.write_text(text, encoding="utf-8")
    problems = check_project(tmp_path)
    assert [(p.file, p.field) for p in problems] == [
        ("config/indicators.yaml", "gdp_real_pc.weight_indicator")
    ]


def test_check_reports_unregistered_names(tmp_path: Path) -> None:
    import shutil

    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    path = tmp_path / "config" / "settings.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("strategy: recursive", "strategy: magia"),
        encoding="utf-8",
    )
    problems = check_project(tmp_path)
    assert [(p.field, "magia" in p.message) for p in problems] == [
        ("indexing.chunking.strategy", True)
    ]
