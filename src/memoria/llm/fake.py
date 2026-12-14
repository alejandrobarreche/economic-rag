"""``FakeLLM``: LLM determinista para tests y para probar el flujo sin API."""

from __future__ import annotations

import re
import time
from collections.abc import Sequence

from pydantic import BaseModel

from memoria import registry
from memoria.config import Settings
from memoria.contracts import (
    Catalog,
    CharRepairAnswer,
    CharRepairRequest,
    Claim,
    ClaimKind,
    Draft,
    DraftInput,
    EvidenceKind,
    LLMCall,
    LLMTask,
    RewriteInput,
    RewriteResult,
    RewrittenClaim,
    SemanticCheckInput,
    SemanticCheckResult,
    SemanticVerdict,
    SemanticVerdictKind,
)
from memoria.llm.base import LLMOutputError, estimate_tokens, prompt_sha256

DATA_SECTIONS = ("data", "summary")
NON_TEXT_SECTIONS = {"data", "data_notes", "aggregation_method"}


def _first_sentence(text: str) -> str:
    for line in text.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if len(sentence.split()) >= 6:
                return sentence.strip()
    return text.strip().split("\n")[0][:200]


@registry.llm_providers.register("fake")
class FakeLLM:
    """LLM falso y determinista.

    - ``interpret``: delega en el intérprete heurístico.
    - ``draft``: una afirmación por evidencia, con marcadores válidos para las de datos.
    - ``semantic_check``: todo ``supported``.
    - ``rewrite``: devuelve las mismas frases.
    - ``text_repair``: el carácter que darían las reglas.

    ``responses`` permite inyectar, por tarea, respuestas (o excepciones) que se consumen
    en orden antes del comportamiento por defecto.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        catalog: Catalog | None = None,
        responses: dict[LLMTask, Sequence[BaseModel | Exception]] | None = None,
    ) -> None:
        self.settings = settings
        self.model = (settings.llm.model if settings else None) or "fake"
        self.catalog = catalog
        self.responses = {task: list(items) for task, items in (responses or {}).items()}
        self.calls: list[LLMCall] = []

    def generate_json[T: BaseModel](
        self, task: LLMTask, system: str, user: str, schema: type[T], *, attempt: int = 1
    ) -> tuple[T, LLMCall]:
        start = time.perf_counter()
        queued = self.responses.get(task)
        if queued:
            item = queued.pop(0)
            if isinstance(item, Exception):
                raise item
            result = schema.model_validate(item.model_dump())
        elif task == LLMTask.interpret:
            result = schema.model_validate(self._interpret(user).model_dump())
        elif task == LLMTask.draft:
            result = schema.model_validate(self._draft(user).model_dump())
        elif task == LLMTask.semantic_check:
            result = schema.model_validate(self._semantic(user).model_dump())
        elif task == LLMTask.rewrite:
            result = schema.model_validate(self._rewrite(user).model_dump())
        elif task == LLMTask.text_repair:
            result = schema.model_validate(self._text_repair(user).model_dump())
        else:
            raise LLMOutputError(f"Tarea desconocida: {task}")
        call = LLMCall(
            task=task,
            model=self.model,
            prompt_sha256=prompt_sha256(system, user),
            input_tokens=estimate_tokens(system + user),
            output_tokens=estimate_tokens(result.model_dump_json()),
            latency_ms=int((time.perf_counter() - start) * 1000),
            attempt=attempt,
        )
        self.calls.append(call)
        return result, call

    def _text_repair(self, user: str) -> CharRepairAnswer:
        from memoria.ingest.repair import MARK, rule_char

        request = CharRepairRequest.model_validate_json(user)
        i = request.context.index(MARK)
        text = request.context.replace(MARK, "\ufffd", 1)
        return CharRepairAnswer(char=rule_char(text, i))

    def _interpret(self, question: str):
        from memoria.config import load_catalog
        from memoria.pipeline.interpret import HeuristicInterpreter

        if self.settings is None:
            raise LLMOutputError("FakeLLM necesita la configuración para interpretar")
        catalog = self.catalog or load_catalog(self.settings.root)
        return HeuristicInterpreter(self.settings).interpret(question, catalog)

    def _draft(self, user: str) -> Draft:
        request = DraftInput.model_validate_json(user)
        section_ids = [s.id for s in request.sections]
        data_section = next((s for s in DATA_SECTIONS if s in section_ids), section_ids[0])
        text_sections = [s for s in section_ids if s not in NON_TEXT_SECTIONS] or section_ids
        claims: list[Claim] = []
        disclosed: list[str] = []
        text_count: dict[str, int] = {}
        for ev in request.evidences:
            subquestion = ev.subquestion_ids[0]
            if ev.kind == EvidenceKind.text:
                i = text_count.get(subquestion, 0)
                text_count[subquestion] = i + 1
                claims.append(
                    Claim(
                        claim_id=f"c{len(claims) + 1}",
                        section=text_sections[i % len(text_sections)],
                        subquestion_id=subquestion,
                        text=f"Según la fuente, «{_first_sentence(ev.text or '')}»",
                        evidence_ids=[ev.evidence_id],
                        kind=ClaimKind.fact,
                    )
                )
                continue
            for stats in ev.stats:
                start_year = stats.start_period[:4]
                end_year = stats.end_period[:4]
                text = (
                    f"Entre {start_year} y {end_year}, la serie de {stats.territory} pasó de "
                    f"{{{{{ev.evidence_id}:{stats.territory}:start}}}} a "
                    f"{{{{{ev.evidence_id}:{stats.territory}:end}}}}."
                )
                if ev.conflicts:
                    text += " Las fuentes discrepan en algunos periodos."
                    if ev.evidence_id not in disclosed:
                        disclosed.append(ev.evidence_id)
                claims.append(
                    Claim(
                        claim_id=f"c{len(claims) + 1}",
                        section=data_section,
                        subquestion_id=subquestion,
                        text=text,
                        evidence_ids=[ev.evidence_id],
                        kind=ClaimKind.figure,
                    )
                )
        unknowns = [f"{sq}: {gap}" for sq, gap in request.gaps.items()]
        return Draft(claims=claims, unknowns=unknowns, conflicts_disclosed=disclosed)

    def _rewrite(self, user: str) -> RewriteResult:
        request = RewriteInput.model_validate_json(user)
        return RewriteResult(
            claims=[RewrittenClaim(claim_id=c.claim_id, text=c.text) for c in request.claims]
        )

    def _semantic(self, user: str) -> SemanticCheckResult:
        request = SemanticCheckInput.model_validate_json(user)
        return SemanticCheckResult(
            verdicts=[
                SemanticVerdict(claim_id=c.claim_id, verdict=SemanticVerdictKind.supported)
                for c in request.claims
            ]
        )
