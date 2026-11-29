# Decisiones técnicas

**Finalidad**: justificar cada decisión con su estado actual. Si una cambia, se edita su fila; no se guarda el historial aquí.
**Experimentos**: cada comparación de configuración deja una fila en `eval/experiments.csv`.

## 1. Arquitectura

| Decisión | Motivo | Alternativas valoradas |
|---|---|---|
| Un único LLM detrás de una interfaz (`llm/base.py`, registro por nombre) | El enunciado exige un solo LLM; la interfaz permite cambiar de proveedor sin tocar el flujo y probar todo con `FakeLLM` | Llamar al SDK del proveedor desde cada etapa |
| El LLM solo interpreta y redacta | Restricción del enunciado; la recuperación, las cifras y la abstención las decide el código | Agentes con herramientas de búsqueda (excluidos) |
| Intérprete heurístico por defecto; LLM opcional (`pipeline.interpreter`) | Determinista, sin coste y suficiente para el anexo; el LLM se evaluará en la Fase 4 | Siempre con LLM (una llamada más por pregunta) |
| Embeddings locales con un modelo *encoder* (`multilingual-e5-base`) | Los *encoders* están entrenados para similitud; locales, gratuitos, reproducibles y multilingües | Embeddings del propio LLM (*decoder*), API de embeddings |
| Qdrant local embebido (`QdrantClient(path=…)`) | Base vectorial real con filtros por payload, sin Docker ni servidor | Chroma, FAISS, Qdrant en Docker |
| Búsqueda híbrida: densa + BM25 (`bm25s`) con fusión RRF propia (`k = 60`) | Lo denso capta paráfrasis; BM25, nombres propios, siglas y años. RRF combina rangos sin calibrar puntuaciones | Solo densa; suma ponderada de puntuaciones |
| Reranker con cross-encoder, desactivado | Se decidirá en la Fase 4 midiendo mejora frente a latencia | Activarlo por defecto |
| DuckDB para las cifras | SQL analítico embebido sobre Parquet, reproducible y con parámetros enlazados | SQLite, pandas en memoria, Postgres |
| Docling para PDF, con OCR y sin LLM | Conserva estructura y páginas; OCR para escaneados. El enunciado prohíbe usar el LLM en la ingesta | PyMuPDF, pdfplumber, LLM multimodal |
| De LangChain, solo los fragmentadores (`langchain-text-splitters`) | Fragmentadores probados sin arrastrar el resto del marco; el flujo queda explícito en nuestro código | LangChain completo, LlamaIndex |
| Sin Dify ni plataformas RAG externas | Requisito: ingesta, embeddings y recuperación deben estar en el repositorio y ser revisables | Dify, Flowise |
| Marcadores `{{E3:ESP:2015}}` en lugar de cifras escritas por el LLM | Ninguna cifra procede del LLM: el código sustituye el valor real y la verificación rechaza cifras literales | Pedir al LLM que copie las cifras y comprobarlas después |
| Puerta de suficiencia antes de llamar al LLM | Abstención fiable y barata (0 llamadas) cuando no hay evidencia | Dejar que el LLM decida si sabe responder |
| Verificación en código; verificación semántica desactivada | Las 8 comprobaciones son deterministas. La semántica sería una tercera llamada: pendiente de confirmar con el profesor si encaja en «interpretar y redactar» | Verificación solo con el LLM |
| Experimentos con `--set` y `eval/experiments.csv` | Una sola configuración; cada variante se prueba sin editar archivos y deja una fila comparable con su hash | Ramas o copias de la configuración |
| Índice en `data/index/<hash de indexing>/` | Varias configuraciones de índice conviven y se reutilizan sin reconstruir | Un único índice que se sobrescribe |
| Conda + pip con `pyproject.toml` (hatchling) | Entorno del curso; las dependencias viven en un solo sitio | uv, poetry |

## 2. Adaptaciones respecto al encargo de la Fase 0

Decisiones del encargo que se han ajustado al implementarlas.

| Decisión | Motivo | Alternativas valoradas |
|---|---|---|
| `TabularMapping.base_years` (indicador → año base) | `IndicatorDef.base_year` es nulo y cada fuente fija su año base; sin este campo las observaciones reales no validan | Poner el año base en el catálogo |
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
| Coste por pregunta: 1 llamada en el caso normal con intérprete heurístico (2 con intérprete LLM) | Consecuencia de usar el intérprete heurístico por defecto | — |
| JSON Schema con `"$comment"` como aviso de archivo generado | JSON no admite una línea de texto inicial | Archivo de aviso aparte |
| Adaptador PDF escrito contra el código de Docling 2.154 (`PdfPipelineOptions(do_ocr=True)`, `export_to_markdown(page_no=…)`), sin ejecutarlo | Docling es un extra pesado (torch) no instalado en el entorno base; su test usa `importorskip` | Instalar Docling en la Fase 0 |
| Ruff ignora `RUF001-003` (caracteres ambiguos en textos en español), `B008` (opciones de Typer) y `SIM905` | Falsos positivos para este proyecto | — |

## 3. Limitaciones conocidas

- **Sin datos reales todavía**: todo se ha probado con datos sintéticos (`tests/fixtures/`). Las fuentes de `config/sources.yaml` son candidatas sin URL.
- **Umbrales provisionales**: `min_dense_similarity: 0.80` está pensado para e5 y se calibrará en la Fase 6; los tests usan 0,15 con `FakeEmbedder`.
- **Intérprete heurístico**: reconoce sinónimos del catálogo, años, rangos y décadas, pero no paráfrasis complejas, negaciones ni territorios fuera del catálogo salvo nombres propios tras «de/en». Detecta temas ajenos con listas de términos.
- **Agregados sin definir**: `WLD`, `EMU`, `EUU`, `EUROPE` y `ASIA` no tienen miembros ni códigos de fuente hasta la Fase 1; hasta entonces la puerta se abstiene en esas preguntas.
- **Sin proveedor de LLM real**: solo `FakeLLM`; el proveedor se elige al final de la Fase 2.
- **PDF sin probar de punta a punta**: el adaptador Docling no se ha ejecutado en este entorno.
- **Qdrant local** admite un solo proceso por carpeta de índice; no sirve para varios usuarios a la vez.
- **Cobertura temporal por años**: la puerta mide años con dato también en series trimestrales o mensuales.
- **Estimación de tokens** de `FakeLLM` aproximada (4 caracteres por token).
- **Conflictos**: se detectan y se muestran, pero el sistema no elige entre fuentes.
