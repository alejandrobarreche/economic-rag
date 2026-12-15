"""Preguntas sugeridas desde la cobertura, sin LLM."""

import pytest

from memoria.config import Settings
from memoria.contracts import QuestionType
from memoria.spanish import contract, phrase
from memoria.suggest import suggest_questions


@pytest.mark.parametrize(
    ("name", "override", "common", "expected"),
    [
        ("Crisis financiera de 2008", None, False, "la crisis financiera de 2008"),
        ("Gran Depresión", None, False, "la Gran Depresión"),
        ("Plan Marshall", None, False, "el Plan Marshall"),
        ("Pactos de la Moncloa", "los", False, "los Pactos de la Moncloa"),
        ("Sanciones a Irán", None, False, "las sanciones a Irán"),
        ("Crisis bancarias nórdicas", None, False, "las crisis bancarias nórdicas"),
        ("Bretton Woods y posguerra", "", False, "Bretton Woods y posguerra"),
        ("Inflación (IPC)", None, True, "la inflación"),
        ("PIB real", None, True, "el PIB real"),
        ("Población", None, True, "la población"),
    ],
)  # fmt: skip
def test_phrase(name: str, override: str | None, common: bool, expected: str) -> None:
    assert phrase(name, override, common=common) == expected


def test_contractions() -> None:
    assert contract("en torno a el rescate de el banco") == "en torno al rescate del banco"


def test_suggestions_are_answerable_and_varied(settings: Settings) -> None:
    questions = suggest_questions(settings, n=6)
    assert questions, "el proyecto de test tiene datos y textos"
    assert len({q.question for q in questions}) == len(questions)
    assert all(q.type != QuestionType.out_of_scope and q.reason for q in questions)
    types = {q.type for q in questions}
    assert QuestionType.quantitative in types
    assert suggest_questions(settings, n=6, seed=1) == suggest_questions(settings, n=6, seed=1)


def test_indicator_verb_agrees_in_number() -> None:
    from memoria.suggest import _indicator

    assert _indicator("Inflación (IPC)")["evolved"] == "evolucionó"
    assert _indicator("Importaciones de bienes y servicios")["evolved"] == "evolucionaron"
