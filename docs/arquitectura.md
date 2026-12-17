<div align="center">

# Arquitectura de Botín

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../README.md)
[![Flujo](https://img.shields.io/badge/Flujo-008575?style=for-the-badge)](flujo-rag.md)
[![Evaluación](https://img.shields.io/badge/Evaluación-8250df?style=for-the-badge)](evaluacion.md)
[![Guía](https://img.shields.io/badge/Guía-2da44e?style=for-the-badge)](guia.md)

</div>

La aplicación prepara las fuentes una vez y reutiliza los resultados en cada consulta. El chat web y la línea de comandos comparten el mismo [motor de respuesta](../src/memoria/pipeline/run.py).

## 01 · Preparación del corpus

```mermaid
flowchart TD
    A["Archivos originales"] --> B["PDF · HTML · TXT"]
    A --> C["CSV · Excel · JSON"]
    B --> D["Texto y páginas"]
    D --> E["Qdrant + BM25"]
    C --> F["Series normalizadas"]
    F --> G["DuckDB"]
    classDef text fill:#deecff,color:#123d78,stroke:#3674bf
    classDef data fill:#d5f7ef,color:#075746,stroke:#008575
    class B,D,E text
    class C,F,G data
```

Los índices permiten buscar un pasaje por significado o por palabras exactas. DuckDB conserva los valores de las series y sus unidades para que el código pueda calcular y comparar cifras.

## 02 · Consulta y control

```mermaid
flowchart TD
    A["Pregunta en el chat o la CLI"] --> B["Plan validado"]
    B --> C["Pasajes reordenados"]
    B --> D["Datos y cálculos"]
    C --> E{"¿Hay respaldo?"}
    D --> E
    E -->|Total o parcial| F["Redacción y verificación"]
    E -->|Ninguno| G["Abstención"]
    F --> H["Respuesta y traza"]
    G --> H
    style C fill:#deecff,color:#123d78,stroke:#3674bf
    style D fill:#d5f7ef,color:#075746,stroke:#008575
    style G fill:#ffebdb,color:#8e3114,stroke:#bd4428
    style H fill:#0760ab,color:#fff,stroke:#0760ab
```

Botín evalúa cada parte de la pregunta por separado. Una serie puede documentar una caída del PIB sin explicar su causa. En ese caso, Botín presenta la variación y deja la explicación pendiente.

[Ver la lámina completa](presentacion/diapositivas/02-Arquitectura.svg) · [Seguir una consulta real](flujo-rag.md)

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

<details>
<summary><b>Qué actualizar al hacer cambios</b></summary>


- Si cambian los originales o su lectura, ejecuta `memoria build` para repetir la ingesta y la indexación.
- Si solo cambian la fragmentación o los embeddings, ejecuta `memoria index`. El índice se identifica por su configuración.
- Si cambian contratos, fuentes, cobertura o configuración, ejecuta `memoria docs`. Regenera [fuentes](fuentes.md), [cobertura](cobertura.md), [esquemas](schemas/) y [diagramas](diagramas/).

</details>
