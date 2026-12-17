# Rerankers: modelos, precios y dónde conseguir la clave

**Finalidad**: decidir si activamos el reranker (Fase 4) y con qué modelo.
**Consultado**: 07-12-2026. Los precios cambian; confírmalos en la web del proveedor antes de pagar.
**Qué hace un reranker**: recibe la pregunta y los fragmentos que ha encontrado la búsqueda híbrida, los puntúa uno a uno y los reordena. Mejora el orden de las 8 evidencias finales, pero añade tiempo a cada pregunta.
**Cómo leer los precios**: dólares por millón de tokens. Un millón de tokens da para unas 150 preguntas a 6.400 tokens cada una (20 candidatos de unos 300 tokens más la pregunta repetida en cada uno).
**Coste por 100 preguntas**: estimación con esos 6.400 tokens por pregunta. Sirve para comparar, no es una factura.

## 1. Gratis o casi gratis

| Modelo | Distribuidor | Qué incluye | Conseguir clave |
|---|---|---|---|
| Nemotron 3.5 Rerank 8B (`:free`) | OpenRouter | Gratis con límite de peticiones al día | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |
| rerank-3 y rerank-3-lite | Voyage AI | 200 millones de tokens gratis por cuenta: unas 30.000 preguntas | [Voyage › API keys](https://dashboard.voyageai.com/organization/api-keys) |
| jina-reranker-v3.5 | Jina AI | La clave nueva trae tokens gratis (no dicen cuántos); 100 peticiones por minuto | [Jina › Key manager](https://jina.ai/api-dashboard/key-manager) |
| Rerank 5 (Pro y Fast) | Cohere | Clave de prueba gratis con límite de peticiones; no se permite en producción ni uso comercial | [Cohere › API keys](https://dashboard.cohere.com/api-keys) |

## 2. De pago

| Modelo | Distribuidor | Precio por millón | Coste por 100 preguntas | Conseguir clave |
|---|---|---|---|---|
| Qwen3-Reranker-0.6B | DeepInfra | 0,010 $ | 0,006 $ | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Qwen3-Reranker-4B | DeepInfra | 0,025 $ | 0,016 $ | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Qwen3-Reranker-8B | DeepInfra | 0,050 $ | 0,03 $ | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Qwen3-Reranker-8B | OpenRouter | 0,20 $ | 0,13 $ | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |
| Nemotron 3.5 Rerank 8B | DeepInfra | 0,050 $ | 0,03 $ | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| rerank-3 | Voyage AI | 0,05 $ (tras los 200 M gratis) | 0,03 $ | [Voyage › API keys](https://dashboard.voyageai.com/organization/api-keys) |
| rerank-3-lite | Voyage AI | 0,02 $ (tras los 200 M gratis) | 0,013 $ | [Voyage › API keys](https://dashboard.voyageai.com/organization/api-keys) |
| Rerank 5 Pro / Fast | Cohere | No publicado en su web; cobra por búsqueda (1 pregunta con hasta 100 documentos). Versiones anteriores: unos 2–2,5 $ por 1.000 búsquedas | 0,20–0,25 $ | [Cohere › API keys](https://dashboard.cohere.com/api-keys) |
| jina-reranker-v3.5 | Jina AI | Paquetes de tokens; terceros citan 0,05 $ | 0,03 $ | [Jina › Key manager](https://jina.ai/api-dashboard/key-manager) |

Los pesos de los rerankers de Jina tienen licencia no comercial (CC-BY-NC); usarlos por su API sí está permitido.

## 3. Locales (sin clave ni red)

| Modelo | Tamaño | Notas |
|---|---|---|
| `BAAI/bge-reranker-v2-m3` | 0,6 B | La alternativa local registrada. Multilingüe |
| `Qwen/Qwen3-Reranker-0.6B` | 0,6 B | Misma familia que nuestros embeddings; puntúa bien en multilingüe |
| `Qwen/Qwen3-Reranker-4B` | 4 B | Mejor, pero lento en el Mac: el embedding 4B tardó 6 veces más que el 0.6B |

## 4. Calidad

No hay una comparativa fiable en español y con textos de historia económica. En un banco multilingüe de la comunidad (MIRACL), Nemotron 3.5 Rerank 8B y Qwen3-Reranker-8B quedan prácticamente empatados (nDCG@10 de 0,81). La única forma de saberlo para nuestro caso es medirlo con `memoria eval`.

## 5. Qué conviene para este proyecto

**Decisión vigente**: Nemotron 3.5 Rerank 8B por API desde el 14-12 (`docs/decisiones.md`). Lo que sigue es el análisis previo a elegirlo.

- **El coste no decide**: cualquier opción cuesta menos de 0,30 $ por 100 preguntas.
- **Una API choca con una regla del proyecto**: el reranker se ejecuta en cada pregunta, y CLAUDE.md prohíbe llamar a APIs al responder. Para usar uno por API hay que cambiar esa regla a propósito y anotarlo en `docs/decisiones.md`. Un reranker local no tiene este problema.
- **Umbral**: `retrieval.gate.min_rerank_score: 0.30` depende del modelo. Hay que recalibrarlo con cada uno, porque algunos (Nemotron) devuelven puntuaciones sin normalizar, incluso negativas.
- **Orden recomendado**:
  1. Medir primero sin reranker para tener la línea base.
  2. Probar en local `bge-reranker-v2-m3` y `Qwen3-Reranker-0.6B`: `memoria eval --set retrieval.reranker.enabled=true`.
  3. Solo si la mejora es pequeña y el tiempo grande, probar Voyage rerank-3 (gratis hasta 200 M tokens) o Nemotron gratis en OpenRouter.

## Fuentes

- [Precios de Voyage AI](https://docs.voyageai.com/docs/pricing)
- [Rerank de Cohere](https://cohere.com/rerank) · [Precios de Cohere](https://cohere.com/pricing)
- [Rerankers de Jina](https://jina.ai/reranker/)
- [Rerankers en DeepInfra](https://deepinfra.com/models/reranker) · [Nemotron 3.5 Embed y Rerank en DeepInfra](https://deepinfra.com/blog/nvidia-nemotron-3.5-embed-rerank-release)
- [Nemotron 3.5 Rerank 8B (free) en OpenRouter](https://openrouter.ai/nvidia/nemotron-3.5-rerank-8b:free) · [Qwen3 Reranker 8B en OpenRouter](https://openrouter.ai/qwen/qwen3-reranker-8b)
- [Banco MIRACL y JQaRA de rerankers (GitHub)](https://github.com/vkehfdl1/jev-reranker)
- [Comparativa de rerankers (alatirok)](https://alatirok.com/best-reranker-model-2026/) · [Cohere, Voyage y BGE (beri.net)](https://www.beri.net/article/cohere-vs-voyage-vs-bge-reranker-per-search-vs-per-token-cost-2026)
