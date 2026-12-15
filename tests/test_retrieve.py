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


# --- Variedad y duplicados (select) con un índice simulado ---------------------------


class _Store:
    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self._vectors = vectors

    def vectors(self, chunk_ids: list[str]) -> dict[str, list[float]]:
        return {c: self._vectors[c] for c in chunk_ids if c in self._vectors}


def _retriever(project_root: Path, chunks: dict[str, tuple[str, str, list[float]]], **cfg):
    """``chunks``: chunk_id → (source_id, título del documento, vector)."""
    from memoria.contracts import Chunk, Download, SourceRecord
    from memoria.indexing.run import LoadedIndex

    overrides = [f"retrieval.{k}={'null' if v is None else v}" for k, v in cfg.items()]
    settings = get_settings(overrides, root=project_root)
    index = LoadedIndex(
        path=project_root,
        chunks={
            cid: Chunk(
                chunk_id=cid, doc_id=cid.rsplit(":", 1)[0], source_id=src, text=cid,
                position=0, strategy="test", char_count=3,
            )
            for cid, (src, _, _) in chunks.items()
        },
        embedder=None,
        vector_store=_Store({cid: v for cid, (_, _, v) in chunks.items()}),
        bm25=None,
    )  # fmt: skip
    wiki = {
        "es": SourceRecord(
            id="wiki_es", title="W es", publisher="Wikimedia",
            category="encyclopedia", kind="document", format="html",
            origin="download", status="candidate",
            downloads=[Download(url="https://x/es", filename="es-bw.html", title="Acuerdos",
                                same_article="wiki_en:en-bw.html")],
        ),
        "en": SourceRecord(
            id="wiki_en", title="W en", publisher="Wikimedia",
            category="encyclopedia", kind="document", format="html",
            origin="download", status="candidate",
            downloads=[Download(url="https://x/en", filename="en-bw.html", title="BW system")],
        ),
    }  # fmt: skip
    retriever = Retriever(settings, load_catalog(project_root), {s.id: s for s in wiki.values()})
    retriever._index = index
    retriever._titles = {cid.rsplit(":", 1)[0]: title for cid, (_, title, _) in chunks.items()}
    return retriever


def _ranked(*ids: str) -> list[tuple[str, float]]:
    return [(cid, 1.0 / (n + 1)) for n, cid in enumerate(ids)]


def test_max_per_document(project_root: Path) -> None:
    chunks = {
        "a:1": ("s", "A", [1, 0, 0]), "a:2": ("s", "A", [0, 1, 0]),
        "a:3": ("s", "A", [0, 0, 1]), "b:1": ("s", "B", [1, 1, 0]),
    }  # fmt: skip
    r = _retriever(project_root, chunks, max_per_document=2, dedup_similarity=None)
    selected, concordant = r.select(_ranked("a:1", "a:2", "a:3", "b:1"))
    assert selected == ["a:1", "a:2", "b:1"]
    assert concordant == {}


def test_near_duplicates_become_concordant(project_root: Path) -> None:
    chunks = {
        "a:1": ("s", "A", [1.0, 0.0]), "b:1": ("s", "B", [0.99, 0.05]),
        "c:1": ("s", "C", [0.0, 1.0]),
    }  # fmt: skip
    r = _retriever(project_root, chunks, max_per_document=None, dedup_similarity=0.92)
    selected, concordant = r.select(_ranked("a:1", "b:1", "c:1"))
    assert selected == ["a:1", "c:1"]
    [copy] = concordant["a:1"]
    assert copy.chunk_id == "b:1" and copy.reason == "similar" and copy.similarity > 0.99


def test_same_article_in_other_language_shares_quota(project_root: Path) -> None:
    chunks = {
        "wiki_es:x:1": ("wiki_es", "Acuerdos", [1, 0, 0, 0]),
        "wiki_es:x:2": ("wiki_es", "Acuerdos", [0, 1, 0, 0]),
        "wiki_en:y:1": ("wiki_en", "BW system", [0, 0, 1, 0]),
        "other:z:1": ("s", "Otro", [0, 0, 0, 1]),
    }
    r = _retriever(project_root, chunks, max_per_document=2, dedup_similarity=0.92)
    selected, concordant = r.select(
        _ranked("wiki_es:x:1", "wiki_es:x:2", "wiki_en:y:1", "other:z:1")
    )
    assert selected == ["wiki_es:x:1", "wiki_es:x:2", "other:z:1"]
    [copy] = concordant["wiki_es:x:1"]
    assert copy.chunk_id == "wiki_en:y:1" and copy.reason == "same_article"


def test_best_text_evidences_carry_neighbors(project_root: Path) -> None:
    from memoria.contracts import EvidenceSet, ValidatedPlan
    from memoria.pipeline.draft import build_draft_input

    settings = get_settings(
        [
            "retrieval.neighbor_top_n=1",
            "retrieval.max_per_document=null",
            "retrieval.top_k_final=1",
        ],
        root=project_root,
    )
    catalog = load_catalog(project_root)
    retriever = Retriever(settings, catalog)
    sq = SubQuestion(
        id="q1", text="¿Qué instituciones creó el sistema de Bretton Woods?",
        type=QuestionType.qualitative, episodes=["bretton_woods_postwar"], period=(1944, 1971),
    )  # fmt: skip
    found = retriever.text_evidence(sq)
    chunks = retriever.index().chunks
    first, rest = found[0], found[1:]
    selected = {e.chunk_id for e in found}
    doc_id, _, n = first.chunk_id.rpartition(":")
    for step, context in ((-1, first.context_before), (1, first.context_after)):
        neighbor = chunks.get(f"{doc_id}:{int(n) + step}")
        expected = neighbor.text if neighbor and neighbor.chunk_id not in selected else None
        assert context == expected
    assert first.context_before or first.context_after
    assert all(e.context_before is None and e.context_after is None for e in rest)

    from memoria.config import load_templates
    from memoria.contracts import QueryPlan

    vplan = ValidatedPlan(
        plan=QueryPlan(question="?", type="qualitative", template="qualitative", subquestions=[sq])
    )
    evidences = [e.model_copy(update={"evidence_id": f"E{i}"}) for i, e in enumerate(found, 1)]
    draft_input = build_draft_input(
        vplan,
        EvidenceSet(evidences=evidences),
        load_templates(project_root).templates["qualitative"],
    )
    assert draft_input.evidences[0].context_after == first.context_after
    assert draft_input.evidences[0].context_before == first.context_before


class _RecordingReranker:
    def __init__(self) -> None:
        self.queries: list[tuple[str, list[str]]] = []

    def score_logged(self, query: str, texts: list[str]) -> tuple[list[float], object]:
        self.queries.append((query, texts))
        return [0.5 if "great depression" in query.lower() else 0.1 for _ in texts], object()


def test_english_chunks_reranked_with_english_query(project_root: Path, monkeypatch) -> None:
    chunks = {"es:1": ("s", "A", [1, 0]), "en:1": ("s", "B", [0, 1])}
    fake = _RecordingReranker()
    monkeypatch.setattr("memoria.pipeline.retrieve.get_reranker", lambda settings: fake)

    plain = _retriever(project_root, chunks)
    plain.index().chunks["en:1"].language = "en"
    query = text_query(_sq(), plain.catalog)
    assert set(plain.rerank(_sq(), query, ["es:1", "en:1"])) == {"es:1", "en:1"}
    assert fake.queries == [(query, ["es:1", "en:1"])]

    fake.queries.clear()
    split = _retriever(project_root, chunks, **{"reranker.english_query": "true"})
    split.index().chunks["en:1"].language = "en"
    scores = split.rerank(_sq(), query, ["es:1", "en:1"])
    english = text_query(_sq(), split.catalog, english=True)
    assert fake.queries == [(query, ["es:1"]), (english, ["en:1"])]
    assert scores == {"es:1": 0.1, "en:1": 0.5}
    assert len(split.rerank_calls) == 2


# --- Búsqueda por apartados al comparar episodios -------------------------------------


def _compared(project_root: Path, monkeypatch, passages: int, found: dict, episodes=None):
    """Recupera una comparación con ``found``: (apartado | "general", episodio) → lista de
    (chunk_id, similitud densa). Devuelve el plan, la configuración y las evidencias."""
    from memoria.contracts import Citation, Evidence, QueryPlan, ValidatedPlan

    ids = {cid for hits in found.values() for cid, _ in hits}
    axis = sorted(ids)
    chunks = {cid: ("s", cid, [float(cid == a) for a in axis]) for cid in ids}
    retriever = _retriever(project_root, chunks, section_passages=passages)
    searched: list[tuple[str, str]] = []

    def text_evidence(self, sq):
        key = next((k for k in ("monetaria", "fiscal") if k in sq.text), "general")
        searched.append((key, sq.episodes[0]))
        return [
            Evidence(
                evidence_id="E?", kind="text", subquestion_ids=[sq.id], text=cid, chunk_id=cid,
                citation=Citation(source_id="s", title=cid, publisher="P"),
                dense_similarity=sim, context_before="antes",
            )
            for cid, sim in found.get((key, sq.episodes[0]), [])
        ]  # fmt: skip

    monkeypatch.setattr(Retriever, "text_evidence", text_evidence)
    subquestions = [
        SubQuestion(id=f"q{n}", text=f"¿Qué diferencias hay? ({ep})", type="comparative",
                    episodes=[ep])
        for n, ep in enumerate(episodes or ["great_depression", "gfc_2008"], start=1)
    ]  # fmt: skip
    vplan = ValidatedPlan(
        plan=QueryPlan(question="¿Qué diferencias hay?", type="comparative",
                       template="comparative", subquestions=subquestions)
    )  # fmt: skip
    return vplan, retriever, retriever.retrieve(vplan), searched


FOUND = {
    ("general", "great_depression"): [("g29", 0.9), ("weak29", 0.01)],
    ("general", "gfc_2008"): [("g08", 0.9)],
    # Repetido, por debajo del umbral, el que la búsqueda general no respaldaba, y dos más.
    ("monetaria", "great_depression"): [
        ("g29", 0.9), ("low", 0.01), ("weak29", 0.8), ("m29", 0.7), ("extra", 0.6),
    ],
    ("fiscal", "gfc_2008"): [("f08", 0.8)],
}  # fmt: skip


def test_compared_episodes_search_each_section(project_root: Path, monkeypatch) -> None:
    from memoria.pipeline.gate import apply_gate

    vplan, r, evidence, searched = _compared(project_root, monkeypatch, 2, FOUND)
    assert len(searched) == 6
    added = [(e.chunk_id, e.section_id, e.subquestion_ids) for e in evidence.evidences
             if e.section_id]  # fmt: skip
    assert added == [
        ("weak29", "monetary_policy", ["q1"]),
        ("m29", "monetary_policy", ["q1"]),
        ("f08", "fiscal_policy", ["q2"]),
    ]
    assert all(e.context_before is None for e in evidence.evidences if e.section_id)

    _, kept = apply_gate(vplan, evidence, r.settings, r.catalog)
    assert [e.chunk_id for e in kept.evidences] == ["g29", "weak29", "m29", "g08", "f08"]
    assert [e.evidence_id for e in kept.evidences] == ["E1", "E2", "E3", "E4", "E5"]


def test_section_search_only_when_enabled_and_comparing(project_root: Path, monkeypatch) -> None:
    _, _, off, searched = _compared(project_root, monkeypatch, 0, FOUND)
    assert len(searched) == 2 and not any(e.section_id for e in off.evidences)
    _, _, single, searched = _compared(project_root, monkeypatch, 2, FOUND, ["great_depression"])
    assert len(searched) == 1 and not any(e.section_id for e in single.evidences)


def test_sections_do_not_replace_general_support(project_root: Path, monkeypatch) -> None:
    from memoria.pipeline.gate import apply_gate

    found = {**FOUND, ("general", "gfc_2008"): [("g08", 0.01)]}
    vplan, r, evidence, _ = _compared(project_root, monkeypatch, 2, found)
    decision, kept = apply_gate(vplan, evidence, r.settings, r.catalog)
    assert decision.per_subquestion == {"q1": "sufficient", "q2": "insufficient"}
    assert "f08" not in {e.chunk_id for e in kept.evidences}


def test_failed_section_search_keeps_the_answer(project_root: Path, monkeypatch) -> None:
    from memoria.pipeline.rerank import RerankerError

    vplan, r, _, _ = _compared(project_root, monkeypatch, 2, FOUND)
    search = Retriever.text_evidence

    def rejected(self, sq):
        if "monetaria" in sq.text:
            raise RerankerError("HTTP 422")
        return search(self, sq)

    monkeypatch.setattr(Retriever, "text_evidence", rejected)
    evidence = r.retrieve(vplan)
    assert [e.chunk_id for e in evidence.evidences if e.section_id] == ["f08"]
    assert len(r.notes) == 2 and "HTTP 422" in r.notes[0]
