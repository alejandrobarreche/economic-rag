"""Índice léxico BM25 con ``bm25s`` (minúsculas, sin tildes y sin stopwords en español)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import bm25s

from memoria.textutils import tokenize

IDS_FILE = "chunk_ids.json"


@dataclass
class BM25Hit:
    """Resultado de BM25."""

    chunk_id: str
    score: float


class BM25Index:
    """Índice BM25 sobre los fragmentos, guardado en disco."""

    def __init__(self, model: bm25s.BM25 | None, chunk_ids: list[str]) -> None:
        self.model = model
        self.chunk_ids = chunk_ids

    @classmethod
    def build(cls, chunk_ids: list[str], texts: list[str]) -> BM25Index:
        """Construye el índice."""
        if not texts:
            return cls(None, [])
        model = bm25s.BM25()
        model.index([tokenize(t) for t in texts], show_progress=False)
        return cls(model, list(chunk_ids))

    def save(self, directory: Path) -> None:
        """Guarda el índice y los ids de fragmento."""
        directory.mkdir(parents=True, exist_ok=True)
        if self.model is not None:
            self.model.save(str(directory), show_progress=False)
        (directory / IDS_FILE).write_text(json.dumps(self.chunk_ids), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> BM25Index:
        """Carga un índice guardado."""
        ids_path = directory / IDS_FILE
        if not ids_path.exists():
            raise FileNotFoundError(f"No hay índice BM25 en {directory}: ejecuta `memoria index`")
        chunk_ids = json.loads(ids_path.read_text(encoding="utf-8"))
        if not chunk_ids:
            return cls(None, [])
        model = bm25s.BM25.load(str(directory), show_progress=False)
        return cls(model, chunk_ids)

    def search(self, query: str, top_k: int) -> list[BM25Hit]:
        """Fragmentos con puntuación BM25 positiva, de mayor a menor."""
        tokens = tokenize(query)
        if self.model is None or not tokens:
            return []
        k = min(top_k, len(self.chunk_ids))
        docs, scores = self.model.retrieve([tokens], k=k, show_progress=False)
        return [
            BM25Hit(self.chunk_ids[int(d)], float(s))
            for d, s in zip(docs[0], scores[0], strict=True)
            if s > 0
        ]
