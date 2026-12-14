"""Recuperación: consultas bilingües para BM25."""

from __future__ import annotations

from pathlib import Path

from helpers import FIXTURES

from memoria.config import get_settings, load_catalog
from memoria.contracts import QuestionType, SubQuestion
from memoria.indexing.run import build_index, load_index
from memoria.ingest.fetch import import_files
from memoria.ingest.run import ingest
from memoria.pipeline.retrieve import Retriever, text_query

QUESTION = "¿Qué provocó el hundimiento de la Gran Depresión?"


def _sq(**extra) -> SubQuestion:
    return SubQuestion(
        id="q1",
        text=QUESTION,
        type=QuestionType.qualitative,
        episodes=["great_depression"],
        period=(1929, 1939),
        **extra,
    )


def test_text_query_adds_english_terms(project_root: Path) -> None:
    catalog = load_catalog(project_root)
    plain = text_query(_sq(), catalog)
    bilingual = text_query(_sq(query_en="causes of the Great Depression"), catalog, english=True)
    assert "wall street crash" not in plain
    assert bilingual.startswith(plain)
    assert "Great Depression" in bilingual and "wall street crash" in bilingual
    assert bilingual.endswith("causes of the Great Depression")


def test_spanish_question_finds_english_text(fresh_project: Path) -> None:
    settings = get_settings(root=fresh_project)
    import_files("fx_texts", settings, [FIXTURES / "extra" / "great_depression_en.txt"])
    ingest(settings)
    build_index(settings)
    catalog = load_catalog(fresh_project)
    idx = load_index(settings)
    english_chunks = {cid for cid, c in idx.chunks.items() if "Wall Street crash" in c.text}
    assert english_chunks

    before = {h.chunk_id for h in idx.bm25.search(text_query(_sq(), catalog), 20)}
    after = {h.chunk_id for h in idx.bm25.search(text_query(_sq(), catalog, english=True), 20)}
    assert not before & english_chunks
    assert after & english_chunks

    found = Retriever(settings, catalog).text_evidence(_sq())
    assert any(ev.chunk_id in english_chunks for ev in found)
