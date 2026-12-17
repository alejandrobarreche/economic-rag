<div align="center">

# Modelos de lenguaje

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../../README.md)
[![Embeddings](https://img.shields.io/badge/Embeddings-008575?style=for-the-badge)](../proveedores/embeddings.md)
[![Rerankers](https://img.shields.io/badge/Rerankers-8250df?style=for-the-badge)](../proveedores/rerankers.md)

</div>

**Elección del proyecto** · Nemotron 3.5 Super VL mediante OpenRouter. [Ver configuración](../../config/settings.yaml)

> [!NOTE]
> Comparativa del 7 de diciembre de 2026. Los precios y límites corresponden a esa fecha.

**Finalidad**: comparar modelos y proveedores para elegir el único LLM del asistente.

**Cómo leer los precios**: dólares por millón de tokens, entrada / salida.

**Coste por 100 preguntas**: estimación con unos 20.000 tokens de entrada y 2.000 de salida por pregunta (redactar y verificar). Sirve para comparar, no es una factura.

## 1. Gratis (para desarrollar)

| Modelo | Distribuidor | Precio | Límite | Conseguir clave |
|---|---|---|---|---|
| Nemotron 3 Ultra, 3.5 Lightning, 3.5 Super VL y otros | NVIDIA Build | 0 $ | Peticiones por minuto limitadas; sin tarjeta | [build.nvidia.com › API keys](https://build.nvidia.com/settings/api-keys) |
| Nemotron 3 Ultra, 3.5 Lightning, 3.5 Super VL (`:free`) | OpenRouter | 0 $ | 1.000 peticiones al día con saldo, que es nuestro caso (50 sin él) | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |

Qwen y Kimi ya no tienen versión gratis estable en OpenRouter. NVIDIA Build incluye modelos de otras empresas; mira en su catálogo si están el Qwen o el Kimi que te interesan.

## 2. De pago, por familia de modelo

### Claude (Anthropic)

| Modelo | Distribuidor | Entrada / salida | Coste por 100 preguntas | Conseguir clave |
|---|---|---|---|---|
| Claude Haiku 5.5 | Anthropic | 0,10 / 0,50 | 0,30 $ | [platform.claude.com › API keys](https://platform.claude.com/keys/api-keys) |
| Claude Sonnet 5.5 | Anthropic | 2,00 / 10,00 | 6,00 $ | [platform.claude.com › API keys](https://platform.claude.com/keys/api-keys) |

Haiku 5.5 sube a 0,50 / 2,50 si una petición pasa de 100.000 tokens de entrada; con este proyecto no ocurre.

### GPT Luna (OpenAI)

| Modelo | Distribuidor | Entrada / salida | Coste por 100 preguntas | Conseguir clave |
|---|---|---|---|---|
| GPT-6 Luna | OpenAI | 0,10 / 0,50 | 0,30 $ | [platform.openai.com › API keys](https://platform.openai.com/api-keys) |
| GPT-5.6 Luna | OpenAI | 0,20 / 1,20 | 0,64 $ | [platform.openai.com › API keys](https://platform.openai.com/api-keys) |

### Nemotron (NVIDIA)

| Modelo | Distribuidor | Entrada / salida | Coste por 100 preguntas | Conseguir clave |
|---|---|---|---|---|
| Nemotron 3 Ultra | OpenRouter | 0,50 / 2,20 | 1,44 $ | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |
| Nemotron 3 Ultra | DeepInfra | 0,50 / 2,20 | 1,44 $ | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Nemotron 3 Ultra | Together AI | 0,60 / 3,60 | 1,92 $ | [api.together.ai › API keys](https://api.together.ai/settings/api-keys) |
| Nemotron 3.5 Lightning | Fireworks | 0,05 / 0,20 | 0,14 $ | [app.fireworks.ai › API keys](https://app.fireworks.ai/settings/users/api-keys) |

### Qwen (Alibaba)

| Modelo | Distribuidor | Entrada / salida | Coste por 100 preguntas | Conseguir clave |
|---|---|---|---|---|
| Qwen4-Max | Alibaba Model Studio (Singapur) | 1,50 / 4,50 | 3,90 $ | [Model Studio › API key](https://modelstudio.console.alibabacloud.com/?tab=playground#/api-key) |
| Qwen3.7-Plus | Alibaba Model Studio (Singapur) | 0,40 / 1,60 | 1,12 $ | [Model Studio › API key](https://modelstudio.console.alibabacloud.com/?tab=playground#/api-key) |
| Qwen3.8-Flash | Alibaba Model Studio (Singapur) | 0,15 / 0,47 | 0,39 $ | [Model Studio › API key](https://modelstudio.console.alibabacloud.com/?tab=playground#/api-key) |
| Qwen4-35B-A3B (pesos abiertos) | Alibaba Model Studio (Singapur) | 0,06 / 0,36 | 0,19 $ | [Model Studio › API key](https://modelstudio.console.alibabacloud.com/?tab=playground#/api-key) |
| Qwen3.7-Flash | OpenRouter | 0,03 / 0,13 | 0,09 $ | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |

En Model Studio, elige la región arriba a la derecha antes de crear la clave: cada región tiene sus propias claves.

### Kimi (Moonshot)

| Modelo | Distribuidor | Entrada / salida | Coste por 100 preguntas | Conseguir clave |
|---|---|---|---|---|
| Kimi K3.1 Pro | Moonshot (Kimi Platform) | 2,00 / 10,00 | 6,00 $ | [platform.kimi.ai › API keys](https://platform.kimi.ai/console/api-keys) |
| Kimi K3 | Moonshot (Kimi Platform) | 3,00 / 15,00 | 9,00 $ | [platform.kimi.ai › API keys](https://platform.kimi.ai/console/api-keys) |
| Kimi K3 | DeepInfra | 2,85 / 14,25 | 8,55 $ | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Kimi K3 | Fireworks | 3,00 / 15,00 | 9,00 $ | [app.fireworks.ai › API keys](https://app.fireworks.ai/settings/users/api-keys) |
| Kimi K3 | OpenRouter | Varía según la ruta (las fuentes no coinciden) | Entre 3 y 9 $ | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |
| Kimi K2.6 | Together AI | 1,20 / 4,50 | 3,30 $ | [api.together.ai › API keys](https://api.together.ai/settings/api-keys) |

Moonshot cerró la serie K2 a usuarios nuevos el 31-10-2026; en otros distribuidores puede seguir un tiempo.

## 3. Distribuidores de un vistazo

| Distribuidor | Qué ofrece | Ventaja | Conseguir clave |
|---|---|---|---|
| OpenRouter | Casi todos los modelos con una sola clave | Probar varios modelos sin cambiar de cuenta | [openrouter.ai › Keys](https://openrouter.ai/settings/keys) |
| NVIDIA Build | Nemotron y otros modelos abiertos | Gratis sin tarjeta | [build.nvidia.com › API keys](https://build.nvidia.com/settings/api-keys) |
| DeepInfra | Modelos abiertos | Suele ser el más barato | [deepinfra.com › Keys](https://deepinfra.com/dash/keys) |
| Together AI | Modelos abiertos | Catálogo amplio | [api.together.ai › API keys](https://api.together.ai/settings/api-keys) |
| Fireworks | Modelos abiertos | Rápido | [app.fireworks.ai › API keys](https://app.fireworks.ai/settings/users/api-keys) |
| Groq | Muy pocos modelos de texto; no tiene los de esta lista | Muy rápido | [console.groq.com › Keys](https://console.groq.com/keys) |
| Anthropic | Claude | Proveedor directo | [platform.claude.com › API keys](https://platform.claude.com/keys/api-keys) |
| OpenAI | GPT | Proveedor directo | [platform.openai.com › API keys](https://platform.openai.com/api-keys) |
| Moonshot | Kimi | Proveedor directo | [platform.kimi.ai › API keys](https://platform.kimi.ai/console/api-keys) |
| Alibaba Model Studio | Qwen | Proveedor directo | [Model Studio › API key](https://modelstudio.console.alibabacloud.com/?tab=playground#/api-key) |

Todos salvo Anthropic ofrecen una API compatible con la de OpenAI: un mismo adaptador sirve para todos cambiando la URL base, el modelo y la clave.

## 4. Qué conviene para este proyecto

- **En uso, también para la demo**: `nvidia/nemotron-3.5-super-vl:free` por OpenRouter. La cuenta tiene saldo y permite 1.000 peticiones al día.
- **Si hubiera que cambiar**: cualquier modelo barato de pago cuesta menos de 1 $ por 100 preguntas. El precio no decide; deciden la calidad en español, que obedezca las citas y la abstención y que devuelva JSON válido.
- **Candidatos a medir con `memoria eval`**: Claude Haiku 5.5, GPT-6 Luna, Qwen3.8-Flash y Nemotron 3 Ultra. Se elige el que mejor puntúe en `eval/experiments.csv`.
- **Kimi K3 y Claude Sonnet 5.5** son los más caros de la lista; solo compensan si los baratos fallan en el banco de preguntas.

<details>
<summary><b>Fuentes de la comparativa</b></summary>


- [Precios de Claude](https://platform.claude.com/docs/en/about-claude/pricing)
- [GPT-6 Luna (compareaibots)](https://compareaibots.com/gpt-6-luna-pricing/) · [GPT-5.6 Luna (layer3labs)](https://www.layer3labs.io/guides/gpt-5-6-pricing)
- [Kimi API (benchlm)](https://benchlm.ai/moonshot/api-pricing) · [Kimi K3 en OpenRouter](https://openrouter.ai/moonshotai/kimi-k3)
- [Qwen API (cloudzero)](https://www.cloudzero.com/blog/qwen-api-pricing/) · [Qwen API (benchlm)](https://benchlm.ai/alibaba/api-pricing) · [Precios de Model Studio](https://help.aliyun.com/en/model-studio/model-pricing) · [Qwen4-35B-A3B (datastudios)](https://www.datastudios.org/post/alibaba-qwen4-35b-a3b-open-weights-api-0-06-input-0-36-output) · [OpenRouter (computeprices)](https://computeprices.com/providers/openrouter)
- [Nemotron 3 Ultra frente a Kimi K3 (OpenRouter)](https://openrouter.ai/compare/moonshotai/kimi-k3/nvidia/nemotron-3-ultra-550b-a55b) · [Modelos de NVIDIA en OpenRouter](https://openrouter.ai/nvidia) · [Catálogo de NVIDIA Build](https://build.nvidia.com/models)
- [Fireworks frente a Together (maximem)](https://www.maximem.ai/blog/fireworks-vs-together-ai-pricing-2026) · [Together, Fireworks y DeepInfra (getoffgridai)](https://getoffgridai.co/articles/together-ai-vs-fireworks-vs-deepinfra-in-2026-open-model-prices-per-million-tokens/) · [Together (aipricing.guru)](https://www.aipricing.guru/together-pricing/) · [Proveedores de inferencia (infrabase)](https://infrabase.ai/blog/ai-inference-api-providers-compared)
- [Límites del gratis de OpenRouter (klymentiev)](https://klymentiev.com/blog/openrouter-free-tier) · [Modelos gratis de OpenRouter (BULDRR)](https://buldrr.com/openrouter-free-api-keys-free-models-simple-guide)

</details>
