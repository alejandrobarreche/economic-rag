"""Lo que recibe el LLM al redactar: ``build_draft_input`` y los prompts."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from memoria.config import load_templates
from memoria.contracts import (
    Citation,
    Evidence,
    EvidenceSet,
    QueryPlan,
    SubQuestion,
    ValidatedPlan,
)
from memoria.pipeline.draft import build_draft_input

SQ = SubQuestion(id="q1", text="¿Qué pasó?", type="qualitative", period=(1990, 2000))
VPLAN = ValidatedPlan(
    plan=QueryPlan(question="¿Qué pasó?", type="qualitative", template="qualitative",
                   subquestions=[SQ])
)  # fmt: skip


def _templates(root: Path):
    return load_templates(root).templates


def test_evidence_card_for_llm(project_root: Path) -> None:
    citation = Citation(
        source_id="bis_publications", title="Informe anual", publisher="BPI",
        category="international_org", published=date(1998, 6, 1), language="en",
        page_start=3, page_end=5, section_path=["Capítulo 2", "Crisis asiática"],
    )  # fmt: skip
    ev = Evidence(
        evidence_id="E1", kind="text", subquestion_ids=["q1"], citation=citation, text="x"
    )
    [card] = build_draft_input(
        VPLAN, EvidenceSet(evidences=[ev]), _templates(project_root)["qualitative"]
    ).evidences
    assert card.category == "international_org"
    assert card.published_year == 1998
    assert card.language == "en"
    assert card.section_path == ["Capítulo 2", "Crisis asiática"]
    assert card.pages == "pp. 3–5"
    assert card.source == "Informe anual — BPI"


def test_evidence_card_without_metadata(project_root: Path) -> None:
    ev = Evidence(
        evidence_id="E1", kind="text", subquestion_ids=["q1"], text="x",
        citation=Citation(source_id="s", title="T", publisher="P", page_start=7),
    )  # fmt: skip
    [card] = build_draft_input(
        VPLAN, EvidenceSet(evidences=[ev]), _templates(project_root)["qualitative"]
    ).evidences
    assert card.category is None and card.published_year is None and card.pages == "p. 7"


def test_templates_carry_guidance(project_root: Path) -> None:
    templates = _templates(project_root)
    assert set(templates) == {"qualitative", "quantitative", "comparative", "aggregate", "mixed"}
    for name, template in templates.items():
        assert template.type_guidance, name
        assert all(section.guidance for section in template.sections), name
    assert "paralela" in templates["comparative"].type_guidance
    assert "Primero el dato" in templates["mixed"].type_guidance


def test_draft_input_transports_guidance(project_root: Path) -> None:
    template = _templates(project_root)["comparative"]
    draft_input = build_draft_input(VPLAN, EvidenceSet(), template)
    assert draft_input.type_guidance == template.type_guidance
    assert [s.guidance for s in draft_input.sections] == [s.guidance for s in template.sections]
    assert '"guidance"' in draft_input.model_dump_json()
