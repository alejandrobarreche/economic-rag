"""Indexación (``memoria index``): fragmentos, embeddings, Qdrant y BM25.

Todo se escribe en ``data/index/<hash>/``, con el hash de la sección ``indexing``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from memoria.config import Settings, index_dir, index_hash, load_sources
from memoria.contracts import Chunk, Document
from memoria.indexing.bm25 import BM25Index
from memoria.indexing.chunking import get_chunker
from memoria.indexing.embeddings import Embedder, get_embedder
from memoria.indexing.vector_store import VectorStore, close_clients, get_vector_store
from memoria.ingest.run import read_documents

CHUNKS_FILE = "chunks.parquet"
MANIFEST_FILE = "manifest.json"
# Vectores ya calculados, por huella del texto: un índice nuevo solo calcula los que faltan.
# Se guardan por tandas para no perder el trabajo hecho si la indexación se corta.
VECTOR_CACHE_DIR = "vector_cache"
EMBED_BATCH = 4096
UPSERT_BATCH = 4096


class IndexNotFoundError(FileNotFoundError):
    """No existe el índice para la configuración actual."""


@dataclass
class IndexResult:
    """Resultado de ``memoria index``."""

    path: Path
    n_chunks: int
    skipped: bool


def interim_fingerprint(settings: Settings) -> str:
    """Huella de los documentos de ``data/interim/documents/``."""
    digest = hashlib.sha256()
    for path in sorted((settings.paths.interim / "documents").glob("*.jsonl")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def load_interim_documents(settings: Settings) -> list[Document]:
    """Todos los documentos ingeridos."""
    return [
        doc
        for path in sorted((settings.paths.interim / "documents").glob("*.jsonl"))
        for doc in read_documents(path)
    ]


def write_chunks(path: Path, chunks: list[Chunk]) -> None:
    """Guarda los fragmentos en Parquet."""
    rows = [c.model_dump(mode="json") for c in chunks]
    for row in rows:
        row["period"] = list(row["period"]) if row["period"] else None
    schema = pa.schema(
        [
            ("chunk_id", pa.string()),
            ("doc_id", pa.string()),
            ("source_id", pa.string()),
            ("text", pa.string()),
            ("embed_text", pa.string()),
            ("doc_title", pa.string()),
            ("kind", pa.string()),
            ("language", pa.string()),
            ("years_mentioned", pa.list_(pa.int32())),
            ("extraction", pa.list_(pa.string())),
            ("repaired_chars", pa.int32()),
            ("section_path", pa.list_(pa.string())),
            ("page_start", pa.int32()),
            ("page_end", pa.int32()),
            ("episodes", pa.list_(pa.string())),
            ("period", pa.list_(pa.int32())),
            ("position", pa.int32()),
            ("strategy", pa.string()),
            ("char_count", pa.int32()),
        ]
    )
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)


def read_chunks(path: Path) -> list[Chunk]:
    """Lee los fragmentos de Parquet."""
    return [Chunk.model_validate(row) for row in pq.read_table(path).to_pylist()]


def text_key(text: str) -> str:
    """Huella del texto que se convierte en vector."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _read_vector_cache(cache: Path) -> tuple[dict[str, tuple[int, int]], list[np.ndarray]]:
    """Huella → (tanda, fila) de todas las tandas guardadas."""
    where: dict[str, tuple[int, int]] = {}
    shards: list[np.ndarray] = []
    for path in sorted(cache.glob("*.npz")):
        with np.load(path) as data:
            keys, vectors = data["keys"], data["vectors"]
        for row, key in enumerate(keys.tolist()):
            where[key] = (len(shards), row)
        shards.append(vectors)
    return where, shards


def embed_with_cache(embedder: Embedder, texts: list[str], cache: Path) -> tuple[np.ndarray, int]:
    """Vectores de ``texts``; reutiliza los de ``cache`` y guarda allí los nuevos por tandas.

    Devuelve la matriz (float32, una fila por texto) y cuántos vectores se reutilizaron.
    """
    cache.mkdir(parents=True, exist_ok=True)
    keys = [text_key(t) for t in texts]
    where, shards = _read_vector_cache(cache)
    out = np.zeros((len(texts), embedder.dimension), dtype=np.float32)
    missing: dict[str, list[int]] = {}
    for i, key in enumerate(keys):
        if key in where:
            shard, row = where[key]
            out[i] = shards[shard][row]
        else:
            missing.setdefault(key, []).append(i)
    reused = len(texts) - sum(len(v) for v in missing.values())
    pending = list(missing)
    for start in range(0, len(pending), EMBED_BATCH):
        batch = pending[start : start + EMBED_BATCH]
        vectors = np.asarray(
            embedder.embed_documents([texts[missing[k][0]] for k in batch]), dtype=np.float32
        )
        for key, vector in zip(batch, vectors, strict=True):
            out[missing[key]] = vector
        name = f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}.npz"
        np.savez(cache / name, keys=np.array(batch), vectors=vectors)
    return out, reused


def compact_vector_cache(cache: Path, texts: list[str], vectors: np.ndarray) -> None:
    """Deja en la caché solo los vectores del índice actual, en una tanda."""
    keys = [text_key(t) for t in texts]
    unique = {k: i for i, k in enumerate(keys)}
    tmp = cache / "current.npz.part"
    with tmp.open("wb") as fh:
        np.savez(fh, keys=np.array(list(unique)), vectors=vectors[list(unique.values())])
    for path in cache.glob("*.npz"):
        path.unlink()
    tmp.replace(cache / "current.npz")


def build_index(settings: Settings, *, force: bool = False) -> IndexResult:
    """Fragmenta, calcula embeddings y escribe el índice si ha cambiado algo."""
    target = index_dir(settings)
    fingerprint = interim_fingerprint(settings)
    manifest_path = target / MANIFEST_FILE
    indexing_config = settings.indexing.model_dump(mode="json")
    if manifest_path.exists() and not force:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("indexing") == indexing_config and manifest.get("interim") == fingerprint:
            return IndexResult(target, int(manifest["n_chunks"]), skipped=True)

    documents = load_interim_documents(settings)
    patterns = {s.id: s.drop_patterns for s in load_sources(settings.root) if s.drop_patterns}
    chunker = get_chunker(settings.indexing.chunking, patterns)
    chunks = [chunk for doc in documents for chunk in chunker.split(doc)]
    embedder = get_embedder(settings.indexing.embeddings)
    texts = [c.embed_text or c.text for c in chunks]
    target.mkdir(parents=True, exist_ok=True)
    vectors, _ = embed_with_cache(embedder, texts, target / VECTOR_CACHE_DIR)

    write_chunks(target / CHUNKS_FILE, chunks)
    store = get_vector_store(
        settings.indexing.vector_store.provider,
        target / "qdrant",
        embedder.dimension,
        create=True,
    )
    for start in range(0, len(chunks), UPSERT_BATCH):
        end = start + UPSERT_BATCH
        store.upsert(chunks[start:end], vectors[start:end].tolist())
    BM25Index.build([c.chunk_id for c in chunks], texts).save(target / "bm25")
    compact_vector_cache(target / VECTOR_CACHE_DIR, texts, vectors)
    manifest = {
        "index_hash": index_hash(settings),
        "indexing": indexing_config,
        "interim": fingerprint,
        "n_chunks": len(chunks),
        "n_documents": len(documents),
        "created_at": datetime.now(UTC).isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return IndexResult(target, len(chunks), skipped=False)


@dataclass
class LoadedIndex:
    """Índice listo para buscar."""

    path: Path
    chunks: dict[str, Chunk]
    embedder: Embedder
    vector_store: VectorStore
    bm25: BM25Index


_LOADED: dict[tuple[Path, str], LoadedIndex] = {}


def load_index(settings: Settings) -> LoadedIndex:
    """Carga (y guarda en memoria) el índice de la configuración actual."""
    target = index_dir(settings)
    manifest_path = target / MANIFEST_FILE
    if not manifest_path.exists():
        raise IndexNotFoundError(
            f"No hay índice en {target} para esta configuración: ejecuta `memoria index`"
        )
    stamp = manifest_path.read_text(encoding="utf-8")
    key = (target.resolve(), hashlib.sha256(stamp.encode()).hexdigest())
    if key not in _LOADED:
        embedder = get_embedder(settings.indexing.embeddings)
        _LOADED[key] = LoadedIndex(
            path=target,
            chunks={c.chunk_id: c for c in read_chunks(target / CHUNKS_FILE)},
            embedder=embedder,
            vector_store=get_vector_store(
                settings.indexing.vector_store.provider, target / "qdrant", embedder.dimension
            ),
            bm25=BM25Index.load(target / "bm25"),
        )
    return _LOADED[key]


def release_index(settings: Settings) -> None:
    """Libera el índice cargado y su cliente Qdrant."""
    target = index_dir(settings).resolve()
    for key in [k for k in _LOADED if k[0] == target]:
        del _LOADED[key]
    close_clients(target / "qdrant")
