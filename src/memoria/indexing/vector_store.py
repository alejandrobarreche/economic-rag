"""Almacenes vectoriales registrados: ``qdrant_local`` (Qdrant embebido, sin Docker)."""

from __future__ import annotations

import atexit
import math
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from qdrant_client import QdrantClient, models

from memoria import registry
from memoria.contracts import Chunk

COLLECTION = "chunks"
_CLIENTS: dict[Path, QdrantClient] = {}


@dataclass
class SearchFilters:
    """Filtros de metadatos.

    Un fragmento pasa si su periodo se solapa con ``period``, si comparte algún episodio
    con ``episodes`` o si no tiene periodo ni episodios (no hay información para excluirlo).
    Sin filtros, pasan todos.
    """

    period: tuple[int, int] | None = None
    episodes: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return self.period is None and not self.episodes

    def matches(self, chunk: Chunk) -> bool:
        """Misma regla que el filtro de Qdrant, aplicada en Python (para BM25)."""
        if self.empty or (chunk.period is None and not chunk.episodes):
            return True
        if (
            self.period
            and chunk.period
            and chunk.period[0] <= self.period[1]
            and chunk.period[1] >= self.period[0]
        ):
            return True
        return bool(set(self.episodes) & set(chunk.episodes))


@dataclass
class VectorHit:
    """Resultado de una búsqueda densa."""

    chunk_id: str
    score: float


class VectorStore(ABC):
    """Almacén de vectores de fragmentos."""

    @abstractmethod
    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        """Inserta o reemplaza fragmentos con sus vectores."""

    @abstractmethod
    def search(
        self, vector: list[float], top_k: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        """Fragmentos más similares (similitud coseno)."""

    @abstractmethod
    def similarities(self, vector: list[float], chunk_ids: list[str]) -> dict[str, float]:
        """Similitud coseno entre ``vector`` y los fragmentos indicados."""

    @abstractmethod
    def vectors(self, chunk_ids: list[str]) -> dict[str, list[float]]:
        """Vector guardado de cada fragmento indicado."""


def cosine(a: list[float], b: list[float]) -> float:
    """Similitud coseno entre dos vectores."""
    na = math.sqrt(sum(v * v for v in a)) or 1.0
    nb = math.sqrt(sum(v * v for v in b)) or 1.0
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


def _client(path: Path) -> QdrantClient:
    """Un cliente por carpeta: Qdrant local no admite dos clientes sobre la misma ruta."""
    path = path.resolve()
    if path not in _CLIENTS:
        path.mkdir(parents=True, exist_ok=True)
        _CLIENTS[path] = QdrantClient(path=str(path))
    return _CLIENTS[path]


def close_clients(path: Path | None = None) -> None:
    """Cierra los clientes abiertos (todos o el de ``path``)."""
    targets = [path.resolve()] if path else list(_CLIENTS)
    for target in targets:
        client = _CLIENTS.pop(target, None)
        if client is not None:
            client.close()


atexit.register(close_clients)


def point_id(chunk_id: str) -> str:
    """Id de punto estable a partir del id del fragmento."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


@registry.vector_stores.register("qdrant_local")
class QdrantLocalStore(VectorStore):
    """Colección Qdrant en ``data/index/<hash>/qdrant`` con payload de procedencia."""

    def __init__(self, path: Path, dimension: int, *, create: bool = False) -> None:
        self.path = path
        self.client = _client(path)
        exists = self.client.collection_exists(COLLECTION)
        if create:
            if exists:
                self.client.delete_collection(COLLECTION)
            self.client.create_collection(
                COLLECTION,
                vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE),
            )
        elif not exists:
            raise FileNotFoundError(f"No hay colección Qdrant en {path}: ejecuta `memoria index`")

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        points = [
            models.PointStruct(
                id=point_id(chunk.chunk_id),
                vector=vector,
                payload={
                    "chunk_id": chunk.chunk_id,
                    "source_id": chunk.source_id,
                    "doc_id": chunk.doc_id,
                    "episodes": chunk.episodes,
                    "period_start": chunk.period[0] if chunk.period else None,
                    "period_end": chunk.period[1] if chunk.period else None,
                    "has_period": chunk.period is not None,
                },
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        for start in range(0, len(points), 256):
            self.client.upsert(COLLECTION, points=points[start : start + 256])

    @staticmethod
    def build_filter(filters: SearchFilters | None) -> models.Filter | None:
        """Filtro Qdrant equivalente a :class:`SearchFilters`."""
        if filters is None or filters.empty:
            return None
        alternatives: list[models.Condition] = [
            models.Filter(
                must=[
                    models.FieldCondition(key="has_period", match=models.MatchValue(value=False)),
                    models.IsEmptyCondition(is_empty=models.PayloadField(key="episodes")),
                ]
            )
        ]
        if filters.period:
            start, end = filters.period
            alternatives.append(
                models.Filter(
                    must=[
                        models.FieldCondition(key="period_start", range=models.Range(lte=end)),
                        models.FieldCondition(key="period_end", range=models.Range(gte=start)),
                    ]
                )
            )
        if filters.episodes:
            alternatives.append(
                models.FieldCondition(key="episodes", match=models.MatchAny(any=filters.episodes))
            )
        return models.Filter(should=alternatives)

    def search(
        self, vector: list[float], top_k: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        response = self.client.query_points(
            COLLECTION,
            query=vector,
            query_filter=self.build_filter(filters),
            limit=top_k,
            with_payload=["chunk_id"],
        )
        return [VectorHit(p.payload["chunk_id"], float(p.score)) for p in response.points]

    def vectors(self, chunk_ids: list[str]) -> dict[str, list[float]]:
        if not chunk_ids:
            return {}
        records = self.client.retrieve(
            COLLECTION,
            ids=[point_id(c) for c in chunk_ids],
            with_payload=["chunk_id"],
            with_vectors=True,
        )
        return {r.payload["chunk_id"]: list(r.vector) for r in records}

    def similarities(self, vector: list[float], chunk_ids: list[str]) -> dict[str, float]:
        return {cid: cosine(vector, other) for cid, other in self.vectors(chunk_ids).items()}


def get_vector_store(
    provider: str, path: Path, dimension: int, *, create: bool = False
) -> VectorStore:
    """Almacén vectorial registrado con el nombre de la configuración."""
    return registry.vector_stores.get(provider)(path, dimension, create=create)
