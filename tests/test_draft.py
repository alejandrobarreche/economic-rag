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


def test_no_prompt_keeps_unfilled_slots(project_root: Path) -> None:
    from memoria.config import load_prompt, load_system_prompt, unfilled_slots

    assert unfilled_slots(load_prompt("system", project_root)) == ["corpus_inventory"]
    names = [p.stem for p in (project_root / "config" / "prompts").glob("*.md")]
    for name in names:
        if name == "system":
            continue
        text = load_system_prompt(name, project_root)
        assert unfilled_slots(text) == [], name
    assert unfilled_slots('Marcador {{E1:ESP:2015}} y JSON {"a": 1}') == []


def test_corpus_inventory_is_short_and_factual(project_root: Path) -> None:
    from memoria.inventory import corpus_inventory

    text = corpus_inventory(project_root)
    lines = text.splitlines()
    assert 4 <= len(lines) <= 15
    assert "**Fuentes de texto**: 1, de otras (1)." in text
    assert "**Bases estadísticas**: 3" in text
    assert "Tasa de desempleo" in text
    assert "documentos" in text.lower() and "Series" in text


def test_glossary_terms_only_from_sent_evidence(project_root: Path) -> None:
    from memoria.config import load_glossary
    from memoria.pipeline.draft import select_glossary

    glossary = load_glossary(project_root)
    assert len(glossary.terms) >= 60
    texts = ["The Fed launched Quantitative Easing after the bank run.", "Pegged rates."]
    selected = select_glossary(glossary, texts)
    assert selected == {
        "quantitative easing": "expansión cuantitativa",
        "bank run": "pánico bancario",
        "easing": "relajación monetaria",
    }  # «peg» no está como palabra completa en «Pegged»

    ev = Evidence(
        evidence_id="E1", kind="text", subquestion_ids=["q1"], text="A sovereign debt crisis.",
        context_after="Then came the bailout.",
        citation=Citation(source_id="s", title="T", publisher="P"),
    )  # fmt: skip
    draft_input = build_draft_input(
        VPLAN, EvidenceSet(evidences=[ev]), _templates(project_root)["qualitative"],
        glossary=glossary,
    )  # fmt: skip
    assert draft_input.glossary == {"sovereign debt": "deuda soberana", "bailout": "rescate"}


def test_long_series_are_trimmed_but_all_markers_verify(project_root: Path) -> None:
    from memoria.contracts import Claim, DataRow, Draft
    from memoria.data.stats import compute_series_stats
    from memoria.pipeline.verify import verify_draft

    values = {y: 10.0 + (y - 2000) for y in range(2000, 2020)}
    values[2008] = 99.0  # máximo
    values[2003] = 1.0  # mínimo
    rows = [
        DataRow(indicator_id="unemployment_rate", territory="ESP", period=str(y), value=v,
                unit="%", price_basis="not_applicable", source_id="s")
        for y, v in values.items()
    ]  # fmt: skip
    ev = Evidence(
        evidence_id="E1", kind="data", subquestion_ids=["q1"], period=(2000, 2019), rows=rows,
        citation=Citation(source_id="s", title="T", publisher="P"),
        stats=[compute_series_stats(rows, (2000, 2019))],
    )  # fmt: skip
    sq = SubQuestion(id="q1", text="?", type="quantitative", period=(2000, 2019),
                     territories=["ESP"], indicators=["unemployment_rate"])  # fmt: skip
    vplan = ValidatedPlan(
        plan=QueryPlan(question="¿Cómo evolucionó el paro entre 2000 y 2019, y en 2012?",
                       type="quantitative", template="quantitative", subquestions=[sq])
    )  # fmt: skip
    evidence_set = EvidenceSet(evidences=[ev])
    template = _templates(project_root)["quantitative"]

    [card] = build_draft_input(vplan, evidence_set, template, max_rows=15).evidences
    assert [r.period for r in card.rows] == ["2000", "2003", "2008", "2012", "2019"]
    assert card.rows_omitted == 15
    assert "{{E1:ESP:2008}}" in card.markers and "{{E1:ESP:2010}}" not in card.markers
    assert "{{E1:ESP:mean}}" in card.markers and "{{E1:ESP:cagr}}" in card.markers

    [full] = build_draft_input(vplan, evidence_set, template, max_rows=None).evidences
    assert len(full.rows) == 20 and full.rows_omitted == 0

    claim = Claim(claim_id="c1", section="data", subquestion_id="q1", kind="figure",
                  text="En 2010 el paro era de {{E1:ESP:2010}}.", evidence_ids=["E1"])  # fmt: skip
    report = verify_draft(Draft(claims=[claim]), vplan, evidence_set)
    assert report.passed, report.results


def test_data_summary_for_semantic_check() -> None:
    from memoria.contracts import Claim, DataRow
    from memoria.data.stats import compute_series_stats
    from memoria.pipeline.draft import evidence_summary

    rows = [
        DataRow(indicator_id="unemployment_rate", territory="USA", period=str(y), value=v,
                unit="% de la población activa", price_basis="not_applicable", source_id="s")
        for y, v in [(2008, 5.785), (2025, 4.279)]
    ]  # fmt: skip
    ev = Evidence(
        evidence_id="E1", kind="data", subquestion_ids=["q1"], rows=rows,
        citation=Citation(source_id="s", title="World Economic Outlook", publisher="FMI"),
        stats=[compute_series_stats(rows, (2008, 2025))], aggregation_note="Agregado del FMI.",
    )  # fmt: skip
    claim = Claim(claim_id="c1", section="s", subquestion_id="q1", text="x",
                  evidence_ids=["E1"], kind="figure")  # fmt: skip
    [summary] = evidence_summary(claim, EvidenceSet(evidences=[ev]))
    assert "World Economic Outlook — FMI" in summary
    assert "Agregado del FMI." in summary
    assert "USA 2025: 4,3 % de la población activa" in summary  # redondeado como en la frase
    assert "USA change_pct: -26,0 %" in summary


def test_section_search_is_not_sent_to_llm(project_root: Path) -> None:
    template = _templates(project_root)["comparative"]
    assert any(s.search_query for s in template.sections)
    sent = build_draft_input(VPLAN, EvidenceSet(evidences=[]), template).model_dump_json()
    assert "search_query" not in sent


def test_data_notes_guidance_agrees_with_the_price_basis_rule() -> None:
    """La plantilla no puede pedir «nominal o real» en tasas: la verificación lo rechaza."""
    from memoria.config import load_templates

    guidance = [
        s.guidance
        for template in load_templates().templates.values()
        for s in template.sections
        if s.id == "data_notes"
    ]
    assert len(guidance) == 2
    assert all("omítelo" in " ".join(g.split()) and "price_basis" not in g for g in guidance)
