"""Revisión manual de páginas: se guardan en ``eval/page_reviews.jsonl`` (versionado) y
dan una tasa de error estimada con su cota superior al 95 %."""

from __future__ import annotations

import hashlib
import math
from datetime import UTC, datetime

from memoria.config import Settings
from memoria.contracts import Document, PageReview, ReviewSummary, ReviewVerdict

Z95 = 1.96


def page_text(doc: Document, page: int) -> str:
    """Texto extraído de una página (vacío si el documento no tiene esa página)."""
    span = next((s for s in doc.page_spans if s.page == page), None)
    return doc.text_md[span.char_start : span.char_end] if span else ""


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_reviews(settings: Settings) -> list[PageReview]:
    """Todas las revisiones, la última de cada página al final."""
    path = settings.paths.page_reviews
    if not path.exists():
        return []
    return [
        PageReview.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def save_review(
    settings: Settings, doc: Document, page: int, verdict: ReviewVerdict, note: str = ""
) -> PageReview:
    """Añade una revisión; si la página ya estaba revisada, manda la última."""
    review = PageReview(
        source_id=doc.source_id,
        doc_id=doc.doc_id,
        page=page,
        verdict=verdict,
        note=note.strip(),
        text_sha=text_sha(page_text(doc, page)),
        reviewed_at=datetime.now(UTC),
    )
    path = settings.paths.page_reviews
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(review.model_dump_json() + "\n")
    return review


def latest_reviews(reviews: list[PageReview]) -> dict[tuple[str, int], PageReview]:
    """Última revisión de cada (documento, página)."""
    return {(r.doc_id, r.page): r for r in reviews}


def wilson_upper(bad: int, n: int, z: float = Z95) -> float:
    """Cota superior del intervalo de Wilson para una proporción."""
    if n == 0:
        return 1.0
    p = bad / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return min(1.0, (centre + margin) / (1 + z * z / n))


def summarize(reviews: list[PageReview], documents: list[Document]) -> ReviewSummary:
    """Recuento de revisiones vigentes (el texto no ha cambiado desde que se revisó)."""
    docs = {d.doc_id: d for d in documents}
    current, stale = [], 0
    for (doc_id, page), review in latest_reviews(reviews).items():
        doc = docs.get(doc_id)
        if doc is None or text_sha(page_text(doc, page)) != review.text_sha:
            stale += 1
        else:
            current.append(review)
    n = len(current)
    bad = sum(r.verdict == ReviewVerdict.bad for r in current)
    return ReviewSummary(
        reviewed=n,
        ok=sum(r.verdict == ReviewVerdict.ok for r in current),
        minor=sum(r.verdict == ReviewVerdict.minor for r in current),
        bad=bad,
        stale=stale,
        bad_rate=bad / n if n else None,
        bad_rate_upper=wilson_upper(bad, n) if n else None,
        population=sum(len(d.page_spans) for d in documents),
    )
