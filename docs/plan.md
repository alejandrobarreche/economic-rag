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
| 1 · Fuentes | Elegir y descargar las fuentes reales | Cada episodio e indicador del anexo tiene fuente activa | 29-11 a 01-12 | [ ] |
| 2 · Recorrido mínimo real | Validar la arquitectura con datos reales | Una pregunta cualitativa y otra cuantitativa devuelven las evidencias correctas | 02-12 a 04-12 | [ ] |
| 3 · Ingesta completa | Todas las fuentes en formato estándar | `memoria build` reconstruye todo y `memoria coverage` no tiene huecos inesperados | 05-12 a 06-12 | [ ] |
| 4 · Recuperación | Recuperar bien texto y datos | Las métricas de recuperación del banco superan el umbral fijado | 07-12 a 09-12 | [ ] |
| 5 · Generación con verificación | Respuestas citadas y abstención fiable | Todas las preguntas trampa devuelven el estado esperado | 10-12 a 12-12 | [ ] |
| 6 · Evaluación e iteración | Decisiones respaldadas por datos | Cada decisión final tiene su fila en `eval/experiments.csv` | 13-12 a 14-12 | [ ] |
| 7 · Interfaz | Chat para la demo | Se pregunta y se ven las evidencias de cada respuesta | 15-12 a 17-12 | [ ] |
| 8 · Entregables y ensayo | Todo listo para entregar | Ensayo con 5 preguntas no preparadas sin fallos | 18-12 a 20-12 | [ ] |

## Decisiones tomadas

Son el estado actual. Si alguna cambia, se edita esta tabla y desaparece la anterior.

| Tema | Decisión |
|---|---|
| Plataforma | Todo en código propio, sin Dify ni plataformas RAG externas |
| Lenguaje y entorno | Python 3.12 en el entorno conda `economic-rag`, instalado con `pip install -e`; CLI `memoria` con Typer |
| Formatos estándar | Dos salidas de la ingesta: **Documento** (texto) y **Observación** (dato en formato largo) |
| Datos numéricos | DuckDB; las cifras salen siempre de plantillas SQL, nunca del LLM |
| Texto | Fragmentos con `RecursiveCharacterTextSplitter`, embeddings locales, Qdrant local y BM25 combinados con RRF |
| Embeddings | Locales con sentence-transformers: `Qwen/Qwen3-Embedding-0.6B` (medido frente al 4B; se confirma con el banco en la Fase 4) |
| PDF | Docling, con OCR para escaneados; comparado con Marker y MinerU en `docs/experimentos/pdf-extractores.md` |
| LLM | Uno solo, detrás de una interfaz; solo interpreta la pregunta y redacta |
| Cifras en la respuesta | El LLM escribe marcadores `{{E3:ESP:2015}}` y el código pone el valor real |
| Abstención | La decide el código antes y después del LLM; frase exacta: «No dispongo de evidencia suficiente para responder» |
| Cambios de configuración | Un solo `config/settings.yaml`; cada índice se guarda con el hash de su configuración |
| Experimentos | Con `--set clave=valor`, sin ramas; las ramas `exp/…` solo cuando cambia el código |
| Verificación | 8 comprobaciones en código y, después, comprobación semántica con el LLM (activada; se apaga con `pipeline.semantic_check: false`) |
| Licencias | Uso privado y no comercial: vale cualquier dato obtenido; la licencia se anota solo como procedencia |
| Interfaz | HTML propio con un backend Python (propuesta: FastAPI + SSE); sin Streamlit, Gradio ni Chainlit. Detalle en `docs/stack.md` §12 |
| Europa y Asia | Agregados del FMI (WEO), mostrados por separado: Europa = zona euro + Europa emergente y en desarrollo; Asia = Asia emergente y en desarrollo. La respuesta dice qué queda fuera |
| Fuentes por API | Se descargan durante la ingesta con `memoria fetch`, guardando URL y fecha; nunca al responder |

## Decisiones pendientes

| Decisión | Se cierra en | Criterio |
|---|---|---|
| Proveedor y modelo del LLM | Final de la Fase 2 | Salida JSON fiable, obedece citas y abstención, buen español, coste, estabilidad en directo |
| Fuentes concretas | Fase 1 | Cobertura del anexo y procedencia clara (uso privado: la licencia no limita la elección) |
| OCR con modelo de visión en la ingesta | Respuesta del profesor | Se permite de forma provisional si cada página queda marcada con su método de extracción, para poder retirarla |
| Reranker activado o no | Fase 4 | Mejora medida en el banco frente a su coste en tiempo |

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
6. Elegir el LLM con el banco de preguntas.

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
1. Backend (propuesta: FastAPI) que expone `answer_question` y emite el progreso de cada etapa por SSE.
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
| Aplicación conversacional | `memoria ask` y la interfaz de la Fase 7 |
| Repositorio con instrucciones y configuración del LLM | `README.md` y sección `llm` de `config/settings.yaml` |
| Diagrama de arquitectura | `docs/arquitectura.md` |
| Justificación de decisiones | `docs/decisiones.md` |
| Inventario de fuentes | `docs/fuentes.md`, generado desde `config/sources.yaml` |
| Ingesta, recuperación y generación | `docs/arquitectura.md` y `docs/flujo-respuesta.md` |
| Pruebas y limitaciones | `eval/experiments.csv` y `docs/decisiones.md` |
| Plantilla Excel | Exportada desde `data/traces/` en la Fase 8 |

## Riesgos

| Riesgo | Mitigación |
|---|---|
| La API del LLM falla en la demo | Modo `--evidence-only` como plan B y prueba de la API justo antes |
| Pregunta fuera de la cobertura | Puerta de suficiencia y frase de abstención exacta |
| Modelos pesados lentos en el portátil | Embeddings base en vez de large; índices construidos antes de la demo |
| Agregados mal definidos («Europa») | Agregados de la fuente o miembros explícitos en la respuesta |
| Cifras nominales y reales mezcladas | `price_basis` y `base_year` obligatorios y comprobados en la verificación |
| Falta de tiempo | Priorizar las fases 2 y 5; la interfaz puede ser mínima |