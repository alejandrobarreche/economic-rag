# Plan de trabajo · Memoria económica

**Finalidad**: llevar el proyecto de un repositorio vacío a la demo en directo sin perder de vista qué está hecho y qué falta.
**Cómo se usa**: cada fase tiene objetivo, tareas y una condición de «terminada». Una fase no empieza hasta cerrar la anterior, salvo las tareas marcadas como paralelas.
**Stack técnico razonado**: `docs/stack.md`.
**Fechas**: demo prevista hacia el 20-12-2026. Las fechas de la tabla son objetivos; si una fase se retrasa, se recorta la Fase 7 antes que las fases 2 y 5.
**Dónde vive**: `docs/plan.md`. Se actualiza al cerrar cada fase marcando la casilla; no se reescribe la historia.

## Resumen

| Fase | Objetivo | Terminada cuando | Fechas | Hecho |
|---|---|---|---|---|
| 0 · Cimientos | Arquitectura completa con datos sintéticos | `pytest` en verde y `memoria ask` funciona con `FakeLLM` | — | [x] |
| 1 · Fuentes | Elegir y descargar las fuentes reales | Cada episodio e indicador del anexo tiene fuente activa | 29-11 | [x] |
| 2 · Recorrido mínimo real | Validar la arquitectura con datos reales | Una pregunta cualitativa y otra cuantitativa devuelven las evidencias correctas | 29-11 | [x] |
| 3 · Ingesta completa | Todas las fuentes en formato estándar | `memoria build` reconstruye todo y `memoria coverage` no tiene huecos inesperados | 29-11 | [x] |
| 4 · Recuperación | Recuperar bien texto y datos | Las métricas de recuperación del banco superan el umbral fijado | 09-12 a 11-12 | [x] `retrieval_hit` de 1,0 en los cuatro bancos |
| 5 · Generación con verificación | Respuestas citadas y abstención fiable | Todas las preguntas trampa devuelven el estado esperado | 12-12 a 14-12 | [ ] Construida; 2 trampas no dan el estado esperado: V3_04 se responde y X077 se abstiene del todo |
| 6 · Evaluación e iteración | Decisiones respaldadas por datos | Cada decisión final tiene su fila en `eval/experiments.csv` | 15-12 | [ ] 36 ejecuciones; sin fila propia el reranker local, los embeddings ni el tamaño de fragmento |
| 7 · Interfaz | Chat para la demo | Se pregunta y se ven las evidencias de cada respuesta | 16-12 a 17-12 | [ ] Botín funciona; falta probarlo con una persona ajena |
| 8 · Entregables y ensayo | Todo listo para entregar | Ensayo con 5 preguntas no preparadas sin fallos | 18-12 a 20-12 | [ ] Ver «Qué falta para la demo» |

## Estado a 17-12

El sistema funciona de principio a fin. Falta la Fase 8: ensayar, preparar la presentación y completar los entregables.

| Banco | Estado correcto | Ejecución | Fallos |
|---|---:|---|---|
| Principal | 17/18 | `20261217-163928-6044e4` | anexo_05 (parcial en vez de completa) |
| v2 | 28/30 | `20261217-165111-b797c8` | X061 (parcial en vez de completa) y X077 (trampa: se abstiene en vez de responder en parte) |
| v3 | 20/21 | `20261217-165729-e773db` | V3_04 (trampa que se responde); V3_21 queda fuera por el HTTP 422 del reranker |
| Guía docente | 7/7 | `20261217-170049-a4fcf5` | — |

- **Corpus**: 66 fuentes activas, 559 documentos, 122.591 fragmentos y 44.237 observaciones. El índice y el almacén locales están al día: no hace falta `memoria build`.
- **Prompts**: congelados desde `5f33bf5`.
- **API**: OpenRouter con saldo, 1.000 peticiones al día. Una pregunta gasta de 3 a 5 y los tres bancos, unas 110–150 llamadas al LLM: hay margen para evaluar y ensayar el mismo día.
- **Latencia**: la redacción tiene una mediana de 21–29 s por pregunta.
- **Mediciones**: `eval/experiments.csv` y [`experimentos/mejoras-14-12.md`](experimentos/mejoras-14-12.md).

### Qué falta para la demo

| # | Qué | Hecha cuando | Hecho |
|---|---|---|---|
| 1 | Ensayo con 5 preguntas no preparadas en Botín | Sin fallos; tiempos y respuestas anotados | [ ] |
| 2 | Ensayo del plan B con la API caída | Botín responde con «Solo fuentes» o con el respaldo sin LLM | [ ] |
| 3 | Una persona ajena usa Botín | Entiende de dónde sale cada afirmación (cierra la Fase 7) | [ ] |
| 4 | Presentación de 5 minutos: arquitectura, fuentes, recuperación y trazabilidad | Preparada y cronometrada | [ ] |
| 5 | Plantilla Excel del profesor | Columnas de `config/export.yaml` adaptadas y exportación de prueba con 5 respuestas | [ ] |
| 6 | Instalación desde cero siguiendo `README.md` | `memoria ask` responde en un entorno nuevo | [ ] |
| 7 | Preguntar al profesor si admite el reranker por API | Respuesta anotada en «Decisiones pendientes» | [ ] |

### Fallos conocidos de redacción y recuperación

No bloquean la demo. Los prompts están congelados: solo se tocan si el ensayo muestra que molestan.

- **Episodios cercanos**: un pasaje de 2008 puede acabar atribuido a la crisis del euro.
- **Huecos** (anexo_03): que falta la política fiscal de 1929 solo se dice en la síntesis, no en «Lo que no puedo afirmar».
- **Enumeraciones de años** (X048, X049, X051): el LLM las repite en el reintento y se pierden 2 o 3 frases; los datos siguen en la tabla.
- **Códigos de fuente en el texto** (anexo_08): «eurostat: EA21, wb_wdi: EMU». `no_internal_names` no lo rechaza porque son ids de fuente, no campos.
- **Frase rescatada sin sentido** (X069): «8,4 % (IAPC, media anual)» suelto en las notas.

## Decisiones tomadas

Son el estado actual. Si alguna cambia, se edita esta tabla y desaparece la anterior.

| Tema | Decisión |
|---|---|
| Plataforma | Todo en código propio, sin Dify ni plataformas RAG externas |
| Lenguaje y entorno | Python 3.12 en el entorno conda `economic-rag`, instalado con `pip install -e`; CLI `memoria` con Typer |
| Formatos estándar | Dos salidas de la ingesta: **Documento** (texto) y **Observación** (dato en formato largo) |
| Datos numéricos | DuckDB; las cifras salen siempre de plantillas SQL, nunca del LLM |
| Texto | Fragmentación `structured` (por secciones, con cabecera de contexto y tablas enteras), embeddings locales, Qdrant local y BM25 combinados con RRF |
| Embeddings | Locales con sentence-transformers: `Qwen/Qwen3-Embedding-0.6B` (medido frente al 4B; se confirma con el banco en la Fase 4) |
| PDF | Docling, con OCR para escaneados; comparado con Marker y MinerU en `docs/experimentos/pdf-extractores.md` |
| LLM | Uno solo, detrás de una interfaz; redacta, hace la comprobación semántica e interpreta solo con `pipeline.interpreter: llm` |
| Cifras en la respuesta | El LLM escribe marcadores `{{E3:ESP:2015}}` y el código pone el valor real |
| Abstención | La decide el código antes y después del LLM; frase exacta: «No dispongo de evidencia suficiente para responder» |
| Cambios de configuración | Un solo `config/settings.yaml`; cada índice se guarda con el hash de su configuración |
| Experimentos | Con `--set clave=valor`, sin ramas; las ramas `exp/…` solo cuando cambia el código |
| Verificación | Comprobaciones en código (lista en `docs/flujo-respuesta.md`) y, después, comprobación semántica con el LLM (activada; se apaga con `pipeline.semantic_check: false`) |
| Licencias | Uso privado y no comercial: vale cualquier dato obtenido; la licencia se anota solo como procedencia |
| Interfaz | Botín (`memoria web`): HTML propio con FastAPI; sin Streamlit, Gradio ni Chainlit. Detalle en `docs/stack.md` §12 |
| Europa y Asia | Agregados del FMI (WEO), mostrados por separado: Europa = zona euro + Europa emergente y en desarrollo; Asia = Asia emergente y en desarrollo. La respuesta dice qué queda fuera |
| Fuentes por API | Se descargan durante la ingesta con `memoria fetch`, guardando URL y fecha; nunca al responder |
| LLM | `nvidia/nemotron-3.5-super-vl:free` por OpenRouter con el proveedor `openai_compatible`, sin razonamiento; clave y URL en `.env` |
| Reranker | `nvidia/nemotron-3.5-rerank-8b:free` por OpenRouter (`provider: api`), activado; la alternativa local `cross_encoder` queda registrada |

## Decisiones pendientes

| Decisión | Se cierra en | Criterio |
|---|---|---|
| OCR con modelo de visión en la ingesta | Respuesta del profesor | Se permite de forma provisional si cada página queda marcada con su método de extracción, para poder retirarla |
| Reranker por API | Respuesta del profesor | El enunciado excluye las APIs «para recuperar información». Si no lo admite: `retrieval.reranker.provider: cross_encoder`, recalibrar `min_rerank_score` y repetir los bancos |

## Mejoras por incorporar

Salen de la revisión del estado (07-12), del informe `memoria quality` y de la guía de RAG agéntico de Cohere. Las que siguen en [ ] no se hacen antes de la demo y figuran en «Limitaciones conocidas» de `docs/decisiones.md`. Cada mejora se valida con `memoria eval` frente a la fila anterior de `eval/experiments.csv`.

**Prioridad**: alta = antes de la demo; media = si da tiempo; baja = después o se documenta como limitación.

| Mejora | Qué se hace | Fase | Prioridad | Hecha cuando | Hecho |
|---|---|---|---|---|---|
| LLM real | Proveedor compatible con la API de OpenAI (`base_url`, `model`, `api_key_env`) registrado en `memoria.registry`; sirve para NVIDIA, OpenRouter, DeepInfra, Ollama y los demás | 2 | Alta | `memoria ask` redacta una respuesta con un LLM real | [x] |
| JSON fiable | Salida estructurada del proveedor si la tiene; si no, validar contra `Draft` y reintentar una vez con el error | 2 | Alta | Ninguna pregunta del banco falla por JSON mal formado | [x] |
| Línea base | Primera ejecución de `memoria eval` con el banco completo | 4 | Alta | Hay una fila en `eval/experiments.csv` | [x] |
| Consultas bilingües | `name_en` y `synonyms_en` en episodios e indicadores; `text_query(english=True)` los añade a la consulta de BM25, con `query_en` del intérprete LLM si lo hay | 4 | Alta | Test: una pregunta en español recupera un fragmento en inglés que BM25 no encontraba. Pendiente: `retrieval_hit` frente a la línea base | [x] |
| Variedad de evidencias | `retrieval.max_per_document` (2) y `retrieval.dedup_similarity` (0,92): las copias y el mismo artículo de Wikipedia en otro idioma (`same_article`) se anotan como fuentes concordantes | 4 | Alta | En «¿Qué se acordó en Bretton Woods?» salen 6 documentos distintos (antes 5). Pendiente: `retrieval_hit` no baja | [x] |
| Puerta del reranker robusta | Umbral relativo (`gate.min_rerank_ratio`) y doble llave (`gate.require_dense_with_rerank`); recalibración con las marcas de lectura (ver `decisiones.md` §3.3) | 4 | Alta | Tests de las tres combinaciones; las 8 trampas siguen en `insufficient` con `--evidence-only` (1 llamada al reranker) | [x] |
| Fragmentos vecinos | Las `retrieval.neighbor_top_n` (3) mejores evidencias de texto de cada subpregunta llevan el fragmento anterior y el siguiente (`context_before`, `context_after`), que se citan como la misma evidencia y también los ven la verificación y la comprobación semántica | 5 | Alta | Test con fixtures; `draft.md` explica los campos | [x] |
| Ficha de cada evidencia | `category` en las 62 fuentes (enum validado por `memoria check`); el LLM recibe tipo de editor, año de publicación, idioma, sección y páginas, y `draft.md` le pide atribuir y matizar las enciclopedias | 5 | Alta | Tests de `build_draft_input`; `docs/schemas/` regenerado. 153 de 552 documentos tienen fecha | [x] |
| Guía por sección y por tipo | Cada sección de `answer_templates.yaml` lleva `guidance` y cada plantilla `type_guidance` (comparativa paralela, cuantitativa con tendencia e inflexión, mixta con el dato primero, agregada con miembros y método); llegan al LLM en `DraftInput` | 5 | Alta | Tests; `memoria docs` regenerado | [x] |
| Inventario del corpus | `system.md` lleva el hueco `{corpus_inventory}`, que `inventory.py` rellena desde `sources.yaml` y el almacén (tipos de fuente, documentos por idioma, episodios con textos, series, años, territorios e indicadores; 8 líneas) | 5 | Alta | Test: ningún prompt queda con huecos sin rellenar | [x] |
| Glosario inglés–español | `config/glossary.yaml` (81 términos, contrato `Glossary`); al redactar, `DraftInput.glossary` lleva solo los que aparecen en las evidencias enviadas | 5 | Media | Test de selección de términos | [x] |
| Certeza y datos repetidos | `draft.md`: tres fórmulas fijas de certeza («las fuentes coinciden…», «según X…», «X sostiene…») y concordancia; nueva comprobación `no_repeated_data` («repite datos de cN») | 5 | Alta | Test de la comprobación nueva | [x] |
| Menos filas al LLM | Con más de `pipeline.max_rows_to_llm` (15) filas, al LLM van las estadísticas y los años de inicio, fin, máximo, mínimo y los que nombra la pregunta (`rows_omitted`); la verificación y la tabla usan todas | 5 | Media | Test: `DraftInput` recortado y marcadores de años no enviados aceptados | [x] |
| Rescatar afirmaciones | Lo que solo falla la comprobación semántica tras los reintentos se reescribe (tarea `rewrite`, `rewrite.md`) y se verifica otra vez; si falla, se elimina. `Claim.support` guarda `partial` y `Claim.rescued` la reescritura | 5 | Alta | Tests con `FakeLLM` de los dos caminos | [x] |
| Coherencia de fechas | Comprobación `dates_coherent`: una afirmación no puede apoyarse solo en textos publicados antes de un año que menciona (salvo que el texto lo escriba); sin fecha no se comprueba | 5 | Media | Test de la comprobación | [x] |
| Marcas de lectura | Pestaña «Leer respuestas» de `memoria panel`: evidencia útil o sobrante y afirmación bien o mal escrita, con nota, en `data/reviews/marks.jsonl` (`ReadingMark`); `memoria quality` resume reranker y similitud densa de útiles frente a sobrantes | 6 | Alta | Tests de guardado, API y resumen | [x] |
| Territorio desconocido con artículo | «el PIB de la Atlántida» ya no cae en «Mundo»: el intérprete reconoce nombres propios con artículo fuera de los catálogos y la validación responde «la Atlántida no está entre los territorios disponibles» | 5 | Media | Test en `test_interpret.py`; el banco no cambia | [x] |
| Preguntas sugeridas | `memoria suggest`: cualitativas de los episodios con más textos, cuantitativas de las series más largas y mixtas de los hechos con datos; solo las que el intérprete y la validación dan por respondibles, sin LLM. `article_es` en el catálogo para los nombres que la regla de artículos no acierta | 7 | Baja | Tests de artículos, contracciones y respondibilidad | [x] |
| Preguntas de seguimiento | `memoria ask --follow <traza>`: lo que la pregunta nueva no dice (indicador o episodio, territorio, periodo) se hereda del plan anterior y se añade entre paréntesis, sin LLM; la traza guarda `follows` y `resolved_question` | 7 | Baja | Tests de herencia y del plan resultante | [x] |
| Respuesta en inglés | `pipeline.answer_language: en` (o `--set`): el LLM redacta afirmaciones y lagunas en inglés (`DraftInput.language`, línea en `draft.md`); la abstención sigue en español. **Limitación**: títulos de sección, tablas, unidades y formato de números siguen en español, y `price_basis_consistent` solo reconoce las expresiones españolas («a precios constantes»); para una respuesta íntegra en inglés harían falta plantillas y ensamblado bilingües | 7 | Baja | Test: `language` llega al LLM y la abstención no cambia | [x] |
| Segundo intento antes de abstenerse | Si una búsqueda de texto no pasa la puerta, se repite sin filtro de episodio o con el periodo ampliado | 5 | Alta | Más respuestas `complete` y todas las preguntas trampa siguen en `insufficient` | [ ] |
| Fragmentos repetidos y muy cortos | Quitar los fragmentos duplicados (4.503 a 17-12) y unir los de menos de 120 caracteres (3.158) al fragmento vecino | 4 | Media | `memoria quality` no los marca | [ ] |
| Reranker local | Probar `bge-reranker-v2-m3` y `Qwen3-Reranker-0.6B` y recalibrar `min_rerank_score` | 4 | Media | Fila en `experiments.csv` con y sin reranker | [ ] |
| De datos a texto | Una subpregunta cuantitativa sin observaciones busca la cifra en los textos (la verificación ya admite cifras literales citadas) | 5 | Media | Una pregunta con cifras fuera de las series se responde con cita de texto | [x] |
| Fragmentos más grandes | Experimento con unos 2.400 caracteres (unas 400 palabras, lo que recomienda Cohere) | 6 | Media | `memoria eval --set indexing.chunking.chunk_size=2400` comparado con la línea base | [ ] |
| Frase de apoyo por afirmación | Cada afirmación guarda la frase de la evidencia que la respalda, para resaltarla en la interfaz | 7 | Media | La interfaz resalta la frase al pulsar una cita | [ ] |
| Latencia de la demo | `warm_up(settings)` y `memoria warmup` precargan índice, embedder y reranker local; la interfaz lo llamará al arrancar | 7 | Media | La primera pregunta tarda lo mismo que las siguientes: `retrieve` pasa de 14,0 s a 1,7 s tras `warm_up` (14-12) | [x] |
| Excel de entrega | `memoria export --traces … --out …`: una fila por respuesta; columnas en `config/export.yaml` para adaptarlas a la plantilla del profesor | 7 | Alta | Test con trazas sintéticas, abstención incluida | [x] |
| Caché y modo repetición | Respuestas válidas del LLM y del reranker en `data/cache/`; si la API falla, se repite la guardada y `Answer.replayed` lo dice | 7 | Alta | `memoria ask` repetido no gasta peticiones (comprobado: 3 → 0) | [x] |
| Embeddings por API | Probar `Qwen3-Embedding-8B` (DeepInfra) o `voyage-4-large` | 6 | Baja | Fila en `experiments.csv`; se adopta solo si mejora claramente | [ ] |
| Datos al LLM en YAML | Enviar las filas de datos de `DraftInput` en YAML en vez de JSON | 5 | Baja | Menos tokens de entrada sin peor resultado en el banco | [ ] |
| Recortar fragmentos | Enviar al LLM solo el pasaje relevante de cada fragmento | 6 | Baja | Solo si se adoptan fragmentos grandes | [ ] |
| Preguntas en cadena | Búsquedas que dependen del resultado de una anterior («¿y en Francia?» ya lo resuelve la fila «Preguntas de seguimiento») | — | Baja | Documentadas como limitación | [x] |

## Plan de mejora tras la evaluación del 14-12

**Origen**: revisión de las 48 respuestas de los dos bancos con LLM (`eval/runs/revision-claude-20261214.md`, local) y comparación con el repositorio `RAG_historia_economia` de un compañero. Validado el 14-12.

**Ya hecho el 14-12** (commits `96fd8c5` a `715da8e`): nomenclátor `config/places.yaml` (un país sin datos nunca cae en «Mundo»); periodos abiertos («tras/desde 1978») y episodios con margen en preguntas de evolución; discrepancias solo si se ven al redondear; búsqueda en documentos antes de abstenerse si no hay datos; «cómo afectó» y «qué impacto» como `mixed`; comprobación `attribution`; decimales traducidos y años de la serie admitidos en la verificación; `min_rerank_score` de 0,08 a 0,07. Resultado: estado correcto 0,83 → 0,89 (principal) y 0,73 → 0,80 (v2); tipo correcto en el v2, 0,67 → 0,77.

**Reranker**: se mantiene el reranker por API (decisión del equipo). Se desactiva con `retrieval.reranker.enabled: false` en `config/settings.yaml`; entonces la puerta decide solo con `min_dense_similarity`, así que antes conviene pasar `memoria eval --set retrieval.reranker.enabled=false`.

**Reglas**: un commit por paso con su test; cada paso se mide con `memoria eval` en los dos bancos frente a la fila anterior de `eval/experiments.csv`. Una evaluación de los dos bancos gasta unas 110–150 llamadas al LLM (la cuota es de 1000 al día).

### Fase A · Medir bien (primero: hace fiable todo lo demás)

| # | Qué | Por qué | Hecha cuando | Hecho |
|---|---|---|---|---|
| A1 | `expected_sources` en `eval/questions.yaml` y `eval/questions_v2.yaml` | Medir el acierto de recuperación antes de la puerta | `retrieval_hit` con valor en los dos bancos | [x] |
| A2 | Ampliar el banco con unas 20 preguntas: trampas cualitativas, fuentes en inglés y patrones de error | El umbral 0,07 se calibró con 3 preguntas | Banco `v3` con 22 preguntas y su primera fila en `experiments.csv` | [x] |
| A3 | Métricas de citas y cifras también sobre la respuesta final | Medir las afirmaciones que ve el usuario | Columnas nuevas en `experiments.csv` y test | [x] |
| A4 | *(Opcional)* Banco común con el compañero: las 5 preguntas del Excel y las del anexo | Única forma de comparar los dos sistemas | Ejecución en ambos repositorios | [ ] |

### Fase B · Datos y corpus

| # | Qué | Por qué | Hecha cuando | Hecho |
|---|---|---|---|---|
| B1 | Ampliar `territories.yaml` con 12 países, sinónimos y adjetivos; quitarlos de `places.yaml` y actualizar la ingesta | WEO y Maddison ya incluían los países; la descarga de WDI requería ampliar la lista | X042, X044 y X062 con datos; `memoria coverage` | [x] |
| B2 | Rupturas de serie en el catálogo (`breaks`, p. ej. Alemania 1991 y URSS/Rusia) que la respuesta avise si el periodo las cruza | X084 no advirtió de la reunificación alemana | Test y X084 | [x] |
| B3 | Informe de texto por episodio (`memoria coverage --text`) | Encontrar los huecos del corpus con método | Lista de episodios con poco texto | [x] |
| B4 | Fuentes para los huecos: Unión Europea de Pagos y OECE, estabilización alemana de 1923–24 (Rentenmark, Plan Dawes), Plan Werner, SME y Acta Única, reunificación alemana; preferir fuentes institucionales y académicas a Wikipedia | X029, X002 y X015 quedaron cortas; muchas respuestas solo citan Wikipedia | Mejor completitud en X002, X015 y X029 | [x] Cerrada sin la mejora buscada. Cinco fuentes ingeridas (559 documentos, 122 591 fragmentos), pero con `top_k` en 20 y 30 candidatos X002 y X029 siguen citando Wikipedia. Evaluado el 15-12 con 45/45 y 55 candidatos: no se adopta, porque X002 sigue citando solo Wikipedia y la latencia sube de 3 a 5 s por pregunta |

### Fase C · Robustez en la demo

| # | Qué | Por qué | Hecha cuando | Hecho |
|---|---|---|---|---|
| C1 | Respaldo sin LLM: si el proveedor falla con una pregunta nueva (sin repetición en caché), responder con `evidence_only_answer` (cifras calculadas y pasajes citados) y un aviso | Hoy el usuario ve un error; idea del `sin_llm` del compañero | Test con `FakeLLM` que lanza `LLMError` | [x] |
| C2 | Mensajes de abstención e incógnitas más claros | X085 da un párrafo sobre agregados del FMI; X078 corta el nombre («la República Democrática») | Revisión de las trampas en el informe | [x] |

### Fase D · Recuperación

| # | Qué | Por qué | Hecha cuando | Hecho |
|---|---|---|---|---|
| D1 | Reordenar los fragmentos en inglés con la consulta ampliada (`retrieval.reranker.english_query`) | Español contra inglés da puntuaciones bajas y apretadas (0,06–0,084 en X008) | Implementado y medido; desactivado porque no mejora la separación en v3 | [x] |
| D2 | Recalibrar `min_rerank_score` y `min_dense_similarity` con el banco ampliado | Calibración actual con pocos puntos | Medido; los umbrales vigentes se conservan: 0,67 resuelve V3_04, pero pierde X085 y pasajes de Volcker | [x] |
| D3 | Aplicar también el margen del episodio a la subpregunta de texto | En X051 el texto buscaba solo 2008 | Test y X051 | [x] |

### Fase E · Interpretación

| # | Qué | Por qué | Hecha cuando | Hecho |
|---|---|---|---|---|
| E1 | Probar `pipeline.interpreter: llm` con `--set` | El heurístico falla con paráfrasis | Fila en `experiments.csv`: `type_accuracy` y llamadas por pregunta | [ ] |
| E2 | Sinónimos que faltan: «crecimiento» en contexto de datos → `gdp_real_growth`; adjetivos de países | X049 se quedó sin serie | X049 con datos | [x] |
| E3 | Tipos mal asignados y deuda sobre PIB como un solo indicador | 7 de 30 tipos fallaban en el v2 | 28/30 en v2 | [x] |

### Fase F · Redacción y verificación

| # | Qué | Por qué | Hecha cuando | Hecho |
|---|---|---|---|---|
| F1 | Diagnosticar por qué la verificación elimina las frases de comparación o variación | Faltó la conclusión en anexo_07, anexo_08, X043 y X086 | Las trazas nuevas conservan comparaciones y variaciones verificadas | [x] |
| F2 | `no_repeated_data` en toda la respuesta, no solo por sección, y sin listados año por año en «Datos» | «Notas» repite el «Resumen» (X033, X080, X051) | Verificación y revisión del informe | [x] |
| F3 | Medir si la regla de atribución reduce «según la enciclopedia» en cada frase | Patrón de estilo frecuente en la revisión | Recuento en los informes: 16,5 % → 16,4 % | [x] |

### Orden

1. A1, A2 y A3 (sin LLM, salvo una evaluación final).
2. B1 y C1.
3. D1 y D2 (dos o tres evaluaciones con `--set`).
4. F1, D3, E2 y E3 (diagnóstico sobre las trazas guardadas y una evaluación).
5. B2, C2 y F2.
6. B3 y B4 (lo más largo: buscar y descargar fuentes nuevas).
7. E1 y A4, opcionales.

**Para la revisión externa**: `memoria eval` escribe `eval/runs/<run_id>.md` con la respuesta, los pasajes citados con su contexto y una rúbrica en blanco; `memoria eval --review <run_id>` lo rehace desde las trazas sin gastar llamadas.

## Fase 0 · Cimientos

**Objetivo**: que todo lo que venga después tenga dónde encajar. La genera `Prompt.md` en una sola sesión de Claude Code.

**Tareas**
1. Repositorio con `pyproject.toml`, `environment.yml`, `ruff`, `pytest` y `.gitignore`.
2. Contratos Pydantic: fuentes, catálogos, documentos, fragmentos, observaciones, plan, evidencias, borrador, verificación, respuesta y traza.
3. `config/settings.yaml` con carga, sobrescritura `--set` y hash de configuración.
4. Catálogos semilla: fuentes, indicadores, territorios y episodios.
5. Adaptadores TXT, tabular (CSV, Excel, JSON) y PDF.
6. Fragmentación, embeddings, Qdrant local, BM25 y DuckDB.
7. Flujo de respuesta en 7 etapas con `FakeLLM` y modo solo evidencias.
8. Banco de preguntas v0 (8 del anexo y 10 trampa) y comando `memoria eval`.
9. Documentación generada (`docs/fuentes.md`, `docs/cobertura.md`, `docs/schemas/`) y escrita (`docs/arquitectura.md`, `docs/flujo-respuesta.md`, `docs/decisiones.md`, `README.md`).

**Terminada cuando**: `pytest` pasa, `memoria check` no da errores y `memoria ask` responde con datos sintéticos y `FakeLLM`.

## Fase 1 · Fuentes

**Objetivo**: decidir qué entra, con su procedencia y cobertura.

**Tareas**
1. Datos estadísticos. Candidatas a comprobar: Maddison Project (PIB por habitante a largo plazo), Jordà-Schularick-Taylor Macrohistory (desde 1870, incluye España), Banco Mundial, FMI, Eurostat y FRED.
2. Textos: uno o dos documentos sólidos por episodio del anexo (informes del FMI, BPI y BCE, ensayos históricos de la Reserva Federal, discursos en TXT).
3. Alta de cada fuente en `config/sources.yaml` con `status: active`; las descartadas se borran.
4. Mapeo de series a indicadores en `config/indicators.yaml`.
5. Definir los agregados de `config/territories.yaml`.
6. **Paralela**: investigar el LLM con los criterios de «Decisiones pendientes».

**Terminada cuando**: cada episodio y cada indicador del anexo tiene al menos una fuente activa.

## Fase 2 · Recorrido mínimo real

**Objetivo**: comprobar la arquitectura con un PDF y un conjunto de datos reales.

**Tareas**
1. `memoria fetch`, `memoria ingest` y `memoria index` con esas dos fuentes.
2. `memoria ask --evidence-only` con una pregunta cualitativa y otra cuantitativa.
3. Experimento de PDF: Docling, MinerU y Marker con el Acta Final de Bretton Woods (escaneada), un PDF con tablas y uno normal.
4. Guardar en cada Documento y Fragmento el método de extracción de cada página (capa de texto, OCR clásico u OCR con modelo de visión), para poder retirar lo hecho con un modelo de visión.
5. Proveedor de LLM local con Ollama para desarrollar sin claves de API; los proveedores por API se añaden cuando haya claves.
6. Elegir el LLM con el banco de preguntas. Pasa al comienzo de la Fase 4 (decisión pendiente).

**Terminada cuando**: las dos preguntas devuelven las evidencias correctas con fuente, página o serie, y unidades.

## Fase 3 · Ingesta completa

**Tareas**
1. Ingerir todas las fuentes activas.
2. Revisar la calidad de la conversión de los PDF (tablas, OCR, orden de lectura).
3. Etiquetar fragmentos por episodio y periodo.

**Terminada cuando**: `memoria build` reconstruye todo desde `data/raw/` y `memoria coverage` solo muestra huecos conocidos.

## Fase 4 · Recuperación

**Tareas**
1. Ajustar la búsqueda híbrida y los filtros por periodo y episodio.
2. Interpretación con el LLM real (`pipeline.interpreter: llm`), validada contra los catálogos.
3. Agregados con territorios incluidos y método.
4. Probar el reranker.

**Terminada cuando**: en el banco, la fuente esperada aparece entre las evidencias en el porcentaje fijado al empezar la fase.

## Fase 5 · Generación con verificación

**Tareas**
1. Prompts de interpretación y redacción en `config/prompts/`.
2. Calibrar los umbrales de la puerta de suficiencia.
3. Respuestas parciales y detección de conflictos entre fuentes.
4. Medir la comprobación semántica: cuántas afirmaciones rechaza, si los rechazos son correctos y cuánto añade de latencia.

**Terminada cuando**: todas las preguntas trampa devuelven el estado esperado y ninguna cifra sale sin marcador o cita.

## Fase 6 · Evaluación e iteración

**Tareas**
1. Comparar tamaños de fragmento, modelos de embeddings y `top_k` con `memoria eval --set …`.
2. Ampliar el banco con preguntas nuevas que no se hayan visto antes.
3. Volcar las conclusiones en `docs/decisiones.md`.

**Terminada cuando**: cada decisión final está respaldada por una fila de `eval/experiments.csv`.

## Fase 7 · Interfaz

**Tareas**
1. Backend FastAPI que expone `answer_question`. El progreso de cada etapa por SSE no se ha hecho.
2. Página HTML propia: chat, panel de evidencias enlazado a cada `[E3]`, estado (completa, parcial, insuficiente) y fuentes.
3. Gráficos de las series con fuente y conflictos, PDF abierto por la página citada y la traza como línea de tiempo.
4. Interruptores de la demo: solo evidencias (plan B) y comprobación semántica.

**Terminada cuando**: una persona ajena hace una pregunta y entiende de dónde sale cada afirmación.

## Fase 8 · Entregables y ensayo

**Tareas**
1. Diagrama de arquitectura final y documentación técnica revisada.
2. Exportar las 5 respuestas de la demo desde `data/traces/` a la plantilla Excel.
3. `README.md` con instalación, ejecución y configuración del LLM.
4. Ensayo con preguntas no preparadas y con el plan B si falla la API.

**Terminada cuando**: el ensayo sale sin fallos y el repositorio se instala desde cero siguiendo el README.

## Durante todo el proyecto

- **Evaluación**: `memoria eval` tras cada cambio importante.
- **CLAUDE.md**: al cerrar cada fase, revisar que describe el estado actual, sin historial.
- **Ramas**: `exp/…` solo para cambios de código; si no sirven, se borran.
- **Plan**: marcar la casilla de la fase al cerrarla.

## Entregables: dónde se produce cada uno

| Entregable del enunciado | Dónde sale |
|---|---|
| Aplicación conversacional | Botín (`memoria web`) y `memoria ask` |
| Repositorio con instrucciones y configuración del LLM | `README.md` y sección `llm` de `config/settings.yaml` |
| Diagrama de arquitectura | `docs/arquitectura.md` |
| Justificación de decisiones | `docs/decisiones.md` |
| Inventario de fuentes | `docs/fuentes.md`, generado desde `config/sources.yaml` |
| Ingesta, recuperación y generación | `docs/arquitectura.md` y `docs/flujo-respuesta.md` |
| Pruebas y limitaciones | `eval/experiments.csv` y `docs/decisiones.md` |
| Plantilla Excel | `memoria export`, con las columnas de `config/export.yaml` |

## Riesgos

| Riesgo | Mitigación |
|---|---|
| La API del LLM falla en la demo | Respuesta guardada en caché, respaldo sin LLM y «Solo fuentes» en Botín; prueba de la API justo antes |
| Pregunta fuera de la cobertura | Puerta de suficiencia y frase de abstención exacta |
| Modelos pesados lentos en el portátil | Qwen3-Embedding-0.6B en vez del 4B; índices construidos y modelos precargados antes de la demo |
| Agregados mal definidos («Europa») | Agregados de la fuente o miembros explícitos en la respuesta |
| Cifras nominales y reales mezcladas | `price_basis` y `base_year` obligatorios y comprobados en la verificación |
| Falta de tiempo | Priorizar el ensayo y los entregables; ninguna mejora opcional antes de la demo |
