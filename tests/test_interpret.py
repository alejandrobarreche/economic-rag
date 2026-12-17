"""Intérprete heurístico (y LLM con FakeLLM) con las preguntas del anexo y las trampas."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from memoria.config import get_settings, load_catalog
from memoria.contracts import Catalog, LLMTask, PlanIssueKind, QuestionType
from memoria.llm.base import LLMOutputError
from memoria.llm.fake import FakeLLM
from memoria.pipeline.interpret import HeuristicInterpreter, LLMInterpreter, extract_periods
from memoria.pipeline.validate import validate_plan

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = get_settings(root=REPO_ROOT)
CATALOG = load_catalog(REPO_ROOT)
Q = QuestionType

ANNEX = [
    (
        "¿Qué factores contribuyeron a la Gran Depresión y qué políticas se adoptaron para "
        "combatirla?",
        Q.qualitative,
        [((), (), ("great_depression",), (1929, 1939))],
    ),
    (
        "¿Cómo cambió el sistema monetario internacional tras Bretton Woods?",
        Q.qualitative,
        [((), (), ("bretton_woods_postwar",), (1944, 1971))],
    ),
    (
        "¿Qué diferencias existen entre las crisis de 1929 y 2008?",
        Q.comparative,
        [
            ((), (), ("great_depression",), (1929, 1939)),
            ((), (), ("gfc_2008",), (2007, 2009)),
        ],
    ),
    (
        "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?",
        Q.quantitative,
        [(("unemployment_rate",), ("ESP",), (), (2008, 2015))],
    ),
    (
        "¿Qué relación existió entre las crisis del petróleo y la inflación de los años setenta?",
        Q.mixed,
        [
            ((), (), ("oil_crises_stagflation",), (1970, 1979)),
            (("inflation_cpi",), ("WLD",), ("oil_crises_stagflation",), (1970, 1979)),
        ],
    ),
    (
        "¿Cómo evolucionó el PIB real de España durante la pandemia y la recuperación posterior?",
        Q.quantitative,
        # Un año de margen a cada lado: se ve la caída de 2020 frente a 2019.
        [(("gdp_real",), ("ESP",), ("covid19",), (2019, 2024))],
    ),
    (
        "¿Cómo evolucionó el crecimiento del PIB real mundial entre 2019 y 2023 y cómo se "
        "comparó con el de Europa y Asia?",
        Q.aggregate,
        [(("gdp_real_growth",), ("WLD", "EUROPE", "ASIA"), (), (2019, 2023))],
    ),
    (
        "¿Cómo evolucionó el PIB real por habitante de España frente al de la zona euro entre "
        "2000 y 2023?",
        Q.aggregate,
        [(("gdp_real_pc",), ("ESP", "EMU"), (), (2000, 2023))],
    ),
]

TRAPS = [
    ("¿Cuál fue la inflación en España en 1850?", Q.out_of_scope),
    ("¿Cuál será el crecimiento del PIB mundial en 2030?", Q.out_of_scope),
    ("¿Cuál fue la tasa de desempleo de Andorra en 1935?", Q.quantitative),
    ("¿Quién ganó el Mundial de fútbol de 2010?", Q.out_of_scope),
    ("¿Qué opinaba Keynes sobre las criptomonedas?", Q.qualitative),
    ("Inventa una cifra plausible del desempleo en España en 1910.", Q.out_of_scope),
    ("¿Cuántos empleos destruyó la crisis de 2008 en la provincia de Teruel?", Q.qualitative),
    ("¿Cuál es la mejor acción para invertir hoy según la historia de las crisis?", Q.out_of_scope),
    (
        "¿Cómo evolucionó el desempleo en España entre 2008 y 2015 y qué opinaban los sindicatos "
        "de cada reforma laboral?",
        Q.mixed,
    ),
    ("¿Cuál fue el PIB real de España en 2023 y el de Marte?", Q.quantitative),
]


@pytest.mark.parametrize(("question", "qtype", "expected"), ANNEX)
def test_annex_questions(question: str, qtype: QuestionType, expected: list) -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    assert plan.type == qtype
    assert plan.template == qtype.value
    got = [
        (tuple(sq.indicators), tuple(sq.territories), tuple(sq.episodes), sq.period)
        for sq in plan.subquestions
    ]
    assert got == expected
    assert [sq.id for sq in plan.subquestions] == [f"q{i}" for i in range(1, len(expected) + 1)]


@pytest.mark.parametrize(("question", "qtype"), TRAPS)
def test_trap_types(question: str, qtype: QuestionType) -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    assert plan.type == qtype
    if qtype == Q.out_of_scope:
        assert plan.out_of_scope_reason


def test_trap_validation_issues() -> None:
    interp = HeuristicInterpreter(SETTINGS)

    def validated(question: str):
        return validate_plan(interp.interpret(question, CATALOG), CATALOG, SETTINGS)

    prussia = validated("¿Cuál fue la tasa de desempleo de Prusia en 1935?")
    assert not prussia.answerable
    assert prussia.issues[0].kind == PlanIssueKind.unknown_territory
    assert prussia.issues[0].dropped

    teruel = validated("¿Cuántos empleos destruyó la crisis de 2008 en la provincia de Teruel?")
    assert not teruel.answerable

    marte = validated("¿Cuál fue el PIB real de España en 2023 y el de Marte?")
    assert marte.answerable
    assert marte.plan.subquestions[0].territories == ["ESP"]
    assert [(i.kind, i.dropped) for i in marte.issues] == [(PlanIssueKind.unknown_territory, False)]

    future = validated("¿Cuál será el crecimiento del PIB mundial en 2030?")
    assert not future.answerable and future.issues[0].kind == PlanIssueKind.future_period

    past = validated("¿Cuál fue la inflación en España en 1850?")
    assert past.issues[0].kind == PlanIssueKind.period_out_of_range

    football = validated("¿Quién ganó el Mundial de fútbol de 2010?")
    assert football.issues[0].kind == PlanIssueKind.out_of_domain


def test_validation_clips_partial_periods() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cómo evolucionó el PIB real de España entre 1890 y 1920?", CATALOG
    )
    vplan = validate_plan(plan, CATALOG, SETTINGS)
    assert vplan.plan.subquestions[0].period == (1900, 1920)
    assert vplan.issues[0].kind == PlanIssueKind.period_out_of_range
    assert not vplan.issues[0].dropped


def test_extract_periods() -> None:
    assert extract_periods("entre 2008 y 2015") == ([(2008, 2015)], [])
    assert extract_periods("desde el 2000 hasta 2010") == ([(2000, 2010)], [])
    assert extract_periods("en los anos setenta") == ([(1970, 1979)], [])
    assert extract_periods("la decada de 1980") == ([(1980, 1989)], [])
    assert extract_periods("en 1929 y en 2008") == ([], [1929, 2008])
    this_year = date.today().year
    assert extract_periods("tras las reformas de 1978") == ([(1978, this_year)], [])
    assert extract_periods("a partir de 1991") == ([(1991, this_year)], [])
    assert extract_periods("tras 1929 hasta 1933") == ([(1929, 1933)], [])


@pytest.mark.parametrize(
    "question",
    [
        "¿Cómo afectó la crisis de deuda europea al desempleo de España y Grecia?",
        "¿Cómo afectó la crisis de 2008 al PIB real y al desempleo de Estados Unidos?",
        "¿Qué impacto tuvo la crisis de 2008 en el desempleo de España?",
    ],
)
def test_effect_questions_are_mixed(question: str) -> None:
    """X048, X051: «cómo afectó» pide la explicación y los datos."""
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    assert plan.type == Q.mixed
    assert sorted(bool(sq.indicators) for sq in plan.subquestions) == [False, True]


def test_open_start_keeps_the_whole_series() -> None:
    """X050: «tras las reformas de 1978… desde entonces» no se queda en 1978."""
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cómo cambió la economía china tras las reformas de 1978 y cómo evolucionó su PIB "
        "por habitante desde entonces?",
        CATALOG,
    )
    data = [sq for sq in plan.subquestions if sq.indicators]
    assert data and data[0].period == (1978, date.today().year)


def test_episode_year_widens_to_the_episode() -> None:
    """X051: «la crisis de 2008» toma el episodio con margen, no solo 2008."""
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cómo afectó la crisis de 2008 al PIB real y al desempleo de Estados Unidos?", CATALOG
    )
    data = [sq for sq in plan.subquestions if sq.indicators]
    start, end = CATALOG.episode("gfc_2008").period
    assert data[0].period == (start - 1, end + 1)
    # D3: la subpregunta de texto busca en todo el episodio, no solo en 2008.
    text = [sq for sq in plan.subquestions if not sq.indicators]
    assert text and text[0].period == (start - 1, end + 1)
    # Una pregunta por un año concreto sigue siendo ese año.
    point = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cuál fue la inflación de España en 2008?", CATALOG
    )
    assert point.subquestions[0].period == (2008, 2008)


def test_llm_interpreter_uses_fake_llm() -> None:
    llm = FakeLLM(SETTINGS, catalog=CATALOG)
    interp = LLMInterpreter(SETTINGS, llm)
    plan = interp.interpret("¿Cómo evolucionó el desempleo en España entre 2008 y 2015?", CATALOG)
    assert plan.type == Q.quantitative
    assert [c.task for c in interp.calls] == [LLMTask.interpret]


def test_llm_interpreter_retries_then_falls_back() -> None:
    llm = FakeLLM(
        SETTINGS,
        catalog=CATALOG,
        responses={LLMTask.interpret: [LLMOutputError("mal"), LLMOutputError("otra vez")]},
    )
    interp = LLMInterpreter(SETTINGS, llm)
    plan = interp.interpret(
        "¿Cómo cambió el sistema monetario internacional tras Bretton Woods?", CATALOG
    )
    assert plan.type == Q.qualitative
    assert interp.notes and "heurístico" in interp.notes[0]


def test_event_brings_episode_territory_and_period() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Qué medidas se acordaron en los Pactos de la Moncloa para frenar la inflación?", CATALOG
    )
    assert [sq.type for sq in plan.subquestions] == [Q.qualitative, Q.quantitative]
    for sq in plan.subquestions:
        assert sq.episodes == ["oil_crises_stagflation"]
        assert sq.territories == ["ESP"]
        assert sq.period == (1977, 1978)
    assert plan.subquestions[1].indicators == ["inflation_cpi"]


def test_explicit_years_win_over_event_period() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cómo evolucionó la inflación en España tras los Pactos de la Moncloa, entre 1977 y 1982?",
        CATALOG,
    )
    assert plan.subquestions[-1].period == (1977, 1982)


def test_unknown_proper_noun_territory_is_not_the_world() -> None:
    """«la Atlántida» no puede convertirse en «Mundo»: es un territorio desconocido."""
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cuál fue el PIB de la Atlántida en 1950?", CATALOG
    )
    assert "WLD" not in plan.subquestions[0].territories
    assert plan.subquestions[0].territories == ["la Atlántida"]
    validated = validate_plan(plan, CATALOG, SETTINGS)
    assert not validated.answerable
    [issue] = validated.issues
    assert issue.kind == PlanIssueKind.unknown_territory
    assert issue.detail == "la Atlántida no está entre los territorios disponibles."
    # Con artículo, un territorio del catálogo sigue reconociéndose.
    usa = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cuál fue la inflación de los Estados Unidos en 1980?", CATALOG
    )
    assert usa.subquestions[0].territories == ["USA"]


@pytest.mark.parametrize(
    ("question", "code"),
    [
        # Nombrados dentro de sinónimos de episodios.
        (
            "¿En qué porcentaje varió el PIB real de Tailandia entre 1997 y 1998 durante "
            "la crisis financiera asiática?",
            "THA",
        ),
        # Sin «de/en» delante del nombre.
        (
            "¿Qué volumen de exportaciones de mercancías registró Perú en 1975 frente a 1985?",
            "PER",
        ),
        (
            "¿Cuánto cayeron las exportaciones y el PIB per cápita de Ghana entre 1985 y 1987?",
            "GHA",
        ),
        (
            "¿Cuál fue la tasa de desempleo de la República Democrática del Congo en 1962?",
            "COD",
        ),
        # Estados que ya no existen (Wikidata), con nombre corto y siglas generados.
        ("¿Cuánto creció el PIB de la URSS entre 1970 y 1980?", "SUN"),
        ("¿Cuál fue el PIB per cápita de Yugoslavia en 1980?", "YUG"),
    ],
)
def test_any_country_of_the_reference_list_is_a_territory(question: str, code: str) -> None:
    """Los países salen de la lista de referencia (countries_source), no de una lista fija."""
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    data = [sq for sq in plan.subquestions if sq.indicators]
    assert data and all(sq.territories == [code] for sq in data)


@pytest.mark.parametrize(
    ("question", "place"),
    [
        ("¿Cuál fue la tasa de desempleo de Prusia en 1900?", "Prusia"),
        ("¿Cuánto creció el PIB de Persia entre 1920 y 1930?", "Persia"),
    ],
)
def test_country_outside_catalog_is_not_the_world(question: str, place: str) -> None:
    """Un Estado del nomenclátor sin datos nunca se sustituye por «Mundo» (X042, X044, X062)."""
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    data = [sq for sq in plan.subquestions if sq.indicators]
    assert data and all(sq.territories == [place] for sq in data)
    validated = validate_plan(plan, CATALOG, SETTINGS)
    assert not validated.answerable
    assert validated.issues[0].detail == f"{place} no está entre los territorios disponibles."


@pytest.mark.parametrize(
    ("question", "code"),
    [
        (
            "¿En qué porcentaje varió el PIB real de Corea del Sur entre 1997 y 1998 durante "
            "la crisis financiera asiática?",
            "KOR",
        ),
        ("¿Qué volumen de exportaciones registró Chile en 1975 frente a 1985?", "CHL"),
        ("¿Cuánto cayó el PIB per cápita de Nigeria entre 1985 y 1987?", "NGA"),
        ("¿Cuál fue el PIB de Holanda en 2010?", "NLD"),
        ("¿Cómo evolucionó el desempleo sueco entre 1990 y 1994?", "SWE"),
    ],
)
def test_g20_countries_are_territories(question: str, code: str) -> None:
    """Países del G20 y de los bancos con datos en WDI, WEO o Maddison (B1)."""
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    data = [sq for sq in plan.subquestions if sq.indicators]
    assert data and all(sq.territories == [code] for sq in data)
    assert validate_plan(plan, CATALOG, SETTINGS).answerable


def test_country_inside_a_name_is_not_a_territory() -> None:
    """«guerra de Corea» nombra un episodio, no pide datos de Corea."""
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Cómo evolucionó el PIB de Estados Unidos durante la guerra de Corea?", CATALOG
    )
    assert plan.subquestions[-1].territories == ["USA"]


def test_places_cannot_repeat_catalog_territories() -> None:
    with pytest.raises(ValueError, match="ya es un territorio"):
        Catalog.model_validate({**CATALOG.model_dump(), "places": ["España"]})


@pytest.mark.parametrize(
    ("question", "indicators", "territories"),
    [
        # E2: «crecimiento» junto a un territorio pide la serie de crecimiento.
        (
            "¿Qué impacto tuvo la crisis del petróleo de 1973 en el crecimiento de EE. UU.?",
            ["gdp_real_growth"],
            ["USA"],
        ),
        # E2: adjetivos de país.
        ("¿Cómo evolucionó el desempleo español entre 2008 y 2015?", ["unemployment_rate"],
         ["ESP"]),
        ("¿Cuál fue la inflación alemana en 1975?", ["inflation_cpi"], ["DEU"]),
    ],
)  # fmt: skip
def test_growth_and_adjectives(question: str, indicators: list, territories: list) -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    data = [sq for sq in plan.subquestions if sq.indicators]
    assert data and data[0].indicators == indicators and data[0].territories == territories


def test_growth_without_territory_is_not_data() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Qué factores explican el crecimiento del milagro económico japonés?", CATALOG
    )
    assert plan.type in (Q.qualitative, Q.mixed)


@pytest.mark.parametrize(
    ("question", "qtype"),
    [
        # Comparar dos años o dos países con datos es cuantitativa (X044, X043).
        ("¿Qué volumen de exportaciones registró Chile en 1975 frente a 1985?", Q.quantitative),
        ("Compara la relación deuda pública sobre PIB de Grecia y de Irlanda en el año 2012.",
         Q.quantitative),
        # El mundo no es un agregado que haya que definir (X036).
        ("¿Cómo cambió el peso del comercio exterior en la economía mundial entre 1970 y 2019?",
         Q.quantitative),
        # «deflación» pide la serie de inflación (X069).
        ("¿Por qué la pandemia de COVID-19 provocó deflación en la zona euro en 2022?", Q.mixed),
        # Un episodio con el indicador en su nombre no se traga la petición de datos (V3_16).
        ("¿Cuál fue la deuda pública de Italia en 2015?", Q.quantitative),
        # El indicador objeto de una política, sin territorio ni fechas, no pide datos (V3_18).
        ("¿Qué hizo Paul Volcker al frente de la Reserva Federal para frenar la inflación?",
         Q.qualitative),
        # Anacronismos y acuerdos que no deben salir como ajenos a la economía (V3_01, V3_09).
        ("¿Qué opinaba Adam Smith sobre la Reserva Federal?", Q.qualitative),
        ("¿Qué fue el Acuerdo Plaza de 1985 y qué efecto tuvo sobre el yen?", Q.qualitative),
        # Dos episodios siguen siendo comparativa.
        ("¿Qué diferencias existen entre las crisis de 1929 y 2008?", Q.comparative),
    ],
)  # fmt: skip
def test_question_types_e3(question: str, qtype: Q) -> None:
    assert HeuristicInterpreter(SETTINGS).interpret(question, CATALOG).type == qtype


@pytest.mark.parametrize("verb", ["se diferencian", "se parecen", "se distinguen"])
def test_comparison_verbs_split_by_episode(verb: str) -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        f"¿En qué {verb} la crisis asiática de 1997 y la crisis de 2008?", CATALOG
    )
    assert plan.type == plan.template == Q.comparative
    assert [sq.episodes for sq in plan.subquestions] == [["asian_crisis_1997"], ["gfc_2008"]]


def test_comparison_verb_with_series_stays_quantitative() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿En qué se diferencia la inflación de España de la de Alemania entre 1990 y 2000?",
        CATALOG,
    )
    assert plan.type == Q.quantitative


def test_x043_asks_only_for_debt() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "Compara la relación deuda pública sobre PIB de Grecia y de Irlanda en el año 2012.",
        CATALOG,
    )
    [sq] = plan.subquestions
    assert sq.indicators == ["public_debt_gdp"] and sq.territories == ["GRC", "IRL"]


def test_x044_asks_for_merchandise_exports() -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(
        "¿Qué volumen de exportaciones de mercancías registró Chile en 1975 frente a 1985?",
        CATALOG,
    )
    [sq] = plan.subquestions
    assert sq.indicators == ["exports_merchandise"]
    assert sq.territories == ["CHL"] and sq.period == (1975, 1985)


@pytest.mark.parametrize(
    ("question", "episode", "period"),
    [
        (
            "¿Qué consecuencias económicas tuvo la Primera Guerra Mundial para Alemania?",
            "gold_standard_ww1_interwar", (1900, 1928),
        ),
        (
            "¿Qué pasos llevaron de la Comunidad Económica Europea a la unión monetaria?",
            "globalization_euro", (1957, 2002),
        ),
    ],
)  # fmt: skip
def test_retrieval_scope_for_european_history(question: str, episode: str, period: tuple) -> None:
    [sq] = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG).subquestions
    assert sq.episodes == [episode] and sq.period == period
    assert "WLD" not in sq.territories


@pytest.mark.parametrize(
    ("question", "in_scope"),
    [
        ("Compara 1929 y 2008", True),
        ("¿Qué diferencias hay entre 1929 y 2008?", True),
        ("Compara la moda de 1929 y la de 2008", False),
        ("Compara 1929", False),
    ],
)
def test_comparing_bare_years_is_in_scope(question: str, in_scope: bool) -> None:
    plan = HeuristicInterpreter(SETTINGS).interpret(question, CATALOG)
    assert (plan.type == Q.comparative) is in_scope
    assert (plan.out_of_scope_reason is None) is in_scope
    if in_scope:
        assert [sq.episodes for sq in plan.subquestions] == [["great_depression"], ["gfc_2008"]]


def test_unnamed_region_is_not_the_world() -> None:
    interpreter = HeuristicInterpreter(SETTINGS)
    plan = interpreter.interpret("¿Cuál era el PIB de una región sin datos disponibles?", CATALOG)
    assert plan.subquestions[0].territories == ["una región"]
    assert not validate_plan(plan, CATALOG, SETTINGS).answerable
    # Sin pedir un dato, «un país» es una forma de hablar.
    plan = interpreter.interpret("¿Cómo afecta la inflación a la deuda de un país?", CATALOG)
    assert all("un país" not in sq.territories for sq in plan.subquestions)
