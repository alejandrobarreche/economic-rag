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


ASIA = "Dime quién fue la figura más importante de Asia entre los años 1900 y 1950 para la economía"
AVAILABLE = "¿Qué datos hay disponibles sobre este tema?"


def test_free_topic_survives_abstention(settings: Settings, catalog: Catalog) -> None:
    from memoria.pipeline.run import answer_question

    _, first = answer_question(ASIA, settings, evidence_only=True, catalog=catalog)
    assert first.answer.status == "insufficient"
    _, second = answer_question(
        AVAILABLE, settings, evidence_only=True, catalog=catalog, follow=first
    )
    assert second.validated_plan.answerable
    assert second.gate_decision is not None
    assert "figura más importante" in second.resolved_question
    assert "economía" in second.resolved_question
    [sq] = second.plan.subquestions
    assert sq.territories == ["ASIA"] and sq.period == (1900, 1950)

    third = resolve_follow_up("¿Y en Francia entre 1960 y 1970?", second.plan, catalog)
    assert AVAILABLE not in third
    assert third.count("figura más importante") == 1
    [changed] = _plan(settings, catalog, third).subquestions
    assert changed.territories == ["FRA"] and changed.period == (1960, 1970)


def test_free_topic_does_not_leak(settings: Settings, catalog: Catalog) -> None:
    prev = _plan(settings, catalog, ASIA)
    for question in ("¿Qué es el comercio internacional?", "¿Quién ganó el partido de fútbol?"):
        assert resolve_follow_up(question, prev, catalog) == question
    assert resolve_follow_up(AVAILABLE, _plan(settings, catalog, "fútbol"), catalog) == AVAILABLE


def test_available_data_lists_observed_years(settings: Settings, catalog: Catalog) -> None:
    from memoria.pipeline.run import answer_question

    _, first = answer_question(FIRST, settings, evidence_only=True, catalog=catalog)
    answer, second = answer_question(
        AVAILABLE, settings, evidence_only=True, catalog=catalog, follow=first
    )
    assert second.rerank_calls == []
    assert second.llm_calls == []
    assert answer.status == "evidence_only"
    assert answer.sources
    assert "Tema anterior" not in answer.markdown
    assert any(
        row[:3] == ["España", "Tasa de desempleo", "2008–2015"] for row in answer.tables[0].rows
    )


def test_abstention_hides_internal_context(settings: Settings, catalog: Catalog) -> None:
    from memoria.contracts import EvidenceSet
    from memoria.pipeline.gate import apply_gate
    from memoria.pipeline.validate import validate_plan

    topic = resolve_follow_up("¿Y qué consecuencias tuvo?", _plan(settings, catalog, ASIA), catalog)
    plan = validate_plan(_plan(settings, catalog, topic), catalog, settings)
    decision, _ = apply_gate(plan, EvidenceSet(evidences=[]), settings, catalog)
    reason = decision.reasons["q1"]
    assert "Asia" in reason and "1900–1950" in reason
    assert "Tema anterior" not in reason


def test_reading_requires_a_matching_active_passage(fresh_project, catalog: Catalog) -> None:
    from datetime import UTC, datetime

    import pyarrow as pa
    import pyarrow.parquet as pq
    import yaml

    from memoria.config import get_settings, index_dir
    from memoria.contracts import Trace
    from memoria.indexing.run import CHUNKS_FILE
    from memoria.pipeline.readings import readings
    from memoria.pipeline.run import answer_question

    settings = get_settings(root=fresh_project)
    path = settings.paths.config / "sources.yaml"
    sources = yaml.safe_load(path.read_text())
    source = sources["sources"][0]
    source["downloads"] = [{"filename": "test.txt", "title": "Texto", "url": "https://example.org"}]
    path.write_text(yaml.safe_dump(sources))
    question = "¿Qué política económica impulsó Ana Ejemplo en Japón en 1930?"
    card = dict(
        person="Ana Ejemplo",
        surname="Ejemplo",
        title="Texto",
        source=source["id"],
        territory="JPN",
        period=[1930, 1930],
        question=question,
        anchors=["Ana Ejemplo", "reforma fiscal"],
    )
    (settings.paths.config / "follow_ups.yaml").write_text(yaml.safe_dump([card]))
    plan = _plan(settings, catalog, ASIA)
    folder = index_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)

    def write_passage(text):
        pq.write_table(
            pa.Table.from_pylist(
                [
                    {
                        "source_id": source["id"],
                        "doc_title": "Texto",
                        "chunk_id": "test:1",
                        "position": 1,
                        "text": text,
                    }
                ]
            ),
            folder / CHUNKS_FILE,
        )

    write_passage("Ana Ejemplo nació en Japón.")
    assert not readings(plan, settings, catalog)
    write_passage("Ana Ejemplo impulsó una reforma fiscal en Japón en 1930.")
    assert list(readings(plan, settings, catalog)) == [question]
    for other in (ASIA.replace("Asia", "Europa"), ASIA.replace("1950", "1910"), FIRST):
        assert not readings(_plan(settings, catalog, other), settings, catalog)

    prev = Trace(
        trace_id="abc12345",
        created_at=datetime.now(UTC),
        question=ASIA,
        settings_hash="test",
        index_hash="test",
        plan=plan,
    )
    answer, trace = answer_question(question, settings, evidence_only=True, follow=prev)
    assert "reforma fiscal" in answer.markdown
    assert trace.evidence_set.evidences[0].chunk_id == "test:1"
    assert answer.sources[0].citation.title == "Texto"
    source["status"] = "candidate"
    path.write_text(yaml.safe_dump(sources))
    assert not readings(plan, settings, catalog)


def test_cited_passage_can_be_reopened(settings: Settings, catalog: Catalog) -> None:
    from memoria.pipeline.readings import supporting_passages
    from memoria.pipeline.run import answer_question

    _, trace = answer_question(
        "¿Cómo cambió el sistema monetario internacional tras Bretton Woods?",
        settings,
        llm=FakeLLM(settings, catalog=catalog),
        catalog=catalog,
    )
    choices = supporting_passages(trace)
    question = next(iter(choices))
    answer, second = answer_question(question, settings, evidence_only=True, follow=trace)
    assert choices[question].text in answer.markdown
    assert second.evidence_set.evidences[0].chunk_id == choices[question].chunk_id
