"""Tests de la carga de configuración."""

from pathlib import Path

import pytest

from memoria.config import ConfigError, get_settings, index_hash, settings_hash
from memoria.registry import Registry, RegistryError

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_loads_real_settings() -> None:
    settings = get_settings(root=REPO_ROOT)
    assert settings.project.year_min == 1900
    assert settings.retrieval.rrf_k == 60
    assert settings.llm.provider == "openai_compatible"
    assert settings.root == REPO_ROOT
    assert settings.paths.raw == REPO_ROOT / "data" / "raw"


def test_overrides_are_parsed_as_yaml() -> None:
    settings = get_settings(
        [
            "indexing.chunking.chunk_size=500",
            "pipeline.semantic_check=true",
            "llm.model=null",
            'llm.provider="fake"',
            "retrieval.gate.min_dense_similarity=0.5",
        ],
        root=REPO_ROOT,
    )
    assert settings.indexing.chunking.chunk_size == 500
    assert settings.pipeline.semantic_check is True
    assert settings.llm.model is None
    assert settings.llm.provider == "fake"
    assert settings.retrieval.gate.min_dense_similarity == 0.5


def test_unknown_key_gives_clear_error() -> None:
    with pytest.raises(ConfigError, match=r"inexistente: «indexing\.chunking\.tamano»"):
        get_settings(["indexing.chunking.tamano=3"], root=REPO_ROOT)


def test_malformed_override() -> None:
    with pytest.raises(ConfigError, match="mal formada"):
        get_settings(["indexing.chunking.chunk_size"], root=REPO_ROOT)


def test_invalid_type_is_rejected() -> None:
    with pytest.raises(ConfigError):
        get_settings(["indexing.chunking.chunk_size=mucho"], root=REPO_ROOT)


def test_hashes_are_stable_and_scoped() -> None:
    base = get_settings(root=REPO_ROOT)
    again = get_settings(root=REPO_ROOT)
    assert settings_hash(base) == settings_hash(again)
    assert len(settings_hash(base)) == 12
    assert index_hash(base) == index_hash(again)

    other_llm = get_settings(["llm.temperature=0.5"], root=REPO_ROOT)
    assert settings_hash(other_llm) != settings_hash(base)
    assert index_hash(other_llm) == index_hash(base)

    other_chunks = get_settings(["indexing.chunking.chunk_size=500"], root=REPO_ROOT)
    assert index_hash(other_chunks) != index_hash(base)


def test_root_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "settings.yaml").write_text(
        (REPO_ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setenv("MEMORIA_ROOT", str(tmp_path))
    assert get_settings().root == tmp_path.resolve()


def test_registry() -> None:
    reg: Registry[type] = Registry("pruebas")

    @reg.register("uno")
    class Uno:
        pass

    assert reg.get("uno") is Uno
    assert "uno" in reg.names()
    with pytest.raises(RegistryError, match="Registrados"):
        reg.get("dos")
