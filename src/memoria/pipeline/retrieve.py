"""Etapa 3 · Recuperar: texto (denso + BM25 + RRF) y datos (plantillas SQL)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import duckdb

from memoria.config import Settings, load_sources, load_templates
from memoria.contracts import (
    Catalog,
    Citation,
    ConcordanceReason,
    ConcordantSource,
    Evidence,
    EvidenceKind,
    EvidenceSet,
    RerankCall,
    ScoreKind,
    SearchableSection,
    SourceRecord,
    SubQuestion,
    ValidatedPlan,
)
from memoria.data.queries import document_published, document_titles
from memoria.data.store import connect
from memoria.indexing.fusion import rrf_fuse
from memoria.indexing.run import LoadedIndex, load_index
from memoria.indexing.vector_store import SearchFilters, cosine
from memoria.pipeline.data_tool import collect_data_evidence
from memoria.pipeline.rerank import RerankerError, get_reranker
from memoria.pipeline.thresholds import text_passes


def text_query(sq: SubQuestion, catalog: Catalog, *, english: bool = False) -> str:
    """Consulta de texto: la subpregunta y el nombre de sus episodios.

    Con ``english``, añade los términos en inglés (``name_en`` y ``synonyms_en``) de sus
    episodios e indicadores y la consulta en inglés del plan (``query_en``), para que BM25,
    que no cruza idiomas, encuentre también los textos en inglés. La búsqueda densa usa
    la consulta original. El reranker solo usa esta ampliación para pasajes en inglés
    cuando se activa ``retrieval.reranker.english_query``.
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


def compared_subquestions(vplan: ValidatedPlan) -> list[SubQuestion]:
    """Subpreguntas de texto de un solo episodio, si entre todas comparan al menos dos."""
    single = [sq for sq in vplan.plan.subquestions if not sq.indicators and len(sq.episodes) == 1]
    return single if len({sq.episodes[0] for sq in single}) > 1 else []


@dataclass
class Retriever:
    """Recupera evidencias para un plan validado."""

    settings: Settings
    catalog: Catalog
    sources: dict[str, SourceRecord] = field(default_factory=dict)
    _index: LoadedIndex | None = None
    _con: duckdb.DuckDBPyConnection | None = None
    _titles: dict[str, str] | None = None
    _articles: dict[tuple[str, str], str] | None = None
    _published: dict[str, date] | None = None
    rerank_calls: list[RerankCall] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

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
            rerank = self.rerank(sq, query, [cid for cid, _ in fused])
            fused = sorted(fused, key=lambda item: -rerank[item[0]])
        selected, concordant = self.select(fused)
        similarity = {h.chunk_id: h.score for h in dense}
        missing = [cid for cid in selected if cid not in similarity]
        similarity |= idx.vector_store.similarities(vector, missing)
        rrf = dict(fused)

        evidences = []
        for rank, chunk_id in enumerate(selected):
            chunk = idx.chunks[chunk_id]
            before = after = None
            if rank < cfg.neighbor_top_n:
                before, after = (
                    self.neighbor_text(chunk_id, step, set(selected)) for step in (-1, 1)
                )
            evidences.append(
                Evidence(
                    evidence_id="E?",
                    kind=EvidenceKind.text,
                    subquestion_ids=[sq.id],
                    citation=self.citation(chunk_id),
                    text=chunk.text,
                    context_before=before,
                    context_after=after,
                    chunk_id=chunk_id,
                    period=chunk.period,
                    score=rerank.get(chunk_id, rrf[chunk_id]),
                    score_kind=ScoreKind.rerank if rerank else ScoreKind.rrf,
                    dense_similarity=similarity.get(chunk_id),
                    rerank_score=rerank.get(chunk_id),
                    concordant=concordant.get(chunk_id, []),
                )
            )
        return evidences

    def rerank(self, sq: SubQuestion, query: str, chunk_ids: list[str]) -> dict[str, float]:
        """Puntuación del reranker por fragmento. Con ``reranker.english_query``, los
        fragmentos en inglés se puntúan con la consulta en inglés y el resto con la original."""
        idx = self.index()
        groups = {query: chunk_ids}
        if self.settings.retrieval.reranker.english_query:
            english = {cid for cid in chunk_ids if idx.chunks[cid].language == "en"}
            query_en = text_query(sq, self.catalog, english=True)
            if english and query_en != query:
                groups = {
                    query: [cid for cid in chunk_ids if cid not in english],
                    query_en: [cid for cid in chunk_ids if cid in english],
                }
        reranker = get_reranker(self.settings)
        scores: dict[str, float] = {}
        for group_query, ids in groups.items():
            if not ids:
                continue
            values, call = reranker.score_logged(group_query, [idx.chunks[c].text for c in ids])
            self.rerank_calls.append(call)
            scores |= dict(zip(ids, values, strict=True))
        return scores

    def neighbor_text(self, chunk_id: str, step: int, exclude: set[str]) -> str | None:
        """Texto del fragmento ``step`` posiciones más allá en el mismo documento
        (``<doc_id>:<n>``), salvo que no exista o ya sea una evidencia."""
        doc_id, _, n = chunk_id.rpartition(":")
        if not n.isdigit():
            return None
        neighbor = f"{doc_id}:{int(n) + step}"
        chunk = self.index().chunks.get(neighbor)
        return chunk.text if chunk is not None and neighbor not in exclude else None

    def published(self) -> dict[str, date]:
        if self._published is None:
            try:
                self._published = document_published(self.con())
            except FileNotFoundError:
                self._published = {}
        return self._published

    def citation(self, chunk_id: str) -> Citation:
        """Procedencia de un fragmento."""
        chunk = self.index().chunks[chunk_id]
        source = self.sources.get(chunk.source_id)
        return Citation(
            source_id=chunk.source_id,
            title=self.titles().get(chunk.doc_id) or (source.title if source else chunk.source_id),
            publisher=source.publisher if source else "",
            category=source.category if source else None,
            published=self.published().get(chunk.doc_id),
            language=chunk.language,
            url=source.url if source else None,
            downloaded_at=source.downloaded_at if source else None,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            section_path=chunk.section_path,
        )

    def articles(self) -> dict[tuple[str, str], str]:
        """(fuente, título) → clave común de los documentos que son el mismo artículo en
        otro idioma (``same_article`` en ``config/sources.yaml``)."""
        if self._articles is None:
            titles = {
                (s.id, d.filename): d.title or d.filename
                for s in self.sources.values()
                for d in s.downloads
            }
            self._articles = {}
            for s in self.sources.values():
                for d in s.downloads:
                    if not d.same_article:
                        continue
                    key = f"{s.id}:{d.filename}"
                    target = tuple(d.same_article.split(":", 1))
                    self._articles[(s.id, d.title or d.filename)] = key
                    if target in titles:
                        self._articles[(target[0], titles[target])] = key
        return self._articles

    def document_key(self, chunk_id: str) -> str:
        """Documento al que cuenta el fragmento; el mismo artículo en dos idiomas cuenta
        como uno."""
        chunk = self.index().chunks[chunk_id]
        title = self.titles().get(chunk.doc_id, "")
        return self.articles().get((chunk.source_id, title), chunk.doc_id)

    def select(
        self, ranked: list[tuple[str, float]]
    ) -> tuple[list[str], dict[str, list[ConcordantSource]]]:
        """Los ``top_k_final`` mejores candidatos con variedad y sin copias.

        - Un candidato cuya similitud coseno con uno ya elegido llega a
          ``retrieval.dedup_similarity`` es una copia: se anota como fuente concordante
          del elegido.
        - Cada documento aporta como mucho ``retrieval.max_per_document`` fragmentos. Los
          que sobran de la traducción de un artículo ya elegido se anotan como
          concordantes (``same_article``); los del mismo documento se descartan.
        """
        cfg = self.settings.retrieval
        idx = self.index()
        ids = [cid for cid, _ in ranked]
        vectors = idx.vector_store.vectors(ids) if cfg.dedup_similarity is not None else {}
        selected: list[str] = []
        concordant: dict[str, list[ConcordantSource]] = {}
        per_document: dict[str, list[str]] = {}
        for cid in ids:
            if len(selected) >= cfg.top_k_final:
                break
            copy = None
            if cid in vectors:
                for kept in selected:
                    if kept not in vectors:
                        continue
                    sim = cosine(vectors[cid], vectors[kept])
                    if sim >= cfg.dedup_similarity:
                        copy = (kept, ConcordanceReason.similar, sim)
                        break
            doc = self.document_key(cid)
            kept_here = per_document.setdefault(doc, [])
            if copy is None and cfg.max_per_document and len(kept_here) >= cfg.max_per_document:
                other_language = [
                    k for k in kept_here if idx.chunks[k].doc_id != idx.chunks[cid].doc_id
                ]
                if not other_language:
                    continue
                copy = (other_language[0], ConcordanceReason.same_article, None)
            if copy is not None:
                kept, reason, sim = copy
                concordant.setdefault(kept, []).append(
                    ConcordantSource(
                        chunk_id=cid, citation=self.citation(cid), reason=reason, similarity=sim
                    )
                )
                continue
            selected.append(cid)
            kept_here.append(cid)
        return selected, concordant

    def searchable_sections(self, vplan: ValidatedPlan) -> list[SearchableSection]:
        """Apartados de la plantilla del plan con búsqueda propia."""
        if not self.settings.retrieval.section_passages:
            return []
        template = load_templates(self.settings.root).templates.get(vplan.plan.template)
        return [s for s in template.sections if s.search_query] if template else []

    def section_evidence(
        self, sq: SubQuestion, section: SearchableSection, known: list[str]
    ) -> list[Evidence]:
        """Hasta ``retrieval.section_passages`` pasajes nuevos sobre un apartado y el episodio
        de ``sq``.

        Cada pasaje supera los umbrales de la puerta frente a los de su propia búsqueda, y no
        está en ``known`` ni es copia de uno de ellos. Van sin fragmentos vecinos para no
        alargar el prompt. La búsqueda es un añadido: si el reranker la rechaza, se anota en
        ``notes`` y la respuesta sigue con las evidencias generales.
        """
        cfg = self.settings.retrieval
        query = sq.model_copy(
            update={"text": section.search_query, "query_en": section.search_query_en}
        )
        try:
            found = self.text_evidence(query)
        except RerankerError as exc:
            self.notes.append(f"Sin búsqueda de «{section.title}» para {sq.id}: {exc}")
            return []
        store = self.index().vector_store
        ids = [*known, *(ev.chunk_id for ev in found)]
        vectors = store.vectors(ids) if cfg.dedup_similarity is not None else {}
        kept = list(known)
        added: list[Evidence] = []
        for ev in found:
            if len(added) >= cfg.section_passages:
                break
            if ev.chunk_id in kept or not text_passes(ev, found, self.settings):
                continue
            if ev.chunk_id in vectors and any(
                cosine(vectors[ev.chunk_id], vectors[k]) >= cfg.dedup_similarity
                for k in kept
                if k in vectors
            ):
                continue
            kept.append(ev.chunk_id)
            added.append(
                ev.model_copy(
                    update={
                        "section_id": section.id,
                        "context_before": None,
                        "context_after": None,
                    }
                )
            )
        return added

    def add_section_evidence(
        self, vplan: ValidatedPlan, evidences: list[Evidence]
    ) -> list[Evidence]:
        """Añade, detrás de las evidencias de cada episodio comparado, las de sus apartados.

        Un fragmento de la búsqueda general que la puerta va a descartar no cuenta como
        conocido: puede entrar por el apartado.
        """
        compared = compared_subquestions(vplan)
        sections = self.searchable_sections(vplan) if compared else []
        if not sections:
            return evidences
        known: list[str] = []
        for sq in compared:
            own = [e for e in evidences if sq.id in e.subquestion_ids]
            known += [e.chunk_id for e in own if text_passes(e, own, self.settings)]
        result = list(evidences)
        for sq in compared:
            extra: list[Evidence] = []
            for section in sections:
                found = self.section_evidence(sq, section, known)
                known += [e.chunk_id for e in found]
                extra += found
            last = max((n for n, e in enumerate(result) if sq.id in e.subquestion_ids), default=-1)
            result[last + 1 : last + 1] = extra
        return result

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
        evidences = self.add_section_evidence(vplan, evidences)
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
    notes: list[str] | None = None,
) -> EvidenceSet:
    """Etapa 3 completa. Las llamadas al reranker se añaden a ``rerank_calls`` y los avisos
    de búsquedas omitidas, a ``notes``."""
    sources = {s.id: s for s in load_sources(settings.root)}
    retriever = Retriever(settings, catalog, sources)
    try:
        return retriever.retrieve(vplan)
    finally:
        retriever.close()
        if rerank_calls is not None:
            rerank_calls += retriever.rerank_calls
        if notes is not None:
            notes += retriever.notes
