"""Etapa 3 · Recuperar: texto (denso + BM25 + RRF) y datos (plantillas SQL)."""

from __future__ import annotations

from dataclasses import dataclass, field

import duckdb

from memoria.config import Settings, load_sources
from memoria.contracts import (
    Catalog,
    Citation,
    Evidence,
    EvidenceKind,
    EvidenceSet,
    RerankCall,
    ScoreKind,
    SourceRecord,
    SubQuestion,
    ValidatedPlan,
)
from memoria.data.queries import document_titles
from memoria.data.store import connect
from memoria.indexing.fusion import rrf_fuse
from memoria.indexing.run import LoadedIndex, load_index
from memoria.indexing.vector_store import SearchFilters
from memoria.pipeline.data_tool import collect_data_evidence
from memoria.pipeline.rerank import get_reranker


def text_query(sq: SubQuestion, catalog: Catalog, *, english: bool = False) -> str:
    """Consulta de texto: la subpregunta y el nombre de sus episodios.

    Con ``english``, añade los términos en inglés (``name_en`` y ``synonyms_en``) de sus
    episodios e indicadores y la consulta en inglés del plan (``query_en``), para que BM25,
    que no cruza idiomas, encuentre también los textos en inglés. La búsqueda densa y el
    reranker usan la consulta sin ellos: el modelo ya es multilingüe y los términos de
    más diluirían el vector.
    """
    episodes = [ep for e in sq.episodes if (ep := catalog.episode(e))]
    extra = [ep.name_es for ep in episodes if ep.name_es.lower() not in sq.text.lower()]
    if english:
        indicators = [ind for i in sq.indicators if (ind := catalog.indicator(i))]
        for entry in [*episodes, *indicators]:
            extra += [t for t in [entry.name_en, *entry.synonyms_en] if t]
        if sq.query_en:
            extra.append(sq.query_en)
    return " ".join(dict.fromkeys([sq.text, *extra]))


@dataclass
class Retriever:
    """Recupera evidencias para un plan validado."""

    settings: Settings
    catalog: Catalog
    sources: dict[str, SourceRecord] = field(default_factory=dict)
    _index: LoadedIndex | None = None
    _con: duckdb.DuckDBPyConnection | None = None
    _titles: dict[str, str] | None = None
    rerank_calls: list[RerankCall] = field(default_factory=list)

    def index(self) -> LoadedIndex:
        if self._index is None:
            self._index = load_index(self.settings)
        return self._index

    def con(self) -> duckdb.DuckDBPyConnection:
        if self._con is None:
            self._con = connect(self.settings)
        return self._con

    def close(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None

    def titles(self) -> dict[str, str]:
        if self._titles is None:
            try:
                self._titles = document_titles(self.con())
            except FileNotFoundError:
                self._titles = {}
        return self._titles

    def text_evidence(self, sq: SubQuestion) -> list[Evidence]:
        """Búsqueda híbrida con filtros, fusión RRF y, si está activo, reranker."""
        cfg = self.settings.retrieval
        idx = self.index()
        query = text_query(sq, self.catalog)
        vector = idx.embedder.embed_query(query)
        filters = SearchFilters(period=sq.period, episodes=list(sq.episodes))
        dense = idx.vector_store.search(vector, cfg.top_k_dense, filters)
        lexical = [
            hit
            for hit in idx.bm25.search(
                text_query(sq, self.catalog, english=True), cfg.top_k_bm25 * 3
            )
            if filters.matches(idx.chunks[hit.chunk_id])
        ][: cfg.top_k_bm25]
        fused = rrf_fuse([[h.chunk_id for h in dense], [h.chunk_id for h in lexical]], cfg.rrf_k)
        rerank: dict[str, float] = {}
        if cfg.reranker.enabled and fused:
            fused = fused[: cfg.reranker.candidates]
            texts = [idx.chunks[cid].text for cid, _ in fused]
            scores, call = get_reranker(self.settings).score_logged(query, texts)
            self.rerank_calls.append(call)
            rerank = {cid: s for (cid, _), s in zip(fused, scores, strict=True)}
            fused = sorted(fused, key=lambda item: -rerank[item[0]])
        fused = fused[: cfg.top_k_final]
        similarity = {h.chunk_id: h.score for h in dense}
        missing = [cid for cid, _ in fused if cid not in similarity]
        similarity |= idx.vector_store.similarities(vector, missing)

        evidences = []
        for chunk_id, rrf_score in fused:
            chunk = idx.chunks[chunk_id]
            source = self.sources.get(chunk.source_id)
            evidences.append(
                Evidence(
                    evidence_id="E?",
                    kind=EvidenceKind.text,
                    subquestion_ids=[sq.id],
                    citation=Citation(
                        source_id=chunk.source_id,
                        title=self.titles().get(chunk.doc_id)
                        or (source.title if source else chunk.source_id),
                        publisher=source.publisher if source else "",
                        url=source.url if source else None,
                        downloaded_at=source.downloaded_at if source else None,
                        page_start=chunk.page_start,
                        page_end=chunk.page_end,
                        section_path=chunk.section_path,
                    ),
                    text=chunk.text,
                    chunk_id=chunk_id,
                    period=chunk.period,
                    score=rerank.get(chunk_id, rrf_score),
                    score_kind=ScoreKind.rerank if rerank else ScoreKind.rrf,
                    dense_similarity=similarity.get(chunk_id),
                    rerank_score=rerank.get(chunk_id),
                )
            )
        return evidences

    def retrieve(self, vplan: ValidatedPlan) -> EvidenceSet:
        """Evidencias numeradas ``E1…En`` por orden de subpregunta."""
        evidences: list[Evidence] = []
        by_chunk: dict[str, Evidence] = {}
        gaps: dict[str, str] = {}
        for sq in vplan.plan.subquestions:
            if sq.indicators:
                result = collect_data_evidence(
                    sq, self.con(), self.catalog, self.sources, self.settings
                )
                found = result.evidences
                if not found:
                    gaps[sq.id] = (
                        " ".join(result.notes) or "No hay datos en las fuentes incorporadas."
                    )
                elif result.notes:
                    gaps[sq.id] = " ".join(result.notes)
            else:
                found = []
                for ev in self.text_evidence(sq):
                    existing = by_chunk.get(ev.chunk_id)
                    if existing is not None:
                        existing.subquestion_ids.append(sq.id)
                        if (ev.dense_similarity or 0) > (existing.dense_similarity or 0):
                            existing.dense_similarity = ev.dense_similarity
                        continue
                    by_chunk[ev.chunk_id] = ev
                    found.append(ev)
                if not found and not any(sq.id in e.subquestion_ids for e in evidences):
                    gaps[sq.id] = (
                        "No se encontraron fragmentos de texto en las fuentes incorporadas."
                    )
            evidences += found
        return renumber(EvidenceSet(evidences=evidences, gaps=gaps))


def renumber(evidence_set: EvidenceSet) -> EvidenceSet:
    """Numera ``E1…En`` en orden y recalcula la cobertura por subpregunta."""
    evidences = [
        ev.model_copy(update={"evidence_id": f"E{n}"})
        for n, ev in enumerate(evidence_set.evidences, start=1)
    ]
    coverage: dict[str, list[str]] = {}
    for ev in evidences:
        for sq_id in ev.subquestion_ids:
            coverage.setdefault(sq_id, []).append(ev.evidence_id)
    return EvidenceSet(evidences=evidences, coverage=coverage, gaps=dict(evidence_set.gaps))


def retrieve(
    vplan: ValidatedPlan,
    settings: Settings,
    catalog: Catalog,
    rerank_calls: list[RerankCall] | None = None,
) -> EvidenceSet:
    """Etapa 3 completa. Las llamadas al reranker se añaden a ``rerank_calls``."""
    sources = {s.id: s for s in load_sources(settings.root)}
    retriever = Retriever(settings, catalog, sources)
    try:
        return retriever.retrieve(vplan)
    finally:
        retriever.close()
        if rerank_calls is not None:
            rerank_calls += retriever.rerank_calls
