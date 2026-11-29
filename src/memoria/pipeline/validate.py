"""Etapa 2 · Validar: comprueba el plan contra los catálogos y el alcance."""

from __future__ import annotations

from datetime import date

from memoria.config import Settings
from memoria.contracts import (
    Catalog,
    PlanIssue,
    PlanIssueKind,
    QueryPlan,
    QuestionType,
    ValidatedPlan,
)


def _period_text(period: tuple[int, int]) -> str:
    return str(period[0]) if period[0] == period[1] else f"{period[0]}–{period[1]}"


def validate_plan(plan: QueryPlan, catalog: Catalog, settings: Settings) -> ValidatedPlan:
    """Elimina ids desconocidos, recorta periodos y registra los problemas.

    Una subpregunta que se queda sin territorios, sin indicadores o sin años dentro del
    alcance se elimina (``PlanIssue.dropped``).
    """
    year_min = settings.project.year_min
    current = date.today().year
    issues: list[PlanIssue] = []

    if plan.type == QuestionType.out_of_scope:
        for sq in plan.subquestions:
            if sq.period and sq.period[0] > current:
                issues.append(
                    PlanIssue(
                        subquestion_id=sq.id,
                        kind=PlanIssueKind.future_period,
                        detail=f"El periodo pedido ({_period_text(sq.period)}) es futuro.",
                        dropped=True,
                    )
                )
            elif sq.period and sq.period[1] < year_min:
                issues.append(
                    PlanIssue(
                        subquestion_id=sq.id,
                        kind=PlanIssueKind.period_out_of_range,
                        detail=f"El periodo pedido ({_period_text(sq.period)}) es anterior a "
                        f"{year_min}, el inicio del alcance.",
                        dropped=True,
                    )
                )
        if not issues:
            issues.append(
                PlanIssue(
                    kind=PlanIssueKind.out_of_domain,
                    detail=plan.out_of_scope_reason or "La pregunta está fuera del alcance.",
                    dropped=True,
                )
            )
        return ValidatedPlan(plan=plan, issues=issues)

    kept = []
    for sq in plan.subquestions:
        sq_issues: list[PlanIssue] = []
        drop = False
        indicators = [i for i in sq.indicators if catalog.indicator(i)]
        for unknown in (i for i in sq.indicators if not catalog.indicator(i)):
            sq_issues.append(
                PlanIssue(
                    subquestion_id=sq.id,
                    kind=PlanIssueKind.unknown_indicator,
                    detail=f"No reconozco el indicador «{unknown}» en los catálogos.",
                )
            )
        territories = [t for t in sq.territories if catalog.territory(t)]
        for unknown in (t for t in sq.territories if not catalog.territory(t)):
            sq_issues.append(
                PlanIssue(
                    subquestion_id=sq.id,
                    kind=PlanIssueKind.unknown_territory,
                    detail=f"No reconozco el territorio «{unknown}» en los catálogos.",
                )
            )
        episodes = [e for e in sq.episodes if catalog.episode(e)]
        if (sq.indicators and not indicators) or (sq.territories and not territories):
            drop = True

        period = sq.period
        if period:
            start, end = sorted(period)
            if start > current:
                drop = True
                sq_issues.append(
                    PlanIssue(
                        subquestion_id=sq.id,
                        kind=PlanIssueKind.future_period,
                        detail=f"El periodo pedido ({_period_text((start, end))}) es futuro.",
                    )
                )
            elif end < year_min:
                drop = True
                sq_issues.append(
                    PlanIssue(
                        subquestion_id=sq.id,
                        kind=PlanIssueKind.period_out_of_range,
                        detail=f"El periodo pedido ({_period_text((start, end))}) es anterior a "
                        f"{year_min}.",
                    )
                )
            else:
                if start < year_min:
                    sq_issues.append(
                        PlanIssue(
                            subquestion_id=sq.id,
                            kind=PlanIssueKind.period_out_of_range,
                            detail=f"Solo cubro desde {year_min}: no puedo afirmar nada de "
                            f"{start}–{year_min - 1}.",
                        )
                    )
                if end > current:
                    sq_issues.append(
                        PlanIssue(
                            subquestion_id=sq.id,
                            kind=PlanIssueKind.future_period,
                            detail=f"Los años posteriores a {current} son futuros: no hay datos.",
                        )
                    )
                period = (max(start, year_min), min(end, current))

        if drop:
            sq_issues = [i.model_copy(update={"dropped": True}) for i in sq_issues]
        else:
            kept.append(
                sq.model_copy(
                    update={
                        "indicators": indicators,
                        "territories": territories,
                        "episodes": episodes,
                        "period": period,
                    }
                )
            )
        issues += sq_issues

    return ValidatedPlan(plan=plan.model_copy(update={"subquestions": kept}), issues=issues)
