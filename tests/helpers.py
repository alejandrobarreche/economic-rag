"""Construcción de proyectos de test en carpetas temporales (datos sintéticos)."""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"

TEST_SETTINGS_OVERRIDES = {
    ("indexing", "chunking", "chunk_size"): 400,
    ("indexing", "chunking", "chunk_overlap"): 80,
    ("indexing", "embeddings", "provider"): "fake",
    ("indexing", "embeddings", "model"): "fake-bow-256",
    ("retrieval", "gate", "min_dense_similarity"): 0.15,
    ("retrieval", "reranker", "enabled"): False,
    ("llm", "provider"): "fake",
    ("llm", "model"): "fake",
    ("llm", "cache"): "off",
    ("retrieval", "reranker", "cache"): "off",
    ("pipeline", "replay_on_failure"): False,
    ("ingest", "text_repair", "provider"): "fake",
}

# Composición ficticia de la zona euro para probar agregados calculados.
TEST_EMU_MEMBERS = ["ESP", "DEU", "FRA"]


def make_project(base: Path) -> Path:
    """Crea en ``base`` un proyecto completo con la configuración real y datos sintéticos."""
    root = base / "project"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    shutil.copy(FIXTURES / "sources.yaml", root / "config" / "sources.yaml")

    settings_path = root / "config" / "settings.yaml"
    settings = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    for keys, value in TEST_SETTINGS_OVERRIDES.items():
        node = settings
        for key in keys[:-1]:
            node = node[key]
        node[keys[-1]] = value
    settings_path.write_text(yaml.safe_dump(settings, allow_unicode=True), encoding="utf-8")

    territories_path = root / "config" / "territories.yaml"
    territories = yaml.safe_load(territories_path.read_text(encoding="utf-8"))
    fixture_ids = {
        s["id"]
        for s in yaml.safe_load((FIXTURES / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    }
    for ter in territories["territories"]:
        # Los códigos de agregado de las fuentes reales no existen en el inventario sintético.
        ter["source_codes"] = {
            k: v for k, v in (ter.get("source_codes") or {}).items() if k in fixture_ids
        }
        if ter["code"] == "EMU":
            ter["members"] = list(TEST_EMU_MEMBERS)
    territories_path.write_text(yaml.safe_dump(territories, allow_unicode=True), encoding="utf-8")

    shutil.copytree(FIXTURES / "raw", root / "data" / "raw")
    (root / "eval").mkdir()
    questions = REPO_ROOT / "eval" / "questions.yaml"
    if questions.exists():
        shutil.copy(questions, root / "eval" / "questions.yaml")
    return root
