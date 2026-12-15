"""Preguntas sugeridas a partir de la cobertura del corpus, sin LLM.

Salen de los episodios con más documentos (cualitativas), de las series con más
observaciones (cuantitativas) y de los hechos con territorio que tienen datos (mixtas).
Cada una pasa por el intérprete heurístico y la validación: solo se sugiere lo que el
flujo puede responder.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from itertools import zip_longest

from memoria.config import Settings, load_catalog
from memoria.contracts import Catalog, Measure, QuestionType, SuggestedQuestion
from memoria.data.queries import CoverageRow, coverage, episode_documents
from memoria.data.store import connect
from memoria.pipeline.interpret import HeuristicInterpreter
from memoria.pipeline.validate import validate_plan
from memoria.spanish import contract, phrase

QUALITATIVE = "¿Qué causas y consecuencias económicas tuvo {episode}?"
QUANTITATIVE = "¿Cómo {evolved} {indicator} en {territory} entre {start} y {end}?"
MIXED = "¿Cómo {evolved} {indicator} en {territory} en torno a {event} y por qué?"
MIXED_MEASURES = {Measure.growth_rate, Measure.ratio}  # lo que un texto puede explicar


def _indicator(name: str) -> dict[str, str]:
    """El indicador con su artículo y el verbo en el número que le toca."""
    text = phrase(name, common=True)
    plural = text.startswith(("los ", "las "))
    return {"indicator": text, "evolved": "evolucionaron" if plural else "evolucionó"}


def _interleave(groups: dict[str, list]) -> list:
    """Uno de cada grupo por turnos, para que no salga siempre el mismo indicador."""
    return [x for batch in zip_longest(*groups.values()) for x in batch if x is not None]


def _answerable(question: str, settings: Settings, catalog: Catalog) -> QuestionType | None:
    plan = HeuristicInterpreter(settings).interpret(question, catalog)
    validated = validate_plan(plan, catalog, settings)
    return plan.type if validated.answerable and not validated.issues else None


def _qualitative(catalog: Catalog, docs: dict[str, int]) -> Iterator[tuple[str, str]]:
    for episode_id, n in docs.items():
        ep = catalog.episode(episode_id)
        if ep is not None:
            text = contract(QUALITATIVE.format(episode=phrase(ep.name_es, ep.article_es)))
            yield text, f"{n} documentos del episodio «{ep.name_es}»"


def _quantitative(
    catalog: Catalog, rows: list[CoverageRow], span: int
) -> Iterator[tuple[str, str]]:
    countries = [r for r in rows if (t := catalog.territory(r.territory)) and not t.is_aggregate]
    by_indicator: dict[str, list[CoverageRow]] = {}
    for r in sorted(countries, key=lambda r: (-r.n, r.indicator_id, r.territory)):
        by_indicator.setdefault(r.indicator_id, []).append(r)
    for r in _interleave(by_indicator):
        ind, ter = catalog.indicator(r.indicator_id), catalog.territory(r.territory)
        start = max(r.first_year, r.last_year - span)
        text = QUANTITATIVE.format(
            **_indicator(ind.name_es),
            territory=ter.name_es,
            start=start,
            end=r.last_year,
        )
        yield text, f"{r.n} observaciones de {r.sources}, {r.first_year}–{r.last_year}"


def _mixed(catalog: Catalog, rows: list[CoverageRow]) -> Iterator[tuple[str, str]]:
    covered: dict[str, list[CoverageRow]] = {}
    for r in rows:
        covered.setdefault(r.territory, []).append(r)
    used: dict[str, int] = {}
    for ep in catalog.episodes:
        for ev in ep.events:
            for ter_id in ev.territories:
                ter = catalog.territory(ter_id)
                series = [
                    r for r in covered.get(ter_id, [])
                    if r.first_year <= ev.period[0] - 2 and r.last_year >= ev.period[1] + 2
                    and catalog.indicator(r.indicator_id).measure in MIXED_MEASURES
                ]  # fmt: skip
                if ter is None or not series:
                    continue
                r = min(series, key=lambda r: (used.get(r.indicator_id, 0), -r.n, r.indicator_id))
                used[r.indicator_id] = used.get(r.indicator_id, 0) + 1
                ind = catalog.indicator(r.indicator_id)
                text = contract(
                    MIXED.format(
                        **_indicator(ind.name_es),
                        territory=ter.name_es,
                        event=phrase(ev.name_es, ev.article_es),
                    )
                )
                yield text, f"textos de «{ep.name_es}» y {r.n} observaciones de {r.sources}"


def suggest_questions(
    settings: Settings, n: int = 9, seed: int | None = None
) -> list[SuggestedQuestion]:
    """Hasta ``n`` preguntas respondibles, alternando cualitativas, cuantitativas y mixtas.

    Sin ``seed`` salen las de más cobertura; con ``seed``, una muestra al azar reproducible.
    """
    catalog = load_catalog(settings.root)
    con = connect(settings)
    try:
        docs, rows = episode_documents(con), coverage(con)
    finally:
        con.close()
    span = settings.suggest.span_years
    pools = [
        list(_qualitative(catalog, docs)),
        list(_quantitative(catalog, rows, span)),
        list(_mixed(catalog, rows)),
    ]
    if seed is not None:
        rng = random.Random(seed)
        for pool in pools:
            rng.shuffle(pool)
    out: list[SuggestedQuestion] = []
    seen: set[str] = set()
    for group in zip_longest(*pools):
        for item in group:
            if item is None or item[0] in seen or len(out) >= n:
                continue
            seen.add(item[0])
            qtype = _answerable(item[0], settings, catalog)
            if qtype is not None:
                out.append(SuggestedQuestion(question=item[0], type=qtype, reason=item[1]))
        if len(out) >= n:
            break
    return out
