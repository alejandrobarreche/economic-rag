"""Estadísticas de series (``SeriesStats``) para los marcadores."""

from __future__ import annotations

from memoria.contracts import DataRow, SeriesStats, parse_period


def compute_series_stats(
    rows: list[DataRow], requested: tuple[int, int] | None = None
) -> SeriesStats:
    """Estadísticas de una serie (un indicador, un territorio y una fuente).

    ``change_pct`` y ``cagr`` se expresan en %. ``cagr`` usa los años entre el primer y
    el último periodo y solo se calcula si ambos valores son positivos.
    """
    if not rows:
        raise ValueError("No se pueden calcular estadísticas sin filas")
    keys = {(r.indicator_id, r.territory, r.source_id) for r in rows}
    if len(keys) != 1:
        raise ValueError(f"Las filas mezclan series: {sorted(keys)}")
    ordered = sorted(rows, key=lambda r: r.period)
    first, last = ordered[0], ordered[-1]
    values = [r.value for r in ordered]
    lowest = min(ordered, key=lambda r: r.value)
    highest = max(ordered, key=lambda r: r.value)
    change_abs = last.value - first.value
    change_pct = (last.value / first.value - 1) * 100 if first.value else None
    years = parse_period(last.period)[1] - parse_period(first.period)[1]
    cagr = (
        ((last.value / first.value) ** (1 / years) - 1) * 100
        if years > 0 and first.value > 0 and last.value > 0
        else None
    )
    present_years = {parse_period(r.period)[1] for r in ordered}
    missing = []
    if requested is not None:
        missing = [str(y) for y in range(requested[0], requested[1] + 1) if y not in present_years]
    indicator_id, territory, source_id = keys.pop()
    return SeriesStats(
        indicator_id=indicator_id,
        territory=territory,
        source_id=source_id,
        start_period=first.period,
        end_period=last.period,
        start=first.value,
        end=last.value,
        min=lowest.value,
        min_period=lowest.period,
        max=highest.value,
        max_period=highest.period,
        mean=sum(values) / len(values),
        change_abs=change_abs,
        change_pct=change_pct,
        cagr=cagr,
        n=len(ordered),
        missing_periods=missing,
    )
