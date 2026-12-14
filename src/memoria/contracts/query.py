"""Plan de la pregunta (etapas 1 y 2)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from memoria.contracts.base import Contract


class QuestionType(StrEnum):
    """Tipo de pregunta."""

    qualitative = "qualitative"
    quantitative = "quantitative"
    comparative = "comparative"
    aggregate = "aggregate"
    mixed = "mixed"
    out_of_scope = "out_of_scope"


class SubQuestion(Contract):
    """Parte de la pregunta que se recupera y se responde por separado."""

    id: str = Field(description="q1, q2…")
    text: str = Field(description="Texto de la subpregunta")
    type: QuestionType = Field(description="Tipo de la subpregunta")
    episodes: list[str] = Field(default_factory=list, description="Ids de episodio")
    period: tuple[int, int] | None = Field(default=None, description="Primer y último año")
    territories: list[str] = Field(default_factory=list, description="Códigos de territorio")
    indicators: list[str] = Field(default_factory=list, description="Ids de indicador")
    query_en: str | None = Field(
        default=None,
        description="La subpregunta reformulada en inglés para buscar textos en inglés "
        "(solo con el intérprete LLM; opcional)",
    )


class QueryPlan(Contract):
    """Interpretación estructurada de la pregunta."""

    question: str = Field(description="Pregunta original")
    type: QuestionType = Field(description="Tipo de pregunta")
    language: str = Field(default="es", description="Idioma de la pregunta")
    subquestions: list[SubQuestion] = Field(default_factory=list, description="Subpreguntas")
    template: str = Field(description="Clave de config/answer_templates.yaml")
    out_of_scope_reason: str | None = Field(default=None, description="Motivo si es out_of_scope")


class PlanIssueKind(StrEnum):
    """Tipo de problema detectado al validar el plan."""

    unknown_indicator = "unknown_indicator"
    unknown_territory = "unknown_territory"
    period_out_of_range = "period_out_of_range"
    future_period = "future_period"
    out_of_domain = "out_of_domain"


class PlanIssue(Contract):
    """Problema del plan frente a los catálogos o el alcance."""

    subquestion_id: str | None = Field(default=None, description="Subpregunta afectada")
    kind: PlanIssueKind = Field(description="Tipo de problema")
    detail: str = Field(description="Explicación en español")
    dropped: bool = Field(
        default=False, description="Verdadero si la subpregunta se eliminó por este problema"
    )


class ValidatedPlan(Contract):
    """Plan corregido y problemas encontrados."""

    plan: QueryPlan = Field(description="Plan limpio: solo ids del catálogo y periodos en alcance")
    issues: list[PlanIssue] = Field(default_factory=list, description="Problemas detectados")

    @property
    def answerable(self) -> bool:
        """Verdadero si queda alguna subpregunta que recuperar."""
        return self.plan.type != QuestionType.out_of_scope and bool(self.plan.subquestions)


class SuggestedQuestion(Contract):
    """Pregunta sugerida a partir de la cobertura del corpus (``memoria suggest``)."""

    question: str = Field(description="Pregunta en español")
    type: QuestionType = Field(description="Tipo que le asigna el intérprete")
    reason: str = Field(description="Qué hay en el corpus para responderla")


class ReadingQuestion(Contract):
    """Pregunta editorial vinculada a un pasaje verificable del índice."""

    person: str
    surname: str
    territory: str
    period: tuple[int, int]
    question: str
    source: str
    title: str
    anchors: list[str] = Field(min_length=1)
