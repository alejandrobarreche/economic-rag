"""Fixtures compartidas: un proyecto de test con datos sintéticos, ingerido una sola vez."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import make_project

from memoria.config import Settings, get_settings, load_catalog
from memoria.contracts import Catalog
from memoria.indexing.run import build_index
from memoria.ingest.run import ingest


@pytest.fixture(scope="session")
def project_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Proyecto de test con ingesta e índice construidos una vez por sesión. No modificar."""
    root = make_project(tmp_path_factory.mktemp("memoria"))
    settings = get_settings(root=root)
    ingest(settings)
    build_index(settings)
    return root


@pytest.fixture(scope="session")
def settings(project_root: Path) -> Settings:
    """Configuración del proyecto de test."""
    return get_settings(root=project_root)


@pytest.fixture(scope="session")
def catalog(project_root: Path) -> Catalog:
    """Catálogo del proyecto de test."""
    return load_catalog(project_root)


@pytest.fixture
def fresh_project(tmp_path: Path) -> Path:
    """Proyecto de test nuevo, sin ingerir, que el test puede modificar."""
    return make_project(tmp_path)
