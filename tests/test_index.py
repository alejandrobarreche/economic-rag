"""Índice híbrido con FakeEmbedder: búsqueda densa, BM25, RRF y filtros."""

from __future__ import annotations

import json
import math
from pathlib import Path

from memoria.config import EmbeddingsSettings, Settings, get_settings, index_dir
from memoria.indexing.bm25 import BM25Index
from memoria.indexing.embeddings import FakeEmbedder
from memoria.indexing.fusion import rrf_fuse
from memoria.indexing.run import VECTOR_CACHE_DIR, build_index, load_index, release_index
from memoria.indexing.vector_store import SearchFilters
from memoria.ingest.run import ingest


def test_fake_embedder_is_deterministic_and_normalized() -> None:
    emb = FakeEmbedder(EmbeddingsSettings(provider="fake", model="x"))
    a = emb.embed_query("El sistema monetario internacional")
    b = emb.embed_documents(["El sistema monetario internacional"])[0]
    assert a == b and len(a) == 256
    assert math.isclose(sum(v * v for v in a), 1.0)
    assert sum(v * v for v in emb.embed_query("de la el")) == 0


def test_index_files_and_manifest(settings: Settings) -> None:
    target = index_dir(settings)
    assert (target / "chunks.parquet").exists()
    assert (target / "bm25" / "chunk_ids.json").exists()
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["n_documents"] == 2 and manifest["n_chunks"] >= 4


def test_index_is_skipped_when_unchanged(settings: Settings) -> None:
    assert build_index(settings).skipped


def test_dense_search(settings: Settings) -> None:
    idx = load_index(settings)
    hits = idx.vector_store.search(idx.embedder.embed_query("Fondo Monetario Internacional"), 3)
    assert hits and "bretton_woods" not in hits[0].chunk_id  # ids son hashes
    top = idx.chunks[hits[0].chunk_id]
    assert "Fondo Monetario Internacional" in top.text
    assert 0 < hits[0].score <= 1.0001


def test_bm25_search(settings: Settings) -> None:
    idx = load_index(settings)
    hits = idx.bm25.search("hipotecas de alto riesgo", 5)
    assert hits
    assert "hipotecas" in idx.chunks[hits[0].chunk_id].text
    assert idx.bm25.search("zzzz", 5) == []


def test_bm25_round_trip(tmp_path: Path) -> None:
    index = BM25Index.build(["a", "b"], ["hola mundo económico", "adiós a todos"])
    index.save(tmp_path)
    loaded = BM25Index.load(tmp_path)
    assert [h.chunk_id for h in loaded.search("economico", 2)] == ["a"]


def test_rrf_fusion() -> None:
    fused = rrf_fuse([["a", "b", "c"], ["c", "a"]], k=60)
    assert [item for item, _ in fused] == ["a", "c", "b"]
    assert math.isclose(fused[0][1], 1 / 61 + 1 / 62)


def test_period_and_episode_filters(settings: Settings) -> None:
    idx = load_index(settings)
    vector = idx.embedder.embed_query("sistema monetario bancos centrales crisis")
    only_1950 = idx.vector_store.search(vector, 20, SearchFilters(period=(1950, 1960)))
    assert only_1950
    assert all(idx.chunks[h.chunk_id].period == (1944, 1971) for h in only_1950)
    only_2008 = idx.vector_store.search(vector, 20, SearchFilters(period=(2008, 2015)))
    assert all(idx.chunks[h.chunk_id].period == (2007, 2009) for h in only_2008)
    none = idx.vector_store.search(vector, 20, SearchFilters(period=(1900, 1920)))
    assert none == []
    by_episode = idx.vector_store.search(vector, 20, SearchFilters(episodes=["gfc_2008"]))
    assert by_episode
    assert all("gfc_2008" in idx.chunks[h.chunk_id].episodes for h in by_episode)


def test_index_hash_changes_folder(project_root: Path) -> None:
    other = get_settings(["indexing.chunking.chunk_size=300"], root=project_root)
    base = get_settings(root=project_root)
    assert index_dir(other) != index_dir(base)


def test_warm_up_loads_index_once(settings) -> None:
    from memoria.indexing.run import load_index
    from memoria.pipeline.warmup import warm_up

    report = warm_up(settings)
    assert set(report.timings_ms) == {"index", "embedder"}  # reranker desactivado en tests
    assert load_index(settings) is load_index(settings)


def test_warm_up_skips_api_reranker(project_root) -> None:
    from memoria.config import get_settings
    from memoria.pipeline.warmup import warm_up

    settings = get_settings(["retrieval.reranker.enabled=true"], root=project_root)
    assert "reranker" not in warm_up(settings).timings_ms


def test_rebuild_reuses_cached_vectors(fresh_project: Path, monkeypatch) -> None:
    settings = get_settings(root=fresh_project)
    ingest(settings)
    build_index(settings)
    first = load_index(settings)
    some_id = next(iter(first.chunks))
    before = first.vector_store.vectors([some_id])[some_id]
    release_index(settings)
    calls: list[int] = []
    original = FakeEmbedder.embed_documents

    def counting(self, texts):
        calls.append(len(texts))
        return original(self, texts)

    monkeypatch.setattr(FakeEmbedder, "embed_documents", counting)
    assert not build_index(settings, force=True).skipped
    assert calls == []  # ningún texto nuevo: todos los vectores salen de la caché
    after = load_index(settings).vector_store.vectors([some_id])[some_id]
    assert math.isclose(sum(a * b for a, b in zip(before, after, strict=True)), 1.0, rel_tol=1e-5)
    assert len(list((index_dir(settings) / VECTOR_CACHE_DIR).glob("*.npz"))) == 1
    release_index(settings)
