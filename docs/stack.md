# Stack técnico

**Finalidad**: explicar cada pieza del sistema: qué hace, qué usamos, por qué, qué alternativas hay y qué nos haría cambiarla.
**Cómo leerlo**: empieza por el glosario (1) y el resumen (3). Cada sección posterior se lee por separado.
**Revisado**: 29-11-2026. Este campo cambia rápido: revisa el documento al empezar cada fase.
**Relación con otros documentos**: aquí se razona el stack. `docs/decisiones.md` dice en qué estado está cada decisión y `eval/experiments.csv` guarda las mediciones que la respaldan.

## 1. Glosario

Términos técnicos que aparecen en el documento, en el orden en que se usan al responder una pregunta.

| Término | Qué significa |
|---|---|
| **LLM** | Modelo de lenguaje grande, como Claude, GPT o Gemini. Recibe texto y genera texto. En este proyecto solo interpreta la pregunta, redacta la respuesta y revisa que la respuesta se apoye en las evidencias. |
| **Token** | Trozo de palabra con el que trabaja un LLM. Un token equivale más o menos a 0,75 palabras. Las API cobran por millón de tokens. |
| **API** | Servicio en internet al que el programa envía una petición y del que recibe una respuesta. «LLM por API» significa que el modelo corre en los servidores del proveedor. |
| **Fragmento** (*chunk*) | Trozo de un documento, de unos cientos de palabras. Se busca por fragmentos y no por documentos enteros porque así la evidencia es precisa. |
| **Embedding** | Lista de números (un vector) que representa el significado de un texto. Dos textos con significado parecido tienen vectores cercanos, aunque no compartan palabras. |
| **Modelo de embeddings** | Modelo que convierte un texto en su embedding. No genera texto: solo calcula vectores. Corre en el portátil. |
| **Búsqueda densa** o **semántica** | Buscar los fragmentos cuyo embedding está más cerca del embedding de la pregunta. Encuentra sinónimos y paráfrasis. |
| **Base de datos vectorial** | Base de datos que guarda los embeddings y encuentra rápido los más cercanos a uno dado. La nuestra es Qdrant. |
| **Búsqueda léxica** o **BM25** | Buscar por palabras exactas, dando más peso a las palabras raras. Encuentra nombres propios, siglas y cifras que la búsqueda densa puede pasar por alto. |
| **Vector denso / disperso** | Denso: unos cientos de números, casi todos distintos de cero (embeddings). Disperso: tan largo como el vocabulario, casi todo ceros, un número por palabra presente (BM25). |
| **Búsqueda híbrida** | Hacer las dos búsquedas, densa y léxica, y combinar los resultados. |
| **RRF** (*Reciprocal Rank Fusion*) | Forma sencilla de combinar dos listas ordenadas: cada fragmento suma puntos según su posición en cada lista. Solo usa posiciones, así que no hace falta que las puntuaciones de las dos búsquedas sean comparables. |
| **Reranker** | Modelo que recibe la pregunta y cada fragmento candidato y les da una puntuación de relevancia más fina. Reordena los 20–50 primeros resultados. No genera texto. |
| **Ranking de modelos** (MTEB, MMTEB) | Tablas públicas que comparan modelos de embeddings en muchas tareas e idiomas. Sirven para elegir candidatos, no para decidir: hay que medir con nuestras preguntas. |
| **OCR** | Reconocimiento óptico de caracteres: convierte la imagen de una página escaneada en texto. |
| **Modelo de visión-lenguaje** (VLM) | Modelo generativo que «mira» una imagen y escribe texto. Es muy bueno leyendo páginas difíciles, pero es un tipo de LLM. |
| **Salida estructurada** | Opción de la API del LLM que obliga a responder con un JSON que cumple un esquema dado. Evita respuestas mal formadas. |
| **Pydantic** | Librería de Python que define la forma de los datos (los «contratos») y comprueba que lo que llega la cumple. |
| **Puerta de suficiencia** | Etapa de nuestro flujo que decide, sin LLM, si hay evidencia suficiente para responder. Usa un umbral de similitud que depende del modelo de embeddings. |
| **Backend / frontend** | Backend: el programa en Python que hace el trabajo y responde peticiones. Frontend: la página web que ve el usuario. |
| **SSE** (*Server-Sent Events*) | Forma estándar de que el servidor envíe mensajes a la página mientras trabaja. Sirve para mostrar el progreso etapa a etapa. |
| **Latencia** | Tiempo que tarda una respuesta. |
| ***Preview*** | Versión preliminar de un modelo: puede cambiar o desaparecer sin aviso. |

## 2. Lo que condiciona las elecciones

| Condición | De dónde viene | Qué implica |
|---|---|---|
| Un único LLM, solo para interpretar y redactar | Enunciado | El modelo de embeddings, el reranker y el OCR no pueden ser modelos que generan texto. Todo lo demás es código. |
| No usar API ni web para recuperar información | Enunciado | Los embeddings se calculan en el portátil. Calcular el embedding de la pregunta con una API sería una llamada externa al buscar. |
| No usar el LLM en la ingesta | Enunciado y `CLAUDE.md` | Los PDF escaneados se leen con OCR clásico, no con un modelo de visión-lenguaje (ver 10). |
| Uso privado, académico y nunca comercial | Equipo | La licencia de datos y modelos no limita la elección. Se anota solo para saber de dónde viene cada cosa. |
| Portátil Apple M4 Pro con 24 GB de memoria | Equipo | Caben modelos locales de hasta unos 8 GB con holgura. Los de 16 GB o más van justos. |
| Demostración en directo | Enunciado | Hace falta latencia baja, un plan B si falla la API y nada que tenga que descargarse en el momento. |

**Aviso**: este documento lo ha escrito Claude, que es uno de los LLM candidatos. Por eso el LLM se elige con el banco de preguntas y no por esta opinión.

## 3. Resumen

Estados: **Firme** (no se espera cambiarlo), **A medir** (punto de partida; se decide con el banco de preguntas), **Cambio propuesto** y **Pendiente de consulta**.

| Pieza | Qué usamos | Estado | Alternativa principal |
|---|---|---|---|
| LLM | `nvidia/nemotron-3.5-super-vl:free` por OpenRouter | Elegido 14-12, provisional | Cualquier modelo compatible con la API de OpenAI |
| Modelo de embeddings | `Qwen3-Embedding-0.6B` | Velocidad medida; calidad, con el banco en la Fase 4 | Qwen3-Embedding-4B, bge-m3 |
| Base de datos vectorial | Qdrant en modo local | Firme, con un riesgo (ver 7) | LanceDB |
| Búsqueda léxica | bm25s | A medir | BM25 dentro de Qdrant |
| Fusión de resultados | RRF propia | Firme | La RRF de Qdrant |
| Reranker | `nvidia/nemotron-3.5-rerank-8b:free` por OpenRouter | Elegido 14-12, provisional | `bge-reranker-v2-m3` local |
| Cifras | DuckDB | Firme | SQLite |
| PDF y OCR | Docling | A medir, Fase 2 | MinerU, Marker |
| Fragmentación | Corte por tamaño (`langchain-text-splitters`) | A medir, Fase 6 | Corte por estructura de Docling |
| Interfaz | Página HTML propia con FastAPI | Cambio propuesto, Fase 7 | — |
| Lenguaje y entorno | Python 3.12, conda + pip | Firme | uv |
| Orquestación | Código propio en 7 etapas | Firme | LangChain, LlamaIndex |
| Evaluación y trazas | Banco de preguntas propio y JSON por pregunta | Firme | Ragas, Langfuse |

## 4. Dónde actúa cada pieza

Para situar las secciones siguientes, este es el camino de una pregunta:

1. **Ingesta** (una vez, antes de preguntar): los PDF y textos se convierten en texto (Docling y OCR), se cortan en fragmentos y cada fragmento se convierte en un embedding. Los embeddings se guardan en Qdrant y el texto en el índice BM25. Las series de datos van a DuckDB.
2. **Interpretar**: se identifica qué indicador, país y periodo pide la pregunta. Lo hace código; el LLM solo si se activa.
3. **Recuperar**: búsqueda densa en Qdrant y léxica con BM25, combinadas con RRF y, si está activo, reordenadas con el reranker. Las cifras salen de DuckDB.
4. **Puerta de suficiencia**: si la evidencia no basta, se responde «No dispongo de evidencia suficiente para responder» sin llamar al LLM.
5. **Redactar**: el LLM escribe la respuesta usando solo las evidencias.
6. **Verificar**: el código comprueba cifras y citas; después el LLM revisa si cada afirmación se apoya en su evidencia.
7. **Ensamblar** y mostrar en la interfaz.

## 5. LLM (se decide al final de la Fase 2)

**Qué tiene que hacer**: redactar en español a partir de las evidencias, devolver un JSON con la forma que pide el contrato `Draft` y revisar si cada afirmación se apoya en su evidencia. Opcionalmente, interpretar la pregunta. Cada llamada envía unos 3.000–6.000 tokens y recibe menos de 1.500.

**Qué importa, por orden**:
1. Que devuelva un JSON válido a la primera.
2. Que use solo las evidencias y no invente cifras.
3. Que escriba bien en español.
4. Que sea estable y rápido en directo.
5. El precio.

| Candidato | Precio por millón de tokens (entrada / salida) | A favor | En contra |
|---|---|---|---|
| Claude Sonnet 5.5 | 2 $ / 10 $ | Buen equilibrio entre calidad y precio; salida estructurada | Más lento que un modelo pequeño |
| Claude Opus 5.5 | 4 $ / 20 $ | El más capaz a un precio razonable; útil si Sonnet falla al revisar | Cuesta el doble que Sonnet |
| Claude Haiku 5.5 | 0,10 $ / 0,50 $ | Muy barato y rápido | Puede seguir peor las reglas de citas |
| GPT-5.5 (OpenAI) | Por confirmar | Salida estructurada muy probada | Sin comprobar todavía |
| Gemini 3.1 Pro | 2 $ / 12 $ | Precio parecido a Sonnet | En *preview* |
| Gemini 3 Flash | 0,25 $ / 1,50 $ | Barato | En *preview* |
| Modelo local (Qwen 3.6 35B-A3B o Gemma 4 26B) | 0 $ | Funciona sin internet | Muy justo en 24 GB, más lento, calidad sin comprobar |

**Coste por pregunta**: con dos llamadas (redactar y revisar), unos 6.000 tokens de entrada y 2.000 de salida en total. Sonnet cuesta unos 0,03 $ por pregunta, Opus 0,06 $ y Haiku 0,002 $. Pasar el banco entero (18 preguntas) cuesta céntimos con cualquiera, así que el precio no decide.

**Cómo se decide**: se programan dos o tres proveedores y se pasa el banco con cada uno:

```bash
memoria eval --set llm.provider=<proveedor> --set llm.model=<modelo>
```

Se compara cuántos borradores pasan la verificación a la primera, cuántas respuestas acaban en el estado correcto, cuántas afirmaciones se rechazan y cuánto tarda cada pregunta.

**A tener en cuenta**:
- **Salida estructurada**: se usa la del proveedor además de la validación con Pydantic. Así hay menos reintentos.
- **Claude y `temperature`**: la API actual de Claude rechaza el parámetro `temperature`. El proveedor de Claude debe ignorar `llm.temperature` de `settings.yaml`. La profundidad de razonamiento se regula con otro parámetro, `effort`.
- **Modelo local**: si sustituye a la API, sigue habiendo un solo LLM. Aun así, el plan B más seguro para la demo es `--evidence-only`, que no usa LLM.

## 6. Modelo de embeddings (se decide en la Fase 4)

**Qué hace**: convierte cada fragmento y cada pregunta en un vector para la búsqueda densa. De él depende que se encuentre el fragmento correcto aunque use otras palabras que la pregunta.

**Qué usamos**: `Qwen/Qwen3-Embedding-0.6B`, en el portátil. Medido con 300 fragmentos reales en el M4: indexa los 9.318 fragmentos en unos 10 minutos con 3,4 GB de memoria. El 4B tardaría unos 62 minutos y ocupa 12,8 GB, demasiado para tenerlo cargado junto al LLM local. Script: `experiments/embeddings/speed.py`.

| Modelo | Tamaño | ¿Cabe en el portátil? | Notas |
|---|---|---|---|
| multilingual-e5-base | 1,1 GB | Sí | Primer punto de partida; recorta a 512 tokens |
| Qwen3-Embedding-0.6B (actual) | 1,2 GB | Sí | 14,9 fragmentos/s en el M4; admite textos largos |
| Qwen3-Embedding-4B | 8 GB | Sí | 2,5 fragmentos/s y 12,8 GB en el M4: índice en unos 62 min |
| Qwen3-Embedding-8B | 16 GB | Justo | De los mejores abiertos; indexar sería lento |
| BAAI/bge-m3 | 2,2 GB | Sí | Da a la vez el vector denso y uno disperso: podría sustituir a BM25 |
| Granite Embedding multilingüe R2 | 0,6 GB | Sí | De los mejores entre los pequeños |
| Harrier-OSS-v1 27B | 54 GB | No | Primero en el ranking multilingüe, pero no cabe |
| Embeddings por API (OpenAI, Gemini, Voyage) | — | — | Descartados: calcular el embedding de la pregunta al buscar sería usar una API |

**Cómo se decide**: se pasa el banco con cada modelo. Cada modelo crea su propio índice, así que no se pisan.

```bash
memoria eval --set indexing.embeddings.model=<modelo>
```

Se compara cuántas preguntas encuentran el fragmento esperado (`retrieval_hit`) y cuánto tardan.

**A tener en cuenta**: el umbral de la puerta de suficiencia (`min_dense_similarity`) depende del modelo. Cada vez que se cambia de modelo hay que volver a ajustarlo.

## 7. Base de datos vectorial (firme, con un riesgo)

**Qué hace**: guarda el embedding de cada fragmento junto con su procedencia (fuente, documento, página) y devuelve los más cercanos a la pregunta.

**Qué usamos**: Qdrant en modo local. Funciona dentro de nuestro programa, sin servidor aparte, y guarda los datos en `data/index/<hash>/qdrant/`.

**Comprobado**: el modo local permite búsqueda híbrida (densa y léxica) con fusión RRF en una sola consulta.

| Opción | A favor | En contra |
|---|---|---|
| Qdrant local (actual) | Filtra por procedencia, hace búsqueda híbrida y usa el mismo código que la versión servidor | Solo un programa puede abrirlo a la vez |
| Qdrant servidor (con Docker) | Varios programas a la vez, mismo código | Hay que tener Docker en marcha en la demo |
| LanceDB | Local y en disco; varios programas pueden leer a la vez; búsqueda híbrida | Habría que rehacer el almacén |
| Chroma | Muy sencillo | Búsqueda híbrida limitada en local |
| DuckDB con vectores | Una sola base para cifras y vectores | Esa función aún es experimental |
| Postgres con pgvector | SQL completo | Un servidor más que mantener |

**Riesgo y solución**: la interfaz web y la línea de comandos no pueden abrir el índice a la vez. En la Fase 7, el backend web será el único programa que lo abra. Si aun así molesta, se cambia a Qdrant servidor; el código ya permite registrar otro almacén.

## 8. Búsqueda léxica, fusión y reranker

**Qué hacen**: la búsqueda léxica encuentra palabras exactas (nombres, siglas, años). La fusión combina sus resultados con los de la búsqueda densa. El reranker reordena los mejores candidatos con más precisión.

| Pieza | Qué usamos | Estado | Alternativas |
|---|---|---|---|
| Búsqueda léxica | bm25s, con palabras vacías del español | A medir | Guardar BM25 como vectores dispersos en Qdrant (todo en una base); el vector disperso de bge-m3 |
| Fusión | RRF propia | Firme | La RRF de Qdrant, si la búsqueda léxica pasa a Qdrant |
| Reranker | Apagado; configurado `bge-reranker-v2-m3` | Cambio propuesto | Qwen3-Reranker-0.6B o 4B (más reciente y mejor en los rankings); mxbai-rerank-large-v2; jina-reranker-v3 |

**Propuesta**: en la Fase 4, pasar el banco sin reranker, con bge-reranker-v2-m3 y con Qwen3-Reranker-0.6B. Se mide cuánto mejora la búsqueda y cuánto tiempo añade.

```bash
memoria eval --set retrieval.reranker.enabled=true --set retrieval.reranker.model=<modelo>
```

## 9. Cifras: DuckDB (firme)

**Qué hace**: guarda las series de datos (PIB, paro, inflación…) y responde consultas SQL. El LLM nunca escribe SQL: el código rellena plantillas fijas con los parámetros de la pregunta.

**Por qué DuckDB**: es una base de datos analítica que funciona dentro del programa, sin servidor. Es muy rápida con series y la consulta exacta se guarda en la traza para poder repetirla.

| Opción | A favor | En contra |
|---|---|---|
| DuckDB (actual) | Rápida, sin servidor, consultas reproducibles | — |
| SQLite | Está en todas partes | Más lenta para análisis y más laxa con los tipos de datos |
| pandas o Polars en memoria | Sencillo | No deja una consulta SQL que guardar en la traza |
| Postgres | Completo | Un servidor más sin necesidad |

## 10. PDF y OCR (se decide en la Fase 2)

**Qué hace**: convierte los PDF en texto conservando páginas, títulos y tablas. Si una página es una imagen escaneada, aplica OCR.

**Qué usamos**: Docling con el OCR activado. Conserva la estructura y el número de página, que hace falta para citar.

**Qué dicen las comparativas de 2026**: en olmOCR-Bench, Marker (76,0) y MinerU (72,7) superan a Docling (50,3), aunque esas cifras las publica un competidor. En tablas, MinerU suele salir mejor. Ninguna comparativa mide bien los documentos escaneados, así que hay que probar con los nuestros.

| Opción | Tipo | A favor | En contra |
|---|---|---|---|
| Docling (actual) | Clásico: detecta la maquetación y aplica OCR | Conserva estructura y páginas | Por detrás en algunas comparativas |
| MinerU | Clásico | Muy bueno en tablas | Instalación pesada |
| Marker | Clásico | Primero en algunas pruebas | El más lento |
| PaddleOCR | Solo OCR | Muy bueno en varios idiomas | No conserva la estructura |
| Tesseract | Solo OCR | Estable | Peor con maquetaciones complejas |
| PaddleOCR-VL, olmOCR, Granite-Docling | Modelo de visión-lenguaje | Los mejores con páginas difíciles | Generan texto: pueden contar como usar un LLM en la ingesta |

**Propuesta**:
1. En la Fase 2, comparar Docling, MinerU y Marker con 2–3 PDF reales: uno escaneado y uno con tablas. Revisar el texto página a página y el tiempo de cada uno.
2. Añadir a `settings.yaml` una sección `ingest.pdf` (motor de OCR, idiomas, OCR de página completa) para probar variantes con `--set`.
3. Preguntar al profesor si un modelo de visión-lenguaje pequeño, usado solo como OCR, es aceptable. Hasta entonces, solo herramientas clásicas.
4. Si una tabla de un PDF tiene cifras que necesitamos, pasarla a CSV a mano y registrarla como fuente.

## 11. Fragmentación (se decide en la Fase 6)

**Qué hace**: corta cada documento en fragmentos. Si son muy grandes, la evidencia es imprecisa; si son muy pequeños, pierden el contexto.

| Opción | A favor | En contra |
|---|---|---|
| Corte por tamaño (actual) | Simple y probado | Puede cortar a mitad de una idea |
| Corte por secciones (ya programado) | Respeta los títulos | Fragmentos de tamaños muy distintos |
| Corte por estructura de Docling | Usa títulos, párrafos y tablas, y mide en tokens del modelo de embeddings | Solo sirve para lo que pasa por Docling |
| Corte por cambio de tema | Corta donde cambia el tema | Más lento; la mejora no está clara |

Se decide pasando el banco con cada opción, por ejemplo `memoria eval --set indexing.chunking.chunk_size=500`.

## 12. Interfaz: página HTML propia (Fase 7)

**Decisión**: una página HTML propia con un backend en Python. No se usan Streamlit, Gradio ni Chainlit, porque limitan lo que se puede mostrar.

| Parte | Propuesta | Por qué | Alternativas |
|---|---|---|---|
| Backend | FastAPI | Usa Pydantic, así que nuestros contratos se envían tal cual como JSON | Flask |
| Progreso en vivo | SSE | Muestra cada etapa mientras ocurre; más sencillo que WebSockets | WebSockets |
| Página | HTML, CSS y JavaScript sin herramientas de compilación | No hay paso de compilación y se puede explicar entero en la defensa | HTMX; React o Svelte si la interfaz crece mucho |
| Gráficos de series | Observable Plot o Apache ECharts | Cada punto puede llevar su fuente y unidad | Chart.js |
| Ver el PDF citado | PDF.js | Al pulsar `[E3]` se abre el documento en la página citada | — |
| Diagramas | Mermaid | Reutiliza el diagrama del flujo que ya se genera | — |

**Qué permite**:
- Pasar el ratón por `[E3]` y resaltar ese fragmento en el panel de evidencias.
- Abrir el PDF original en la página citada.
- Dibujar la serie con los desacuerdos entre fuentes marcados.
- Ver la traza como una línea de tiempo: etapas, tiempos, llamadas al LLM y comprobaciones.
- Activar o apagar desde la página la revisión del LLM y el modo solo evidencias.

**Dependencias**: `fastapi` y `uvicorn` (el servidor que ejecuta FastAPI), en el grupo opcional `web`: `pip install -e ".[dev,web]"`. Las librerías de JavaScript se guardan en el repositorio para que la demo no dependa de internet.

## 13. Lenguaje, entorno y herramientas de base (firme)

| Pieza | Qué usamos | Por qué | Alternativa |
|---|---|---|---|
| Lenguaje | Python 3.12 | Todas las librerías que usamos están hechas para Python y tienen versión para 3.12 | 3.13: alguna librería pesada aún va por detrás |
| Entorno | Conda + `pip install -e` | Es el entorno del curso; las dependencias se declaran en un solo sitio (`pyproject.toml`) | uv: más rápido, pero se sale del entorno del curso |
| Contratos | Pydantic | Comprueba todo lo que entra y sale, incluido el JSON del LLM | dataclasses: sin comprobación |
| Configuración | Un YAML y `--set` | Cada variante se prueba sin editar archivos | Hydra: más de lo que necesitamos |
| Línea de comandos | Typer y Rich | Pocos comandos con poco código, y tablas legibles | Click |
| Orquestación | Código propio en 7 etapas | Cada etapa se lee, se prueba y se explica en la defensa | LangChain o LlamaIndex: esconden lo que el enunciado pide enseñar |
| Textos, tablas y descargas | Biblioteca estándar, pandas y httpx | Suficiente y sin dependencias raras | requests |
| Evaluación | Banco de preguntas propio; una fila por ejecución en `eval/experiments.csv` | Mide lo que nos importa sin otro LLM | Ragas o DeepEval: usan un LLM como juez |
| Trazas | Un JSON por pregunta en `data/traces/` | La interfaz las mostrará | Langfuse: un servicio más |
| Calidad | ruff y pytest | Lint y tests en un comando | Añadir pyright (tipos) y CI en GitHub |

De LangChain solo usamos los fragmentadores (`langchain-text-splitters`), no el resto.

## 14. Próximos pasos

| Paso | Fase | Qué hace falta |
|---|---|---|
| Interfaz HTML con FastAPI y SSE | 7 | — (dependencias ya añadidas) |
| Probar proveedores de LLM con el banco | 2 | Claves de API |
| Comparar Qwen3-Embedding-0.6B con el 4B y bge-m3 usando el banco | 4 | Instalar el grupo `embeddings` |
| Comparar Qwen3-Reranker con bge-reranker-v2-m3 | 4 | — |
| Comparar Docling, MinerU y Marker con PDF reales | 2 | Aprobar MinerU y Marker si se prueban |
| Hacer que el proveedor de Claude ignore `temperature` | 2 | — |
| Probar BM25 como vectores dispersos en Qdrant | 4 | Calcular BM25 nosotros o aprobar `fastembed` |
| Preguntar si se acepta un OCR con modelo de visión-lenguaje | Antes de la Fase 3 | Profesor |

## Fuentes consultadas

Las cifras de rankings y precios varían entre fuentes: se confirman en la página oficial antes de decidir.

- Modelos y precios de Claude: documentación de Anthropic.
- Embeddings: [MTEB multilingüe – isitsota](https://isitsota.com/benchmarks/mteb-multilingual), [llmlearner](https://llmlearner.com/rankings/mteb-multilingual-v2), [maximem](https://www.maximem.ai/blog/best-embedding-models-2026), [Granite Embedding Multilingual R2](https://arxiv.org/pdf/2605.13521).
- PDF: [Comparativa de parsers de PDF – LlamaIndex](https://www.llamaindex.ai/insights/best-ai-pdf-parsers), [PaddleOCR-VL](https://arxiv.org/pdf/2510.14528), [Dr. DocBench](https://arxiv.org/pdf/2606.01393), [MinerU2.5-Pro](https://arxiv.org/pdf/2604.04771), [parsing-benchmark-notes](https://github.com/tmnestor/parsing-benchmark-notes).
- Bases vectoriales: [Búsqueda híbrida en Qdrant](https://qdrant.tech/documentation/search-tuning/hybrid-search/), [encore](https://encore.dev/articles/best-vector-databases), [techsy](https://techsy.io/en/blog/best-vector-databases-2026).
- Rerankers: [xerj](https://xerj.org/compare/best-reranker-models-2026), [ianas](https://ianas.fr/en/blog/2026/06/07/reranker-comparatif-cohere-bge-jina-voyage/), [ai-opensource](https://ai-opensource.com/best/reranker-models/).
- Precios de LLM: [OpenAI](https://developers.openai.com/api/docs/pricing), [Gemini](https://ai.google.dev/gemini-api/docs/pricing), [benchlm](https://benchlm.ai/llm-pricing).
- LLM locales: [llmcheck](https://llmcheck.net/blog/best-local-llm-24gb-mac-october-2026/), [dev.to](https://dev.to/pickuma/running-local-llms-on-m4-mac-with-24gb-ram-what-actually-fits-7jf).
