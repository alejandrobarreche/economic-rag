"""Borrador del LLM, verificación y respuesta final (etapas 5–7)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from memoria.contracts.base import Contract
from memoria.contracts.evidence import (
    Citation,
    Conflict,
    DataRow,
    EvidenceKind,
    SeriesStats,
)
from memoria.contracts.query import QuestionType, SubQuestion
from memoria.contracts.sources import SourceCategory


class SemanticVerdictKind(StrEnum):
    """Juicio del LLM sobre una afirmación frente a su evidencia."""

    supported = "supported"
    partial = "partial"
    unsupported = "unsupported"


class AnswerLanguage(StrEnum):
    """Idioma en que el LLM redacta las afirmaciones."""

    es = "es"
    en = "en"


class ClaimKind(StrEnum):
    """Tipo de afirmación."""

    fact = "fact"
    figure = "figure"
    interpretation = "interpretation"


class Claim(Contract):
    """Afirmación del borrador, con marcadores en lugar de cifras."""

    claim_id: str = Field(description="c1, c2…")
    section: str = Field(description="Id de sección de la plantilla")
    subquestion_id: str = Field(description="Subpregunta a la que responde")
    text: str = Field(
        description="Texto con marcadores {{E<n>:<territorio>:<periodo|estadística>}}"
    )
    evidence_ids: list[str] = Field(description="Evidencias citadas")
    kind: ClaimKind = Field(description="fact | figure | interpretation")
    support: SemanticVerdictKind | None = Field(
        default=None,
        description="Juicio de la comprobación semántica (lo pone la aplicación, no el LLM): "
        "partial marca las afirmaciones que la evidencia respalda solo en parte",
    )
    rescued: bool = Field(
        default=False,
        description="Reescrita por la aplicación tras fallar la comprobación semántica",
    )


class Draft(Contract):
    """Lo que devuelve el LLM al redactar."""

    claims: list[Claim] = Field(default_factory=list, description="Afirmaciones")
    unknowns: list[str] = Field(
        default_factory=list, description="«<subquestion_id>: lo que no se puede afirmar»"
    )
    conflicts_disclosed: list[str] = Field(
        default_factory=list, description="Ids de evidencias con conflicto mencionadas"
    )


class CheckResult(Contract):
    """Resultado de una comprobación."""

    check: str = Field(description="Nombre estable de la comprobación")
    claim_id: str | None = Field(default=None, description="Afirmación comprobada")
    passed: bool = Field(description="Si la comprobación pasa")
    detail: str = Field(default="", description="Explicación del fallo")


class VerificationReport(Contract):
    """Resultado de verificar un borrador."""

    results: list[CheckResult] = Field(default_factory=list, description="Comprobaciones")
    failed_claim_ids: list[str] = Field(default_factory=list, description="Afirmaciones que fallan")
    passed: bool = Field(description="Verdadero si todo pasa")


class TemplateSection(Contract):
    """Sección de una plantilla de respuesta."""

    id: str = Field(description="Id estable de la sección")
    title: str = Field(description="Título en español")
    guidance: str = Field(
        default="", description="Qué contiene, qué no y qué hacer si no hay evidencia"
    )


class SearchableSection(TemplateSection):
    """Sección de plantilla con búsqueda propia; la búsqueda no se envía al LLM."""

    search_query: str | None = Field(
        default=None,
        description="Consulta de texto del apartado al comparar episodios; se le añade el "
        "nombre de cada episodio. None = sin búsqueda propia",
    )
    search_query_en: str | None = Field(
        default=None, description="La misma consulta en inglés, para BM25"
    )


class AnswerTemplate(Contract):
    """Estructura de la respuesta para un tipo de pregunta."""

    type_guidance: str = Field(
        default="", description="Cómo se organiza la respuesta de este tipo de pregunta"
    )
    sections: list[SearchableSection] = Field(min_length=1, description="Secciones en orden")


class AnswerTemplates(Contract):
    """Contenido de ``config/answer_templates.yaml``."""

    templates: dict[str, AnswerTemplate] = Field(description="Tipo de pregunta → plantilla")


class EvidenceForLLM(Contract):
    """Una evidencia tal como se envía al LLM para redactar."""

    evidence_id: str = Field(description="E1, E2…")
    kind: EvidenceKind = Field(description="text | data")
    subquestion_ids: list[str] = Field(description="Subpreguntas a las que responde")
    source: str = Field(description="Título y editor de la fuente")
    category: SourceCategory | None = Field(
        default=None,
        description="Tipo de editor: encyclopedia, central_bank, international_org, government, "
        "academic, statistics, classic, press u other",
    )
    published_year: int | None = Field(default=None, description="Año de publicación")
    language: str | None = Field(default=None, description="Idioma original del texto (es, en…)")
    section_path: list[str] = Field(default_factory=list, description="Sección del documento")
    pages: str | None = Field(default=None, description="Páginas citadas («p. 3», «pp. 3–5»)")
    period: tuple[int, int] | None = Field(default=None, description="Periodo que cubre")
    text: str | None = Field(default=None, description="Texto del fragmento (evidencias de texto)")
    context_before: str | None = Field(
        default=None,
        description="Fragmento anterior del mismo documento; forma parte de la evidencia",
    )
    context_after: str | None = Field(
        default=None,
        description="Fragmento siguiente del mismo documento; forma parte de la evidencia",
    )
    rows: list[DataRow] = Field(default_factory=list, description="Filas (evidencias de datos)")
    rows_omitted: int = Field(
        default=0,
        ge=0,
        description="Filas no enviadas (series largas): las resumen las estadísticas, y sus "
        "marcadores de periodo siguen siendo válidos",
    )
    stats: list[SeriesStats] = Field(default_factory=list, description="Estadísticas por serie")
    markers: dict[str, str] = Field(
        default_factory=dict,
        description="Marcador que el LLM escribe en lugar de la cifra → texto que lo sustituirá",
    )
    conflicts: list[Conflict] = Field(default_factory=list, description="Conflictos entre fuentes")
    aggregation_note: str | None = Field(default=None, description="Miembros y método")
    break_notes: list[str] = Field(
        default_factory=list, description="Rupturas de serie dentro del periodo: hay que avisar"
    )


class DraftInput(Contract):
    """Todo lo que se envía al LLM en la etapa de redacción (además del prompt)."""

    question: str = Field(description="Pregunta del usuario")
    question_type: QuestionType = Field(description="Tipo de pregunta")
    type_guidance: str = Field(
        default="", description="Cómo se organiza la respuesta de este tipo de pregunta"
    )
    sections: list[TemplateSection] = Field(
        description="Secciones de la plantilla, con lo que va en cada una (guidance)"
    )
    subquestions: list[SubQuestion] = Field(description="Subpreguntas del plan validado")
    evidences: list[EvidenceForLLM] = Field(description="Evidencias numeradas")
    gaps: dict[str, str] = Field(default_factory=dict, description="Subpreguntas sin evidencia")
    glossary: dict[str, str] = Field(
        default_factory=dict,
        description="Términos en inglés de las evidencias → cómo decirlos en español",
    )
    language: AnswerLanguage = Field(
        default=AnswerLanguage.es, description="Idioma de las afirmaciones: es | en"
    )
    previous_failures: list[str] = Field(
        default_factory=list, description="Fallos del borrador anterior (solo en reintentos)"
    )


class SemanticClaimInput(Contract):
    """Afirmación renderizada y texto de sus evidencias, para la comprobación semántica."""

    claim_id: str = Field(description="Afirmación")
    text: str = Field(description="Texto renderizado")
    evidence: list[str] = Field(description="Texto o resumen de cada evidencia citada")


class SemanticCheckInput(Contract):
    """Lo que se envía al LLM en la comprobación semántica."""

    claims: list[SemanticClaimInput] = Field(description="Afirmaciones a juzgar")


class SemanticVerdict(Contract):
    """Juicio sobre una afirmación."""

    claim_id: str = Field(description="Afirmación juzgada")
    verdict: SemanticVerdictKind = Field(description="supported | partial | unsupported")
    reason: str = Field(default="", description="Motivo breve")


class SemanticCheckResult(Contract):
    """Respuesta del LLM a la comprobación semántica."""

    verdicts: list[SemanticVerdict] = Field(default_factory=list, description="Juicios")


class RewriteClaimInput(Contract):
    """Afirmación rechazada que hay que reescribir, con sus evidencias."""

    claim_id: str = Field(description="Afirmación")
    text: str = Field(description="Texto con marcadores, tal como se redactó")
    kind: ClaimKind = Field(description="fact | figure | interpretation")
    evidence: list[str] = Field(description="Texto o resumen de cada evidencia citada")
    markers: dict[str, str] = Field(
        default_factory=dict, description="Marcadores válidos de sus evidencias de datos"
    )
    reason: str = Field(default="", description="Por qué no la respalda la evidencia")


class RewriteInput(Contract):
    """Lo que se envía al LLM para rescatar afirmaciones (tarea ``rewrite``)."""

    claims: list[RewriteClaimInput] = Field(description="Afirmaciones que reescribir")


class RewrittenClaim(Contract):
    """Afirmación reescrita."""

    claim_id: str = Field(description="La misma afirmación")
    text: str = Field(description="Texto nuevo, limitado a lo que dicen sus evidencias")


class RewriteResult(Contract):
    """Respuesta del LLM a la tarea ``rewrite``."""

    claims: list[RewrittenClaim] = Field(default_factory=list, description="Afirmaciones")


class AnswerStatus(StrEnum):
    """Estado de la respuesta."""

    complete = "complete"
    partial = "partial"
    insufficient = "insufficient"
    evidence_only = "evidence_only"


class AnswerSection(Contract):
    """Sección renderizada de la respuesta."""

    id: str = Field(description="Id de la sección")
    title: str = Field(description="Título en español")
    paragraphs: list[str] = Field(default_factory=list, description="Párrafos con citas [E1]")


class AnswerTable(Contract):
    """Tabla de datos de la respuesta."""

    title: str = Field(description="Título")
    columns: list[str] = Field(description="Columnas")
    rows: list[list[str]] = Field(default_factory=list, description="Filas ya formateadas")
    notes: list[str] = Field(
        default_factory=list,
        description="Indicador, unidad, nominal/real, año base, fuente y método de agregación",
    )


class SourceRef(Contract):
    """Referencia de una evidencia en la sección de fuentes."""

    evidence_id: str = Field(description="E1, E2…")
    citation: Citation = Field(description="Procedencia")
    concordant: list[Citation] = Field(
        default_factory=list, description="Otras fuentes que dicen lo mismo (copias, traducciones)"
    )


class Answer(Contract):
    """Respuesta final al usuario."""

    question: str = Field(description="Pregunta")
    status: AnswerStatus = Field(description="complete | partial | insufficient | evidence_only")
    sections: list[AnswerSection] = Field(default_factory=list, description="Secciones")
    tables: list[AnswerTable] = Field(default_factory=list, description="Tablas de datos")
    unknowns: list[str] = Field(default_factory=list, description="Lo que no se puede afirmar")
    sources: list[SourceRef] = Field(default_factory=list, description="Fuentes citadas")
    markdown: str = Field(description="Respuesta completa en Markdown")
    trace_id: str = Field(description="Id de la traza")
    replayed: bool = Field(
        default=False,
        description="Alguna llamada al LLM o al reranker falló y se usó la respuesta guardada",
    )
    fallback: bool = Field(
        default=False,
        description="El LLM falló sin respuesta guardada: solo evidencias, sin redacción",
    )
