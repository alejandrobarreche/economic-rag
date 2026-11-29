"""Embedders registrados: ``sentence_transformers`` (real) y ``fake`` (tests)."""

from __future__ import annotations

import hashlib
import math
from abc import ABC, abstractmethod
from collections import Counter

from memoria import registry
from memoria.config import EmbeddingsSettings
from memoria.textutils import tokenize


class EmbedderError(RuntimeError):
    """Error del embedder."""


class Embedder(ABC):
    """Convierte textos en vectores."""

    def __init__(self, settings: EmbeddingsSettings) -> None:
        self.settings = settings

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Dimensión de los vectores."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Vectores de pasajes."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Vector de una consulta."""


@registry.embedders.register("sentence_transformers")
class SentenceTransformersEmbedder(Embedder):
    """Modelo local de sentence-transformers con los prefijos o la instrucción de la
    configuración (``passage: `` de e5, ``Instruct: …`` de Qwen3)."""

    def __init__(self, settings: EmbeddingsSettings) -> None:
        super().__init__(settings)
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbedderError(
                'sentence-transformers no está instalado: ejecuta pip install -e ".[embeddings]"'
            ) from exc
        self.model = SentenceTransformer(settings.model)
        if settings.max_seq_length:
            self.model.max_seq_length = settings.max_seq_length

    @property
    def dimension(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(
            texts,
            batch_size=self.settings.batch_size,
            normalize_embeddings=self.settings.normalize,
            show_progress_bar=False,
        )
        return [list(map(float, v)) for v in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self.settings.passage_prefix + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([self.settings.query_prefix + text])[0]


@registry.embedders.register("fake")
class FakeEmbedder(Embedder):
    """Determinista: bolsa de palabras con hashing a 256 dimensiones, normalizada.

    Recupera por coincidencia de palabras, lo justo para los tests. Ignora los prefijos.
    """

    DIMENSION = 256

    @property
    def dimension(self) -> int:
        return self.DIMENSION

    def _vector(self, text: str) -> list[float]:
        counts = Counter(
            int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % self.DIMENSION
            for token in tokenize(text)
        )
        vector = [0.0] * self.DIMENSION
        for index, count in counts.items():
            vector[index] = float(count)
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def get_embedder(settings: EmbeddingsSettings) -> Embedder:
    """Embedder registrado con el nombre de la configuración."""
    return registry.embedders.get(settings.provider)(settings)
