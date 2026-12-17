<div align="center">

# Embeddings

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../../README.md)
[![Rerankers](https://img.shields.io/badge/Rerankers-8250df?style=for-the-badge)](../proveedores/rerankers.md)
[![LLM](https://img.shields.io/badge/LLM-b08800?style=for-the-badge)](../proveedores/llm.md)

</div>

**Elección del proyecto** · Qwen3-Embedding-0.6B en local. [Ver configuración](../../config/settings.yaml)

> [!NOTE]
> Comparativa del 7 de diciembre de 2026. Los precios y límites corresponden a esa fecha.

**Finalidad**: ver si un modelo de embeddings por API mejora la búsqueda densa frente al que usamos en local (`Qwen/Qwen3-Embedding-0.6B`).

**Cómo leer los precios**: dólares por millón de tokens.

**Muestra de coste** · La estimación usa los 9.318 fragmentos de la prueba inicial, unos dos millones de tokens. El índice de la evaluación final contiene 122.591 fragmentos.

## 1. Modelos por API

| Modelo | Distribuidor | Precio por millón | Indexar la muestra | Notas | Conseguir clave |
|---|---|---|---|---|---|
| voyage-4-large | Voyage AI | 0,12 $ | Gratis (200 M tokens gratis) | Primero en el ranking de recuperación de MTEB (RTEB) | [Voyage › API keys](https://dashboard.voyageai.com/organization/api-keys) |
| voyage-4 | Voyage AI | 0,06 $ | Gratis (200 M tokens gratis) | Versión media | [Voyage › API keys](https://dashboard.voyageai.com/organization/api-keys) |
| voyage-4-lite | Voyage AI | 0,02 $ | Gratis (200 M tokens gratis) | La más barata | [Voyage › API keys](https://dashboard.voyageai.com/organization/api-keys) |
| gemini-embedding-001 | Google | 0,15 $ | 0,30 $ | El modelo por API mejor situado en MTEB multilingüe | [Google AI Studio › API key](https://aistudio.google.com/apikey) |
| Gemini Embedding 2 | Google | 0,18–0,20 $ | 0,40 $ | También acepta imagen, audio y vídeo | [Google AI Studio › API key](https://aistudio.google.com/apikey) |
| text-embedding-3-large | OpenAI | 0,13 $ | 0,26 $ | Mitad de precio por lotes | [platform.openai.com › API keys](https://platform.openai.com/api-keys) |
| text-embedding-3-small | OpenAI | 0,02 $ | 0,04 $ | Barato, más flojo | [platform.openai.com › API keys](https://platform.openai.com/api-keys) |
| Qwen3-Embedding-8B | DeepInfra | Entre 0,01 y 0,07 $ (sin confirmar) | Menos de 0,15 $ | Hermano mayor del que usamos: el mismo formato de instrucción | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| text-embedding-v4 (Qwen) | Alibaba Model Studio | 0,07 $ | 0,14 $ | 1 M tokens gratis 90 días a cuentas nuevas | [Model Studio › API key](https://modelstudio.console.alibabacloud.com/?tab=playground#/api-key) |
| Nemotron 3.5 Embed 8B | DeepInfra | 0,035 $ | 0,07 $ | Contexto de 32.000 tokens | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Nemotron 3.5 Embed 1B | DeepInfra | 0,015 $ | 0,03 $ | Pequeño y barato | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Embed 5 (Pro y Fast) | Cohere | No publicado en su web (Embed v4: unos 0,10 $ según terceros) | 0,20 $ | Clave de prueba gratis, no para producción | [Cohere › API keys](https://dashboard.cohere.com/api-keys) |
| Mistral Embed | Mistral | 0,10 $ | 0,20 $ | — | [Mistral › API keys](https://console.mistral.ai/api-keys) |
| jina-embeddings-v5-text-small | Jina AI | Paquetes de tokens; la clave nueva trae tokens gratis | — | — | [Jina › Key manager](https://jina.ai/api-dashboard/key-manager) |

## 2. Modelos locales (referencia)

| Modelo | MTEB multilingüe | Notas |
|---|---|---|
| `Qwen/Qwen3-Embedding-0.6B` | — | El actual: 1.024 dimensiones, unos 10 minutos para indexar |
| `Qwen/Qwen3-Embedding-4B` | — | Ya medido: 62 minutos y 12,8 GB de memoria; descartado por eso |
| `Qwen/Qwen3-Embedding-8B` | ≈ 70,6 | Demasiado pesado para el Mac; tiene sentido por API |
| `microsoft/harrier-oss-v1-27b` | ≈ 74,3 | El mejor modelo abierto en multilingüe, pero enorme |

La gran ventaja de una API es poder usar un modelo grande sin la memoria ni el tiempo que exigiría en el Mac.

## 3. Qué hay que tener en cuenta

- El proyecto calcula los vectores en local. Usar una API requeriría enviar también cada consulta de texto al proveedor y revisar las restricciones de red del proyecto.
- **La demo ya depende de la red** por el LLM, así que el riesgo añadido es pequeño. Aun así, si falla la API de embeddings, falla también el plan B (`--evidence-only`). BM25 seguiría funcionando.
- **Hay que recalibrar** `min_dense_similarity` (hoy 0,58, medido con el 0.6B) y revisar `query_prefix` con cada modelo. Con Qwen3-Embedding-8B el prefijo sirve tal cual.
- **Índice nuevo**: al cambiar el modelo cambia el hash y `memoria index` crea otra carpeta en `data/index/`. El índice actual no se pierde.
- **Se envían los textos al proveedor**: no hay problema, porque todo el corpus es público.

## 4. Qué conviene para este proyecto

1. Pasar `memoria eval` con el modelo actual para tener la línea base de `retrieval_hit`.
2. Si la recuperación densa falla en preguntas en español sobre textos en inglés, probar dos candidatos:
   - **Qwen3-Embedding-8B por DeepInfra**: misma familia, mismo prefijo y casi gratis. Es el cambio más limpio.
   - **voyage-4-large**: el mejor en recuperación, y el corpus entero cabe en los tokens gratis.
3. Quedarse con la API solo si mejora claramente el banco de preguntas. Si la mejora es pequeña, mantener el modelo local evita depender de otra API y cambiar la regla.

<details>
<summary><b>Fuentes de la comparativa</b></summary>


- [Precios de Voyage AI](https://docs.voyageai.com/docs/pricing)
- [Nemotron 3.5 Embed y Rerank en DeepInfra](https://deepinfra.com/blog/nvidia-nemotron-3.5-embed-rerank-release) · [Qwen3-Embedding-8B en DeepInfra](https://deepinfra.com/Qwen/Qwen3-Embedding-8B)
- [Embed de Cohere](https://cohere.com/embed) · [Embeddings de Jina](https://jina.ai/embeddings/)
- [Mejores modelos de embeddings, MTEB y precios (getaight)](https://getaight.ai/blog/best-embedding-models/) · [Ranking para RAG (premai)](https://www.premai.io/blog/best-embedding-models-for-rag-2026-ranked-by-mteb-score-cost-and-self-hosting/) · [Clasificación MTEB 2026 (ailog)](https://app.ailog.fr/en/blog/news/embedding-models-leaderboard-2026)
- [Precios de embeddings (aitokenprice)](https://aitokenprice.com/embedding-pricing) · [Precios de embeddings (tokenscost)](https://tokenscost.com/embeddings-pricing) · [Precios de OpenAI Embeddings (activepieces)](https://www.activepieces.com/blog/openai-embeddings-api-pricing-in-2026-dated-and-checked)

</details>
