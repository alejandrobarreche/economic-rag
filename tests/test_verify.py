"""Cada comprobación de la verificación, en positivo y en negativo."""

from __future__ import annotations

import pytest

from memoria import constants as C
from memoria.contracts import (
    Citation,
    Claim,
    Conflict,
    ConflictValue,
    DataRow,
    Draft,
    Evidence,
    EvidenceSet,
    QueryPlan,
    SemanticVerdict,
    SemanticVerdictKind,
    SubQuestion,
    ValidatedPlan,
)
from memoria.data.stats import compute_series_stats
from memoria.pipeline.verify import check_claim, internal_names, semantic_results, verify_draft

CIT = Citation(source_id="s", title="T", publisher="P")
TEXT = Evidence(
    evidence_id="E1", kind="text", subquestion_ids=["q1"], citation=CIT, period=(1944, 1971),
    text="En 1944, delegaciones de 44 países se reunieron. En 1973 todo cambió.",
)  # fmt: skip
ROWS = [
    DataRow(indicator_id="gdp_real", territory="ESP", period=str(y), value=v, unit="M€",
            price_basis="real", base_year=2015, source_id="s")
    for y, v in [(2019, 100.0), (2020, 90.0)]
]  # fmt: skip
DATA = Evidence(
    evidence_id="E2", kind="data", subquestion_ids=["q2"], citation=CIT, period=(2019, 2020),
    rows=ROWS, stats=[compute_series_stats(ROWS, (2019, 2020))],
)  # fmt: skip
CONFLICTED = DATA.model_copy(
    update={
        "evidence_id": "E3",
        "conflicts": [
            Conflict(indicator_id="gdp_real", territory="ESP", period="2020", rel_diff=0.05,
                     values=[ConflictValue(source_id="s", value=90.0),
                             ConflictValue(source_id="t", value=95.0)])
        ],
    }
)  # fmt: skip
EVIDENCE = EvidenceSet(evidences=[TEXT, DATA, CONFLICTED])


def claim(text: str, ids: list[str], kind: str = "fact", sq: str = "q1") -> Claim:
    return Claim(
        claim_id="c1", section="s", subquestion_id=sq, text=text, evidence_ids=ids, kind=kind
    )


def result(c: Claim, check: str) -> bool:
    return next(r.passed for r in check_claim(c, EVIDENCE) if r.check == check)


@pytest.mark.parametrize(
    ("check", "good", "bad"),
    [
        (C.CHECK_CITATIONS_EXIST, claim("Hubo acuerdo.", ["E1"]), claim("Hubo acuerdo.", ["E9"])),
        (
            C.CHECK_CLAIM_HAS_CITATION,
            claim("Fue decisivo.", ["E1"], kind="interpretation"),
            claim("Fue decisivo.", ["E2"], kind="interpretation"),
        ),
        (
            C.CHECK_PLACEHOLDERS_RESOLVE,
            claim("Cayó a {{E2:ESP:2020}} ({{E2:ESP:change_pct}}).", ["E2"]),
            claim("Cayó a {{E2:ESP:2021}}.", ["E2"]),
        ),
        (
            C.CHECK_NO_LITERAL_NUMBERS,
            claim("Se reunieron 44 países en 1944.", ["E1"]),
            claim("El PIB cayó un 10 % en 2020.", ["E2"]),
        ),
        (
            C.CHECK_YEARS_IN_EVIDENCE_RANGE,
            claim("En 1973 todo cambió.", ["E1"]),
            claim("En 2008 el PIB real cayó.", ["E2"]),
        ),
        (
            C.CHECK_PRICE_BASIS_CONSISTENT,
            claim("El PIB real cayó a {{E2:ESP:2020}}.", ["E2"]),
            claim("El PIB nominal cayó a {{E2:ESP:2020}}.", ["E2"]),
        ),
    ],
)
def test_claim_checks(check: str, good: Claim, bad: Claim) -> None:
    assert result(good, check)
    assert not result(bad, check)


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        # 2019: 100; 2020: 90.
        ("El PIB cayó en 2020, situándose por debajo del nivel de 2019.", True),
        ("El PIB cambió en 2020, situándose por encima del nivel de 2019.", False),
        ("El PIB terminó en {{E2:ESP:end}}, por encima del valor registrado en 2019.", False),
        ("El PIB terminó en {{E2:ESP:end}}, inferior al nivel de 2019.", True),
        ("La serie se mantuvo por encima del nivel de 2019.", False),
        ("En 2020 no se situó por encima del nivel de 2019.", True),  # negación: no se juzga
        ("En 2020 creció a un ritmo superior al de 2019.", True),  # ritmos, no niveles
        ("En 2020 quedó por encima del nivel de 1980.", True),  # sin dato de referencia
    ],
)
def test_level_comparison_matches_the_data(text: str, ok: bool) -> None:
    assert result(claim(text, ["E2"]), C.CHECK_LEVEL_COMPARISON) is ok


def test_level_comparison_ignores_text_evidence() -> None:
    c = claim("En 2020 quedó por encima del nivel de 2019.", ["E1", "E2"])
    assert result(c, C.CHECK_LEVEL_COMPARISON)


def test_claim_without_citations_fails() -> None:
    assert not result(claim("Algo.", []), C.CHECK_CLAIM_HAS_CITATION)


def test_marker_must_be_cited() -> None:
    assert not result(claim("Cayó a {{E2:ESP:2020}}.", ["E1"]), C.CHECK_PLACEHOLDERS_RESOLVE)


def _plan() -> ValidatedPlan:
    return ValidatedPlan(
        plan=QueryPlan(
            question="?", type="mixed", template="mixed",
            subquestions=[SubQuestion(id="q1", text="a", type="qualitative"),
                          SubQuestion(id="q2", text="b", type="quantitative")],
        )
    )  # fmt: skip


def test_subquestions_covered() -> None:
    ok = Draft(claims=[claim("Hubo acuerdo.", ["E1"])], unknowns=["q2: sin datos"])
    report = verify_draft(ok, _plan(), EVIDENCE)
    assert report.passed
    missing = Draft(claims=[claim("Hubo acuerdo.", ["E1"])])
    report = verify_draft(missing, _plan(), EVIDENCE)
    covered = [r for r in report.results if r.check == C.CHECK_SUBQUESTIONS_COVERED]
    assert [r.passed for r in covered] == [True, False]
    assert not report.passed and report.failed_claim_ids == []


def test_conflicts_disclosed() -> None:
    c = claim("Las fuentes discrepan: {{E3:ESP:2020}}.", ["E3"], sq="q2")
    bad = verify_draft(Draft(claims=[c], unknowns=["q1: nada"]), _plan(), EVIDENCE)
    assert not bad.passed and bad.failed_claim_ids == ["c1"]
    good = verify_draft(
        Draft(claims=[c], unknowns=["q1: nada"], conflicts_disclosed=["E3"]), _plan(), EVIDENCE
    )
    assert good.passed


def test_semantic_results() -> None:
    results = semantic_results(
        {
            "c1": SemanticVerdict(claim_id="c1", verdict=SemanticVerdictKind.supported),
            "c2": SemanticVerdict(claim_id="c2", verdict=SemanticVerdictKind.unsupported),
        }
    )
    assert [(r.claim_id, r.passed, r.check) for r in results] == [
        ("c1", True, C.CHECK_SEMANTIC_SUPPORT),
        ("c2", False, C.CHECK_SEMANTIC_SUPPORT),
    ]


def test_years_in_subquestion_period_are_allowed() -> None:
    c = claim("La serie no tiene datos de 2008.", ["E2"])
    checks = {r.check: r.passed for r in check_claim(c, EVIDENCE, [(2007, 2020)])}
    assert checks[C.CHECK_YEARS_IN_EVIDENCE_RANGE]
    assert not result(c, C.CHECK_YEARS_IN_EVIDENCE_RANGE)


def test_neighbor_context_counts_as_cited_text() -> None:
    with_context = TEXT.model_copy(update={"context_after": "El acuerdo fijó 35 dólares la onza."})
    evidence = EvidenceSet(evidences=[with_context])
    c = claim("El oro quedó a 35 dólares la onza.", ["E1"])
    assert all(r.passed for r in check_claim(c, evidence))
    assert not result(c, C.CHECK_NO_LITERAL_NUMBERS)  # sin el contexto, la cifra no está


def test_claim_that_only_repeats_markers_fails() -> None:
    def c(cid: str, text: str, section: str = "summary") -> Claim:
        return Claim(claim_id=cid, section=section, subquestion_id="q2", text=text,
                     evidence_ids=["E2"], kind="figure")  # fmt: skip

    draft = Draft(
        claims=[
            c("c1", "El PIB pasó de {{E2:ESP:start}} a {{E2:ESP:end}}."),
            c("c2", "Bajó hasta {{E2:ESP:end}}, desde {{E2:ESP:start}}."),
            c("c3", "Cayó {{E2:ESP:change_pct}} desde {{E2:ESP:start}}."),
            c("c4", "El final fue {{E2:ESP:end}}.", section="data"),
            c("c5", "Fue un año difícil."),
        ]
    )
    plan = ValidatedPlan(
        plan=QueryPlan(question="?", type="quantitative", template="quantitative",
                       subquestions=[SubQuestion(id="q2", text="?", type="quantitative")])
    )  # fmt: skip
    report = verify_draft(draft, plan, EVIDENCE)
    repeated = {r.claim_id: r for r in report.results if r.check == C.CHECK_NO_REPEATED_DATA}
    assert not repeated["c2"].passed and repeated["c2"].detail == "repite datos de c1"
    assert repeated["c1"].passed and repeated["c3"].passed  # c3 añade change_pct
    assert not repeated["c4"].passed  # también en otra sección (F2)
    assert repeated["c5"].passed  # sin marcadores
    assert report.failed_claim_ids == ["c2", "c4"]


def test_claim_listing_every_year_fails() -> None:
    rows = [r.model_copy(update={"period": str(y)}) for y in range(2006, 2011) for r in ROWS[:1]]
    data = DATA.model_copy(update={"rows": rows, "period": (2006, 2010)})
    listing = "PIB: " + ", ".join(f"{{{{E2:ESP:{y}}}}} ({y})" for y in range(2006, 2011)) + "."
    draft = Draft(
        claims=[
            Claim(claim_id="c1", section="data", subquestion_id="q2", text=listing,
                  evidence_ids=["E2"], kind="figure"),
            Claim(claim_id="c2", section="data", subquestion_id="q2", kind="figure",
                  text="Pasó de {{E2:ESP:2006}} en 2006 a {{E2:ESP:2010}} en 2010.",
                  evidence_ids=["E2"]),
        ]
    )  # fmt: skip
    plan = ValidatedPlan(
        plan=QueryPlan(question="?", type="quantitative", template="quantitative",
                       subquestions=[SubQuestion(id="q2", text="?", type="quantitative")])
    )  # fmt: skip
    report = verify_draft(draft, plan, EvidenceSet(evidences=[data]))
    repeated = {r.claim_id: r for r in report.results if r.check == C.CHECK_NO_REPEATED_DATA}
    assert not repeated["c1"].passed and "año por año" in repeated["c1"].detail
    assert repeated["c2"].passed


def test_translated_decimals_and_series_years_are_allowed() -> None:
    """X051: «8.4 %» de una fuente inglesa se escribe «8,4 %»; «dólares de 2015» y
    «octubre de 2026» describen la serie, no el periodo."""
    english = Evidence(
        evidence_id="E1", kind="text", subquestion_ids=["q1"], citation=CIT, period=(2007, 2009),
        text="Real GDP fell at an 8.4% annualized rate in the fourth quarter of 2008.",
    )  # fmt: skip
    weo = DATA.model_copy(
        update={"citation": Citation(source_id="s", title="WEO, octubre de 2026", publisher="P")}
    )
    evidence = EvidenceSet(evidences=[english, weo])

    def ok(sentence: str, ids: list[str], check: str) -> bool:
        return next(
            r for r in check_claim(claim(sentence, ids), evidence) if r.check == check
        ).passed

    assert ok("El PIB real cayó un 8,4 % en 2008.", ["E1"], C.CHECK_NO_LITERAL_NUMBERS)
    assert not ok("El PIB real cayó un 8,5 % en 2008.", ["E1"], C.CHECK_NO_LITERAL_NUMBERS)
    sentence = "El PIB real está en euros de 2015 según la edición de octubre de 2026."
    assert ok(sentence, ["E2"], C.CHECK_YEARS_IN_EVIDENCE_RANGE)
    assert not ok("En 2008 el PIB real cayó.", ["E2"], C.CHECK_YEARS_IN_EVIDENCE_RANGE)


def test_attribution_must_match_the_cited_publisher() -> None:
    """anexo_01: «según la Reserva Federal» citando un artículo de Wikipedia falla."""

    def text(eid: str, publisher: str) -> Evidence:
        cit = Citation(source_id="s", title="T", publisher=publisher)
        return Evidence(evidence_id=eid, kind="text", subquestion_ids=["q1"], citation=cit,
                        text="Los bancos centrales no actuaron.", period=(1929, 1939))  # fmt: skip

    wiki, fed = text("E1", "Wikimedia Foundation"), text("E2", "Sistema de la Reserva Federal")
    evidence = EvidenceSet(evidences=[wiki, fed])

    def ok(sentence: str, ids: list[str]) -> bool:
        results = check_claim(claim(sentence, ids), evidence)
        return next(r for r in results if r.check == C.CHECK_ATTRIBUTION).passed

    sentence = "Según la Reserva Federal, los bancos centrales no actuaron."
    assert not ok(sentence, ["E1"])
    assert ok(sentence, ["E2"]) and ok(sentence, ["E1", "E2"])
    assert not ok("Un ensayo del FMI señala que no actuaron.", ["E2"])
    assert not ok("La Reserva Federal explica que no actuaron.", ["E1"])
    # Nombrar la institución como sujeto de un hecho no es atribuirle la fuente.
    assert ok("La Reserva Federal no actuó a tiempo.", ["E1"])


def test_dates_coherent() -> None:
    from datetime import date

    def text(
        eid: str, published: date | None, body: str = "La crisis bancaria fue grave."
    ) -> Evidence:
        cit = Citation(source_id="s", title="T", publisher="P", published=published)
        return Evidence(evidence_id=eid, kind="text", subquestion_ids=["q1"], citation=cit,
                        text=body, period=(1990, 2010))  # fmt: skip

    old, new, undated = text("E1", date(1998, 5, 1)), text("E2", date(2010, 1, 1)), text("E3", None)
    mentions = text("E4", date(1998, 1, 1), "Se esperaba la unión monetaria en 2002.")
    evidence = EvidenceSet(evidences=[old, new, undated, mentions])

    def ok(ids: list[str], sentence: str = "En 2008 la crisis bancaria fue grave.") -> bool:
        c = claim(sentence, ids)
        return next(r for r in check_claim(c, evidence) if r.check == C.CHECK_DATES_COHERENT).passed

    assert not ok(["E1"])  # texto de 1998 para hablar de 2008
    assert ok(["E2"]) and ok(["E1", "E2"])  # hay uno posterior
    assert ok(["E3"]) and ok(["E1", "E3"])  # sin fecha no se comprueba
    assert ok(["E4"], "En 2002 llegó la unión monetaria.")  # el año está en el texto
    detail = next(r.detail for r in check_claim(claim("En 2008 hubo crisis.", ["E1"]), evidence)
                  if r.check == C.CHECK_DATES_COHERENT)  # fmt: skip
    assert detail == "habla de 2008 citando solo textos publicados hasta 1998"


@pytest.mark.parametrize(
    ("source", "sentence", "ok"),
    [
        ("SVB sold $21 billion in securities.", "Vendió 21 000 millones de dólares.", True),
        ("A $3.6 billion recapitalization.", "Una recapitalización de 3.600 millones.", True),
        ("Monthly inflation was 35,974.9%.", "La inflación mensual fue del 35 974,9 %.", True),
        ("Deposits above $250,000.", "Depósitos de más de 250 000 dólares.", True),
        ("SVB sold $21 billion in securities.", "Vendió 22 000 millones de dólares.", False),
        ("SVB sold $21 billion in securities.", "Vendió 21 millones de dólares.", False),
        ("Prices rose 84 percent.", "Los precios subieron un 8,4 %.", False),
    ],
)
def test_figures_from_english_texts(source: str, sentence: str, ok: bool) -> None:
    text = TEXT.model_copy(update={"text": source, "period": None})
    evidence = EvidenceSet(evidences=[text])
    results = check_claim(claim(sentence, ["E1"]), evidence)
    assert next(r.passed for r in results if r.check == C.CHECK_NO_LITERAL_NUMBERS) is ok


def test_figures_in_the_unit_of_cited_data() -> None:
    rows = [r.model_copy(update={"unit": "% de la población activa (15-74 años)"}) for r in ROWS]
    data = DATA.model_copy(update={"rows": rows})
    results = check_claim(
        claim("Eurostat mide el paro de 15 a 74 años.", ["E2"], sq="q2"),
        EvidenceSet(evidences=[data]),
    )
    assert next(r.passed for r in results if r.check == C.CHECK_NO_LITERAL_NUMBERS)


def test_negative_difference_is_rejected_with_the_right_marker() -> None:
    rows = [
        DataRow(indicator_id="unemployment_rate", territory=t, period="2015", value=v, unit="%",
                price_basis="not_applicable", source_id="s")
        for t, v in [("ESP", 22.1), ("GRC", 25.0)]
    ]  # fmt: skip
    data = Evidence(
        evidence_id="E6", kind="data", subquestion_ids=["q1"], citation=CIT, period=(2015, 2015),
        rows=rows, stats=[compute_series_stats([r], (2015, 2015)) for r in rows],
    )  # fmt: skip

    def check(pair: str) -> tuple[bool, str]:
        c = claim(f"El desempleo griego superaba al español en {{{{E6:{pair}:end}}}}.", ["E6"])
        results = check_claim(c, EvidenceSet(evidences=[data]))
        found = next(r for r in results if r.check == C.CHECK_DIFFERENCE_SIGN)
        return found.passed, found.detail

    assert check("GRC-ESP") == (True, "")
    passed, detail = check("ESP-GRC")
    assert not passed and "{{E6:GRC-ESP:end}}" in detail


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Son tasas, por lo que no son reales ni nominales.", True),
        ("Se publica como porcentaje, sin distinción de precios constantes ni corrientes.", True),
        ("Es una tasa (no aplica nominal ni real).", True),
        ("No aplican distinción entre precios nominales y reales.", True),
        ("La serie es nominal y no aplicable el año base.", False),
        ("Se publica en términos nominales y sin año base.", False),
        ("La serie no tiene huecos y es real.", False),
        ("La serie no es nominal sino real.", False),
        ("No hay años sin dato, en términos reales.", False),
    ],
)
def test_denying_a_price_basis_is_not_claiming_it(text: str, ok: bool) -> None:
    row = DataRow(indicator_id="unemployment_rate", territory="ESP", period="2015", value=22.1,
                  unit="%", price_basis="not_applicable", source_id="s")  # fmt: skip
    data = Evidence(evidence_id="E6", kind="data", subquestion_ids=["q1"], citation=CIT,
                    period=(2015, 2015), rows=[row])  # fmt: skip
    results = check_claim(claim(text, ["E6"]), EvidenceSet(evidences=[data]))
    assert next(r.passed for r in results if r.check == C.CHECK_PRICE_BASIS_CONSISTENT) is ok


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Son tasas, con price_basis not_applicable.", ["price_basis", "not_applicable"]),
        ("No hay `conflicts` entre las fuentes.", ["conflicts"]),
        ("The conflicts of the period raised real prices.", []),
        ("El dato lo publica la fuente (wb_wdi: EMU).", []),
    ],
)
def test_internal_names(text: str, found: list[str]) -> None:
    assert internal_names(text) == found
    result = next(
        r
        for r in check_claim(claim(text, ["E1"]), EVIDENCE)
        if r.check == C.CHECK_NO_INTERNAL_NAMES
    )
    assert result.passed is not bool(found)
