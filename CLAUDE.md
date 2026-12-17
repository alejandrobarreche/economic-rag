# Memoria económica

Asistente RAG que responde preguntas de historia económica (1900–hoy) con evidencias verificables. Python 3.12 en el entorno conda `economic-rag`, DuckDB, Qdrant local, BM25, Docling y un único LLM por API. El enunciado está en `docs/enunciado/`.

## Reglas clave

**Siempre**
- Pasa los datos entre etapas como modelos de `src/memoria/contracts/`; no uses `dict` sueltos.
- Si falta evidencia, devuelve `ABSTENTION_MESSAGE` de `src/memoria/constants.py`: «No dispongo de evidencia suficiente para responder».
- Conserva la procedencia: cada Documento, Fragmento y Observación lleva `source_id` registrado en `config/sources.yaml`.
- Escribe un test por funcionalidad con `FakeLLM` y `FakeEmbedder`; los tests nunca usan red ni modelos reales.

**Nunca**
- No uses Dify ni plataformas RAG externas: ingesta, embeddings y recuperación deben estar en este repo.
- No llames a APIs, web ni herramientas de navegación al responder, salvo el LLM y el reranker de `settings.yaml`; descarga solo con `memoria fetch`.
- No dejes que el LLM escriba SQL ni cifras: rellena parámetros de `src/memoria/data/queries.py` y usa marcadores.
- No uses más de un LLM ni el LLM en la ingesta; para imágenes y escaneados usa el OCR de Docling.
- No modifiques `data/raw/`: es de solo lectura; todo lo derivado se regenera.
- No añadas dependencias sin preguntar.

## Git y commits

Haz commit tú solo cada vez que termines un cambio significativo (una funcionalidad, un arreglo, un refactor), sin preguntar.

- **Formato**: Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
- **Autoría**: nunca añadas una IA como coautor ni firmas tipo «Generated with…» en commits ni PR.
- **Antes de cada commit**: `ruff check . && pytest` en verde.
- **Tamaño**: un commit por cambio lógico; no mezcles refactor y funcionalidad.
- **Push**: pregunta antes de hacer push.
- **Ramas**: `main` es la principal. Cambios de código experimentales en `exp/<nombre>`; si se descartan, borra la rama.

## Comandos

Todos los comandos se ejecutan con el entorno activado.

```bash
conda activate economic-rag              # Siempre antes de cualquier comando
pip install -e ".[dev]"                  # Base + dev, sin modelos pesados
pip install -e ".[dev,pdf,embeddings]"   # Completo: Docling (PDF) y sentence-transformers
pip install -e ".[dev,web]"              # Interfaz web: FastAPI y Uvicorn
memoria check                            # Valida settings y catálogos de config/
memoria fetch --source <id>              # Descarga a data/raw/<id>/ con _meta.yaml (URL, fecha, sha256)
memoria import --source <id> <archivos>  # Lo mismo con archivos bajados a mano (origin: manual)
memoria ingest [--source <id>]           # data/raw → data/interim + data/warehouse.duckdb
memoria repair [--source <id>]           # Repara los «�» del texto ya extraído sin repetir Docling
memoria index                            # Fragmentos (structured), embeddings, Qdrant y BM25 en data/index/<hash>/
memoria build                            # ingest + index
memoria ask "pregunta"                   # --evidence-only sin LLM; --json para la salida completa; --follow <traza>
memoria warmup                           # Precarga índice, embedder y reranker local
memoria eval                             # Banco de preguntas; añade una fila a eval/experiments.csv
memoria eval --bank v2                   # Banco eval/questions_v2.yaml (v3: trampas cualitativas y patrones de error)
memoria eval --bank guia                 # Las 7 preguntas de la guía docente
memoria eval --audit <run_id>            # Excel para puntuar 0–2 una evaluación guardada, sin LLM; columnas en config/audit.yaml
memoria export --traces <dir> --out x.xlsx  # Excel de respuestas; columnas en config/export.yaml
memoria coverage                         # Cobertura indicador × territorio × periodo
memoria suggest [--n 9] [--seed s]       # Preguntas que el corpus puede responder (sin LLM)
memoria quality                          # Informe de calidad por etapas y resumen de marcas de lectura
memoria panel                            # Panel de calidad y marcas de respuestas en http://127.0.0.1:8765 (grupo web)
memoria web                              # Botín: chat sobre el flujo RAG en http://127.0.0.1:8770 (grupo web)
memoria docs                             # Regenera docs/fuentes.md, cobertura.md, schemas/ y diagramas/
memoria diagram [--set …]                # Diagrama Mermaid del flujo con esa configuración
pytest                                   # Tests
ruff check --fix . && ruff format .      # Lint y formato
```

`index`, `ask`, `eval` y `diagram` aceptan `--set clave.anidada=valor` para sobrescribir `config/settings.yaml` sin editarlo.

## Arquitectura

La ingesta convierte cada fuente en Documentos (texto) u Observaciones (datos en formato largo). Las preguntas pasan por 7 etapas en `src/memoria/pipeline/`: interpretar, validar, recuperar, puerta de suficiencia, redactar, verificar y ensamblar. El LLM redacta, revisa el respaldo y puede reescribir afirmaciones. Solo interpreta preguntas con `pipeline.interpreter: llm`.

| Ruta | Qué contiene |
|---|---|
| `config/settings.yaml` | Fragmentación, embeddings, recuperación, umbrales, flujo y LLM |
| `config/sources.yaml` | Inventario de fuentes con URL, licencia, fecha y cobertura |
| `config/indicators.yaml`, `territories.yaml`, `episodes.yaml` | Catálogos y sinónimos; los países salen solos de la fuente `country_names` (`countries_source`) |
| `config/prompts/`, `config/answer_templates.yaml` | Prompts del LLM y estructura de respuesta por tipo |
| `config/export.yaml` | Columnas del Excel de `memoria export` |
| `config/audit.yaml` | Columnas del Excel de `memoria eval --audit` |
| `config/glossary.yaml` | Glosario inglés → español que recibe el LLM al redactar |
| `config/models.yaml` | Modelos que se pueden elegir en Botín |
| `src/memoria/contracts/` | Modelos Pydantic: fuente de verdad de todos los JSON |
| `src/memoria/ingest/adapters/` | Un adaptador por formato |
| `src/memoria/indexing/` | Fragmentación, embeddings, Qdrant y BM25 |
| `src/memoria/data/` | DuckDB, plantillas SQL y estadísticas de series |
| `src/memoria/pipeline/` | Las 7 etapas del flujo de respuesta |
| `src/memoria/llm/` | Interfaz del LLM, `FakeLLM` y proveedores |
| `src/memoria/web/` | Botín: servidor FastAPI, chats y página HTML |
| `eval/` | `questions.yaml`, `questions_v2.yaml` (externas), `questions_v3.yaml` (calibración), `questions_guia.yaml` (guía docente) y `experiments.csv` |
| `data/raw/` | Originales versionados, solo lectura |
| `data/interim/`, `data/index/`, `data/traces/`, `data/chats/`, `data/cache/`, `data/reviews/`, `data/warehouse.duckdb` | Derivados y marcas locales, fuera de git |

## Convenciones

- **Idioma**: identificadores, campos JSON y nombres de archivo en inglés; documentación, prompts, mensajes y respuestas en español.
- **Configuración**: lee todo con `memoria.config.get_settings()`; no hardcodees modelos, umbrales ni rutas.
- **Alternativas**: adaptadores, fragmentadores, embedders, vector stores, intérpretes y LLM se registran por nombre en `memoria.registry`; una alternativa nueva es una clase registrada, no un `if`.
- **Índices**: cada índice vive en `data/index/<hash>/`, con el hash de la sección `indexing` de la configuración.
- **Marcadores**: `{{E<n>:<territorio>:<periodo|estadística>}}`; estadísticas: `start`, `end`, `min`, `max`, `mean`, `change_abs`, `change_pct`, `cagr`. Comparaciones entre territorios de una evidencia: `A-B` (diferencia) y `A/B` (cociente en %, solo niveles).
- **Observaciones**: `price_basis` (`nominal`, `real`, `not_applicable`) siempre explícito; `base_year` obligatorio en niveles e índices reales; opcional en tasas de crecimiento real (cada país usa su año base).
- **Sin listas fijas**: lo que puede deducirse de una fuente se genera desde ella. Países, Estados históricos, nombres y códigos ISO salen de `country_names` (`kind: reference`). Las series sin `indicator_map` entran como indicadores propios de la fuente (`<fuente>__<serie>`, en `data/interim/indicators/`) si la fuente da su nombre (`columns.indicator_name`). Los YAML solo añaden lo que no se deduce. No filtres descargas por país.
- **Discrepancias**: si dos fuentes dan valores distintos para el mismo indicador, territorio y periodo, conserva ambos; nunca promedies.
- **Fixtures**: los datos sintéticos de test viven en `tests/fixtures/`, nunca en `data/`.

## Flujos habituales

**Añadir una fuente**
1. Entrada en `config/sources.yaml` (`id`, `format`, `origin`, `url`, licencia, cobertura). Si son varios archivos, lista `downloads` con `url`, `filename` y, en textos, `title`, `episodes` y `period`.
2. `memoria fetch --source <id>`, o `memoria import --source <id> <archivo>` si `origin: manual`.
3. Si es tabular, completa `tabular_mapping` y los indicadores en `config/indicators.yaml`.
4. `memoria build --source <id>` y `memoria docs`.

**Añadir un formato**: adaptador en `src/memoria/ingest/adapters/` que herede de `BaseAdapter` y devuelva `Document` u `Observation`; ejemplo `text.py`.

**Comparar una alternativa de configuración**
1. `memoria eval --set indexing.chunking.chunk_size=500`.
2. Compara la fila nueva de `eval/experiments.csv` con la anterior.
3. Si mejora, cambia `config/settings.yaml`; si no, no queda nada que limpiar.

## Cuidado con

- El entorno es conda + pip: las dependencias se declaran solo en `pyproject.toml` y se instalan con `pip install -e`; no uses `uv`, `poetry` ni `conda install` para paquetes del proyecto.
- Cada comando de Claude Code arranca en un shell nuevo sin el entorno activado: ejecuta con `conda run -n economic-rag --no-capture-output <comando>`.
- `docs/fuentes.md`, `docs/cobertura.md`, `docs/schemas/` y `docs/diagramas/` se generan: tras cambiar un contrato, un catálogo, una fuente o `settings.yaml`, ejecuta `memoria docs`.
- El modelo de embeddings (Qwen3-Embedding-0.6B) lleva una instrucción delante de cada pregunta (`query_prefix`) y nada en los pasajes; la aplica `indexing/embeddings.py` desde la configuración. Si cambias de modelo, revisa los prefijos y recalibra `min_dense_similarity`.
- Docling y sentence-transformers descargan modelos de varios cientos de MB la primera vez.
- LLM y reranker van por OpenRouter (`openai_compatible` y `api`) con `LLM_API_KEY` y `LLM_BASE_URL` de `.env`; los tests usan `httpx.MockTransport`, nunca la red. La cuenta tiene saldo: 1.000 peticiones al día; una pregunta gasta de 3 a 5.
- Con `llm.provider: none`, `memoria ask` solo funciona con `--evidence-only`.
- Los archivos de más de 20 MB no se versionan en `data/raw/`: se listan con URL en `config/sources.yaml` y se descargan con `memoria fetch`.

## Más información

- Empieza por `docs/memo.md` para conocer el estado y los pendientes.
- Antes de tocar `src/memoria/pipeline/`, lee `docs/flujo-rag.md`.
- Consulta `docs/arquitectura.md` para componentes y datos, y `docs/evaluacion.md` para métricas y límites.
- Interfaz: HTML propio con backend Python; no uses Streamlit, Gradio ni Chainlit.
