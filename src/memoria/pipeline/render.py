"""Marcadores ``{{E<n>:<territorio>:<periodo|estadística>}}`` → valores formateados en español.

El territorio puede ser una comparación entre dos de la misma evidencia: ``A-B`` (diferencia,
en puntos porcentuales si la unidad es un porcentaje) o ``A/B`` (A como porcentaje de B, solo
para niveles). La diferencia se ofrece al LLM con el territorio de valor más alto delante, para
que sea positiva: «Grecia superaba a España en 2,9 p. p.»."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

from memoria.constants import MARKER_STATS
from memoria.contracts import Claim, Evidence, EvidenceKind, EvidenceSet

MARKER_RE = re.compile(r"\{\{\s*(E\d+)\s*:\s*([^:{}]+?)\s*:\s*([^{}]+?)\s*\}\}")
PERCENT_STATS = {"change_pct", "cagr"}
# Claves con las que se ofrecen comparaciones entre territorios (diferencia y cociente).
DIFF_KEYS = ("start", "end", "mean", "change_pct")
RATIO_KEYS = ("start", "end")
# Desde este valor absoluto las cifras se muestran sin decimales.
WHOLE_FROM = 1000


CHANGE_STATS = {"change_abs", "change_pct", "cagr"}
# «una caída de», «cayó un», «un descenso de {{…:change_abs}} (»: la palabra ya dice el signo.
# No cuenta si entre medias hay otra palabra de cambio («la caída supuso una variación de»).
FALL_BEFORE_RE = re.compile(
    r"\b(?:ca[ií]da|cay[oó]|cayeron|descen(?:so|di[oó]|dieron)|disminu(?:ci[oó]n|y[oó]|yeron)|"
    r"reducci[oó]n|red[uú]jo|redujeron|retroce(?:so|di[oó]|dieron)|baj[oó]|bajaron|bajada|"
    r"contracci[oó]n|contrajo|contrajeron|p[eé]rdida|perdi[oó]|perdieron|"
    r"fell|fall|decline[d]?|decrease[d]?|drop(?:ped)?|contraction|contracted)\b"
    r"(?:(?!vari|cambi|crec|aument|sub[ií]|chang|grow|grew|rose|ris)[^.;:,{}\d]){0,40}"
    r"(?:\{\{[^{}]*\}\}\s*\()?$",
    re.IGNORECASE,
)


class MarkerError(ValueError):
    """Marcador que no corresponde a ningún dato disponible."""


@dataclass(frozen=True)
class ResolvedValue:
    """Valor de un marcador con su unidad."""

    value: float
    unit: str


def is_percent_unit(unit: str) -> bool:
    """Unidades en porcentaje o puntos porcentuales."""
    unit = unit.strip().lower()
    return unit.startswith("%") or unit.startswith("p. p.") or "por ciento" in unit


def format_number(value: float, decimals: int) -> str:
    """Formato español: punto de miles y coma decimal (``1.234,56``)."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def format_amount(value: float, unit: str) -> str:
    """Un decimal para porcentajes, dos para el resto y ninguno a partir de 1.000, donde solo
    estorban («1.267.926», no «1.267.926,00»)."""
    decimals = 0 if abs(value) >= WHOLE_FROM else 1 if is_percent_unit(unit) else 2
    return format_number(value, decimals)


def format_value(value: float, unit: str) -> str:
    """Valor de ``format_amount`` seguido de la unidad."""
    return f"{format_amount(value, unit)} {unit}".strip()


def _comparison(evidence: Evidence, territory: str, key: str) -> ResolvedValue | None:
    """``A-B`` o ``A/B``; None si el territorio no es una comparación."""
    op = "-" if "-" in territory else "/" if "/" in territory else None
    if op is None:
        return None
    first, _, second = (t.strip() for t in territory.partition(op))
    if not first or not second or first == second or any(c in first + second for c in "-/"):
        raise MarkerError(f"comparación mal formada: «{territory}»")
    a = resolve_marker(evidence, first, key)
    b = resolve_marker(evidence, second, key)
    rows = {
        code: {r.period: r for r in evidence.rows if r.territory == code}
        for code in (first, second)
    }
    if key in MARKER_STATS:
        periods = {code: sorted(series) for code, series in rows.items()}
        if key == "start":
            comparable = periods[first][0] == periods[second][0]
        elif key == "end":
            comparable = periods[first][-1] == periods[second][-1]
        else:
            comparable = periods[first] == periods[second]
        if not comparable:
            raise MarkerError(f"{first} y {second} no cubren el mismo periodo para «{key}»")
        used = [
            row
            for series in rows.values()
            for row in (
                [series[min(series)]]
                if key == "start"
                else [series[max(series)]]
                if key == "end"
                else series.values()
            )
        ]
    else:
        used = [series[key] for series in rows.values()]
    definitions = {(r.indicator_id, r.unit, r.price_basis, r.base_year, r.source_id) for r in used}
    if len(definitions) != 1:
        raise MarkerError(f"{first} y {second} no tienen la misma definición de serie")
    percent = is_percent_unit(a.unit)
    if op == "-":
        return ResolvedValue(a.value - b.value, "p. p." if percent else a.unit)
    if percent or key in PERCENT_STATS or key == "change_abs":
        raise MarkerError("el cociente solo vale para niveles, no para tasas ni variaciones")
    if b.value == 0:
        raise MarkerError(f"{second} vale 0 en «{key}»")
    return ResolvedValue(100 * a.value / b.value, "%")


def resolve_marker(evidence: Evidence | None, territory: str, key: str) -> ResolvedValue:
    """Valor de un marcador en una evidencia de datos."""
    if evidence is None:
        raise MarkerError("la evidencia no existe")
    if evidence.kind != EvidenceKind.data:
        raise MarkerError(f"{evidence.evidence_id} no es una evidencia de datos")
    compared = _comparison(evidence, territory, key)
    if compared is not None:
        return compared
    rows = [r for r in evidence.rows if r.territory == territory]
    if not rows:
        raise MarkerError(f"{evidence.evidence_id} no tiene datos de «{territory}»")
    unit = rows[0].unit
    if key in MARKER_STATS:
        stats = next((s for s in evidence.stats if s.territory == territory), None)
        value = getattr(stats, key) if stats else None
        if value is None:
            raise MarkerError(f"la estadística «{key}» no está disponible para {territory}")
        if key in PERCENT_STATS:
            unit = "%"
        elif key == "change_abs" and is_percent_unit(unit):
            unit = "p. p."
        return ResolvedValue(value, unit)
    row = next((r for r in rows if r.period == key), None)
    if row is None:
        raise MarkerError(f"{evidence.evidence_id} no tiene el periodo «{key}» de {territory}")
    return ResolvedValue(row.value, unit)


def positive_difference(evidence: Evidence, territory: str, key: str) -> str:
    """``A-B`` en el orden que da una diferencia positiva en ese periodo o estadística."""
    if resolve_marker(evidence, territory, key).value >= 0:
        return territory
    first, _, second = (t.strip() for t in territory.partition("-"))
    return f"{second}-{first}"


def markers_for(evidence: Evidence) -> list[str]:
    """Todos los marcadores válidos de una evidencia de datos."""
    if evidence.kind != EvidenceKind.data:
        return []
    eid = evidence.evidence_id
    markers = [f"{{{{{eid}:{r.territory}:{r.period}}}}}" for r in evidence.rows]
    for stats in evidence.stats:
        markers += [
            f"{{{{{eid}:{stats.territory}:{key}}}}}"
            for key in MARKER_STATS
            if getattr(stats, key) is not None
        ]
    territories = list(dict.fromkeys(s.territory for s in evidence.stats))
    for a, b in combinations(territories, 2):
        for op, keys in (("-", DIFF_KEYS), ("/", RATIO_KEYS)):
            for key in keys:
                pair = f"{a}{op}{b}"
                try:
                    if op == "-":
                        pair = positive_difference(evidence, pair, key)
                    else:
                        resolve_marker(evidence, pair, key)
                except MarkerError:
                    continue
                markers.append(f"{{{{{eid}:{pair}:{key}}}}}")
    return markers


def marker_previews(evidence: Evidence) -> dict[str, str]:
    """Cada marcador válido con el texto que lo sustituirá (valor y unidad)."""
    previews = {}
    for marker in markers_for(evidence):
        _, territory, key = MARKER_RE.fullmatch(marker).groups()
        resolved = resolve_marker(evidence, territory, key)
        previews[marker] = format_value(resolved.value, resolved.unit)
    return previews


def short_unit(unit: str) -> str:
    """«% de la población activa» → «%»; las demás unidades no se acortan."""
    stripped = unit.strip()
    for prefix in ("p. p.", "%"):
        if stripped.startswith(prefix):
            return prefix
    return unit


# Precisiones de una unidad que basta con decir una vez: «(volúmenes encadenados, 2020)»,
# «constantes de 2015», «internacionales de 2021», «corrientes».
UNIT_DETAIL_RE = re.compile(
    r"\s*\([^)]*\)|\s+(?:constantes|internacionales) de \d{4}|\s+corrientes\b"
)


def brief_unit(unit: str) -> str:
    """Unidad sin precisiones: «dólares constantes de 2015 por habitante» → «dólares por
    habitante»."""
    return UNIT_DETAIL_RE.sub("", unit).strip()


def render_text(
    text: str, evidence_set: EvidenceSet, shown_units: dict[str, str] | None = None
) -> str:
    """Sustituye cada marcador por su valor formateado. Error si alguno no resuelve.

    Una variación negativa tras «caída de» o «cayó un» se escribe sin signo («una caída de
    1,3 %», no «de -1,3 %»). En una misma frase, la unidad larga de un porcentaje se escribe
    solo la primera vez.
    ``shown_units`` (unidad breve → última unidad completa a la que se refiere) se comparte
    entre las frases de una sección: la unidad ya dicha se abrevia, salvo que entre medias
    haya salido otra con la misma forma breve (dólares corrientes y constantes).
    """
    seen_units: set[str] = set()

    def replace(match: re.Match) -> str:
        eid, territory, key = match.groups()
        resolved = resolve_marker(evidence_set.get(eid), territory, key)
        unit = short_unit(resolved.unit) if resolved.unit in seen_units else resolved.unit
        seen_units.add(resolved.unit)
        if shown_units is not None:
            brief = brief_unit(resolved.unit)
            if unit == resolved.unit and shown_units.get(brief) == resolved.unit:
                unit = brief
            shown_units[brief] = resolved.unit
        value = resolved.value
        change = key in CHANGE_STATS and not set("-/") & set(territory)
        if change and value < 0 and FALL_BEFORE_RE.search(text[: match.start()]):
            value = -value
        return format_value(value, unit)

    return MARKER_RE.sub(replace, text)


def render_claim(
    claim: Claim, evidence_set: EvidenceSet, shown_units: dict[str, str] | None = None
) -> str:
    """Texto renderizado con las citas ``[E1][E3]`` antes del punto final."""
    citations = "".join(f"[{eid}]" for eid in claim.evidence_ids)
    text = render_text(claim.text, evidence_set, shown_units).rstrip()
    end = text[-1] if text and text[-1] in ".!?" else ""
    body = text[:-1].rstrip() if end else text
    return f"{body} {citations}{end or '.'}".strip() if citations else text
