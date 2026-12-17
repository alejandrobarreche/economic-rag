# Decisiones técnicas

**Finalidad**: justificar cada decisión con su estado actual. Si una cambia, se edita su fila; no se guarda el historial aquí.
**Stack completo con alternativas**: `docs/stack.md`.
**Experimentos**: cada comparación de configuración deja una fila en `eval/experiments.csv`.

## 1. Arquitectura

| Decisión | Motivo | Alternativas valoradas |
|---|---|---|
| Un único LLM detrás de una interfaz (`llm/base.py`, registro por nombre) | El enunciado exige un solo LLM; la interfaz permite cambiar de proveedor sin tocar el flujo y probar todo con `FakeLLM` | Llamar al SDK del proveedor desde cada etapa |
| El LLM solo interpreta y redacta | Restricción del enunciado; la recuperación, las cifras y la abstención las decide el código | Agentes con herramientas de búsqueda (excluidos) |
| Intérprete heurístico por defecto; LLM opcional (`pipeline.interpreter`) | Determinista, sin coste y suficiente para el anexo; el LLM se evaluará en la Fase 4 | Siempre con LLM (una llamada más por pregunta) |
| Embeddings locales con un modelo de embeddings dedicado (`Qwen3-Embedding-0.6B`) | Los *encoders* están entrenados para similitud; locales, gratuitos, reproducibles y multilingües | Embeddings del propio LLM (*decoder*), API de embeddings |
| Qdrant local embebido (`QdrantClient(path=…)`) | Base vectorial real con filtros por payload, sin Docker ni servidor | Chroma, FAISS, Qdrant en Docker |
| Búsqueda híbrida: densa + BM25 (`bm25s`) con fusión RRF propia (`k = 60`) | Lo denso capta paráfrasis; BM25, nombres propios, siglas y años. RRF combina rangos sin calibrar puntuaciones | Solo densa; suma ponderada de puntuaciones |
| Reranker con cross-encoder, desactivado | Se decidirá en la Fase 4 midiendo mejora frente a latencia | Activarlo por defecto |
| DuckDB para las cifras | SQL analítico embebido sobre Parquet, reproducible y con parámetros enlazados | SQLite, pandas en memoria, Postgres |
| Docling para PDF, con OCR y sin LLM | Conserva estructura y páginas; OCR para escaneados. El enunciado prohíbe usar el LLM en la ingesta | PyMuPDF, pdfplumber, LLM multimodal |
| De LangChain, solo los fragmentadores (`langchain-text-splitters`) | Fragmentadores probados sin arrastrar el resto del marco; el flujo queda explícito en nuestro código | LangChain completo, LlamaIndex |
| Cualquier fuente de datos, sin filtrar por licencia | Uso privado y académico, nunca comercial; la licencia se anota en `sources.yaml` solo como procedencia | Limitarse a fuentes abiertas |
| Sin Dify ni plataformas RAG externas | Requisito: ingesta, embeddings y recuperación deben estar en el repositorio y ser revisables | Dify, Flowise |
| Marcadores `{{E3:ESP:2015}}` en lugar de cifras escritas por el LLM | Ninguna cifra procede del LLM: el código sustituye el valor real y la verificación rechaza cifras literales | Pedir al LLM que copie las cifras y comprobarlas después |
| Puerta de suficiencia antes de llamar al LLM | Abstención fiable y barata (0 llamadas) cuando no hay evidencia | Dejar que el LLM decida si sabe responder |
| Verificación en código y, después, comprobación semántica con el LLM (activada) | Las 10 comprobaciones en código detectan errores de forma (citas, cifras, años, base de precios); la semántica detecta afirmaciones bien citadas que la evidencia no dice. Solo se ejecuta si el código da el visto bueno y se apaga con `pipeline.semantic_check: false` | Solo código; solo el LLM |
| Caché del LLM y del reranker, y modo repetición (`llm.cache`, `retrieval.reranker.cache`, `pipeline.replay_on_failure`) | El plan gratis da unas 50 peticiones al día y devuelve 429 a menudo: la demo no puede depender de la API. Cada respuesta válida se guarda en `data/cache/` con clave tarea + modelo + `prompt_sha256` (reranker: modelo + consulta + huella de los textos). Hay tres modos y no dos, como pedía el encargo: con `read_write` lo guardado se sirve sin llamar y la repetición nunca llega a usarse; `write` llama siempre y solo repite lo guardado si la API falla. `Answer.replayed` y la traza (`origin`) lo dicen | Sin caché; otro LLM de reserva (rompe la regla de un único LLM) |
| Experimentos con `--set` y `eval/experiments.csv` | Una sola configuración; cada variante se prueba sin editar archivos y deja una fila comparable con su hash | Ramas o copias de la configuración |
| Índice en `data/index/<hash de indexing>/` | Varias configuraciones de índice conviven y se reutilizan sin reconstruir | Un único índice que se sobrescribe |
| Interfaz en HTML propio con FastAPI y Uvicorn (extra `web`) | Libertad total para enseñar evidencias, trazas, gráficos y el PDF citado; Streamlit y similares limitan lo que se puede mostrar | Streamlit, Gradio, Chainlit (descartados) |
| Conda + pip con `pyproject.toml` (hatchling) | Entorno del curso; las dependencias viven en un solo sitio | uv, poetry |

## 2. Adaptaciones respecto al encargo de la Fase 0

Decisiones del encargo que se han ajustado al implementarlas.

| Decisión | Motivo | Alternativas valoradas |
|---|---|---|
| `TabularMapping.base_years` (indicador → año base) | `IndicatorDef.base_year` es nulo y cada fuente fija su año base; sin este campo las observaciones reales no validan | Poner el año base en el catálogo |
| Europa y Asia con agregados del FMI (`components` en `territories.yaml`) | Ninguna fuente publica «Europa» ni «Asia». El FMI separa avanzadas y emergentes, que crecieron de forma muy distinta en 2022-2023; los componentes se muestran por separado, sin inventar una suma, y la nota dice qué países quedan fuera | Agregados del Banco Mundial (Europa y Asia Central incluye Rusia y Asia Central); un agregado propio con pesos elegidos por nosotros |
| Fragmentos `structured` (`indexing.chunking`) | Corta por títulos y une secciones cortas, deja cada tabla en su fragmento (partida por filas con su cabecera si pasa de 3.000 caracteres), quita líneas repetidas en muchas páginas y los `drop_patterns` de la fuente sin mover posiciones, e indexa `embed_text` = «título (año) · sección · págs.» + texto, citando solo `text`. Cada fragmento guarda años citados, método de extracción de sus páginas y caracteres reparados. Con los 29 documentos: 9.318 fragmentos (519 tablas), mediana 731 caracteres. Tamaño y cabecera se confirmarán midiendo con el banco | `recursive` (cada 1.000 caracteres, sin secciones) y `markdown_sections`, que siguen registrados para comparar |
| PDF con Docling, no Marker ni MinerU | Experimento con 50 páginas difíciles (`docs/experimentos/pdf-extractores.md`): Marker es 5 veces más rápido (0,7 frente a 3,8 s por página), pero borra sin avisar los caracteres que la fuente no mapea («1973–74» pasa a «197374») y descuadra las columnas de las tablas; MinerU (4,6 s por página) junta celdas. Docling alinea bien las tablas y deja los «�» a la vista para repararlos | Marker, si la velocidad importara más que la exactitud; MinerU 4.x descartado porque puede usar un servicio remoto |
| Caracteres «�» de los PDF reparados con reglas (`ingest.text_repair.method: rules`) | Medido en los 214 casos reales (FDIC, Grecia, Bernanke): en puntuación las reglas aciertan 5 de 6 casos típicos frente a 3 de 6 de `gemma3:4b` y 4 de 6 de `phi4-reasoning`; en los 20 casos dudosos (apóstrofo o comillas de cierre), las reglas con emparejado de comillas aciertan unos 17 y `gemma3:4b` 10. Cada sustitución conserva la longitud y queda en `Document.text_repairs` con método y modelo, así que se puede deshacer | `method: llm` con Ollama local (registrado y probado, cae a reglas si falla); repetir el OCR de esas páginas, más lento |
| Año base opcional en tasas de crecimiento real | Un nivel real no se entiende sin año base, pero una tasa de crecimiento no depende de uno único: el FMI calcula la de cada país con su año base nacional. El enunciado pide el año base «cuando proceda» | Exigirlo siempre e inventar uno para el FMI |
| `tabular_mapping` obligatorio solo en datasets `active` | Las candidatas de la Fase 1 no tienen mapeo todavía y no se deben inventar columnas | Mapeos de relleno |
| Campos añadidos: `PlanIssue.dropped`, `Evidence.chunk_id/period/dense_similarity/rerank_score`, `Trace.notes` | Saber qué subpreguntas se eliminan, guardar la similitud que usa la puerta y anotar incidencias (p. ej., vuelta al intérprete heurístico) | Deducirlo de otros campos |
| Contratos añadidos: `DraftInput`, `EvidenceForLLM`, `SemanticCheckInput`, `AnswerTemplates` y los de evaluación | Lo que se envía al LLM y el banco de preguntas también son JSON con esquema publicado en `docs/schemas/` | `dict` sueltos |
| Cabecera YAML opcional en TXT/MD/HTML (`title`, `period`, `episodes`…) | Permite fechar y etiquetar cada documento manual; si falta, se hereda la cobertura de la fuente | Una fuente por documento |
| Los territorios de `source_codes` se traducen en la ingesta | Así el agregado publicado por la fuente queda con el código del catálogo y `aggregate()` lo encuentra | Traducirlo en cada consulta |
| Filtros de texto: pasa un fragmento si su periodo se solapa, si comparte episodio o si no tiene ni periodo ni episodios | No excluir documentos sin fechar por falta de metadatos | Excluirlos siempre |
| Puerta de datos por indicador × territorio: `partial` si solo algunos pares tienen cobertura | Distinguir lo que se sabe de lo que no dentro de una misma subpregunta | Decidir por la subpregunta entera |
| `years_in_evidence_range` admite años que aparecen literalmente en un texto citado | Un texto de 1944–1971 puede mencionar 1973; repetirlo citando el texto es fiel a la fuente | Rechazarlos |
| `claim_has_citation` exige que una interpretación cite una evidencia de texto | Regla del prompt «las interpretaciones deben citar una fuente que las haga», comprobable en código | Sin comprobación |
| Sin territorio en una pregunta con cifras se usa `WLD`; «PIB» a secas se interpreta como PIB real | Respuesta útil por defecto; los dos supuestos quedan visibles en el plan | Abstenerse |
| `memoria eval` con `llm.provider: none` usa `--evidence-only`; `evidence_only` cuenta como `complete` o `partial` | El banco debe poder ejecutarse sin API | Exigir un LLM |
| Coste por pregunta: 2 llamadas en el caso normal (redactar y comprobar), 3 con intérprete LLM | Intérprete heurístico por defecto y comprobación semántica activada | — |
| Diagrama del flujo generado desde `settings.yaml` (`docs/diagramas/`, `memoria diagram`) | Muestra en su sitio cada paso opcional, encendido o apagado, y cuántas llamadas al LLM supone; no se queda desfasado | Diagrama solo a mano |
| JSON Schema con `"$comment"` como aviso de archivo generado | JSON no admite una línea de texto inicial | Archivo de aviso aparte |
| Adaptador PDF escrito contra el código de Docling 2.154 (`PdfPipelineOptions(do_ocr=True)`, `export_to_markdown(page_no=…)`), sin ejecutarlo | Docling es un extra pesado (torch) no instalado en el entorno base; su test usa `importorskip` | Instalar Docling en la Fase 0 |
| Ruff ignora `RUF001-003` (caracteres ambiguos en textos en español), `B008` (opciones de Typer) y `SIM905` | Falsos positivos para este proyecto | — |

## 3. Decisiones a validar durante el trabajo

Son el punto de partida, no la respuesta definitiva: valen hasta que una prueba diga lo contrario. Cuando una se confirma o se cambia, se edita su fila, se mueve a la sección 1 y se apunta la fila de `eval/experiments.csv` que la respalda.

### 3.1 Embeddings y almacenamiento

| Tema | Punto de partida | Qué puede fallar | Cómo se comprueba | Cuándo | Si no sirve |
|---|---|---|---|---|---|
| Modelo que genera los embeddings | `Qwen/Qwen3-Embedding-0.6B`, local con sentence-transformers en la GPU del Mac (MPS): 1.024 dimensiones, 1,2 GB. Instrucción delante de cada pregunta, nada en los pasajes, máximo 1.024 tokens, vectores normalizados. Elegido frente al 4B por tiempo (10 frente a 62 min) y memoria (3,4 frente a 12,8 GB) | Recuperación pobre cuando la pregunta es en español y el texto en inglés; indexación lenta | `retrieval_hit` del banco y tiempo de `memoria index`; `memoria eval --set indexing.embeddings.model=<otro>` | Fases 2, 4 y 6 | `multilingual-e5-large` (mejor y más lento), `BAAI/bge-m3`, o `multilingual-e5-small` si va lento |
| Dónde se guardan los embeddings | En la colección de Qdrant local, en `data/index/<hash>/qdrant/`: un punto por fragmento con su vector y la procedencia como payload (fuente, documento, página, episodios, periodo). Al lado, `bm25/` (índice léxico), `chunks.parquet` (texto de los fragmentos) y `manifest.json`. Todo fuera de git y regenerable con `memoria index` | Que ocupe demasiado o tarde en reconstruirse | Tamaño de la carpeta y tiempo de `memoria index` con todas las fuentes | Fase 3 | Modelo más pequeño; no hace falta cambiar de base de datos |
| Base de datos vectorial | Qdrant embebido (`QdrantClient(path=…)`), sin servidor | Qdrant local bloquea la carpeta para un solo proceso: la interfaz de la Fase 7 y la CLI no pueden abrirla a la vez | Abrir la interfaz y lanzar `memoria ask` en paralelo | Fase 7 | Qdrant en Docker como alternativa registrada en `vector_stores` (el resto del código no cambia) |
| Cifras | DuckDB en `data/warehouse.duckdb`, regenerado desde `data/interim/` | Ninguno previsto con este volumen | Latencia de la herramienta de datos en la traza | Fase 3 | — |

### 3.2 PDF

| Tema | Punto de partida | Qué puede fallar | Cómo se comprueba | Cuándo | Si no sirve |
|---|---|---|---|---|---|
| PDF digitalizado sin capa de texto | Docling con `do_ocr=True`: detecta las páginas o zonas que son imagen y las pasa por OCR. Sin LLM | Motor de OCR por defecto poco preciso, idioma sin configurar, columnas y notas al pie desordenadas, lentitud | Con un PDF escaneado real: revisar el Markdown página a página en `data/interim/documents/` y buscar páginas con poco texto o palabras rotas | Fase 2 | Forzar OCR de página completa, cambiar de motor (Tesseract con `spa+eng`, EasyOCR, ocrmac en macOS) o buscar una edición del documento con texto |
| Configuración del OCR | Opciones por defecto de Docling, fijadas en el código | No poder probar motores ni idiomas con `--set` | — | Fase 2, al instalar Docling y comprobar su API | Añadir una sección `ingest.pdf` (motor, idiomas, OCR forzado) a `settings.yaml` |
| Tablas dentro de un PDF | Docling las exporta como tablas Markdown dentro del texto; se pueden citar como texto, pero no son Observaciones | Que una cifra importante solo exista en una tabla de un PDF | Revisar los PDF que traen tablas con datos del anexo | Fase 3 | Pasar esa tabla a CSV a mano como fuente tabular `manual`, con su `_meta.yaml` |
| Docling en el portátil | Extra `pdf`, descarga modelos la primera vez | Instalación pesada (torch) o conversión muy lenta | Tiempo de `memoria ingest` por página | Fase 2 | Ajustar opciones de Docling; como último recurso, otro adaptador PDF registrado |

### 3.3 Recuperación y generación

| Tema | Punto de partida | Cómo se comprueba | Cuándo |
|---|---|---|---|
| Fragmentación | `recursive`, 1.000 caracteres con 200 de solapamiento | `memoria eval --set indexing.chunking.chunk_size=500` y `strategy=markdown_sections` | Fase 6 |
| Búsqueda híbrida | Top 20 denso + top 20 BM25, RRF `k = 60`, top 8 final | `retrieval_hit` con distintos `top_k` | Fases 4 y 6 |
| Idioma de los textos | Mezcla de español e inglés. La búsqueda densa (Qwen3, multilingüe) y el reranker usan la consulta en español; BM25, que no cruza idiomas, recibe además `name_en` y `synonyms_en` de los episodios e indicadores de la subpregunta y `query_en` si el intérprete es el LLM. Los términos en inglés no van a la densa para no diluir el vector | `retrieval_hit` de las preguntas cuyos textos están en inglés | Fase 4 |
| Variedad y copias | Como mucho `max_per_document` (2) fragmentos por documento entre los `top_k_final`; un candidato con coseno ≥ `dedup_similarity` (0,92) respecto a uno elegido es una copia y se anota en `Evidence.concordant`, sin enviar su texto al LLM. El mismo artículo de Wikipedia en otro idioma (`same_article` en `sources.yaml`, 38 pares escritos a mano) cuenta como un solo documento: lo que pasa del cupo se anota como concordante. No se trata cualquier fragmento de la traducción como copia, porque puede venir de otra sección del artículo | Contar en `retrieval_hit` cuántas preguntas pierden el fragmento clave al limitar por documento | Fase 4 |
| Reranker | Activado: Nemotron 3.5 Rerank 8B gratis por OpenRouter (`provider: api`), reordena los 30 primeros de la fusión. La puerta exige tres cosas a cada fragmento: puntuación ≥ `min_rerank_score` (0,08, calibrado a ojo: relevantes 0,09–0,23, dudosos 0,05–0,07), ≥ `min_rerank_ratio` (0,5) × la mejor de su subpregunta, y similitud densa ≥ `min_dense_similarity` (`require_dense_with_rerank`, doble llave). El umbral relativo evita que pasen fragmentos flojos cuando el mejor es muy bueno, y desde `strong_rerank_score` (0,11) no se aplica: en la crisis de 1973, un fragmento con 0,27 dejaba fuera otros tres con 0,12 y similitud de hasta 0,79; la doble llave, que un error del reranker baste para dejar pasar un fragmento ajeno | **Recalibrar sin eval**: (1) marcar en «Leer respuestas» de `memoria panel` las evidencias de unas 20 trazas (se guardan en `data/reviews/marks.jsonl`) como útiles o sobrantes; (2) `memoria quality` resume la puntuación del reranker y la similitud densa de cada grupo; (3) poner cada umbral entre el percentil 10 de las útiles y el 90 de las sobrantes; (4) comprobar con `--evidence-only` que las preguntas trampa siguen en `insufficient` (no gasta LLM). Alternativa local: `--set retrieval.reranker.provider=cross_encoder retrieval.reranker.model=BAAI/bge-reranker-v2-m3`, con los mismos pasos | Fase 4 |
| Umbral de la puerta | `min_dense_similarity: 0.80` provisional | Similitudes reales de preguntas con y sin respuesta en las trazas | Fase 5 |
| Intérprete | Reglas sobre el catálogo | `type_accuracy` con `--set pipeline.interpreter=llm` | Fase 4 |
| Comprobación semántica | Activada | Afirmaciones rechazadas por `semantic_support` en las trazas, revisadas a mano: ¿rechazos correctos? Latencia y coste añadidos | Fase 5 |
| Rescate de afirmaciones | Activado (`rescue_claims`): tras el reintento, lo que solo falla `semantic_support` se reescribe una vez (tarea `rewrite`) y se verifica otra vez; cuesta 2 peticiones más, solo cuando hay rechazos. Antes se eliminaba sin más y una respuesta casi correcta podía acabar en abstención | Marcas «bien/mal» de las afirmaciones con `rescued: true` en el panel: si las rescatadas salen mal escritas, se desactiva | Fase 5 |
| Series largas al LLM | `max_rows_to_llm: 15`: con más filas, al LLM van estadísticas y años clave (inicio, fin, máximo, mínimo y los de la pregunta). Reduce el prompt en series de 100+ años sin perder nada verificable: los marcadores de todos los años siguen valiendo y la tabla muestra todas las filas | Respuestas a series largas en el panel: ¿le faltan años que el lector esperaba? | Fase 5 |
| Coherencia de fechas | `dates_coherent` en código, solo con fecha de publicación (año). No usa el LLM: compara el año de la frase con el del texto más reciente citado | Rechazos de `dates_coherent` en las trazas: ¿alguno injusto (textos que anticipan una fecha sin escribirla)? | Fase 5 |
| Proveedor del LLM | `nvidia/nemotron-3.5-super-vl:free` por OpenRouter (`openai_compatible`), sin razonamiento (`reasoning_effort: disabled`). Elegido el 14-12 entre los gratis: GLM-5.3 y Gemma 4 31B daban 429, Nemotron 3 Ultra tardaba 71 s y Muse Ember agotaba los tokens razonando. Con razonamiento, 3 min por pregunta; sin él, unos 35 s y pasa la verificación | Lectura de respuestas por el equipo; el adaptador sirve para cualquier API compatible con OpenAI cambiando `llm.model` | Fase 4 |

## 4. Limitaciones conocidas

- **Sin datos reales todavía**: todo se ha probado con datos sintéticos (`tests/fixtures/`). Las fuentes de `config/sources.yaml` son candidatas sin URL.
- **Umbrales provisionales**: `min_dense_similarity: 0.58` para Qwen3-Embedding-0.6B. Con 7 preguntas con respuesta en el corpus la mejor similitud fue 0,65–0,79, y con 4 sin respuesta 0,33–0,52 (la más cercana, hiperinflación de Zimbabue, es económica pero ajena al corpus). Se recalibra al cambiar de modelo y se afina con el banco en la Fase 6; los tests usan 0,15 con `FakeEmbedder`.
- **Intérprete heurístico**: reconoce sinónimos del catálogo, años, rangos y décadas, pero no paráfrasis complejas, negaciones ni territorios fuera del catálogo salvo nombres propios tras «de/en». Detecta temas ajenos con listas de términos.
- **Agregados sin definir**: `WLD`, `EMU`, `EUU`, `EUROPE` y `ASIA` no tienen miembros ni códigos de fuente hasta la Fase 1; hasta entonces la puerta se abstiene en esas preguntas.
- **LLM y reranker gratis**: OpenRouter limita el gratis a unas 50 peticiones al día (1.000 con 10 $ de saldo) y a veces devuelve 429; se reintenta 3 veces. Para la demo conviene saldo o un modelo de pago con el mismo adaptador.
- **Reranker por API**: el enunciado excluye «las llamadas a APIs para recuperar información». El reranker no trae información nueva (puntúa fragmentos del corpus propio), pero se ejecuta al recuperar; si se considera incompatible, se vuelve al reranker local con una línea de `settings.yaml`.
- **PDF sin probar de punta a punta**: el adaptador Docling no se ha ejecutado en este entorno; el OCR usa las opciones por defecto de Docling.
- **Qdrant local** admite un solo proceso por carpeta de índice; no sirve para varios usuarios a la vez.
- **Cobertura temporal por años**: la puerta mide años con dato también en series trimestrales o mensuales.
- **Estimación de tokens** de `FakeLLM` aproximada (4 caracteres por token).
- **Recuperación medida por fuente, no por fragmento**: `source_recall` es Recall@K sobre `expected_sources`, con K = todas las evidencias recuperadas antes de la puerta. Esas fuentes son alternativas, así que un valor bajo no implica una mala respuesta. Precision@K exigiría etiquetar a mano los fragmentos relevantes.
- **Inflación solo como media anual**: las tres fuentes dan la media anual y la tabla lo avisa; no hay series mensuales para dar la interanual de diciembre de todos los países.
- **Tasas acumuladas**: no se componen tasas anuales de crecimiento; la variación acumulada se calcula a partir de niveles.
- **Conflictos**: se detectan y se muestran, pero el sistema no elige entre fuentes.
