# Arquitectura de Botín

La aplicación prepara las fuentes una vez y reutiliza los resultados en cada consulta. El chat web y la línea de comandos comparten el mismo [motor de respuesta](../src/memoria/pipeline/run.py).

```mermaid
flowchart LR
    A[Originales] --> B[Adaptadores]
    B --> C[Documentos]
    B --> D[Observaciones]
    C --> E[Fragmentos]
    E --> F[Qdrant y BM25]
    D --> G[DuckDB]
    C -->|Metadatos| G
    H[Chat o CLI] --> I[Plan de consulta]
    I --> F
    I --> G
    F --> J[Reordenación]
    J --> K[Control de evidencias]
    G --> K
    K -->|Con respaldo| L[Redacción y verificación]
    K -->|Sin respaldo| M[Abstención]
    L --> N[Respuesta y traza]
    M --> N
```

## Dónde está cada cosa

| Componente | Responsabilidad |
|---|---|
| [Configuración](../config/settings.yaml) | Selecciona modelos, tamaños de fragmento, umbrales y políticas de caché. |
| [Ingesta](../src/memoria/ingest/) | Lee los originales. Docling extrae los PDF y pandas normaliza las tablas. |
| [Indexación](../src/memoria/indexing/) | Qwen3-Embedding-0.6B calcula vectores locales. Qdrant busca por significado y BM25 por palabras. |
| [Datos](../src/memoria/data/) | Consulta DuckDB y calcula estadísticas y discrepancias entre series. |
| [Motor de respuesta](../src/memoria/pipeline/) | Interpreta, recupera, filtra, redacta, verifica y presenta las evidencias. |
| [Interfaz web](../src/memoria/web/) y [CLI](../src/memoria/cli.py) | Permiten preguntar, consultar fuentes y revisar resultados. |

## Qué se guarda

Una **fuente** puede contener varios archivos. El identificador de fuente enlaza el inventario, los originales y las citas. Los [contratos Pydantic](../src/memoria/contracts/) definen los campos de cada objeto.

| Objeto | Qué representa | Ubicación |
|---|---|---|
| `SourceRecord` | Procedencia, formato, cobertura y reglas de lectura | [Inventario](../config/sources.yaml) |
| Original | Archivo y registro de descarga con huella SHA-256 | `data/raw/<id>/` |
| `Document` | Texto, autor, fecha y referencias a las páginas | `data/interim/documents/*.jsonl` |
| `Chunk` | Pasaje vinculado al documento, sección y páginas | `data/index/<hash>/chunks.parquet` |
| `Observation` | Valor de un indicador para un territorio, periodo y fuente | `data/interim/observations/*.parquet` y `data/warehouse.duckdb` |
| `Trace` | Plan, evidencias, llamadas, comprobaciones y respuesta | `data/traces/*.json` |

DuckDB también contiene fuentes, indicadores, territorios y metadatos documentales. En la carpeta del índice conviven los fragmentos, los vectores de Qdrant, el índice BM25 y el manifiesto de construcción.

## Qué sale del equipo

Con la configuración predeterminada, OpenRouter presta dos servicios. **Nemotron 3.5 Rerank 8B** puntúa la consulta y los pasajes candidatos. **Nemotron 3.5 Super** redacta y revisa la respuesta con las evidencias seleccionadas. La aplicación busca el material en el corpus local.

Cambiar el modelo de redacción en [Botín](../config/models.yaml) deja intacto el servicio de reordenación. Las llamadas pueden reutilizar resultados de `data/cache/`. Los prompts completos quedan en la traza cuando `save_prompts` está activo.

## Qué actualizar al hacer cambios

- Si cambian los originales o su lectura, ejecuta `memoria build` para repetir la ingesta y la indexación.
- Si solo cambian la fragmentación o los embeddings, ejecuta `memoria index`. El índice se identifica por su configuración.
- Si cambian contratos, fuentes, cobertura o configuración, ejecuta `memoria docs`. Regenera [fuentes](fuentes.md), [cobertura](cobertura.md), [esquemas](schemas/) y [diagramas](diagramas/).

Para seguir una consulta concreta, abre el [flujo del RAG](flujo-rag.md).
