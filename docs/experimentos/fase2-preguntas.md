# Fase 2 · Las dos preguntas de prueba

Ejecutadas el 2026-11-29 con `memoria ask --evidence-only` (sin LLM). Índice `structured` con Qwen3-Embedding-0.6B.

## 1. Cualitativa

> ¿Qué medidas se acordaron en los Pactos de la Moncloa para frenar la inflación?

| Evidencia | Fuente | Dónde |
|---|---|---|
| E1–E5, texto | Los Pactos de la Moncloa (texto completo), 1977 | págs. 6, 10 y 32–33 |
| E6, datos | World Development Indicators, `FP.CPI.TOTL.ZG` | España: 24,5 % (1977), 19,8 % (1978) |

**Primer intento, fallido.** «Pactos de la Moncloa» no estaba en ningún catálogo. La pregunta salió sin territorio ni periodo, y el intérprete pidió la inflación mundial de 1980 a 2025 con 45 notas de discrepancia, una por año.

**Arreglo.**
- Hechos concretos (`events`) dentro de cada episodio de `config/episodes.yaml`, con su territorio y fechas: Pactos de la Moncloa, Plan Marshall, quiebra de Lehman y rescate de Grecia.
- Las discrepancias se resumen en una nota por territorio y par de fuentes.

## 2. Cuantitativa

> ¿Cómo evolucionó la tasa de paro en España entre 2008 y 2013?

| Evidencia | Fuente | Serie | Valores |
|---|---|---|---|
| E1 | Eurostat | `PC_ACT` (15–74 años) | 17,9 % (2009) → 26,1 % (2013); falta 2008 |
| E2 | FMI, WEO | `LUR` | 11,2 % (2008) → 26,1 % (2013) |
| E3 | Jordà-Schularick-Taylor | — | 11,3 % (2008) → 26,1 % (2013) |
| E4 | Banco Mundial, WDI | `SL.UEM.TOTL.ZS` | — |

Todas las series vienen con su unidad (% de la población activa), su territorio y su fuente.

## Pendiente para la Fase 4

- Ningún pasaje de texto del Banco de España acompaña a la pregunta de paro.
- En otras búsquedas aparecen fragmentos casi vacíos (notas al pie, índices).
- La serie de Eurostat empieza en 2009.
