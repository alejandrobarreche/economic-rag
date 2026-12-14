"""Diagrama Mermaid del flujo de respuesta generado desde la configuración.

Cada interruptor de ``config/settings.yaml`` que añade una llamada al LLM o un paso opcional
aparece en su sitio exacto: en color si está activo y gris discontinuo si está apagado,
con la clave que lo enciende.
"""

from __future__ import annotations

from dataclasses import dataclass

from memoria.config import Settings
from memoria.constants import ABSTENTION_MESSAGE, ALL_CHECKS

LLM_INTERPRETER_ATTEMPTS = 2  # LLMInterpreter reintenta una vez antes de volver a las reglas


@dataclass(frozen=True)
class Switch:
    """Interruptor del flujo."""

    key: str
    active: bool
    label: str


def switches(settings: Settings) -> list[Switch]:
    """Interruptores que cambian el dibujo del flujo."""
    p = settings.pipeline
    return [
        Switch("pipeline.interpreter", p.interpreter == "llm", "Interpretar con el LLM"),
        Switch("retrieval.reranker.enabled", settings.retrieval.reranker.enabled, "Reranker"),
        Switch("pipeline.semantic_check", p.semantic_check, "Comprobación semántica con el LLM"),
    ]


def llm_calls(settings: Settings) -> tuple[int, int]:
    """(llamadas al LLM en el caso normal, máximo posible) cuando la puerta deja pasar."""
    interpret_llm = settings.pipeline.interpreter == "llm"
    semantic = settings.pipeline.semantic_check
    attempts = 1 + settings.pipeline.max_draft_retries
    typical = int(interpret_llm) + 1 + int(semantic)
    rescue = 2 if semantic and settings.pipeline.rescue_claims else 0  # rewrite + semantic_check
    maximum = (
        (LLM_INTERPRETER_ATTEMPTS if interpret_llm else 0) + attempts * (1 + int(semantic)) + rescue
    )
    return typical, maximum


def flow_mermaid(settings: Settings) -> str:
    """Diagrama ``flowchart`` del flujo con el estado actual de cada interruptor."""
    interp_llm = settings.pipeline.interpreter == "llm"
    rerank = settings.retrieval.reranker.enabled
    rr = settings.retrieval.reranker
    semantic = settings.pipeline.semantic_check
    retries = settings.pipeline.max_draft_retries
    r = settings.retrieval

    def arrow(active: bool) -> str:
        return "-->" if active else "-.->"

    def off(active: bool, key: str, value: str) -> str:
        return "" if active else f"<br/><i>apagado: {key}: {value}</i>"

    lines = [
        "flowchart TD",
        '    Q(["Pregunta"])',
        "",
        '    subgraph E1["1 · Interpretar"]',
        '        IH["Reglas sobre el catálogo<br/>QueryPlan"]',
        '        IL["LLM · interpret<br/>QueryPlan en JSON'
        + off(interp_llm, "pipeline.interpreter", "heuristic")
        + '"]',
        "    end",
        f"    Q {arrow(not interp_llm)} IH",
        f"    Q {arrow(interp_llm)} IL",
        f'    IL {arrow(interp_llm)}|"JSON no válido dos veces"| IH',
        '    V["2 · Validar contra catálogos<br/>ValidatedPlan"]',
        f"    IH {arrow(True)} V",
        f"    IL {arrow(interp_llm)} V",
        "",
        '    subgraph E3["3 · Recuperar"]',
        f'        RT["Texto: densa en Qdrant (top {r.top_k_dense})<br/>+ BM25 (top {r.top_k_bm25})'
        f'<br/>fusión RRF k = {r.rrf_k}"]',
        f'        RR["Reranker {rr.provider}<br/>{rr.candidates} candidatos'
        + off(rerank, "retrieval.reranker.enabled", "false")
        + '"]',
        '        RD["Datos: plantillas SQL en DuckDB<br/>estadísticas y conflictos"]',
        f"        RT {arrow(rerank)} RR",
        "    end",
        "    V --> RT",
        "    V --> RD",
        '    G{"4 · Puerta de<br/>suficiencia"}',
        f"    RT {arrow(not rerank)} G",
        f"    RR {arrow(rerank)} G",
        "    RD --> G",
        f'    ABS["Abstención<br/>«{ABSTENTION_MESSAGE}»<br/>0 llamadas"]',
        '    EO["Solo evidencias<br/>0 llamadas"]',
        '    V -->|"fuera de alcance"| ABS',
        '    G -->|"insufficient"| ABS',
        '    G -->|"--evidence-only"| EO',
        "",
        '    subgraph E56["5 y 6 · Redactar y verificar"]',
        '        D["5 · LLM · draft<br/>afirmaciones con marcadores y citas"]',
        f'        VC["6a · Verificar en código<br/>{len(ALL_CHECKS)} comprobaciones"]',
        '        VS["6b · LLM · semantic_check<br/>¿la evidencia respalda cada afirmación?'
        + off(semantic, "pipeline.semantic_check", "false")
        + '"]',
        "        D --> VC",
        f'        VC {arrow(semantic)}|"pasa"| VS',
        f'        VC -->|"falla · reintento (máx. {retries})"| D',
        f'        VS {arrow(semantic)}|"alguna unsupported · reintento"| D',
        "    end",
        '    G -->|"sufficient o partial"| D',
        '    A["7 · Ensamblar<br/>Answer + Trace"]',
        f'    VC {arrow(not semantic)}|"pasa"| A',
        f'    VS {arrow(semantic)}|"respaldadas"| A',
        '    VC -->|"sin reintentos: se quitan las que fallan"| A',
        "    ABS --> OUT",
        "    EO --> OUT",
        '    A --> OUT(["Respuesta con citas, tablas,<br/>huecos y fuentes"])',
        "",
        "    classDef code fill:#dbe9f6,stroke:#2b6cb0,color:#000",
        "    classDef llm fill:#fde2c8,stroke:#c46a1b,color:#000",
        "    classDef off fill:#f2f2f2,stroke:#9e9e9e,stroke-dasharray:5 5,color:#777",
        "    classDef stop fill:#f8d7da,stroke:#b02a37,color:#000",
        "    class IH,V,RT,RD,G,VC,A code",
        "    class D llm",
        f"    class IL {'llm' if interp_llm else 'off'}",
        f"    class RR {'code' if rerank else 'off'}",
        f"    class VS {'llm' if semantic else 'off'}",
        "    class ABS,EO stop",
    ]
    return "\n".join(lines) + "\n"


def flow_markdown(settings: Settings, notice: str) -> str:
    """Página Markdown con el diagrama, los interruptores y el número de llamadas."""
    typical, maximum = llm_calls(settings)
    rows = "\n".join(
        f"| {s.label} | `{s.key}` | {'**encendido**' if s.active else 'apagado'} |"
        for s in switches(settings)
    )
    provider = settings.llm.provider
    no_llm = (
        "\n> Con `llm.provider: none` solo funciona `memoria ask --evidence-only`.\n"
        if provider == "none"
        else ""
    )
    return f"""{notice}

# Flujo de respuesta con la configuración actual

Generado desde `config/settings.yaml`. En naranja, las llamadas al LLM; en azul, el código;
en gris discontinuo, lo que está apagado. Para ver otra variante sin editar la configuración:
`memoria diagram --set pipeline.semantic_check=false`.

```mermaid
{flow_mermaid(settings)}```

| Paso opcional | Clave | Estado |
|---|---|---|
{rows}

Llamadas al LLM cuando la puerta deja pasar: **{typical}** en el caso normal y hasta
**{maximum}** con reintentos (`pipeline.max_draft_retries: {settings.pipeline.max_draft_retries}`).
Fuera de alcance, puerta `insufficient` o `--evidence-only`: 0. Proveedor: `{provider}`.
{no_llm}"""
