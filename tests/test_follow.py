"""Preguntas de seguimiento: heredan lo que no dicen de la traza anterior."""

from memoria.config import Settings
from memoria.contracts import Catalog
from memoria.llm.fake import FakeLLM
from memoria.pipeline.follow import resolve_follow_up
from memoria.pipeline.interpret import HeuristicInterpreter

FIRST = "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?"


def _plan(settings: Settings, catalog: Catalog, question: str = FIRST):
    return HeuristicInterpreter(settings).interpret(question, catalog)


def test_missing_parts_are_inherited(settings: Settings, catalog: Catalog) -> None:
    prev = _plan(settings, catalog)
    assert (
        resolve_follow_up("¿Y la inflación?", prev, catalog)
        == "¿Y la inflación? (en España, entre 2008 y 2015)"
    )
    assert (
        resolve_follow_up("¿Y en Francia?", prev, catalog)
        == "¿Y en Francia? (la tasa de desempleo, entre 2008 y 2015)"
    )
    assert (
        resolve_follow_up("¿Y entre 1990 y 1995?", prev, catalog)
        == "¿Y entre 1990 y 1995? (la tasa de desempleo, en España)"
    )
    complete = "¿Cómo evolucionó la inflación en Francia entre 1990 y 1995?"
    assert resolve_follow_up(complete, prev, catalog) == complete


def test_follow_up_plan_and_trace(settings: Settings, catalog: Catalog) -> None:
    from memoria.pipeline.run import answer_question, load_trace

    _, first = answer_question(FIRST, settings, llm=FakeLLM(settings, catalog=catalog),
                               catalog=catalog)  # fmt: skip
    assert load_trace(settings, first.trace_id).trace_id == first.trace_id
    _, second = answer_question(
        "¿Y en Francia?", settings, evidence_only=True, catalog=catalog, follow=first
    )
    assert second.follows == first.trace_id
    assert second.question == "¿Y en Francia?"
    assert second.resolved_question.endswith("(la tasa de desempleo, entre 2008 y 2015)")
    [sq] = second.plan.subquestions
    assert sq.territories == ["FRA"] and sq.indicators == ["unemployment_rate"]
    assert sq.period == (2008, 2015)
