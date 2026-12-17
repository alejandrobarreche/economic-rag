# Prompt: mejoras antes de la demo (sesión nueva)

**Finalidad**: encargo completo para una sesión nueva de Claude Code. Recoge lo que se puede hacer en código, lo que no y por qué, y lo que depende del equipo.
**Escrito**: 14-12-2026. Es un documento histórico: el estado actual está en [`plan.md`](plan.md) y la cuota de OpenRouter es ya de 1.000 peticiones al día.
**Cómo se usa**: copia desde «Contexto» hasta el final como primer mensaje de la sesión.

---

## Contexto

Trabajas en «Memoria económica» (este repositorio). Antes de nada lee `CLAUDE.md`, `docs/plan.md` (sección «Mejoras por incorporar») y `docs/flujo-respuesta.md`; este último es obligatorio antes de tocar `src/memoria/pipeline/`.

Estado a 14-12:

- **Flujo completo funcionando** con LLM real: `memoria ask "…"` interpreta (heurístico), recupera (denso + BM25 + RRF + reranker), pasa la puerta, redacta, verifica (código + comprobación semántica) y ensambla.
- **LLM**: `nvidia/nemotron-3.5-super-vl:free` por OpenRouter, proveedor `openai_compatible` (`src/memoria/llm/openai_compatible.py`), sin razonamiento (`llm.reasoning_effort: disabled`; con razonamiento tarda 3 min por pregunta). Clave y URL en `.env` (`LLM_API_KEY`, `LLM_BASE_URL`).
- **Reranker**: `nvidia/nemotron-3.5-rerank-8b:free` por OpenRouter (`retrieval.reranker.provider: api`, `src/memoria/pipeline/rerank.py`), reordena los 30 primeros de la fusión. Sus puntuaciones van de 0,05 a 0,23; umbral `gate.min_rerank_score: 0.08` calibrado a ojo con 3 preguntas.
- **Prompts**: `config/prompts/system.md` (contexto común, va delante de toda llamada), `draft.md` (reglas, estilo y un ejemplo de forma sobre un tema inventado; con un ejemplo real el modelo lo copiaba), `semantic_check.md` e `interpret.md`. `load_system_prompt()` en `config.py` los combina.
- **El LLM recibe** cada marcador con su vista previa (`EvidenceForLLM.markers: dict`). La traza guarda el prompt completo (`pipeline.save_prompts`).
- **Ensamblado**: un párrafo por sección, citas antes del punto y unidad larga de porcentaje solo la primera vez por frase.
- **Tests**: 211 en verde; los clientes HTTP se prueban con `httpx.MockTransport`.

## Reglas para esta sesión

1. **No ejecutes `memoria eval`** ni crees filas en `eval/experiments.csv`: el equipo evalúa leyendo respuestas.
2. **Cuota**: el plan gratuito de OpenRouter da unas 50 peticiones al día y una pregunta gasta de 3 a 5 (reranker, redacción, comprobación y reintentos). Prueba con el LLM real como máximo 5 preguntas en toda la sesión y apunta cuántas peticiones gastas. Consulta lo que queda con `GET {LLM_BASE_URL}/key`, sin imprimir la clave. Todo lo demás se prueba con `FakeLLM`, `FakeEmbedder` y `MockTransport`.
3. **Commits**: uno por cambio lógico, Conventional Commits, `ruff check . && pytest` en verde antes de cada uno y **sin ninguna línea de coautoría de IA**. No hagas push sin preguntar.
4. **Sin dependencias nuevas** sin preguntar (`openpyxl`, `httpx`, `duckdb` y `pandas` ya están).
5. Tras cambiar un contrato, un catálogo o `settings.yaml`, ejecuta `memoria docs`.
6. Toda alternativa nueva es una clase registrada en `memoria.registry` o una clave de `settings.yaml`, nunca un `if` escondido. Nada de umbrales ni rutas en el código.
7. Al terminar cada bloque, marca o añade su fila en «Mejoras por incorporar» de `docs/plan.md` y anota en `docs/decisiones.md` lo que cambie una decisión.
8. Si algo de esta lista resulta no tener sentido al ver el código, dilo y propón otra cosa en vez de forzarlo.

## Qué hacer, por orden

Cada tarea dice qué hacer y cuándo está hecha. Si el tiempo no da, para al final de un bloque, nunca a medias.

### Bloque A · Entregable y seguridad de la demo

**A1. Exportar a Excel** (`memoria export`)
- Comando `memoria export --traces <archivos o carpeta> --out <xlsx>` que escribe una fila por respuesta: número, pregunta, estado (`complete`, `partial`, `insufficient`), texto de la respuesta (Markdown sin tablas), lo que no se puede afirmar, referencias (por cita: id, título, editor, páginas o serie, URL y fecha de descarga) e id de traza. Las de abstención llevan la frase exacta de `ABSTENTION_MESSAGE`.
- La plantilla del profesor aún no existe. Separa el mapeo de columnas en `config/export.yaml` para poder adaptarlo cuando llegue sin tocar código.
- Lee las trazas con el contrato `Trace`; no reconstruyas nada a mano.
- **Hecha cuando**: un test con trazas sintéticas genera el xlsx con `openpyxl` y comprueba las celdas, incluida una abstención.

**A2. Caché de LLM y reranker, y modo repetición**
- Guarda en `data/cache/llm/<sha256>.json` cada respuesta válida del LLM, con la clave `prompt_sha256` + modelo + tarea, y en `data/cache/rerank/` las puntuaciones del reranker (clave: modelo + consulta + hash de los textos).
- `llm.cache: read_write | off` y `retrieval.reranker.cache` en `settings.yaml`.
- Modo repetición (`pipeline.replay_on_failure: true`): si el LLM o el reranker fallan (429, red, timeout) y hay respuesta guardada para esa misma entrada, se usa. La traza lo anota y `Answer` lo dice con un campo nuevo (por ejemplo `replayed: true`), que el CLI muestra.
- Sin respuesta guardada, el comportamiento actual no cambia: error claro y `--evidence-only` como plan B.
- **Hecha cuando**: hay tests de acierto de caché, de fallo con repetición y de fallo sin caché; y `memoria ask` repetido no gasta peticiones (compruébalo con 1 pregunta real).

**A3. Precarga de modelos**
- La primera pregunta tarda unos 20 s en recuperar porque carga el modelo de embeddings. Añade `memoria warmup` y una función `warm_up(settings)` que cargue el índice, el embedder y el reranker local si lo hay. La reutilizará la interfaz al arrancar.
- **Hecha cuando**: tras `warm_up`, `retrieve` de la primera pregunta no incluye la carga (mídelo en la traza).

### Bloque B · Recuperación

**B1. Búsquedas bilingües**
- `config/episodes.yaml` e `indicators.yaml` no tienen nada en inglés. Añade `name_en` y `synonyms_en` (contratos de catálogo, `memoria check` y documentos generados) a los episodios e indicadores. Escríbelos tú: son traducciones de nombres conocidos, no datos.
- `text_query()` en `retrieve.py` añade los términos en inglés de los episodios de la subpregunta, para que BM25 encuentre los textos en inglés.
- Con `pipeline.interpreter: llm`, el `QueryPlan` puede traer además una consulta en inglés por subpregunta (campo opcional nuevo). Sigue siendo «interpretar la pregunta», que el enunciado permite.
- **Hecha cuando**: un test con fixtures muestra que una pregunta en español recupera un fragmento en inglés que antes no salía.

**B2. Variedad y duplicados entre idiomas**
- Máximo de fragmentos por documento entre los `top_k_final` (`retrieval.max_per_document`, por ejemplo 2).
- Quitar casi duplicados: si dos candidatos tienen similitud coseno de embeddings ≥ `retrieval.dedup_similarity` (por ejemplo 0,92) o son el mismo artículo de Wikipedia en otro idioma, se queda el mejor y el otro se anota como fuente concordante (campo opcional en `Evidence`, sin enviar su texto al LLM).
- **Hecha cuando**: hay tests de los dos filtros y, en «¿Qué se acordó en Bretton Woods?», salen al menos 3 documentos distintos.

**B3. Puerta del reranker más robusta**
- Umbral relativo: además de `min_rerank_score`, el fragmento debe llegar a `gate.min_rerank_ratio` (por ejemplo 0,5) de la mejor puntuación de su subpregunta.
- Doble llave: `gate.require_dense_with_rerank: true` exige también `min_dense_similarity` aunque haya reranker. Hoy la puntuación del reranker sustituye a la densa.
- Documenta en `decisiones.md` cómo se recalibra sin eval: puntuaciones de las trazas y marcas de lectura (ver D3).
- **Hecha cuando**: hay tests de la puerta con las tres combinaciones y las preguntas trampa del banco siguen en `insufficient` con `--evidence-only`. Esto último no gasta LLM, solo una llamada al reranker por pregunta de texto: cuéntalas.

**B4. Fragmentos vecinos**
- `chunk_id` es `<doc_id>:<n>`. Para las `retrieval.neighbor_top_n` mejores evidencias de texto (por ejemplo 3), adjunta el fragmento anterior y el siguiente del mismo documento como `context_before` y `context_after` en `EvidenceForLLM`.
- Se citan como parte de la misma evidencia; la comprobación semántica también los recibe.
- **Hecha cuando**: hay un test con fixtures y el prompt de `draft.md` explica qué son esos campos.

### Bloque C · Lo que recibe el LLM y cómo se le explica

**C1. Ficha de cada evidencia**
- Añade a `sources.yaml` un campo `category` (`encyclopedia`, `central_bank`, `international_org`, `government`, `academic`, `statistics`, `classic`, `press`, `other`) y rellénalo en las 62 fuentes. Es un enum en el contrato y `memoria check` lo valida.
- `EvidenceForLLM` lleva también `category`, el año de publicación (`Document.published`), el idioma original (`Chunk.language`), `section_path` y las páginas.
- `draft.md`: atribuir con naturalidad («según un informe del BPI de 1998…») y matizar cuando la única fuente es una enciclopedia.
- **Hecha cuando**: los tests de `build_draft_input` comprueban los campos y `docs/schemas/` está regenerado.

**C2. Qué va en cada sección e instrucciones por tipo de pregunta**
- `answer_templates.yaml`: cada sección lleva `guidance` (qué contiene, qué no y qué hacer si no hay evidencia) y cada plantilla `type_guidance`:
  - comparativa: estructura paralela con los mismos ejes por episodio y cierre de semejanzas y diferencias;
  - cuantitativa: tendencia, punto de inflexión y fuentes;
  - mixta: primero el dato y luego la explicación;
  - agregada: qué territorios incluye y con qué método.
- `TemplateSection` y `DraftInput` los transportan. `draft.md` remite a ellos en vez de repetirlos.
- **Hecha cuando**: hay tests y `memoria docs` está regenerado.

**C3. Inventario del corpus en el contexto común**
- `system.md` tiene un hueco (por ejemplo `{corpus_inventory}`) que el código rellena desde `sources.yaml` y la cobertura: tipos de fuente, número de documentos y series, periodos y territorios principales. Máximo unas 15 líneas.
- Sirve para que el LLM diga «las fuentes incorporadas no incluyen…» con conocimiento de causa.
- **Hecha cuando**: un test comprueba que no quedan huecos sin rellenar en ningún prompt.

**C4. Glosario inglés–español**
- `config/glossary.yaml` con unos 60 términos de economía (*quantitative easing* → «expansión cuantitativa», *bailout* → «rescate», *peg* → «paridad fija», *sovereign debt* → «deuda soberana»…), validado por un contrato.
- Al redactar, solo se añaden al prompt los términos que aparecen en las evidencias enviadas.
- **Hecha cuando**: hay un test de selección de términos.

**C5. Grados de certeza y frases repetidas**
- `draft.md`: tres fórmulas fijas según el respaldo: «las fuentes coinciden en…» (varias), «según X…» (una) y «X sostiene que…» (interpretación de un autor). Añade también una regla breve de concordancia gramatical.
- Comprobación nueva en `verify.py`: una afirmación que solo repite marcadores ya usados en otra frase de la misma sección falla con el detalle «repite datos de cN». Así se evita decir el inicio y el final dos veces, que pasó con la pregunta del paro.
- **Hecha cuando**: hay un test de la comprobación nueva.

**C6. Menos filas, más estadísticas**
- Si una evidencia de datos tiene más de `pipeline.max_rows_to_llm` filas (por ejemplo 15), al LLM van las estadísticas y solo los años de inicio, fin, máximo y mínimo, más los que pida la pregunta. Los marcadores de todos los años siguen siendo válidos en la verificación, y la tabla de la respuesta muestra todas las filas.
- **Hecha cuando**: un test comprueba que `DraftInput` se recorta y que la verificación sigue aceptando marcadores de años no enviados.

### Bloque D · Verificación y redacción

**D1. Rescatar afirmaciones en vez de borrarlas**
- Hoy, si una afirmación no pasa la comprobación semántica tras los reintentos, se elimina. Añade un paso que pide al LLM reescribir solo esas frases, limitándolas a lo que dice su evidencia (tarea `rewrite` y prompt `config/prompts/rewrite.md`). Se vuelven a verificar; si fallan, se eliminan como ahora.
- `partial` hoy pasa sin marca: guárdalo en la afirmación (campo opcional) para que la interfaz pueda señalarlo.
- **Hecha cuando**: hay tests con `FakeLLM` de los dos caminos (rescatada y eliminada).

**D2. Coherencia de fechas**
- Comprobación en código: una afirmación no puede apoyarse solo en evidencias de texto publicadas antes de un año que la frase menciona (por ejemplo, un texto de 1998 citado para hablar de 2008). Usa `Document.published` (solo el año es fiable). Sin fecha, no se comprueba.
- **Hecha cuando**: hay un test de la comprobación.

**D3. Marcas de lectura en el panel de calidad**
- En `memoria panel`, al ver una traza, poder marcar cada evidencia como útil o sobrante y cada afirmación como bien o mal redactada, con una nota. Se guarda en `data/reviews/` con contrato propio.
- Un informe en `memoria quality` resume las puntuaciones del reranker y la similitud densa de las evidencias útiles frente a las sobrantes, para calibrar los umbrales.
- **Hecha cuando**: hay tests del guardado y del resumen.

**D4. Intérprete: territorios desconocidos**
- «¿Cuál fue el PIB de la Atlántida en 1950?» se interpreta como «Mundo». La abstención es correcta, pero el motivo no. Un nombre propio que no está en el catálogo debe quedar como territorio desconocido, y el motivo debe decir «la Atlántida no está entre los territorios disponibles».
- **Hecha cuando**: hay un test en `test_interpret.py`.

### Bloque E · Si sobra tiempo

- **E1. Preguntas sugeridas**: al final de cada respuesta, 2 o 3 preguntas que el corpus sí puede contestar, generadas por código desde la cobertura y los episodios relacionados, sin LLM.
- **E2. Preguntas de seguimiento**: `memoria ask --follow <trace_id> "¿y en Francia?"` combina la pregunta nueva con el plan anterior (territorio, periodo, indicador) antes de interpretar. Sin memoria en el LLM.
- **E3. Respuesta en inglés**: campo `language` del plan y una línea en el prompt. La frase de abstención sigue en español, porque la pide el enunciado.

## Lo que NO hay que hacer en esta sesión, y por qué

| Idea | Por qué no |
|---|---|
| Gráficos, cronología, color por nivel de respaldo, resaltar la frase citada | Van con la interfaz (fase 7); se decidió dejarlos para entonces. Deja los datos listos (D1 guarda `partial`), no la presentación |
| Herramientas de llamada a funciones o un bucle de agente para el LLM | El enunciado limita el LLM a interpretar y redactar; un agente es justo lo que hay que poder negar ante el profesor |
| Pasar a otro modelo de LLM si el gratis da 429 | Rompe la regla de un único LLM. El plan B es la caché (A2) o `--evidence-only` |
| Usar el LLM como juez de calidad o lanzar `memoria eval` | El equipo evalúa leyendo; el eval se hará más adelante |
| Embeddings por API, cambiar `chunk_size` o reindexar | Sin eval no hay forma de saber si mejora, y reindexar lleva tiempo |
| Ingerir `bis_annual_reports_historical` | Son PDF escaneados cuyo OCR tarda horas; la decisión es del equipo |
| Cambiar el modelo del LLM o del reranker | Elegidos el 14-12; cualquier cambio lo decide el equipo tras leer respuestas |

## Lo que depende del equipo (no lo resuelvas tú; recuérdalo al final)

- **Saldo en OpenRouter** (10 $ suben el límite a 1.000 peticiones al día; los modelos `:free` siguen sin cobrar): casi imprescindible para la demo.
- **Confirmar con el profesor** si el reranker por API cuenta como «llamada a APIs para recuperar información». Si no se permite: `retrieval.reranker.provider: cross_encoder` con `BAAI/bge-reranker-v2-m3` y recalibrar el umbral.
- **La plantilla Excel del profesor**, para ajustar `config/export.yaml` (A1).
- **Leer las respuestas** y marcar evidencias y frases en el panel (D3) para recalibrar los umbrales.
- **Elegir las 5 preguntas de la demo** y lanzarlas con la caché activada antes del ensayo, para que el modo repetición tenga respuestas.
- **Autorizar el push.**

## Cómo terminar

Al acabar, resume en una tabla qué tareas quedaron hechas, cuáles no y por qué. Incluye cuántas peticiones a OpenRouter se gastaron y las preguntas reales que probaste, con la ruta de su traza.
