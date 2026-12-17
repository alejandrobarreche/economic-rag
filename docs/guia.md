<div align="center">

# Guía de uso

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../README.md)
[![Arquitectura](https://img.shields.io/badge/Arquitectura-0760ab?style=for-the-badge)](arquitectura.md)
[![Flujo](https://img.shields.io/badge/Flujo-008575?style=for-the-badge)](flujo-rag.md)
[![Evaluación](https://img.shields.io/badge/Evaluación-8250df?style=for-the-badge)](evaluacion.md)

</div>

[Instalación](#instalación) · [Corpus](#preparar-el-corpus) · [Comandos](#recorrido-rápido) · [Modelo](#el-único-llm)

## Requisitos

- Conda (Anaconda o Miniconda) y Python 3.12.
- Unos 2 GB libres si se instalan los extras `pdf` y `embeddings` (Docling y sentence-transformers descargan modelos la primera vez).

## Instalación

```bash
conda env create -f environment.yml
conda activate economic-rag
python -m pip install -e ".[pdf,embeddings,web]"
cp -n .env.example .env
memoria check
```

Guarda la clave de OpenRouter en `LLM_API_KEY` dentro de `.env`. La búsqueda documental también utiliza este servicio en modo «Solo fuentes».

## Preparar el corpus

Los archivos de más de 20 MB quedan fuera de Git. Descarga el CSV completo de [World Economic Outlook, octubre de 2026](https://data.imf.org/en/datasets/IMF.RES:WEO) y sustituye la ruta del ejemplo. Puedes contrastar la descarga con los [metadatos originales](../data/raw/imf_weo/_meta.yaml).

```bash
memoria import --source imf_weo /ruta/al/weo.csv
for fuente in world_bank_reports bis_annual_reports_historical nasa_history openstax_textbooks us_inquiries_hearings
do
  memoria fetch --source "$fuente"
done
memoria build
```

La primera ejecución descarga los modelos locales y procesa los PDF con Docling.

Ejecuta `memoria web` y abre [Botín](http://127.0.0.1:8770). Detén el servidor antes de abrir el mismo índice desde la terminal.

## Recorrido rápido

```bash
memoria check                                   # valida config/settings.yaml y los catálogos
memoria fetch --source <id>                     # descarga una fuente (origin: download)
memoria import --source <id> <archivo>          # registra un archivo bajado a mano (origin: manual)
memoria build                                   # ingest + index
memoria ask "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?"
memoria ask "…" --evidence-only                 # solo evidencias, sin LLM
memoria ask "…" --json                          # Answer completo en JSON
memoria web                                     # Botín: chat en http://127.0.0.1:8770
memoria eval                                    # banco de preguntas → eval/experiments.csv
memoria eval --audit <run_id>                   # Excel para puntuar a mano esa evaluación
memoria coverage                                # indicador × territorio × periodo
memoria coverage --text                         # fragmentos indexados por episodio
memoria docs                                    # regenera docs/fuentes.md, cobertura.md, schemas/ y diagramas/
memoria diagram --set pipeline.semantic_check=false   # diagrama Mermaid de una variante
pytest                                          # tests (sin red ni modelos)
```

`index`, `ask` y `eval` aceptan `--set clave.anidada=valor` (repetible) para probar alternativas sin editar `config/settings.yaml`, por ejemplo `memoria eval --set indexing.chunking.chunk_size=500`. Cada índice se guarda en `data/index/<hash>/` con el hash de la sección `indexing`.

Las fuentes con `origin: manual` se copian a `data/raw/<id>/` junto con un `_meta.yaml` (URL, fecha de descarga UTC y sha256 de cada archivo). `data/raw/` es de solo lectura: todo lo demás se regenera con `memoria build`.

## El único LLM

Se configura en la sección `llm` de `config/settings.yaml`:

```yaml
llm:
  provider: openai_compatible     # none | fake | ollama | openai_compatible
  model: nvidia/nemotron-3.5-super-vl:free
  temperature: 0
  max_output_tokens: 8000
  timeout_s: 120
  api_key_env: LLM_API_KEY
  base_url_env: LLM_BASE_URL
```

La clave va en `.env` (copia `.env.example`), nunca en el repositorio ni en las trazas:

```
LLM_API_KEY=...
LLM_BASE_URL=https://openrouter.ai/api/v1
```

- `none`: sin LLM. `memoria ask` solo funciona con `--evidence-only` y `memoria eval` se ejecuta en ese modo.
- `fake`: `FakeLLM`, determinista, para tests y demostraciones sin API.
- El modelo redacta, comprueba el respaldo y puede reescribir afirmaciones. La interpretación usa reglas por defecto.
- El [flujo del RAG](flujo-rag.md) también usa un reranker externo para ordenar pasajes, incluso con `--evidence-only`.

<details>
<summary><b>Cómo añadir un proveedor</b></summary>


1. Crea una clase en `src/memoria/llm/` y regístrala con su nombre:

   ```python
   from memoria import registry
   from memoria.contracts import LLMCall, LLMTask
   from memoria.llm.base import parse_json_response, prompt_sha256


   @registry.llm_providers.register("mi_proveedor")
   class MiProveedor:
       def __init__(self, settings):
           self.settings = settings
           self.model = settings.llm.model
           # La clave se lee de os.environ[settings.llm.api_key_env]

       def generate_json(self, task: LLMTask, system, user, schema, *, attempt=1):
           text = ...  # llamada a la API con temperature y max_output_tokens de settings.llm
           result = parse_json_response(text, schema)  # lanza LLMOutputError si no valida
           call = LLMCall(
               task=task,
               model=self.model,
               prompt_sha256=prompt_sha256(system, user),
               input_tokens=...,
               output_tokens=...,
               latency_ms=...,
               attempt=attempt,
           )
           return result, call
   ```

2. Añade el módulo a `_BUILTIN_MODULES` en `src/memoria/registry.py`.
3. Configura `llm.provider: mi_proveedor` y `llm.model` en `config/settings.yaml`.
4. `memoria check` comprueba que el nombre esté registrado.

</details>

## Ver los diagramas en PyCharm

Los diagramas están en Mermaid (`docs/arquitectura.md`, `docs/diagramas/`). Para verlos en PyCharm, instala el plugin **Mermaid** de JetBrains (Settings › Plugins › Marketplace). Con él, la vista previa de Markdown dibuja los bloques de Mermaid y los archivos `.mmd` se abren con vista previa. GitHub también los dibuja.

## Estructura

| Ruta | Qué contiene |
|---|---|
| `config/` | `settings.yaml`, `sources.yaml`, catálogos, plantillas de respuesta y prompts |
| `src/memoria/contracts/` | Modelos Pydantic: fuente de verdad de todos los JSON |
| `src/memoria/ingest/` | `fetch` y un adaptador por formato (texto, tabular, PDF) |
| `src/memoria/indexing/` | Fragmentación, embeddings, Qdrant local, BM25 y RRF |
| `src/memoria/data/` | DuckDB, plantillas SQL y estadísticas |
| `src/memoria/pipeline/` | Las 7 etapas del flujo de respuesta |
| `src/memoria/llm/` | Interfaz del LLM, `FakeLLM` y fábrica |
| `src/memoria/eval/` | `memoria eval` y métricas |
| `eval/` | `questions.yaml` y `experiments.csv` |
| `data/raw/` | Originales versionados, solo lectura |
| `data/interim/`, `data/index/`, `data/traces/`, `data/warehouse.duckdb` | Derivados, fuera de git |
| `tests/` | Tests con `FakeLLM`, `FakeEmbedder` y datos sintéticos en `tests/fixtures/` |
