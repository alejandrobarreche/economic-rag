"""Etapa 6 · Verificar: comprobaciones en código sobre el borrador del LLM."""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from functools import lru_cache

from memoria import constants as C
from memoria.constants import MARKER_STATS
from memoria.contracts import (
    CheckResult,
    Claim,
    ClaimKind,
    Draft,
    DraftInput,
    Evidence,
    EvidenceKind,
    EvidenceSet,
    PriceBasis,
    SemanticVerdict,
    SemanticVerdictKind,
    ValidatedPlan,
    VerificationReport,
    normalize_text,
)
from memoria.pipeline.render import MARKER_RE, MarkerError, positive_difference, resolve_marker

NUMBER_RE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*(?![\w])")
YEAR_RE = re.compile(r"^(1[89]\d{2}|20\d{2}|2100)$")
CITATION_IN_TEXT_RE = re.compile(r"\[?\bE\d+\b\]?")
REAL_RE = re.compile(
    r"\breal(?:es)?\b|\bprecios constantes\b|\b(?:euros|dolares|pesetas|moneda) constantes?\b"
)
NOMINAL_RE = re.compile(
    r"\bnominal(?:es)?\b|\bprecios corrientes\b|\b(?:euros|dolares|pesetas|moneda) corrientes?\b"
)

# Negación que alcanza al final del texto sin cambiar de cláusula: «no aplican las categorías»,
# «sin distinción de precios»; no «sin año base y es», «no nominal sino».
DENIED_RE = re.compile(
    r"\b(?:no|ni|sin|tampoco)\b"
    r"(?:(?!\b(?:sino|pero)\b|\by (?:es|son|esta|estan)\b)[^.;:,()]){0,60}$"
)


def _asserts(pattern: re.Pattern, norm_text: str) -> bool:
    """¿Afirma el texto esa base de precios? Negarla («no son reales ni nominales») no cuenta."""
    return any(
        DENIED_RE.search(norm_text[: match.start()]) is None
        for match in pattern.finditer(norm_text)
    )


def _literal_in(number: str, text: str) -> bool:
    """¿Aparece la cifra en el texto? Admite el separador decimal del otro idioma: una
    fuente inglesa dice «8.4» y la frase en español, «8,4»."""
    swapped = number.translate(str.maketrans(",.", ".,"))
    return any(
        re.search(rf"(?<![\d.,]){re.escape(n)}(?![\d]|[.,]\d)", text) is not None
        for n in dict.fromkeys((number, swapped))
    )


# Cantidad: cifra (con grupos de miles separados por espacio, «21 000», o por punto o
# coma) y, si la lleva, su escala en español o en inglés («21 000 millones», «$21 billion»).
_NUM = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)*"
QUANTITY_RE = re.compile(
    rf"(?<![\w.,])({_NUM})(?!\w)(?:[ \u00a0\u202f]?(mil millones|millones|millon|billones|"
    r"billon|mil|trillion|billion|million|thousand|bn)\b)?"
)
SCALE_EXPONENTS = {
    "mil": 3, "thousand": 3, "millon": 6, "millones": 6, "million": 6,
    "mil millones": 9, "billion": 9, "bn": 9, "billon": 12, "billones": 12,
    "trillion": 12,
}  # fmt: skip


def _readings(number: str) -> set[Decimal]:
    """Valores posibles de una cifra escrita en español o en inglés: «3.600» es 3600 o
    3,6; «35,974.9», 35974,9; «21 000», 21000."""
    digits = re.sub(r"[ \u00a0\u202f]", "", number)
    values = set()
    for thousands, decimal in ((".", ","), (",", ".")):
        integer, _, fraction = digits.partition(decimal)
        groups = integer.split(thousands)
        if thousands in fraction or decimal in fraction:
            continue
        if any(len(g) != 3 for g in groups[1:]) or not groups[0]:
            continue
        values.add(Decimal("".join(groups) + (f".{fraction}" if fraction else "")))
    return values


def quantities(text: str) -> list[tuple[str, str | None, set[Decimal]]]:
    """Cifras y sus valores posibles, aplicando la escala cuando está escrita."""
    found = []
    for match in QUANTITY_RE.finditer(normalize_text(text)):
        number, scale = match.group(1), match.group(2)
        factor = 10 ** SCALE_EXPONENTS.get(scale, 0)
        found.append((number, scale, {v * factor for v in _readings(number)}))
    return found


def _metadata_years(cited: list[Evidence]) -> set[int]:
    """Años que no hablan del periodo sino de la serie: año base de los datos citados
    («dólares constantes de 2015») y años en el título de la fuente («octubre de 2026»)."""
    years = {r.base_year for ev in cited for r in ev.rows if r.base_year}
    for ev in cited:
        years |= {int(y) for y in re.findall(r"\b(1[89]\d{2}|20\d{2})\b", ev.citation.title)}
    return years


def _plain_text(claim: Claim) -> str:
    return CITATION_IN_TEXT_RE.sub(" ", MARKER_RE.sub(" ", claim.text))


def check_claim(
    claim: Claim, evidence_set: EvidenceSet, extra_periods: Sequence[tuple[int, int]] = ()
) -> list[CheckResult]:
    """Comprobaciones de una afirmación.

    ``extra_periods``: periodos admitidos además de los de las evidencias citadas (el de la
    subpregunta), para poder decir, por ejemplo, qué años no cubre una fuente.
    """
    results: list[CheckResult] = []

    def add(check: str, passed: bool, detail: str = "") -> None:
        results.append(
            CheckResult(check=check, claim_id=claim.claim_id, passed=passed, detail=detail)
        )

    cited = [evidence_set.get(eid) for eid in claim.evidence_ids]
    missing = [eid for eid, ev in zip(claim.evidence_ids, cited, strict=True) if ev is None]
    add(
        C.CHECK_CITATIONS_EXIST,
        not missing,
        f"cita evidencias inexistentes: {', '.join(missing)}" if missing else "",
    )
    cited = [ev for ev in cited if ev is not None]
    texts = [ev.full_text for ev in cited if ev.kind == EvidenceKind.text]

    if not claim.evidence_ids:
        add(C.CHECK_CLAIM_HAS_CITATION, False, "la afirmación no cita ninguna evidencia")
    elif claim.kind == ClaimKind.interpretation and not texts:
        add(C.CHECK_CLAIM_HAS_CITATION, False, "una interpretación debe citar un texto que la haga")
    else:
        add(C.CHECK_CLAIM_HAS_CITATION, True)

    marker_errors = []
    for match in MARKER_RE.finditer(claim.text):
        eid, territory, key = match.groups()
        if eid not in claim.evidence_ids:
            marker_errors.append(f"{match.group(0)}: {eid} no está entre las citas")
            continue
        try:
            resolve_marker(evidence_set.get(eid), territory, key)
        except MarkerError as exc:
            marker_errors.append(f"{match.group(0)}: {exc}")
    stray = re.findall(r"\{\{[^}]*\}\}", MARKER_RE.sub("", claim.text))
    marker_errors += [f"{m}: marcador mal formado" for m in stray]
    add(C.CHECK_PLACEHOLDERS_RESOLVE, not marker_errors, "; ".join(marker_errors))

    plain = _plain_text(claim)
    numbers = NUMBER_RE.findall(plain)
    # Los textos citados y, de los datos citados, su unidad y su fuente («15-74 años»).
    sources = texts + [
        f"{ev.citation.title} {r.unit}" for ev in cited if ev.kind == EvidenceKind.data
        for r in ev.rows[:1]
    ]  # fmt: skip
    cited_quantities = [q for text in sources for q in quantities(text)]
    literal_bad = [
        number
        for number, scale, values in quantities(plain)
        if not YEAR_RE.match(number)
        and not any(values & cited for _, _, cited in cited_quantities)
        and not (
            scale is None
            and any(number == raw for raw, other_scale, _ in cited_quantities if not other_scale)
        )
    ]
    add(
        C.CHECK_NO_LITERAL_NUMBERS,
        not literal_bad,
        f"cifras sin marcador ni texto citado: {', '.join(literal_bad)}" if literal_bad else "",
    )

    periods = [ev.period for ev in cited if ev.period] + list(extra_periods)
    metadata_years = _metadata_years(cited)
    years_bad = []
    for number in numbers:
        if not YEAR_RE.match(number):
            continue
        year = int(number)
        if year in metadata_years:
            continue
        in_range = any(start <= year <= end for start, end in periods)
        if not in_range and not any(_literal_in(number, t) for t in texts):
            years_bad.append(number)
    add(
        C.CHECK_YEARS_IN_EVIDENCE_RANGE,
        not years_bad,
        f"años fuera del periodo de las evidencias citadas: {', '.join(years_bad)}"
        if years_bad
        else "",
    )

    add(C.CHECK_DATES_COHERENT, *_dates_coherent(numbers, cited))

    wrong_levels = false_comparisons(claim, cited)
    add(C.CHECK_LEVEL_COMPARISON, not wrong_levels, "; ".join(wrong_levels))

    negative = negative_differences(claim, evidence_set)
    add(C.CHECK_DIFFERENCE_SIGN, not negative, "; ".join(negative))

    internal = internal_names(plain)
    add(
        C.CHECK_NO_INTERNAL_NAMES,
        not internal,
        f"escribe nombres internos ({', '.join(internal)}); dilo con palabras normales o quita "
        "esa parte"
        if internal
        else "",
    )

    norm = normalize_text(plain)
    bases = {pb for ev in cited if ev.kind == EvidenceKind.data for pb in ev.price_bases}
    problems = []
    if bases and _asserts(REAL_RE, norm) and PriceBasis.real not in bases:
        problems.append("dice «real» o «constantes» pero los datos citados no son reales")
    if bases and _asserts(NOMINAL_RE, norm) and PriceBasis.nominal not in bases:
        problems.append("dice «nominal» o «corrientes» pero los datos citados no son nominales")
    add(C.CHECK_PRICE_BASIS_CONSISTENT, not problems, "; ".join(problems))

    wrong = misattributed(norm, cited)
    add(
        C.CHECK_ATTRIBUTION,
        not wrong,
        f"atribuye a {', '.join(wrong)} lo que dice otra fuente; nombra el editor de la "
        "evidencia citada o no nombres ninguno"
        if wrong
        else "",
    )
    return results


# «por debajo del nivel de 1980», «por encima del valor registrado en 2008», «inferior al nivel
# de 1980». Se exige «nivel», «valor», «cifra» o «dato» para no confundirlo con comparar ritmos.
LEVEL_COMPARISON_RE = re.compile(
    r"\b(por debajo|por encima|inferior|superior|menor|mayor) (?:del?|al?)(?: (?:la|los|las))? "
    r"(?:nivel(?:es)?|valor(?:es)?|cifras?|datos?)(?: \w+)? (?:de|en) ((?:1[89]|20)\d{2})\b"
)
BELOW = {"por debajo", "inferior", "menor"}
NEGATION_RE = re.compile(r"\b(?:no|nunca|ni|sin|tampoco|jamas|salvo|excepto)\b")


def _marker_years(match: re.Match, cited: list[Evidence]) -> str:
    """Año al que se refiere un marcador («1990» para ``end``), o nada si no es un año."""
    eid, territory, key = match.groups()
    if key not in MARKER_STATS:
        return f" {key[:4]} "
    for ev in cited:
        for s in ev.stats if ev.evidence_id == eid else []:
            if s.territory == territory:
                periods = {"start": s.start_period, "end": s.end_period,
                           "min": s.min_period, "max": s.max_period}  # fmt: skip
                return f" {periods.get(key, '')[:4]} "
    return " "


def false_comparisons(claim: Claim, cited: list[Evidence]) -> list[str]:
    """Comparaciones con el nivel de un año que los datos citados desmienten (X086).

    Es prudente a propósito: los años comparables son los que la frase menciona antes (o
    todos los de la serie, si no menciona ninguno), y solo falla si la comparación es falsa
    para todos ellos en todas las series citadas.
    """
    if not cited or any(ev.kind != EvidenceKind.data for ev in cited):
        return []
    text = normalize_text(MARKER_RE.sub(lambda m: _marker_years(m, cited), claim.text))
    series: dict[tuple[str, str, str], dict[str, float]] = {}
    for ev in cited:
        for r in ev.rows:
            key = (ev.evidence_id, r.indicator_id, r.territory)
            series.setdefault(key, {})[r.period[:4]] = r.value
    wrong = []
    for match in LEVEL_COMPARISON_RE.finditer(text):
        before, reference = text[: match.start()], match.group(2)
        if NEGATION_RE.search(text):
            continue
        mentioned = set(re.findall(r"\b(?:1[89]|20)\d{2}\b", before)) - {reference}
        pairs = [
            (values[year], values[reference])
            for values in series.values()
            if reference in values
            for year in (mentioned or set(values) - {reference})
            if year in values
        ]
        below = match.group(1) in BELOW
        if pairs and all(v > ref if below else v < ref for v, ref in pairs):
            wrong.append(f"los datos citados desmienten «{match.group(0)}»")
    return wrong


def negative_differences(claim: Claim, evidence_set: EvidenceSet) -> list[str]:
    """Diferencias ``A-B`` que saldrían negativas («superaba en -2,9 p. p.», X048), con el
    marcador que hay que usar. No se quita el signo: ocultaría una comparación al revés."""
    wrong = []
    for match in MARKER_RE.finditer(claim.text):
        eid, territory, key = match.groups()
        if "-" not in territory:
            continue
        try:
            positive = positive_difference(evidence_set.get(eid), territory, key)
        except MarkerError:
            continue  # lo señala placeholders_resolve
        if positive != territory:
            higher, _, lower = positive.partition("-")
            wrong.append(
                f"{match.group(0)} es negativa; usa {{{{{eid}:{positive}:{key}}}}} y di que "
                f"{higher} tiene el valor más alto y {lower} el más bajo"
            )
    return wrong


@lru_cache(maxsize=1)
def _contract_names() -> frozenset[str]:
    """Campos y valores que el LLM ve en ``DraftInput`` o escribe en ``Draft``."""
    names: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            names.update(node.get("properties", {}))
            names.update(v for v in node.get("enum", []) if isinstance(v, str))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(DraftInput.model_json_schema())
    walk(Draft.model_json_schema())
    return frozenset(names)


def internal_names(text: str) -> list[str]:
    """Nombres de campos o valores internos que no debe leer el usuario («price_basis»).

    Los de una sola palabra («conflicts», «real») también son palabras normales en español o
    en inglés: solo cuentan entre comillas invertidas."""
    words = re.findall(r"\b[a-z]+(?:_[a-z0-9]+)+\b", text)
    words += re.findall(r"`([^`]+)`", text)
    return [w for w in dict.fromkeys(words) if w in _contract_names()]


# Instituciones que el LLM suele nombrar como fuente → textos que debe contener el editor
# (``citation.publisher``, normalizado) de alguna evidencia citada para poder nombrarlas.
INSTITUTIONS: dict[str, tuple[str, ...]] = {
    "reserva federal": ("reserva federal", "federal reserve"),
    "fed": ("reserva federal", "federal reserve"),
    "banco mundial": ("banco mundial", "world bank"),
    "fondo monetario internacional": ("fondo monetario", "monetary fund"),
    "fmi": ("fondo monetario", "monetary fund"),
    "banco central europeo": ("banco central europeo", "european central bank"),
    "bce": ("banco central europeo", "european central bank"),
    "banco de espana": ("banco de espana",),
    "comision europea": ("comision europea", "european commission"),
    "banco de pagos internacionales": ("bank for international settlements", "banco de pagos"),
    "bpi": ("bank for international settlements", "banco de pagos"),
    "ocde": ("ocde", "oecd"),
    "organizacion mundial del comercio": ("organizacion mundial del comercio", "world trade"),
    "omc": ("organizacion mundial del comercio", "world trade"),
    "eurostat": ("eurostat", "estadistica de la union europea"),
}
_ALIASES = "|".join(re.escape(a) for a in sorted(INSTITUTIONS, key=len, reverse=True))
# «según (un informe de) la Reserva Federal…» o «la Reserva Federal señala que…»
ATTRIBUTION_RE = re.compile(
    rf"\bsegun (?:\w+ ){{0,4}}?(?:el |la |los |las )?({_ALIASES})\b"
    rf"|\b(?:el |la )?({_ALIASES}) (?:senala|indica|explica|atribuye|sostiene|afirma|"
    rf"considera|estima|advierte|subraya|describe)\b"
)


def misattributed(norm_text: str, cited: list[Evidence]) -> list[str]:
    """Instituciones a las que la frase atribuye algo sin citar ninguna evidencia suya."""
    publishers = [normalize_text(ev.citation.publisher) for ev in cited]
    wrong = []
    for match in ATTRIBUTION_RE.finditer(norm_text):
        alias = match.group(1) or match.group(2)
        keys = INSTITUTIONS[alias]
        if not any(key in pub for key in keys for pub in publishers) and alias not in wrong:
            wrong.append(alias)
    return wrong


def _dates_coherent(numbers: list[str], cited: list[Evidence]) -> tuple[bool, str]:
    """Una afirmación no puede apoyarse solo en textos publicados antes de un año que
    menciona (un texto de 1998 no sirve para hablar de 2008), salvo que ese año esté
    escrito en el texto. Solo se comprueba si todas las evidencias citadas son textos con
    fecha de publicación (de ella solo el año es fiable)."""
    years = [int(n) for n in numbers if YEAR_RE.match(n)]
    if not years or not cited:
        return True, ""
    if any(ev.kind != EvidenceKind.text or ev.citation.published is None for ev in cited):
        return True, ""
    newest = max(ev.citation.published.year for ev in cited)
    late = [
        y
        for y in sorted(set(years))
        if y > newest and not any(_literal_in(str(y), ev.full_text) for ev in cited)
    ]
    if not late:
        return True, ""
    return False, (
        f"habla de {', '.join(map(str, late))} citando solo textos publicados hasta {newest}"
    )


def verify_draft(
    draft: Draft, vplan: ValidatedPlan, evidence_set: EvidenceSet
) -> VerificationReport:
    """Todas las comprobaciones de la sección «Verificar» de docs/flujo-respuesta.md."""
    results: list[CheckResult] = []
    disclosed = set(draft.conflicts_disclosed)
    for claim in draft.claims:
        sq = next((s for s in vplan.plan.subquestions if s.id == claim.subquestion_id), None)
        periods = [sq.period] if sq is not None and sq.period else []
        results += check_claim(claim, evidence_set, periods)
        undisclosed = [
            eid
            for eid in claim.evidence_ids
            if (ev := evidence_set.get(eid)) is not None and ev.conflicts and eid not in disclosed
        ]
        results.append(
            CheckResult(
                check=C.CHECK_CONFLICTS_DISCLOSED,
                claim_id=claim.claim_id,
                passed=not undisclosed,
                detail=f"conflictos no declarados en {', '.join(undisclosed)}"
                if undisclosed
                else "",
            )
        )
    results += repeated_data_results(draft)
    for sq in vplan.plan.subquestions:
        has_claim = any(c.subquestion_id == sq.id for c in draft.claims)
        has_unknown = any(u.split(":", 1)[0].strip() == sq.id for u in draft.unknowns)
        results.append(
            CheckResult(
                check=C.CHECK_SUBQUESTIONS_COVERED,
                passed=has_claim or has_unknown,
                detail="" if has_claim or has_unknown else f"{sq.id} sin afirmaciones ni unknowns",
            )
        )
    return build_report(results)


def _marker_keys(text: str) -> set[tuple[str, str, str]]:
    return {m.groups() for m in MARKER_RE.finditer(text)}


# Más valores de años sueltos de una misma serie en una frase es enumerar año por año.
MAX_PERIOD_MARKERS_PER_SERIES = 3


def _listing(markers: set[tuple[str, str, str]]) -> bool:
    per_series: dict[tuple[str, str], int] = {}
    for eid, territory, key in markers:
        if key not in MARKER_STATS:
            per_series[(eid, territory)] = per_series.get((eid, territory), 0) + 1
    return any(n > MAX_PERIOD_MARKERS_PER_SERIES for n in per_series.values())


def repeated_data_results(draft: Draft) -> list[CheckResult]:
    """Una afirmación cuyos marcadores ya han salido todos en frases anteriores de la
    respuesta, en cualquier sección, solo repite datos (las «Notas» que repiten el
    «Resumen»). Tampoco vale enumerar año por año una serie: eso ya lo muestra la tabla."""
    results = []
    earlier: list[tuple[str, set]] = []
    for claim in draft.claims:
        markers = _marker_keys(claim.text)
        used = set().union(*(m for _, m in earlier)) if earlier else set()
        repeated = bool(markers) and markers <= used
        sources = [cid for cid, m in earlier if m & markers]
        detail = f"repite datos de {', '.join(sources)}" if repeated else ""
        if not repeated and _listing(markers):
            detail = (
                "enumera año por año una serie; usa inicio, final, máximo, mínimo o la "
                "variación (la tabla ya muestra todos los años)"
            )
        results.append(
            CheckResult(
                check=C.CHECK_NO_REPEATED_DATA,
                claim_id=claim.claim_id,
                passed=not detail,
                detail=detail,
            )
        )
        if not detail:  # lo rechazado aquí no cuenta como ya dicho
            earlier.append((claim.claim_id, markers))
    return results


def build_report(results: list[CheckResult]) -> VerificationReport:
    """Agrega los resultados en un informe."""
    failed = []
    for r in results:
        if not r.passed and r.claim_id and r.claim_id not in failed:
            failed.append(r.claim_id)
    return VerificationReport(
        results=results, failed_claim_ids=failed, passed=all(r.passed for r in results)
    )


def semantic_results(verdicts: dict[str, SemanticVerdict]) -> list[CheckResult]:
    """Resultados de la comprobación semántica: falla lo que el LLM juzga ``unsupported``."""
    results = []
    for claim_id, v in verdicts.items():
        ok = v.verdict != SemanticVerdictKind.unsupported
        detail = "" if ok else f"el LLM no la ve respaldada{f': {v.reason}' if v.reason else ''}"
        results.append(
            CheckResult(check=C.CHECK_SEMANTIC_SUPPORT, claim_id=claim_id, passed=ok, detail=detail)
        )
    return results


def failure_messages(report: VerificationReport) -> list[str]:
    """Fallos legibles para pasárselos al LLM en el reintento."""
    return [
        f"{r.check}{f' ({r.claim_id})' if r.claim_id else ''}: {r.detail}"
        for r in report.results
        if not r.passed
    ]
