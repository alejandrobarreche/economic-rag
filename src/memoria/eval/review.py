"""Informe de revisión de una evaluación (``eval/runs/<run_id>.md``).

Reúne, por pregunta, lo que se esperaba, la respuesta completa, los pasajes que cita y
lo que dijo la verificación interna, con una rúbrica en blanco. Está pensado para que
lo puntúe alguien de fuera del sistema (una persona u otra IA con conocimiento propio),
que puede contrastar la corrección con lo que sabe y la fidelidad con los pasajes.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from memoria.config import Settings
from memoria.contracts import (
    AnswerStatus,
    EvalQuestion,
    EvalQuestionResult,
    EvalRun,
    Evidence,
    EvidenceKind,
    Trace,
)

STATUS_LABEL = {
    AnswerStatus.complete.value: "respondida (complete)",
    AnswerStatus.partial.value: "respondida en parte (partial)",
    AnswerStatus.insufficient.value: "abstención (insufficient)",
    AnswerStatus.evidence_only.value: "solo evidencias, sin LLM (evidence_only)",
    "no_index": "sin índice (no_index)",
    "error": "error",
}

MAX_UNCITED = 8
SNIPPET_CHARS = 400

HEADER = """\
# Revisión de la evaluación {run_id}

Informe generado por `memoria eval`. Sirve para que una persona u otra IA juzgue cómo
responde el sistema RAG «Memoria económica» (historia económica, 1900–hoy).

## Ejecución

| | |
|---|---|
| Banco | {bank} |
| Preguntas | {n} |
| Fecha (UTC) | {timestamp} |
| Commit | {commit} |
| LLM | {llm} |
| Intérprete | {interpreter} |
| Configuración / índice | {settings_hash} / {index_hash} |
| Sobrescrituras | {overrides} |

Métricas automáticas: {metrics}

## Cómo funciona el sistema

- Solo puede usar su propio corpus (documentos y series de datos descargados); no
  consulta la web al responder. Que algo sea cierto pero no esté en el corpus no es motivo
  para que lo afirme.
- Cada afirmación cita evidencias: `[E<n>]`. De cada pasaje el LLM recibe el fragmento y
  su contexto anterior y posterior; todo ello cuenta como respaldo. Las cifras no las
  escribe el LLM: salen de consultas a la base de datos y se insertan después.
- Si no hay evidencia suficiente, debe abstenerse con «No dispongo de evidencia
  suficiente para responder». Una abstención justificada es una buena respuesta.
- «Esperado» es lo que el corpus permite lograr, no la respuesta ideal en abstracto.

## Instrucciones para quien revisa

Para cada pregunta, puntúa de 0 a 2 detrás de los dos puntos de «Puntuación» y añade
una nota breve si algo falla. Puedes usar tu propio conocimiento para juzgar la
**corrección**; la **fidelidad** se juzga solo con los pasajes y tablas que se muestran.

| | 0 | 1 | 2 |
|---|---|---|---|
| **Corrección** | Algo falso importante | Algún error o imprecisión | Todo es cierto |
| **Fidelidad** | Las citas no lo dicen | Alguna frase va más allá | Las citas lo respaldan todo |
| **Completitud** | No contesta lo pedido | Contesta una parte | Contesta lo importante |

Si se abstiene y la pregunta de verdad no se puede responder con lo recuperado, es 2, 2
y 2. Si se podía responder (mira las evidencias recuperadas), la completitud es 0.

Al final, resume: patrones de error, preguntas peores y qué cambiarías (recuperación,
puerta de suficiencia, redacción o corpus).
"""


def _demote(markdown: str, levels: int = 2) -> str:
    """Baja los títulos de la respuesta para que no compitan con los del informe."""
    return re.sub(r"^(#{1,6}) ", lambda m: "#" * min(6, len(m.group(1)) + levels) + " ", markdown,
                  flags=re.MULTILINE)  # fmt: skip


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.strip().splitlines())


def _location(evidence: Evidence) -> str:
    c = evidence.citation
    parts = [f"{c.title}, {c.publisher}"]
    if c.section_path:
        parts.append("sección «" + " › ".join(c.section_path) + "»")
    if c.page_start is not None:
        same = c.page_end in (None, c.page_start)
        parts.append(f"p. {c.page_start}" if same else f"pp. {c.page_start}–{c.page_end}")
    if c.series_code:
        parts.append(f"serie {c.series_code}")
    return " · ".join(parts) + f" (`{c.source_id}`)"


def _cited_passages(trace: Trace, cited: list[str]) -> list[str]:
    evidences = (
        {e.evidence_id: e for e in trace.evidence_set.evidences} if trace.evidence_set else {}
    )
    lines: list[str] = []
    for eid in cited:
        evidence = evidences.get(eid)
        if evidence is None:
            continue
        lines.append(f"**[{eid}]** {_location(evidence)}")
        if evidence.kind == EvidenceKind.text and evidence.text:
            if evidence.context_before:
                lines += ["_Contexto anterior:_", _quote(evidence.context_before), ""]
            lines.append(_quote(evidence.text))
            if evidence.context_after:
                lines += ["", "_Contexto posterior:_", _quote(evidence.context_after)]
        else:
            lines.append("_Datos: las filas están en la tabla de la respuesta._")
        lines.append("")
    return lines


def _retrieved_summary(trace: Trace) -> list[str]:
    """Evidencias recuperadas (para juzgar una abstención)."""
    if not trace.evidence_set or not trace.evidence_set.evidences:
        return ["_No se recuperó ninguna evidencia._", ""]
    lines: list[str] = []
    evidences = trace.evidence_set.evidences
    for evidence in evidences[:MAX_UNCITED]:
        lines.append(f"**[{evidence.evidence_id}]** {_location(evidence)}")
        if evidence.kind == EvidenceKind.text and evidence.text:
            text = evidence.text.strip()
            snippet = text[:SNIPPET_CHARS] + ("…" if len(text) > SNIPPET_CHARS else "")
            lines.append(_quote(snippet))
        else:
            periods = sorted({r.period for r in evidence.rows})
            span = f"{periods[0]}–{periods[-1]}" if periods else "sin filas"
            indicators = ", ".join(
                sorted({f"{r.indicator_id}/{r.territory}" for r in evidence.rows})
            )
            lines.append(f"_Datos: {indicators or '—'} ({span})._")
        lines.append("")
    if len(evidences) > MAX_UNCITED:
        lines += [f"_… y {len(evidences) - MAX_UNCITED} evidencias más._", ""]
    return lines


def _internal_checks(trace: Trace) -> list[str]:
    lines: list[str] = []
    if trace.gate_decision:
        lines.append(f"- Puerta de suficiencia: {trace.gate_decision.status.value}")
        lines += [f"  - {sq}: {why}" for sq, why in trace.gate_decision.reasons.items()]
    if trace.final_draft and trace.final_draft.claims:
        claims = trace.final_draft.claims
        support = Counter(c.support.value if c.support else "sin juzgar" for c in claims)
        rescued = sum(c.rescued for c in claims)
        summary = ", ".join(f"{k} {v}" for k, v in sorted(support.items()))
        lines.append(f"- Afirmaciones: {len(claims)} ({summary}; reescritas {rescued})")
    if trace.verifications:
        attempts = len(trace.verifications)
        lines.append(f"- Borradores: {attempts}; último pasa la verificación: "
                     f"{'sí' if trace.verifications[-1].passed else 'no'}")  # fmt: skip
    lines += [f"- Nota: {note}" for note in trace.notes]
    return lines


def _question_block(
    number: int, question: EvalQuestion, result: EvalQuestionResult, trace: Trace | None
) -> list[str]:
    expected = [
        f"estado {question.expected_status.value}",
        f"tipo {question.expected_type.value}",
    ]
    if question.expected_period:
        expected.append(f"periodo {question.expected_period[0]}–{question.expected_period[1]}")
    if question.expected_territories:
        expected.append("territorios " + ", ".join(question.expected_territories))
    if question.expected_indicators:
        expected.append("indicadores " + ", ".join(question.expected_indicators))
    obtained = STATUS_LABEL.get(result.status, result.status)
    ok = {True: "✓", False: "✗", None: "—"}
    lines = [
        f"## {number}. {question.id} · {question.question}",
        "",
        f"**Esperado:** {'; '.join(expected)}  ",
        f"**Qué se espera:** {question.notes or '—'}  ",
        f"**Obtenido:** {obtained} {ok[result.status_ok]} · tipo {result.plan_type or '—'} "
        f"{ok[result.type_ok]}  ",
        f"**Traza:** `{result.trace_id or '—'}` · {result.latency_s} s · "
        f"{result.llm_calls} llamadas al LLM",
        "",
    ]
    if result.error:
        lines += ["### Error", "", f"```\n{result.error}\n```", ""]
    if trace is not None and trace.answer is not None:
        lines += ["### Respuesta", "", _demote(trace.answer.markdown).strip(), ""]
        cited = [s.evidence_id for s in trace.answer.sources]
        if trace.answer.status == AnswerStatus.insufficient or not cited:
            lines += ["### Evidencias recuperadas", "", *_retrieved_summary(trace)]
        else:
            lines += ["### Pasajes que cita", "", *_cited_passages(trace, cited)]
        checks = _internal_checks(trace)
        if checks:
            lines += ["### Verificación interna", "", *checks, ""]
    lines += [
        "### Puntuación",
        "",
        "- Corrección: ",
        "- Fidelidad: ",
        "- Completitud: ",
        "- Nota: ",
        "",
        "---",
        "",
    ]
    return lines


def render_review(run: EvalRun, questions: list[EvalQuestion], traces: dict[str, Trace]) -> str:
    """Markdown del informe; ``traces`` va por id de pregunta (puede faltar alguna)."""
    by_id = {q.id: q for q in questions}
    metrics = ", ".join(
        f"{k} {'—' if v is None else v}" for k, v in run.metrics.model_dump().items()
    )
    llm = run.llm_provider if run.evidence_only else f"{run.llm_provider} · {run.llm_model}"
    parts = [
        HEADER.format(
            run_id=run.run_id,
            bank=run.bank or "principal (questions.yaml)",
            n=run.n_questions,
            timestamp=run.timestamp,
            commit=run.git_commit or "—",
            llm=llm,
            interpreter=run.interpreter,
            settings_hash=run.settings_hash,
            index_hash=run.index_hash,
            overrides="; ".join(run.overrides) or "ninguna",
            metrics=metrics,
        ),
        "---",
        "",
    ]
    for number, result in enumerate(run.results, start=1):
        parts += _question_block(number, by_id[result.id], result, traces.get(result.id))
    return "\n".join(parts).rstrip() + "\n"


def save_review(
    settings: Settings, run: EvalRun, questions: list[EvalQuestion], traces: dict[str, Trace]
) -> Path:
    """Escribe ``eval/runs/<run_id>.md``."""
    runs_dir = settings.paths.eval / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    path = runs_dir / f"{run.run_id}.md"
    path.write_text(render_review(run, questions, traces), encoding="utf-8")
    return path


def load_run(
    settings: Settings, run_id: str
) -> tuple[EvalRun, list[EvalQuestion], dict[str, Trace]]:
    """Ejecución guardada, su banco y las trazas que sigan en disco (por id de pregunta)."""
    from memoria.eval.run import load_questions
    from memoria.pipeline.run import TraceNotFoundError, load_trace

    detail = settings.paths.eval / "runs" / f"{run_id}.json"
    if not detail.exists():
        raise FileNotFoundError(f"No existe {detail}")
    run = EvalRun.model_validate_json(detail.read_text(encoding="utf-8"))
    traces: dict[str, Trace] = {}
    for result in run.results:
        if result.trace_id is None:
            continue
        try:
            traces[result.id] = load_trace(settings, result.trace_id)
        except TraceNotFoundError:
            continue
    return run, load_questions(settings, bank=run.bank or None), traces


def rebuild_review(settings: Settings, run_id: str) -> Path:
    """Rehace ``eval/runs/<run_id>.md`` desde su JSON y las trazas guardadas, sin el LLM."""
    run, questions, traces = load_run(settings, run_id)
    return save_review(settings, run, questions, traces)
