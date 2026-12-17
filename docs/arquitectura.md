# Arquitectura

**Finalidad**: explicar cómo entra la información en el sistema, cómo se recupera y cómo se genera una respuesta verificable.
**Principio**: el código decide qué evidencia hay y qué cifras se muestran; el único LLM solo interpreta la pregunta y redacta con marcadores.

## 1. Ingesta e indexación

```mermaid
flowchart LR
    subgraph Fuentes["data/raw/&lt;id&gt;/ (solo lectura, con _meta.yaml)"]
        PDF[PDF]
        TXT[TXT / MD / HTML]
        TAB[CSV / Excel / JSON]
    end
    PDF -->|Docling + OCR| AP[pdf.py]
    TXT --> AT[text.py]
    TAB -->|tabular_mapping| AB[tabular.py]
    AP --> DOC[(Documentos<br/>data/interim/documents/*.jsonl)]
    AT --> DOC
    AB --> OBS[(Observaciones<br/>data/interim/observations/*.parquet)]
    DOC --> DUCK[(DuckDB<br/>data/warehouse.duckdb)]
    OBS --> DUCK
    DOC --> CH[Fragmentación<br/>structured]
    CH --> EMB[Embeddings locales<br/>Qwen3-Embedding-0.6B]
    EMB --> QD[(Qdrant local)]
    CH --> BM[(BM25<br/>bm25s)]
    QD --- IDX["data/index/&lt;hash&gt;/"]
    BM --- IDX
```

| Paso (vocabulario del curso) | Dónde | Qué hace |
|---|---|---|
| **Carga** | `ingest/fetch.py`, `ingest/adapters/` | `memoria fetch` descarga con `httpx` y guarda URL, fecha UTC y sha256 en `_meta.yaml`. Cada adaptador convierte un formato en Documentos (texto Markdown con páginas) u Observaciones (formato largo) |
| **División** | `indexing/chunking.py` | `structured`: corta por títulos, une secciones cortas y deja cada tabla en su fragmento; 1.000 caracteres con 150 de solapamiento. `recursive` y `markdown_sections` siguen registrados. Cada fragmento conserva documento, fuente, sección, páginas, episodios y periodo |
| **Vectorización** | `indexing/embeddings.py` | Modelo local (`Qwen/Qwen3-Embedding-0.6B`) con una instrucción delante de cada pregunta y nada en los pasajes, normalizado |
| **Almacenamiento** | `indexing/vector_store.py`, `indexing/bm25.py`, `data/store.py` | Qdrant embebido con payload de procedencia, índice BM25 en disco y DuckDB para cifras y metadatos |

Formatos estándar:

- **Documento** (`contracts/documents.py`): `doc_id`, `source_id`, título, `text_md`, episodios, periodo y `page_spans` para recuperar la página de cada fragmento.
- **Observación** (`contracts/observations.py`): un valor de un indicador para un territorio y un periodo según una fuente, con unidad, `measure`, `price_basis` (`nominal`, `real`, `not_applicable`) y `base_year` obligatorio si es real. Si dos fuentes discrepan se guardan ambas.
- **Fragmento** (`Chunk`): unidad de recuperación, con su procedencia completa.

`memoria index` solo reconstruye si cambian la sección `indexing` de la configuración o los documentos de `data/interim/` (manifiesto con sus huellas).

### Modelo de datos

Tablas de `data/warehouse.duckdb` (`data/store.py`). DuckDB no declara claves foráneas ni una
clave en `observations`. Comprobado el 17-12-2026 sobre el almacén real: ninguna fila apunta a una
fuente, un indicador o un territorio inexistentes.

```mermaid
erDiagram
    sources ||--o{ observations : "source_id"
    sources ||--o{ documents : "source_id"
    indicators ||--o{ observations : "indicator_id"
    territories ||--o{ observations : "territory = code"

    sources {
        VARCHAR id PK
        VARCHAR title
        VARCHAR publisher
        VARCHAR kind "document | dataset"
        VARCHAR format
        VARCHAR origin
        VARCHAR url
        VARCHAR license
        DATE downloaded_at
        VARCHAR status "active | candidate"
        JSON coverage
        VARCHAR notes
    }
    documents {
        VARCHAR doc_id PK
        VARCHAR source_id FK
        VARCHAR title
        DATE published
        VARCHAR author
        VARCHAR language
        VARCHAR[] episodes
        INTEGER period_start
        INTEGER period_end
        INTEGER pages
        INTEGER n_chars
    }
    observations {
        VARCHAR source_id FK
        VARCHAR series_code
        VARCHAR indicator_id FK
        VARCHAR territory FK
        VARCHAR period
        VARCHAR frequency
        INTEGER year
        DOUBLE value
        VARCHAR unit
        VARCHAR measure
        VARCHAR price_basis "nominal | real | not_applicable"
        INTEGER base_year
        VARCHAR currency
        DATE downloaded_at
        VARCHAR notes
    }
    indicators {
        VARCHAR id PK
        VARCHAR name_es
        VARCHAR measure
        VARCHAR price_basis
        VARCHAR unit
        INTEGER base_year
        VARCHAR aggregation
        VARCHAR weight_indicator
    }
    territories {
        VARCHAR code PK
        VARCHAR name_es
        VARCHAR type
        VARCHAR[] members
        JSON source_codes
    }
```

El texto de los documentos no está en DuckDB: se guarda en `data/interim/documents/` y, ya
partido en fragmentos, en el índice. Cada fragmento lleva el `doc_id` y el `source_id` de su
documento.

## 2. Flujo de respuesta

```mermaid
flowchart TD
    Q([Pregunta]) --> I[1 · Interpretar<br/>QueryPlan]
    I --> V[2 · Validar<br/>ValidatedPlan]
    V -->|fuera de alcance| A
    V --> R[3 · Recuperar<br/>texto: denso + BM25 + RRF + reranker<br/>datos: plantillas SQL]
    R --> G{4 · Puerta de<br/>suficiencia}
    G -->|insufficient: 0 llamadas| A
    G -->|--evidence-only| A
    G --> D[5 · Redactar<br/>Draft con marcadores]
    D --> VE[6a · Verificar en código<br/>14 comprobaciones]
    VE -->|falla: 1 reintento| D
    VE -->|pasa| VS[6b · Comprobación semántica<br/>¿la evidencia respalda cada afirmación?]
    VS -->|unsupported: reintento| D
    VS --> A[7 · Ensamblar<br/>Answer + Trace]
    A --> OUT([Respuesta con citas, tablas,<br/>huecos y fuentes])

    classDef llm fill:#fde2c8,stroke:#c46a1b,color:#000;
    classDef code fill:#dbe9f6,stroke:#2b6cb0,color:#000;
    class D,VS llm;
    class I,V,R,G,VE,A code;
```

En naranja, las llamadas al LLM: redactar y la comprobación semántica (`pipeline.semantic_check`, activada; se puede apagar). La interpretación usa reglas en código salvo que se elija `pipeline.interpreter: llm`. El resto es código. El diagrama que sigue la configuración real, con los pasos apagados en gris, está en [`diagramas/flujo-respuesta.md`](diagramas/flujo-respuesta.md). Detalle de cada etapa, contratos y ejemplo completo en [`flujo-respuesta.md`](flujo-respuesta.md).

## 3. Componentes

| Componente | Módulo | Función |
|---|---|---|
| Configuración | `config.py` | Carga `settings.yaml`, aplica `--set`, calcula `settings_hash` e `index_hash` y valida el proyecto (`memoria check`) |
| Registro | `registry.py` | Alternativas por nombre: adaptadores, fragmentadores, embedders, almacenes vectoriales, intérpretes y LLM |
| Catálogos | `config/indicators.yaml`, `territories.yaml`, `episodes.yaml` | Ids, sinónimos en español, unidades, base de precios, método de agregación, miembros de agregados y periodos de episodios |
| Intérprete | `pipeline/interpret.py` | Reglas sobre sinónimos, años, rangos y décadas, o el LLM con el esquema de `QueryPlan` |
| Recuperación de texto | `pipeline/retrieve.py` | Búsqueda densa y BM25 con **filtros por metadatos** (periodo y episodio), **fusión RRF** (`k = 60`) y **reranking** por API (cross-encoder local como alternativa) |
| Herramienta de datos | `pipeline/data_tool.py`, `data/queries.py` | Plantillas SQL con parámetros enlazados, agregados (de la fuente o calculados con miembros y método), estadísticas y **detección de conflictos** entre fuentes |
| Puerta de suficiencia | `pipeline/gate.py` | **Condición de parada**: sin evidencia suficiente no se llama al LLM y se responde con la frase de abstención |
| Redacción | `pipeline/draft.py`, `pipeline/render.py` | El LLM escribe marcadores `{{E3:ESP:2015}}`; el código pone el valor real con formato español y añade las citas |
| Verificación | `pipeline/verify.py`, `pipeline/draft.py` | **Validación del contexto**: citas existentes, marcadores resolubles, sin cifras literales, años y base de precios coherentes, subpreguntas cubiertas y conflictos declarados; después, el LLM juzga si la evidencia citada respalda cada afirmación |
| Ensamblado | `pipeline/assemble.py` | Estado (`complete`, `partial`, `insufficient`, `evidence_only`), tablas con indicador, unidad, nominal/real, año base y fuente, «Lo que no puedo afirmar…» y «Fuentes» |
| Trazas | `contracts/trace.py`, `pipeline/run.py` | Plan, evidencias, decisión de la puerta, borradores, verificaciones, llamadas al LLM (sin claves) y tiempos en `data/traces/` |
| Diagramas | `diagrams.py` | Flujo en Mermaid generado desde `settings.yaml` (`memoria docs`, `memoria diagram`) |
| Evaluación | `eval/`, `src/memoria/eval/` | Cuatro bancos de preguntas (principal, v2, v3 y guía), métricas y una fila por ejecución en `eval/experiments.csv` |

## 4. Trazabilidad

Para cada afirmación de una respuesta se puede seguir la cadena completa:

1. `[E3]` en el texto → `Answer.sources` con fuente, editor, página o serie, URL y fecha de descarga.
2. `Trace.evidence_set` → el fragmento exacto (`chunk_id`) o las filas y el SQL con sus parámetros, reproducible en `data/warehouse.duckdb`.
3. `config/sources.yaml` y `data/raw/<id>/_meta.yaml` → el archivo original y su sha256.
4. `Trace.drafts` y `Trace.verifications` → qué escribió el LLM y qué comprobaciones pasó.
