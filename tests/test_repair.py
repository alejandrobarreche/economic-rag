"""Reparación de caracteres no reconocidos («�») al extraer texto."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from memoria.config import check_project, get_settings
from memoria.contracts import CharRepairAnswer, Document, LLMTask, PageSpan, RepairMethod
from memoria.ingest.repair import (
    LLMRepairer,
    RuleRepairer,
    repair_document,
    repair_documents,
    rule_char,
    undo_repairs,
)
from memoria.ingest.run import (
    documents_path,
    ingest,
    read_documents,
    repair_interim,
    write_documents,
)
from memoria.llm.base import LLMError, LLMOutputError
from memoria.llm.fake import FakeLLM
from memoria.llm.ollama import OllamaLLM

R = "�"


def _at(text: str) -> str:
    """Regla para el último «�» del texto."""
    return rule_char(text, text.rindex(R))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"prices rose in 1973{R}74 after", "–"),
        (f"identified as Mexico{R}s inability", "’"),
        (f"they don{R}t know", "’"),
        (f"measures:\n- {R} Increase in VAT", "•"),
        (f"{R} Increase in VAT", "•"),
        (f"the planet{R}a towering sum", "—"),
        (f"it concluded: {R}Had these institutions", "“"),
        (f"the developing countries{R} debt burden", "’"),
        (f"the term {R}Latin America{R} refers to", "”"),
        (f"a word {R} another", "—"),
    ],
)
def test_rules(text: str, expected: str) -> None:
    assert _at(text) == expected


def _doc(text: str) -> Document:
    return Document(
        doc_id="s:1", source_id="s", title="T", text_md=text,
        page_spans=[PageSpan(page=1, char_start=0, char_end=len(text))],
    )  # fmt: skip


def test_repair_keeps_length_and_can_be_undone(settings) -> None:
    original = f"the banks{R} exposure in 1982{R}83"
    repaired = repair_document(_doc(original), RuleRepairer(settings))
    assert repaired.text_md == "the banks’ exposure in 1982–83"
    assert len(repaired.text_md) == len(original)
    assert [(r.position, r.char, r.method) for r in repaired.text_repairs] == [
        (9, "’", RepairMethod.rules),
        (27, "–", RepairMethod.rules),
    ]
    assert repair_document(repaired, RuleRepairer(settings)) == repaired  # idempotente
    assert undo_repairs(repaired).text_md == original


def test_none_leaves_text(settings) -> None:
    none = settings.model_copy(
        update={
            "ingest": settings.ingest.model_copy(
                update={
                    "text_repair": settings.ingest.text_repair.model_copy(update={"method": "none"})
                }
            )
        }
    )
    result = repair_documents(none, [_doc(f"a{R}b")])
    assert result.documents[0].text_md == f"a{R}b"
    assert result.by_method == {}


def _llm_settings(settings):
    repair = settings.ingest.text_repair.model_copy(update={"method": "llm", "provider": "fake"})
    return settings.model_copy(
        update={"ingest": settings.ingest.model_copy(update={"text_repair": repair})}
    )


def test_llm_choice_is_marked_with_model(settings) -> None:
    repairer = LLMRepairer(_llm_settings(settings))
    repairer.llm = FakeLLM(responses={LLMTask.text_repair: [CharRepairAnswer(char="é")]})
    repaired = repair_document(_doc(f"Henri Poincar{R} had"), repairer)
    assert repaired.text_md == "Henri Poincaré had"
    assert repaired.text_repairs[0].method == RepairMethod.llm
    assert repaired.text_repairs[0].model == "fake"
    assert undo_repairs(repaired, RepairMethod.llm).text_md == f"Henri Poincar{R} had"


def test_llm_bad_answer_falls_back_to_rules(settings) -> None:
    repairer = LLMRepairer(_llm_settings(settings))
    repairer.llm = FakeLLM(responses={LLMTask.text_repair: [LLMOutputError("x")]})
    repaired = repair_document(_doc(f"in 1973{R}74"), repairer)
    assert repaired.text_md == "in 1973–74"
    assert repaired.text_repairs[0].method == RepairMethod.rules
    assert repairer.available


def test_llm_unreachable_disables_and_warns(settings) -> None:
    repairer = LLMRepairer(_llm_settings(settings))
    repairer.llm = FakeLLM(responses={LLMTask.text_repair: [LLMError("no responde")]})
    repaired = repair_document(_doc(f"in 1973{R}74 and the Fed{R}s view"), repairer)
    assert repaired.text_md == "in 1973–74 and the Fed’s view"
    assert {r.method for r in repaired.text_repairs} == {RepairMethod.rules}
    assert not repairer.available
    assert "no responde" in repairer.warnings[0]


def test_answer_must_be_in_allowed_list() -> None:
    with pytest.raises(ValueError):
        CharRepairAnswer(char="s")


def test_repair_interim_rewrites_documents(fresh_project: Path) -> None:
    settings = get_settings(root=fresh_project)
    ingest(settings, "fx_texts")
    path = documents_path(settings, "fx_texts")
    docs = read_documents(path)
    broken = docs[0].model_copy(update={"text_md": docs[0].text_md + f" 1929{R}33"})
    write_documents(path, [broken, *docs[1:]])
    summaries = repair_interim(settings, "fx_texts")
    assert summaries[0].repaired_chars == {"rules": 1}
    assert read_documents(path)[0].text_md.endswith(" 1929–33")


def test_ollama_provider(monkeypatch: pytest.MonkeyPatch, settings) -> None:
    sent = {}

    def fake_post(url, json, timeout):
        sent.update(url=url, body=json)
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"char": "–"}'},
                "prompt_eval_count": 50,
                "eval_count": 4,
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    llm_settings = settings.llm.model_copy(update={"provider": "ollama", "model": "gemma3:4b"})
    llm = OllamaLLM(settings.model_copy(update={"llm": llm_settings}))
    answer, call = llm.generate_json(LLMTask.text_repair, "sys", "user", CharRepairAnswer)
    assert answer.char == "–"
    assert (call.input_tokens, call.output_tokens, call.model) == (50, 4, "gemma3:4b")
    assert sent["url"] == "http://localhost:11434/api/chat"
    assert "–" in sent["body"]["format"]["properties"]["char"]["enum"]


def test_ollama_unreachable(monkeypatch: pytest.MonkeyPatch, settings) -> None:
    def fail(*args, **kwargs):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", fail)
    llm_settings = settings.llm.model_copy(update={"provider": "ollama", "model": "m"})
    with pytest.raises(LLMError, match="no responde"):
        OllamaLLM(settings.model_copy(update={"llm": llm_settings})).generate_json(
            LLMTask.text_repair, "s", "u", CharRepairAnswer
        )


def test_check_reports_unknown_repairer(tmp_path: Path) -> None:
    import shutil

    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / "config", tmp_path / "config")
    path = tmp_path / "config" / "settings.yaml"
    text = path.read_text(encoding="utf-8").replace("method: rules", "method: magia", 1)
    path.write_text(text, encoding="utf-8")
    assert [p.field for p in check_project(tmp_path)] == ["ingest.text_repair.method"]
