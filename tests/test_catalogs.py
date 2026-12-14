"""Los catálogos reales de config/ validan."""

import hashlib
from pathlib import Path

from memoria.config import check_project, load_catalog, load_sources, load_templates
from memoria.contracts import QuestionType, SourceStatus
from memoria.ingest.fetch import read_meta

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_real_catalog_loads() -> None:
    catalog = load_catalog(REPO_ROOT)
    assert catalog.indicator("exports_merchandise") is not None
    assert {"ESP", "WLD", "EMU", "EUU", "EUROPE", "ASIA"} <= {t.code for t in catalog.territories}
    assert len(catalog.episodes) == 105
    assert catalog.find_indicator("renta por habitante").id == "gdp_real_pc"
    assert catalog.find_territory("EEUU").code == "USA"
    assert catalog.find_episode("crac del 29").id == "great_depression"


def test_synonyms_not_repeated_within_kind() -> None:
    catalog = load_catalog(REPO_ROOT)
    for kind in ("indicators", "territories", "episodes"):
        terms = catalog.match_terms(kind)
        assert terms  # el validador de Catalog ya impide repetidos


def test_active_sources_have_their_raw_files() -> None:
    """Cada fuente activa tiene sus originales en data/raw/ con la huella de _meta.yaml."""
    ignored = set((REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
    for source in load_sources(REPO_ROOT):
        if source.status != SourceStatus.active:
            continue
        raw_dir = REPO_ROOT / "data" / "raw" / source.id
        meta = read_meta(raw_dir)
        assert meta is not None, f"{source.id}: falta data/raw/{source.id}/_meta.yaml"
        expected = {d.filename for d in source.downloads}
        assert expected <= {f.name for f in meta.files}, source.id
        for file in meta.files:
            path = raw_dir / file.name
            if f"data/raw/{source.id}/{file.name}" in ignored and not path.exists():
                continue  # más de 20 MB: se descarga con memoria fetch
            assert hashlib.sha256(path.read_bytes()).hexdigest() == file.sha256, path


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
        path.read_text(encoding="utf-8").replace("strategy: structured", "strategy: magia"),
        encoding="utf-8",
    )
    problems = check_project(tmp_path)
    assert [(p.field, "magia" in p.message) for p in problems] == [
        ("indexing.chunking.strategy", True)
    ]


def test_check_reports_bad_components(tmp_path: Path) -> None:
    import shutil

    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    path = tmp_path / "config" / "territories.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "components: [EMDE_ASIA]", "components: [EMDE_ASIA, EUROPE]"
        ),
        encoding="utf-8",
    )
    problems = check_project(tmp_path)
    assert [(p.file, p.field) for p in problems] == [("config/territories.yaml", "ASIA.components")]


def test_check_reports_bad_event_territory(tmp_path: Path) -> None:
    import shutil

    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    path = tmp_path / "config" / "episodes.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("territories: [ESP]", "territories: [XXX]"),
        encoding="utf-8",
    )
    problems = check_project(tmp_path)
    assert [(p.file, p.field) for p in problems] == [
        ("config/episodes.yaml", "oil_crises_stagflation.events.moncloa_pacts.territories")
    ]
