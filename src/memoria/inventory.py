"""Inventario del corpus para el contexto común del LLM (hueco ``{corpus_inventory}``).

Resume en unas pocas líneas qué hay en el corpus: tipos de fuente, documentos por idioma,
episodios con textos, series estadísticas, años y territorios principales. Sirve para que
el LLM pueda decir «las fuentes incorporadas no incluyen…» con conocimiento de causa. Sale
de ``config/sources.yaml`` y, si existe, de ``data/warehouse.duckdb``.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from pathlib import Path

from memoria.config import get_settings, load_catalog, load_sources
from memoria.contracts import SourceCategory, SourceKind, SourceStatus

CATEGORY_ES = {
    SourceCategory.central_bank: "bancos centrales",
    SourceCategory.international_org: "organismos internacionales",
    SourceCategory.government: "administraciones públicas",
    SourceCategory.academic: "estudios académicos",
    SourceCategory.encyclopedia: "enciclopedias",
    SourceCategory.classic: "clásicos del pensamiento",
    SourceCategory.statistics: "bases estadísticas",
    SourceCategory.press: "prensa",
    SourceCategory.other: "otras",
}
LANGUAGE_ES = {"es": "en español", "en": "en inglés"}
TOP_TERRITORIES = 8


def corpus_inventory(root: Path | str | None = None) -> str:
    """Inventario en Markdown (como mucho unas 15 líneas)."""
    settings = get_settings(root=root)
    warehouse = settings.paths.warehouse
    stamp = warehouse.stat().st_mtime if warehouse.exists() else 0.0
    sources_file = settings.paths.config / "sources.yaml"
    return _inventory(str(settings.root), stamp, sources_file.stat().st_mtime)


@lru_cache(maxsize=4)
def _inventory(root: str, warehouse_mtime: float, sources_mtime: float) -> str:
    settings = get_settings(root=root)
    catalog = load_catalog(root)
    active = [s for s in load_sources(root) if s.status == SourceStatus.active]
    documents = [s for s in active if s.kind == SourceKind.document]
    datasets = [s for s in active if s.kind == SourceKind.dataset]
    by_category = Counter(s.category for s in documents)
    kinds = ", ".join(f"{CATEGORY_ES[c]} ({n})" for c, n in by_category.most_common())
    lines = [f"- **Fuentes de texto**: {len(documents)}, de {kinds or 'ningún tipo'}."]

    stats = None
    if settings.paths.warehouse.exists():
        from memoria.data.queries import corpus_stats
        from memoria.data.store import connect

        con = connect(settings)
        try:
            stats = corpus_stats(con, TOP_TERRITORIES)
        finally:
            con.close()
    if stats is not None:
        total = sum(stats.documents_by_language.values())
        langs = ", ".join(
            f"{n} {LANGUAGE_ES.get(lang, f'en «{lang}»')}"
            for lang, n in stats.documents_by_language.items()
        )
        lines.append(f"- **Documentos**: {total} ({langs}).")
        lines.append(
            f"- **Episodios con textos**: {stats.episodes_with_documents} de los "
            f"{len(catalog.episodes)} del catálogo."
        )
    titles = "; ".join(s.title for s in datasets)
    lines.append(f"- **Bases estadísticas**: {len(datasets)} ({titles or 'ninguna'}).")
    if stats is not None and stats.series:
        names = [
            ter.name_es if (ter := catalog.territory(code)) else code
            for code in stats.top_territories
        ]
        lines.append(
            f"- **Series**: {stats.series} (indicador × territorio × fuente), con datos entre "
            f"{stats.first_year} y {stats.last_year} en {stats.territories} territorios; "
            f"las más completas, de {', '.join(names)}."
        )
    lines.append("- **Indicadores**: " + ", ".join(i.name_es for i in catalog.indicators) + ".")
    lines.append(
        "- Lo que no está en esta lista no está en el corpus: dilo así («las fuentes "
        "incorporadas no incluyen…») en vez de suplirlo."
    )
    return "\n".join(lines)
