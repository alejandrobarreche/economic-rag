Archivo generado por `memoria docs`; no editar a mano.

# Flujo de respuesta con la configuración actual

Generado desde `config/settings.yaml`. En naranja, las llamadas al LLM; en azul, el código;
en gris discontinuo, lo que está apagado. Para ver otra variante sin editar la configuración:
`memoria diagram --set pipeline.semantic_check=false`.

```mermaid
flowchart TD
    Q(["Pregunta"])

    subgraph E1["1 · Interpretar"]
        IH["Reglas sobre el catálogo<br/>QueryPlan"]
        IL["LLM · interpret<br/>QueryPlan en JSON<br/><i>apagado: pipeline.interpreter: heuristic</i>"]
    end
    Q --> IH
    Q -.-> IL
    IL -.->|"JSON no válido dos veces"| IH
    V["2 · Validar contra catálogos<br/>ValidatedPlan"]
    IH --> V
    IL -.-> V

    subgraph E3["3 · Recuperar"]
        RT["Texto: densa en Qdrant (top 20)<br/>+ BM25 (top 20)<br/>fusión RRF k = 60"]
        RR["Reranker cross-encoder<br/><i>apagado: retrieval.reranker.enabled: false</i>"]
        RD["Datos: plantillas SQL en DuckDB<br/>estadísticas y conflictos"]
        RT -.-> RR
    end
    V --> RT
    V --> RD
    G{"4 · Puerta de<br/>suficiencia"}
    RT --> G
    RR -.-> G
    RD --> G
    ABS["Abstención<br/>«No dispongo de evidencia suficiente para responder»<br/>0 llamadas"]
    EO["Solo evidencias<br/>0 llamadas"]
    V -->|"fuera de alcance"| ABS
    G -->|"insufficient"| ABS
    G -->|"--evidence-only"| EO

    subgraph E56["5 y 6 · Redactar y verificar"]
        D["5 · LLM · draft<br/>afirmaciones con marcadores y citas"]
        VC["6a · Verificar en código<br/>8 comprobaciones"]
        VS["6b · LLM · semantic_check<br/>¿la evidencia respalda cada afirmación?"]
        D --> VC
        VC -->|"pasa"| VS
        VC -->|"falla · reintento (máx. 1)"| D
        VS -->|"alguna unsupported · reintento"| D
    end
    G -->|"sufficient o partial"| D
    A["7 · Ensamblar<br/>Answer + Trace"]
    VC -.->|"pasa"| A
    VS -->|"respaldadas"| A
    VC -->|"sin reintentos: se quitan las que fallan"| A
    ABS --> OUT
    EO --> OUT
    A --> OUT(["Respuesta con citas, tablas,<br/>huecos y fuentes"])

    classDef code fill:#dbe9f6,stroke:#2b6cb0,color:#000
    classDef llm fill:#fde2c8,stroke:#c46a1b,color:#000
    classDef off fill:#f2f2f2,stroke:#9e9e9e,stroke-dasharray:5 5,color:#777
    classDef stop fill:#f8d7da,stroke:#b02a37,color:#000
    class IH,V,RT,RD,G,VC,A code
    class D llm
    class IL off
    class RR off
    class VS llm
    class ABS,EO stop
```

| Paso opcional | Clave | Estado |
|---|---|---|
| Interpretar con el LLM | `pipeline.interpreter` | apagado |
| Reranker | `retrieval.reranker.enabled` | apagado |
| Comprobación semántica con el LLM | `pipeline.semantic_check` | **encendido** |

Llamadas al LLM cuando la puerta deja pasar: **2** en el caso normal y hasta
**4** con reintentos (`pipeline.max_draft_retries: 1`).
Fuera de alcance, puerta `insufficient` o `--evidence-only`: 0. Proveedor: `none`.

> Con `llm.provider: none` solo funciona `memoria ask --evidence-only`.
