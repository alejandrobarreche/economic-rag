# Stack técnico

**Finalidad**: cada pieza del sistema, por qué está, qué alternativas hay y qué nos haría cambiarla.
**Revisado**: 29-11-2026. El ecosistema cambia cada pocos meses: revisa este documento al empezar cada fase.
**Estados**: ✅ firme · 🧪 punto de partida, se decide midiendo · 🔁 cambio propuesto · ❓ depende de una consulta.
**Relación con otros documentos**: aquí se razona el stack; `docs/decisiones.md` recoge el estado de cada decisión y `eval/experiments.csv`, las mediciones que la respaldan.

## 0. Lo que condiciona todo

| Condición | Origen | Consecuencia |
|---|---|---|
| Un único LLM en todo el flujo, solo para interpretar y redactar | Enunciado | Embeddings, reranker y OCR no pueden ser «otro LLM» generativo; todo lo demás es código |
| Sin APIs para recuperar información, sin búsqueda web | Enunciado | Embeddings y búsqueda locales: vectorizar la pregunta con una API de embeddings al responder sería una llamada externa de recuperación |
| Ingesta sin LLM | Enunciado y `CLAUDE.md` | PDF escaneados con OCR clásico, no con un modelo de visión generativo (ver §10) |
| Uso privado, académico y nunca comercial | Equipo | La licencia de datos y modelos no limita la elección; se anota solo como procedencia |
| Portátil Apple M4 Pro con 24 GB de memoria unificada | Equipo | Modelos locales de hasta ~8 GB con margen; los de 16 GB o más van justos |
| Demo en directo | Enunciado | Latencia baja, plan B si falla la API, nada que dependa de una descarga en el momento |

> **Aviso de sesgo**: este documento lo ha escrito Claude, que es uno de los LLM candidatos. Por eso la elección del LLM se decide con el banco de preguntas y no con esta opinión.

## 1. Resumen

| Capa | Elección actual | Estado | Alternativa principal |
|---|---|---|---|
| Lenguaje y entorno | Python 3.12, conda + pip, `pyproject.toml` (hatchling) | ✅ | uv |
| Contratos y configuración | Pydantic v2, YAML, `--set` y hash | ✅ | dataclasses + attrs |
| CLI | Typer + Rich | ✅ | Click |
| LLM | Por elegir; candidatos en §4 | 🧪 Fase 2 | — |
| Embeddings | `intfloat/multilingual-e5-base` (línea base) | 🧪 Fase 4 | Qwen3-Embedding 0.6B/4B, bge-m3 |
| Base vectorial | Qdrant local embebido | ✅ con un riesgo (§6) | LanceDB |
| Búsqueda léxica | bm25s | 🧪 | Vectores dispersos en Qdrant |
| Fusión | RRF propia, `k = 60` | ✅ | Fusión RRF de Qdrant |
| Reranker | Apagado; `bge-reranker-v2-m3` configurado | 🔁 Fase 4 | Qwen3-Reranker 0.6B/4B |
| Cifras | DuckDB + Parquet | ✅ | SQLite, Polars |
| PDF y OCR | Docling con OCR | 🧪 Fase 2 | MinerU, Marker, PaddleOCR |
| Fragmentación | `langchain-text-splitters` | 🧪 Fase 6 | `HybridChunker` de Docling |
| Descargas | httpx | ✅ | requests |
| Interfaz | **HTML propio** sobre un backend Python | 🔁 Fase 7 | — (Streamlit, Gradio y Chainlit descartados) |
| Evaluación | Banco propio + `experiments.csv` | ✅ | Ragas, DeepEval |
| Trazas | JSON propio en `data/traces/` | ✅ | Langfuse, Arize Phoenix |
| Orquestación | Código propio, 7 etapas | ✅ | LangChain, LlamaIndex, Haystack |
| Calidad | ruff + pytest | ✅ | + pyright y CI |

## 2. Lenguaje, entorno y contratos ✅

| Pieza | Elección | Por qué | Alternativas |
|---|---|---|---|
| Lenguaje | Python 3.12 | Todo el ecosistema (Docling, sentence-transformers, Qdrant, DuckDB) es Python primero; 3.12 tiene ruedas binarias para todo | 3.13: alguna dependencia pesada (torch, Docling) puede ir por detrás |
| Entorno | Conda + `pip install -e` | Entorno del curso; dependencias en un solo sitio (`pyproject.toml`) | **uv**: mucho más rápido y con lockfile, pero rompe con el entorno del curso |
| Empaquetado | hatchling, layout `src/` | Estándar, sin magia | setuptools, poetry |
| Contratos | Pydantic v2 | Valida todo lo que entra y sale (incluida la salida JSON del LLM) y genera los JSON Schema de `docs/schemas/` | dataclasses o attrs: sin validación ni esquemas |
| Configuración | YAML + `--set` + hash por sección | Una sola configuración; cada variante se prueba sin editar archivos y el índice se guarda con el hash | Hydra: potente pero excesivo; pydantic-settings: pensado para variables de entorno |
| CLI | Typer + Rich | Comandos tipados con poco código; tablas y colores legibles | Click (Typer está construido encima) |

## 3. Orquestación: código propio ✅

| Opción | A favor | En contra |
|---|---|---|
| **Código propio (actual)** | Cada etapa se lee, se prueba con fakes y se explica en la defensa; control total de la puerta y la verificación | Más código que mantener |
| LangChain / LangGraph | Muchas integraciones | Capas de abstracción que ocultan lo que el enunciado pide ver; cambia rápido |
| LlamaIndex | Muy orientado a RAG | Mismo problema; nuestro flujo de datos (SQL, marcadores) no encaja en su modelo |
| Haystack | Pipelines claros | Otra abstracción encima de algo que ya está escrito |
| DSPy | Optimiza prompts automáticamente | Interesante en la Fase 6, no como base |

De LangChain solo usamos los fragmentadores (`langchain-text-splitters`), sin el resto del marco.

## 4. LLM 🧪 (se decide al final de la Fase 2)

**Qué le pedimos**: interpretar (opcional), redactar en español con marcadores `{{E3:ESP:2015}}` y citas, devolviendo JSON que valida contra `Draft`, y juzgar si la evidencia respalda cada afirmación. Contexto por llamada: unos 3.000–6.000 tokens de entrada y menos de 1.500 de salida. El mismo modelo hace las tres tareas.

**Qué importa**, por orden: (1) JSON válido a la primera; (2) obedecer «solo con las evidencias» y no inventar cifras; (3) buen español; (4) estabilidad y latencia en directo; (5) coste.

| Candidato | Precio entrada / salida por millón de tokens | A favor | En contra |
|---|---|---|---|
| Claude Sonnet 5.5 (`claude-sonnet-5-5`) | 2 $ / 10 $ | Buen equilibrio calidad–coste; salida estructurada con esquema JSON | Latencia mayor que un modelo pequeño |
| Claude Opus 5.5 (`claude-opus-5-5`) | 4 $ / 20 $ | El más capaz de los razonables en precio; útil si Sonnet falla en la verificación semántica | El doble de caro; razona siempre (se regula con `effort`) |
| Claude Haiku 5.5 (`claude-haiku-5-5`) | 0,10 $ / 0,50 $ | Muy barato y rápido | Puede obedecer peor las reglas de citas y marcadores |
| GPT-5.5 (OpenAI) | Por confirmar en la página oficial | Salida estructurada `json_schema` estricta madura | No verificado aún |
| Gemini 3.1 Pro (preview) | 2 $ / 12 $ (≤200k tokens) | Precio parecido a Sonnet | En *preview*: puede cambiar y tiene límites más estrictos |
| Gemini 3 Flash (preview) | 0,25 $ / 1,50 $ | Barato | *Preview* |
| Local: Qwen 3.6 35B-A3B o Gemma 4 26B con Ollama/MLX | 0 $ | Sin API: funciona sin internet en la demo | En 24 GB va muy justo; JSON y español sin verificar; más lento |

**Coste orientativo por pregunta** (2 llamadas: redactar + comprobar, ~6.000 tokens de entrada y ~2.000 de salida en total): Sonnet 5.5 ≈ 0,03 $, Opus 5.5 ≈ 0,06 $, Haiku 5.5 ≈ 0,002 $. Una ejecución completa del banco (18 preguntas) cuesta céntimos con cualquiera: el coste no decide.

**Cómo se decide**: implementar dos o tres proveedores, ejecutar `memoria eval --set llm.provider=… --set llm.model=…` con el banco y comparar el porcentaje de borradores que pasan la verificación a la primera, los estados correctos, las afirmaciones rechazadas y la latencia.

**Detalles técnicos a tener en cuenta**:

- Usar la **salida estructurada nativa** del proveedor (esquema JSON) además de nuestra validación con Pydantic: reduce los reintentos.
- En la API actual de Claude, `temperature` ya no se acepta y los modelos 5.x razonan siempre (la profundidad se controla con `effort`). El campo `llm.temperature` de `settings.yaml` debe ignorarse o retirarse en el proveedor de Claude.
- Un LLM local no es un «segundo LLM» si se usa **en lugar de** la API: el enunciado exige uno solo a la vez, no uno para siempre. Como plan B de la demo, `--evidence-only` sigue siendo más seguro.

## 5. Embeddings 🧪 (se decide en la Fase 4)

**Elección actual**: `intfloat/multilingual-e5-base`, local con sentence-transformers. Es una línea base prudente (ligera, multilingüe, estable), **no** el mejor modelo disponible hoy.

| Modelo | Tamaño aprox. | En tu Mac | Notas |
|---|---|---|---|
| multilingual-e5-base (actual) | ~1,1 GB | ✅ | Línea base. Prefijos `query: ` y `passage: ` |
| **Qwen3-Embedding-0.6B** | ~1,2 GB | ✅ | Mismo tamaño y bastante mejor en los rankings; instrucción solo en la pregunta |
| **Qwen3-Embedding-4B** | ~8 GB | ✅ | Probablemente el mejor equilibrio para 24 GB |
| Qwen3-Embedding-8B | ~16 GB | Justo | De los mejores abiertos en multilingüe; indexar sería lento |
| **BAAI/bge-m3** | ~2,2 GB | ✅ | Da vector denso **y** disperso con un solo modelo: podría sustituir a BM25 |
| Granite-embedding multilingual R2 (311M) | ~0,6 GB | ✅ | Entre los mejores de menos de 500M |
| Harrier-OSS-v1 27B (Microsoft) | ~54 GB | ❌ | Encabeza el MMTEB multilingüe; no cabe. Hay variantes pequeñas por evaluar |
| Embeddings por API (OpenAI, Gemini, Voyage) | — | — | Descartados: vectorizar la pregunta al responder sería una API de recuperación |

**Cómo se decide**: `memoria eval --set indexing.embeddings.model=… --set indexing.embeddings.query_prefix=…` (cada modelo tiene su propio índice en `data/index/<hash>/`). Se compara `retrieval_hit` y la latencia de cada pregunta.

**Ojo**: el umbral de la puerta (`min_dense_similarity`) depende del modelo. Cada cambio de modelo exige recalibrarlo. Qwen3-Embedding pide versiones recientes de transformers y sentence-transformers.

## 6. Base de datos vectorial ✅ (con un riesgo)

**Elección**: Qdrant local embebido (`QdrantClient(path=…)`), un punto por fragmento con su vector y la procedencia como payload, en `data/index/<hash>/qdrant/`.

**Comprobado en el entorno (qdrant-client 1.20)**: el modo local admite vectores dispersos con modificador IDF, consultas con varios `prefetch` y fusión RRF en una sola llamada. La búsqueda BM25 «servidor» (`Qdrant/bm25`) necesita `fastembed`, que no está instalado.

| Opción | A favor | En contra |
|---|---|---|
| **Qdrant local (actual)** | Filtros por payload, híbrida denso + disperso con RRF, mismo código que el servidor | Un solo proceso por carpeta: la interfaz y la CLI no pueden abrirla a la vez |
| Qdrant servidor (Docker) | Varios procesos, mismo código | Docker en la demo |
| LanceDB | Embebido y en disco; varios procesos pueden leer; búsqueda de texto completo e híbrida | Migración del almacén; otra API |
| Chroma | Muy sencillo para prototipos | Híbrida con BM25 limitada en la versión local |
| Milvus Lite | Embebido | Menos maduro en local |
| DuckDB VSS | Una sola base para cifras y vectores | Índice HNSW persistente todavía experimental; sin BM25 integrado comparable |
| pgvector (Postgres) | SQL completo | Un servidor más |

**Riesgo y solución**: en la Fase 7, el backend web será el **único proceso** que abre el índice; la CLI se usa con la interfaz apagada, o pasa a hablar con el backend. Si aun así molesta, se cambia a Qdrant servidor como alternativa registrada en `vector_stores`.

## 7. Búsqueda léxica, fusión y reranking

| Pieza | Elección | Estado | Alternativas |
|---|---|---|---|
| Léxica | bm25s con stopwords en español | 🧪 | **Vectores dispersos en Qdrant** (una sola base y RRF en el servidor; hay que calcular el BM25 nosotros o instalar `fastembed`); disperso de bge-m3 (aprendido); Tantivy |
| Fusión | RRF propia, `k = 60` | ✅ | RRF de Qdrant si la léxica se mueve a Qdrant; suma ponderada (exige calibrar puntuaciones) |
| Reranker | Apagado; configurado `BAAI/bge-reranker-v2-m3` | 🔁 | **Qwen3-Reranker-0.6B/4B** (más reciente y mejor en los rankings); mxbai-rerank-large-v2; jina-reranker-v3 (licencia no comercial: válida para nosotros) |

**Propuesta**: en la Fase 4 comparar sin reranker, bge-reranker-v2-m3 y Qwen3-Reranker-0.6B con `memoria eval --set retrieval.reranker.enabled=true --set retrieval.reranker.model=…`, midiendo mejora frente a latencia. Un reranker no es un LLM generativo: puntúa pares (pregunta, fragmento).

## 8. Cifras: DuckDB ✅

| Opción | A favor | En contra |
|---|---|---|
| **DuckDB + Parquet (actual)** | SQL analítico embebido, rapidísimo con series, parámetros enlazados, el SQL se guarda en la traza y se reproduce | — |
| SQLite | Universal | Peor para análisis; tipos débiles |
| Polars o pandas en memoria | Sencillo | Sin SQL reproducible para la traza |
| Postgres | Completo | Un servidor más para nada |

## 9. Texto, tablas y descargas ✅

| Pieza | Elección | Por qué |
|---|---|---|
| TXT/MD/HTML | Parser propio sobre `html.parser` de la biblioteca estándar + cabecera YAML | Sin dependencias; suficiente para discursos y artículos |
| CSV/Excel/JSON | pandas + openpyxl; Parquet con pyarrow | Estándar; `tabular_mapping` traduce cada fuente al formato largo |
| Descargas | httpx | Moderno, con tiempos de espera; solo en `memoria fetch` |

## 10. PDF y OCR 🧪 (se decide en la Fase 2)

**Elección actual**: Docling con `do_ocr=True`. Conserva estructura, páginas y tablas; el OCR se aplica a las zonas que son imagen.

**Lo que dicen las comparativas de 2026**: en olmOCR-Bench, Marker (76,0) y MinerU (72,7) superan a Docling (50,3), aunque esas cifras las publica un competidor. PaddleOCR-VL afirma 80,0. En tablas, MinerU suele salir mejor. Ninguna comparativa aísla bien los documentos escaneados: hay que probar con los nuestros.

| Opción | Tipo | A favor | En contra |
|---|---|---|---|
| **Docling (actual)** | Pipeline clásico (layout + TableFormer + OCR) | Estructura y páginas; varios motores de OCR; sin modelo generativo | Por detrás en algunas comparativas |
| MinerU (pipeline) | Clásico | Muy bueno en tablas | Instalación pesada |
| Marker | Clásico | Lidera olmOCR-Bench en algunas pruebas | El más lento; licencia restrictiva (válida para nosotros) |
| PaddleOCR (PP-OCR) | OCR clásico | Muy bueno en multilingüe | Solo OCR, no estructura |
| Tesseract | OCR clásico | Estable, `spa+eng` | Peor en maquetaciones complejas |
| PaddleOCR-VL, MinerU VLM, olmOCR, Granite-Docling | **Modelos de visión-lenguaje** | Los mejores en texto difícil y orden de lectura | ❓ Son modelos generativos: pueden contar como «LLM en la ingesta» o «segundo LLM» |

**Propuesta**:

1. Fase 2: tomar 2–3 PDF reales (uno escaneado, uno con tablas) y comparar Docling, MinerU (pipeline) y Marker. Mirar el Markdown página a página y el tiempo de cada uno.
2. Añadir a `settings.yaml` una sección `ingest.pdf` (motor de OCR, idiomas `es`/`en`, OCR de página completa) para probar variantes con `--set`.
3. ❓ Preguntar al profesor si un modelo de visión pequeño usado solo como OCR es aceptable. Mientras tanto, solo pipelines clásicos.
4. Si una tabla de un PDF trae cifras que necesitamos, pasarla a CSV a mano como fuente tabular `manual`.

## 11. Fragmentación 🧪 (Fase 6)

| Opción | A favor | En contra |
|---|---|---|
| **`recursive` de langchain-text-splitters (actual)** | Simple y probado | Corta por caracteres, sin mirar la estructura |
| `markdown_sections` (ya implementado) | Respeta encabezados | Secciones muy desiguales |
| `HybridChunker` de Docling | Usa la estructura del documento y cuenta tokens con el tokenizador del modelo de embeddings | Solo para lo que pasa por Docling |
| Fragmentación semántica | Corta donde cambia el tema | Más lenta; ganancia discutida |

Se decide con `memoria eval --set indexing.chunking.strategy=… --set indexing.chunking.chunk_size=…`.

## 12. Interfaz: HTML propio 🔁 (Fase 7)

**Decisión**: nada de Streamlit, Gradio ni Chainlit. Una página HTML propia, que deja hacer cualquier cosa, con un backend Python que llama a `answer_question`.

**Propuesta de stack**:

| Capa | Opción recomendada | Por qué | Alternativas |
|---|---|---|---|
| Backend | **FastAPI** + Uvicorn | Asíncrono, tipado con Pydantic (nuestros contratos salen tal cual como JSON) y documentación de la API automática | Flask, Litestar |
| Progreso en vivo | **Server-Sent Events** | Muestra cada etapa (interpretando, recuperando, puerta, redactando, verificando) mientras ocurre; más sencillo que WebSockets | WebSockets |
| Frontend | **HTML + JS sin compilación** (módulos ES y Web Components), CSS propio | Cero pasos de *build*, se entiende entero en la defensa | HTMX + Alpine.js (menos JS); Svelte o React con Vite si la interfaz crece mucho |
| Gráficos de series | Observable Plot o Apache ECharts | Series con fuente y unidad en cada punto; ECharts para interacción rica | Chart.js, Vega-Lite |
| Ver el PDF en la página citada | PDF.js | Al pulsar `[E3]` se abre el documento en su página | — |
| Diagramas | Mermaid | Reutiliza el diagrama generado del flujo | — |

**Lo que permite y Streamlit no**:

- Pasar el ratón por `[E3]` y resaltar el fragmento exacto en el panel de evidencias.
- Abrir el PDF original por la página citada.
- Dibujar la serie con los conflictos entre fuentes marcados.
- Mostrar la traza como una línea de tiempo: etapas, tiempos, llamadas al LLM y comprobaciones superadas o fallidas.
- Interruptores en la propia interfaz (comprobación semántica, solo evidencias como plan B) que se traducen en `--set`.

**Dependencias nuevas que hacen falta**: `fastapi`, `uvicorn` y quizá `jinja2`, en un extra `web` de `pyproject.toml`. Las librerías de JS se sirven como archivos estáticos del repositorio, sin CDN, para que la demo no dependa de internet. **Pendiente de tu aprobación**, como pide `CLAUDE.md`.

## 13. Evaluación, trazas y calidad

| Pieza | Elección | Estado | Alternativas |
|---|---|---|---|
| Evaluación | Banco propio (`eval/questions.yaml`) y métricas en código; una fila por ejecución en `experiments.csv` | ✅ | Ragas o DeepEval (métricas de fidelidad con un LLM como juez: sería otra llamada; útil solo fuera del flujo de respuesta), promptfoo |
| Trazas | JSON por pregunta en `data/traces/` con plan, evidencias, borradores, verificaciones y llamadas | ✅ | Langfuse o Arize Phoenix (paneles bonitos, pero un servicio más); la interfaz HTML enseñará nuestras propias trazas |
| Lint y formato | ruff | ✅ | — |
| Tests | pytest con `FakeLLM` y `FakeEmbedder` | ✅ | — |
| Tipos | Sin comprobador | 🔁 opcional | pyright o mypy |
| CI | Ninguna | 🔁 opcional | GitHub Actions con `ruff` + `pytest` en cada push |

## 14. Cambios propuestos y próximos pasos

| # | Cambio | Fase | Necesita |
|---|---|---|---|
| 1 | Interfaz HTML con FastAPI y SSE en lugar de Streamlit | 7 | Aprobar las dependencias `fastapi` y `uvicorn` |
| 2 | Probar proveedores de LLM con el banco | 2 | Claves de API |
| 3 | Comparar Qwen3-Embedding 0.6B/4B y bge-m3 con e5-base | 4 | Extra `embeddings` instalado |
| 4 | Comparar Qwen3-Reranker con bge-reranker-v2-m3 | 4 | — |
| 5 | Comparar Docling, MinerU y Marker con PDF reales; sección `ingest.pdf` | 2 | Aprobar MinerU y Marker como dependencias, si se prueban |
| 6 | Ignorar `temperature` en el proveedor de Claude | 2 | — |
| 7 | Experimento: BM25 como vectores dispersos en Qdrant | 4 | Calcular BM25 nosotros o aprobar `fastembed` |
| 8 | Preguntar si un OCR con modelo de visión pequeño es aceptable | Antes de la Fase 3 | Profesor |

## Fuentes consultadas

- Modelos y precios de Claude: documentación de Anthropic (tabla de modelos a 03-11-2026).
- [MTEB Multilingual v2 – isitsota](https://isitsota.com/benchmarks/mteb-multilingual) · [llmlearner](https://llmlearner.com/rankings/mteb-multilingual-v2) · [maximem](https://www.maximem.ai/blog/best-embedding-models-2026) · [Granite Embedding Multilingual R2 (arXiv)](https://arxiv.org/pdf/2605.13521)
- [Best AI PDF Parsers 2026 – LlamaIndex](https://www.llamaindex.ai/insights/best-ai-pdf-parsers) · [PaddleOCR-VL (arXiv)](https://arxiv.org/pdf/2510.14528) · [Dr. DocBench (arXiv)](https://arxiv.org/pdf/2606.01393) · [MinerU2.5-Pro (arXiv)](https://arxiv.org/pdf/2604.04771) · [parsing-benchmark-notes](https://github.com/tmnestor/parsing-benchmark-notes)
- [Hybrid Search en Qdrant](https://qdrant.tech/documentation/search-tuning/hybrid-search/) · [Vector Databases 2026 – encore](https://encore.dev/articles/best-vector-databases) · [Best Vector Databases 2026 – techsy](https://techsy.io/en/blog/best-vector-databases-2026)
- [Best reranker models 2026 – xerj](https://xerj.org/compare/best-reranker-models-2026) · [Rerankers comparados – ianas](https://ianas.fr/en/blog/2026/06/07/reranker-comparatif-cohere-bge-jina-voyage/) · [Best open-source rerankers 2026](https://ai-opensource.com/best/reranker-models/)
- [Precios de la API de OpenAI](https://developers.openai.com/api/docs/pricing) · [Precios de la API de Gemini](https://ai.google.dev/gemini-api/docs/pricing) · [LLM API pricing Nov 2026 – benchlm](https://benchlm.ai/llm-pricing)
- [LLM locales en un Mac de 24 GB – llmcheck](https://llmcheck.net/blog/best-local-llm-24gb-mac-october-2026/) · [dev.to: M4 con 24 GB](https://dev.to/pickuma/running-local-llms-on-m4-mac-with-24gb-ram-what-actually-fits-7jf)

Las cifras de rankings y precios de terceros varían entre fuentes: se confirman en la página oficial antes de decidir.
