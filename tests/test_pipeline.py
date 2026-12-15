"""Flujo completo con FakeLLM sobre el proyecto de test (datos sintéticos)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from memoria.config import Settings, get_settings
from memoria.constants import ABSTENTION_MESSAGE
from memoria.contracts import (
    AnswerStatus,
    Catalog,
    Claim,
    Draft,
    LLMTask,
    SemanticCheckResult,
    SemanticVerdict,
    SemanticVerdictKind,
    Trace,
)
from memoria.llm.base import LLMError
from memoria.llm.fake import FakeLLM
from memoria.pipeline.run import answer_question, trace_path

COVERED = "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?"
MIXED = (
    "¿Cómo evolucionó el desempleo en España entre 2008 y 2015 y qué opinaban los sindicatos de "
    "cada reforma laboral?"
)


def test_complete_answer(settings: Settings, catalog: Catalog) -> None:
    llm = FakeLLM(settings, catalog=catalog)
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert answer.status == AnswerStatus.complete
    assert answer.unknowns == []
    assert "12,0 % de la población activa" in answer.markdown
    assert "[E1]" in answer.markdown
    assert answer.tables and answer.tables[0].columns[-1] == "Fuente"
    assert [c.task for c in trace.llm_calls] == [LLMTask.draft, LLMTask.semantic_check]
    assert trace.verifications[0].passed
    draft_call = trace.llm_calls[0]
    assert draft_call.system_prompt and draft_call.system_prompt.startswith("Eres el modelo")
    assert '"markers"' in (draft_call.user_prompt or "")
    assert all(len(s.paragraphs) == 1 for s in answer.sections)
    assert set(trace.timings_ms) >= {"interpret", "validate", "retrieve", "gate", "assemble"}
    saved = trace_path(settings, trace)
    assert saved.exists()
    assert Trace.model_validate_json(saved.read_text(encoding="utf-8")).trace_id == trace.trace_id


def test_qualitative_complete(settings: Settings, catalog: Catalog) -> None:
    answer, _ = answer_question(
        "¿Cómo cambió el sistema monetario internacional tras Bretton Woods?",
        settings,
        llm=FakeLLM(settings, catalog=catalog),
        catalog=catalog,
    )
    assert answer.status == AnswerStatus.complete
    assert all(s.citation.source_id == "fx_texts" for s in answer.sources)


def test_trap_abstains_without_llm(settings: Settings, catalog: Catalog) -> None:
    llm = FakeLLM(settings, catalog=catalog)
    answer, trace = answer_question(
        "¿Cuál fue la inflación en España en 1850?", settings, llm=llm, catalog=catalog
    )
    assert answer.status == AnswerStatus.insufficient
    first, second = answer.markdown.split("\n", 1)
    assert first == ABSTENTION_MESSAGE
    assert second.strip()
    assert llm.calls == [] and trace.llm_calls == []


def test_gate_insufficient_abstains_without_llm(settings: Settings, catalog: Catalog) -> None:
    llm = FakeLLM(settings, catalog=catalog)
    answer, _ = answer_question(
        "¿Cómo evolucionó la deuda pública de Grecia entre 2010 y 2014?",
        settings,
        llm=llm,
        catalog=catalog,
    )
    assert answer.markdown.startswith(ABSTENTION_MESSAGE + "\n")
    assert "Deuda pública sobre el PIB de Grecia" in answer.markdown
    assert llm.calls == []


def test_no_data_looks_in_texts_before_abstaining(settings: Settings, catalog: Catalog) -> None:
    """X041: sin la serie pedida, se busca en los documentos antes de abstenerse."""
    llm = FakeLLM(settings, catalog=catalog)
    answer, trace = answer_question(
        "¿Cuál fue la tasa de desempleo de Estados Unidos en 2008 durante la crisis financiera?",
        settings,
        llm=llm,
        catalog=catalog,
    )
    assert any("se buscó también en los documentos" in n for n in trace.notes)
    assert answer.status == AnswerStatus.partial
    assert {s.citation.source_id for s in answer.sources} == {"fx_texts"}
    assert any("Tasa de desempleo de Estados Unidos" in u for u in answer.unknowns)


def test_text_fallback_only_without_text_subquestions(settings: Settings, catalog: Catalog) -> None:
    from memoria.pipeline.gate import text_fallback_plan
    from memoria.pipeline.interpret import HeuristicInterpreter
    from memoria.pipeline.validate import validate_plan

    def vplan(question: str):
        plan = HeuristicInterpreter(settings).interpret(question, catalog)
        return validate_plan(plan, catalog, settings)

    fallback = text_fallback_plan(vplan(COVERED))
    assert fallback is not None
    assert [(sq.id, sq.indicators) for sq in fallback.plan.subquestions] == [
        ("q1", ["unemployment_rate"]),
        ("q1t", []),
    ]
    assert text_fallback_plan(vplan(MIXED)) is None


def test_partial_answer(settings: Settings, catalog: Catalog) -> None:
    answer, _ = answer_question(
        MIXED, settings, llm=FakeLLM(settings, catalog=catalog), catalog=catalog
    )
    assert answer.status == AnswerStatus.partial
    assert "Lo que no puedo afirmar con la evidencia disponible" in answer.markdown
    assert any("sindicatos" in u for u in answer.unknowns)
    assert "12,0 % de la población activa" in answer.markdown


def test_partial_unknown_territory(settings: Settings, catalog: Catalog) -> None:
    answer, _ = answer_question(
        "¿Cuál fue el PIB real de España en 2023 y el de Marte?",
        settings,
        llm=FakeLLM(settings, catalog=catalog),
        catalog=catalog,
    )
    assert answer.status == AnswerStatus.partial
    assert any("Marte" in u for u in answer.unknowns)


def test_retry_after_invalid_draft(settings: Settings, catalog: Catalog) -> None:
    bad = Draft(
        claims=[
            Claim(claim_id="c1", section="summary", subquestion_id="q1", kind="figure",
                  text="El paro subió un 9,5 % en 2008.", evidence_ids=["E99"])
        ]
    )  # fmt: skip
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.draft: [bad]})
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert answer.status == AnswerStatus.complete
    assert [(c.task, c.attempt) for c in trace.llm_calls] == [
        (LLMTask.draft, 1),
        (LLMTask.draft, 2),
        (LLMTask.semantic_check, 2),
    ]
    assert not trace.verifications[0].passed and trace.verifications[1].passed
    assert "9,5 %" not in answer.markdown


def test_failing_claims_are_removed_after_retries(settings: Settings, catalog: Catalog) -> None:
    bad = Draft(
        claims=[
            Claim(claim_id="c1", section="summary", subquestion_id="q1", kind="figure",
                  text="El paro llegó al 30 %.", evidence_ids=["E1"])
        ]
    )  # fmt: skip
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.draft: [bad, bad]})
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert answer.status == AnswerStatus.insufficient
    assert answer.markdown.startswith(ABSTENTION_MESSAGE)
    assert len(trace.llm_calls) == 2
    assert "30 %" not in answer.markdown


def test_empty_retry_keeps_valid_claims(settings: Settings, catalog: Catalog) -> None:
    """X085: un reintento sin afirmaciones no borra las que ya eran válidas."""
    first = FakeLLM(settings, catalog=catalog)
    _, ok_trace = answer_question(COVERED, settings, llm=first, catalog=catalog)
    good = ok_trace.drafts[0].claims[0]
    bad = Claim(claim_id="c9", section="summary", subquestion_id="q1", kind="figure",
                text="El paro llegó al 30 %.", evidence_ids=["E1"])  # fmt: skip
    responses = {LLMTask.draft: [Draft(claims=[good, bad]), Draft()]}
    llm = FakeLLM(settings, catalog=catalog, responses=responses)
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    [kept] = trace.final_draft.claims
    assert kept.claim_id == good.claim_id and kept.support == SemanticVerdictKind.supported
    assert answer.status != AnswerStatus.insufficient and "30 %" not in answer.markdown
    assert any("uno anterior" in note for note in trace.notes)


def test_unknowns_drop_shorter_repetitions() -> None:
    from memoria.pipeline.assemble import _dedupe

    items = ["Brasil: sin serie.", "Brasil: sin serie. Hubo inflación.", "Otro.", "Otro.", ""]
    assert _dedupe(items) == ["Brasil: sin serie. Hubo inflación.", "Otro."]


def test_evidence_only(settings: Settings, catalog: Catalog) -> None:
    answer, trace = answer_question(COVERED, settings, evidence_only=True, catalog=catalog)
    assert answer.status == AnswerStatus.evidence_only
    assert answer.tables and answer.sources
    assert trace.llm_calls == []


def test_no_llm_requires_evidence_only(project_root: Path) -> None:
    settings = get_settings(["llm.provider=none"], root=project_root)
    with pytest.raises(LLMError, match="--evidence-only"):
        answer_question(COVERED, settings)


def test_semantic_check_can_be_switched_off(project_root: Path, catalog: Catalog) -> None:
    settings = get_settings(["pipeline.semantic_check=false"], root=project_root)
    answer, trace = answer_question(
        COVERED, settings, llm=FakeLLM(settings, catalog=catalog), catalog=catalog
    )
    assert answer.status == AnswerStatus.complete
    assert [c.task for c in trace.llm_calls] == [LLMTask.draft]


def test_semantic_unsupported_triggers_retry(settings: Settings, catalog: Catalog) -> None:
    """La comprobación semántica rechaza el primer borrador y obliga a reescribirlo."""
    first = FakeLLM(settings, catalog=catalog)
    _, ok_trace = answer_question(COVERED, settings, llm=first, catalog=catalog)
    claim_ids = [c.claim_id for c in ok_trace.drafts[0].claims]
    rejected = SemanticCheckResult(
        verdicts=[SemanticVerdict(claim_id=claim_ids[0], verdict=SemanticVerdictKind.unsupported)]
    )
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.semantic_check: [rejected]})
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert [c.task for c in trace.llm_calls] == [
        LLMTask.draft,
        LLMTask.semantic_check,
        LLMTask.draft,
        LLMTask.semantic_check,
    ]
    assert not trace.verifications[0].passed and trace.verifications[1].passed
    assert answer.status == AnswerStatus.complete


def test_numbers_come_from_markers(settings: Settings, catalog: Catalog) -> None:
    """Toda cifra de la redacción procede de un marcador o de un texto citado."""
    answer, trace = answer_question(
        "¿Cómo evolucionó el PIB real de España frente al de la zona euro entre 2019 y 2021?",
        settings,
        llm=FakeLLM(settings, catalog=catalog),
        catalog=catalog,
    )
    draft = trace.drafts[-1]
    for c in draft.claims:
        plain = re.sub(r"\{\{[^}]+\}\}", "", c.text)
        assert not re.search(r"\d+[.,]\d+", plain)
    assert any("Discrepancia" in note for t in answer.tables for note in t.notes)


def test_conflict_notes_are_grouped() -> None:
    from memoria.contracts import Conflict, ConflictValue
    from memoria.pipeline.assemble import conflict_notes

    def conflict(year: int) -> Conflict:
        values = [
            ConflictValue(source_id="a", value=1.0 + year),
            ConflictValue(source_id="b", value=2.0),
        ]
        return Conflict(
            indicator_id="x", territory="WLD", period=str(year), values=values, rel_diff=0.5
        )

    from types import SimpleNamespace

    evidence = SimpleNamespace(rows=[], conflicts=[conflict(y) for y in (2001, 2000, 2002)])
    notes = conflict_notes(evidence)
    assert len(notes) == 1
    assert "3 periodos entre 2000 y 2002" in notes[0] and "(a, b)" in notes[0]


def _rejecting(settings: Settings, catalog: Catalog, *extra) -> FakeLLM:
    """FakeLLM cuya comprobación semántica rechaza c1 en los dos borradores."""
    no = SemanticCheckResult(
        verdicts=[SemanticVerdict(claim_id="c1", verdict=SemanticVerdictKind.unsupported,
                                  reason="la evidencia no dice que fuera récord")]
    )  # fmt: skip
    responses = {LLMTask.semantic_check: [no, no, *extra[:1]]}
    if len(extra) > 1:
        responses[LLMTask.rewrite] = [extra[1]]
    return FakeLLM(settings, catalog=catalog, responses=responses)


def test_rejected_claim_is_rescued(settings: Settings, catalog: Catalog) -> None:
    from memoria.contracts import RewriteResult, RewrittenClaim

    rewritten = RewriteResult(
        claims=[RewrittenClaim(claim_id="c1",
                               text="La serie de ESP terminó en {{E1:ESP:end}}.")]
    )  # fmt: skip
    partial = SemanticCheckResult(
        verdicts=[SemanticVerdict(claim_id="c1", verdict=SemanticVerdictKind.partial)]
    )
    llm = _rejecting(settings, catalog, partial, rewritten)
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert [c.task for c in trace.llm_calls][-2:] == [LLMTask.rewrite, LLMTask.semantic_check]
    [claim] = trace.final_draft.claims
    assert claim.rescued and claim.support == SemanticVerdictKind.partial
    assert claim.text == "La serie de ESP terminó en {{E1:ESP:end}}."
    assert answer.status == AnswerStatus.complete
    assert "rescatadas" in " ".join(trace.notes)


def test_rejected_claim_is_removed_if_rewrite_fails(settings: Settings, catalog: Catalog) -> None:
    still_no = SemanticCheckResult(
        verdicts=[SemanticVerdict(claim_id="c1", verdict=SemanticVerdictKind.unsupported)]
    )
    llm = _rejecting(settings, catalog, still_no)  # rewrite por defecto: el mismo texto
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert LLMTask.rewrite in [c.task for c in trace.llm_calls]
    assert trace.final_draft.claims == []
    assert answer.status == AnswerStatus.insufficient
    assert "eliminadas" in " ".join(trace.notes)


def test_partial_verdict_is_kept_on_the_claim(settings: Settings, catalog: Catalog) -> None:
    partial = SemanticCheckResult(
        verdicts=[SemanticVerdict(claim_id="c1", verdict=SemanticVerdictKind.partial)]
    )
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.semantic_check: [partial]})
    _, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert trace.final_draft.claims[0].support == SemanticVerdictKind.partial
    assert not trace.final_draft.claims[0].rescued


def test_answer_language_reaches_llm_but_abstention_stays_spanish(
    project_root: Path, catalog: Catalog
) -> None:
    from memoria.contracts import AnswerLanguage, DraftInput

    english = get_settings(["pipeline.answer_language=en"], root=project_root)
    assert english.pipeline.answer_language == AnswerLanguage.en
    llm = FakeLLM(english, catalog=catalog)
    _, trace = answer_question(COVERED, english, llm=llm, catalog=catalog)
    sent = DraftInput.model_validate_json(trace.llm_calls[0].user_prompt)
    assert sent.language == AnswerLanguage.en and sent.glossary == {}

    trap, _ = answer_question(
        "¿Cuál fue la inflación en España en 1850?", english, llm=llm, catalog=catalog
    )
    assert trap.markdown.startswith(ABSTENTION_MESSAGE)


def test_survivors_of_a_failed_draft_get_the_semantic_check(
    settings: Settings, catalog: Catalog
) -> None:
    """Si el último borrador falla en código, lo que sobrevive pasa igualmente la
    comprobación semántica (y lo que no la pasa se elimina o se rescata)."""
    first = FakeLLM(settings, catalog=catalog)
    _, ok_trace = answer_question(COVERED, settings, llm=first, catalog=catalog)
    good = ok_trace.drafts[0].claims[0]
    bad = Claim(claim_id="c9", section="summary", subquestion_id="q1", kind="figure",
                text="El paro llegó al 30 %.", evidence_ids=["E1"])  # fmt: skip
    draft = Draft(claims=[good, bad])
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.draft: [draft, draft]})
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert [(c.task, c.attempt) for c in trace.llm_calls] == [
        (LLMTask.draft, 1),
        (LLMTask.draft, 2),
        (LLMTask.semantic_check, 2),
    ]
    [kept] = trace.final_draft.claims
    assert kept.claim_id == good.claim_id and kept.support == SemanticVerdictKind.supported
    assert answer.status == AnswerStatus.complete and "30 %" not in answer.markdown


def test_llm_failure_falls_back_to_evidence(settings: Settings, catalog: Catalog) -> None:
    from memoria.constants import LLM_FALLBACK_NOTICE

    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.draft: [LLMError("429")]})
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert answer.fallback and answer.status == AnswerStatus.evidence_only
    assert answer.markdown.startswith(LLM_FALLBACK_NOTICE)
    assert answer.tables and "12,0" in answer.markdown
    assert any("El LLM falló" in n for n in trace.notes)
    saved = Trace.model_validate_json(trace_path(settings, trace).read_text(encoding="utf-8"))
    assert {"draft_verify", "assemble"} <= saved.timings_ms.keys()


def test_llm_failure_raises_without_fallback(project_root: Path, catalog: Catalog) -> None:
    settings = get_settings(["pipeline.llm_fallback=false"], root=project_root)
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.semantic_check: [LLMError("x")]})
    with pytest.raises(LLMError):
        answer_question(COVERED, settings, llm=llm, catalog=catalog)


def test_llm_interpreter_failure_falls_back_to_evidence(
    project_root: Path, catalog: Catalog
) -> None:
    settings = get_settings(["pipeline.interpreter=llm"], root=project_root)
    llm = FakeLLM(settings, catalog=catalog, responses={LLMTask.interpret: [LLMError("429")]})
    answer, trace = answer_question(COVERED, settings, llm=llm, catalog=catalog)
    assert answer.fallback and answer.tables
    assert trace.plan.subquestions[0].indicators == ["unemployment_rate"]
    assert not trace.drafts


@pytest.mark.parametrize(
    ("detail", "expected"),
    [
        (
            "no hay datos de tasa de desempleo para Europa Occidental en 1970–1979 en las "
            "fuentes incorporadas; no se puede afirmar la evolución. Europa: ninguna fuente "
            "publica este agregado.",
            "No hay datos de tasa de desempleo para Europa Occidental en 1970–1979 en las "
            "fuentes incorporadas.",
        ),
        (
            "República Democrática del Congo no está entre los territorios disponibles.",
            "República Democrática del Congo no está entre los territorios disponibles.",
        ),
        ("Los datos de EE. UU. no cubren 1850", "Los datos de EE. UU. no cubren 1850."),
    ],
)
def test_abstention_reason_is_brief(detail: str, expected: str) -> None:
    from memoria.pipeline.run import brief

    assert brief(detail) == expected


def test_abstention_keeps_full_details_in_unknowns(settings: Settings, catalog: Catalog) -> None:
    answer, _ = answer_question(
        "¿Cuál fue la tasa de desempleo de Andorra en 1935?", settings, catalog=catalog,
        llm=FakeLLM(settings, catalog=catalog),
    )  # fmt: skip
    assert answer.markdown.startswith(ABSTENTION_MESSAGE)
    assert "Andorra" in answer.markdown.splitlines()[1]
    assert answer.unknowns
