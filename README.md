<div align="center">

# Botín · Memoria económica

**Un asistente RAG para explorar la historia económica desde 1900 con citas y series verificables.**

[![Python](https://img.shields.io/badge/Python-3.12-0861AA?logo=python&logoColor=white)](pyproject.toml)
[![Búsqueda](https://img.shields.io/badge/Qdrant-BM25-6741B5)](docs/flujo-rag.md)
[![Series](https://img.shields.io/badge/DuckDB-SQL-007966?logo=duckdb&logoColor=white)](docs/cobertura.md)
[![Web](https://img.shields.io/badge/FastAPI-Chat-087F8C?logo=fastapi&logoColor=white)](#probar-botín)

[![Presentación de Botín en tres diapositivas. Pulsa para abrir el PDF.](docs/presentacion/botin.gif)](docs/presentacion/botin.pdf)

[**Presentación PDF**](docs/presentacion/botin.pdf) · [Arquitectura ampliada](docs/presentacion/diapositivas/02-Arquitectura.svg) · [Resumen ejecutivo](docs/memo.md) · [Guía técnica](docs/guia.md)

</div>

## ¿Cuánto cayó el precio del petróleo entre 2008 y 2009?

El precio medio del crudo WTI pasó de **99,57 a 61,69 dólares por barril**. La caída fue del **38,0 %**. Puedes comprobarlo con las doce observaciones mensuales de cada año en el [CSV de FRED](data/raw/fred/fredgraph.csv).

![Precio medio anual del WTI entre 2004 y 2012. Tras la caída de 2009, volvió a superar los 95 dólares en 2011.](docs/diagramas/wti.svg)

La serie permite medir la caída. Si también preguntas **por qué ocurrió**, Botín busca pasajes que expliquen las causas y cita las fuentes. Si solo puede justificar la cifra, te indica qué parte queda pendiente.

## De la pregunta a las fuentes

```mermaid
flowchart LR
    Q[Pregunta] --> P{¿Qué necesita?}
    P -->|Contexto| T["Qdrant + BM25<br/>Reordenación"]
    P -->|Cifras| D["DuckDB<br/>Consultas SQL"]
    T --> E{¿Hay respaldo?}
    D --> E
    E -->|Sí o parcial| V["Nemotron + controles<br/>de citas y cifras"]
    V --> R[Respuesta con fuentes]
    E -->|Ninguno| A[Abstención]
    style T fill:#dbeafe,stroke:#2563eb,color:#143766
    style D fill:#ccfbef,stroke:#008574,color:#064e43
    style R fill:#1061a8,stroke:#1061a8,color:#fff
    style A fill:#ffedd5,stroke:#ea580c,color:#862f10
```

[559 documentos](docs/fuentes.md) aportan **122.591 fragmentos** para la búsqueda híbrida. Otras [6 fuentes estadísticas](docs/cobertura.md) aportan **44.237 observaciones**. El [flujo completo](docs/flujo-rag.md) explica cómo se verifica cada afirmación.

## ¿Cuándo decide responder?

En la [evaluación de 77 preguntas](docs/evaluacion.md), **72 de las 76 respuestas evaluables (94,7 %) tuvieron el estado esperado**. Cuatro se desviaron y una petición falló en el proveedor. La prueba mide la decisión de responder por completo, responder en parte o abstenerse. La exactitud histórica requiere revisar las citas.

## Probar Botín

Desde la raíz del repositorio, con Conda instalado:

```bash
conda env create -f environment.yml
conda activate economic-rag
python -m pip install -e ".[pdf,embeddings,web]"
cp -n .env.example .env
memoria check
```

Añade tu clave de OpenRouter en `LLM_API_KEY` dentro de `.env`. La búsqueda documental también usa este servicio para reordenar pasajes, incluso en modo «Solo fuentes».

<details>
<summary><strong>Primer arranque · Completar el corpus y construir el índice</strong></summary>

Los archivos de más de 20 MB quedan fuera de Git. Descarga el CSV completo de [World Economic Outlook, octubre de 2026](https://data.imf.org/en/datasets/IMF.RES:WEO) y sustituye la ruta del ejemplo. Puedes contrastar la descarga con los [metadatos originales](data/raw/imf_weo/_meta.yaml).

```bash
memoria import --source imf_weo /ruta/al/weo.csv
for fuente in world_bank_reports bis_annual_reports_historical nasa_history openstax_textbooks us_inquiries_hearings
do
  memoria fetch --source "$fuente"
done
memoria build
```

La primera ejecución descarga los modelos locales y procesa los PDF con Docling.

</details>

Con el índice listo, ejecuta `memoria web` y abre [el chat local](http://127.0.0.1:8770). Para ejecutar las pruebas sin modelos ni claves, usa `pytest` en el entorno de desarrollo.

---

**Alejandro Barreche Ruiz** · Aprendizaje Automático · Universidad Alfonso X el Sabio · [Caso 3](docs/enunciado/enunciado.md)
