# Pendientes a 15-12

B4 y X085 están revisados (detalle en
[`experimentos/mejoras-14-12.md`](experimentos/mejoras-14-12.md)). El índice y el almacén locales
están al día: no hace falta `memoria build`.

| Banco | Resultado | Ejecución |
|---|---:|---|
| Principal | 17/18 | `20261214-194141-acaf43` |
| v2 | 27/30 | `20261215-084428-85ec7f` |
| v3 | 20/21 | `20261214-195157-172175` |

El principal y v3 son anteriores a los arreglos de X085.

## 1. Decidir la expectativa de X086

La pregunta compara el PIB de Brasil en moneda local corriente y en dólares constantes. El banco
espera `complete`, pero las dos ejecuciones del 15-12 dan `partial` porque falta la serie en moneda
local. Decidir si la respuesta correcta es `partial` o si hay que añadir esa serie.

## 2. B4: X002 sigue citando solo Wikipedia

La recuperación ampliada (45/45 y 55 candidatos) no se adopta: no arregla X002 y el banco
principal baja de 17 a 16. El problema está en la selección del reranker, no en el corpus.

## 3. Opcional: medir el intérprete LLM (E1)

```bash
conda run -n economic-rag --no-capture-output memoria eval --bank v2 --set pipeline.interpreter=llm
```

Comparar `type_accuracy` y `llm_calls` con `20261215-084428-85ec7f` (28/30 y 79 llamadas).

## 4. Opcional: banco común con el compañero (A4)

Las 5 preguntas del Excel y las del anexo, ejecutadas en los dos repositorios. No hay nada
preparado en el repo.

## Limitaciones conocidas

- **V3_04** (trampa cualitativa) sigue pasando la puerta; el umbral denso 0,67 la rechaza,
  pero pierde X085 y pasajes relevantes de X008.
- **V3_21** falla con HTTP 422 del reranker («input rejected by content safety screening»).
  Queda fuera del denominador; errores así se registran como `error`.
- **X002** cita la enciclopedia en inglés aunque `state_economic_milestones` esté entre los
  candidatos: es selección del reranker, no falta de corpus.
- **D1** (`retrieval.reranker.english_query`) está implementado y desactivado: en v3 bajó la
  separación de V3_12 y no evitó V3_04.
- **F3**: la regla de atribución no reduce «según la enciclopedia» (16,5 % → 16,4 %).

## Entorno y cuidados

- Cada comando en un shell nuevo: `conda run -n economic-rag --no-capture-output <comando>`.
- `data/raw/` es de solo lectura y está versionado; lo derivado (`data/index/`,
  `data/warehouse.duckdb`, `data/traces/`, `eval/runs/`) no va a git.
- El índice se actualizó de forma incremental añadiendo solo las fuentes nuevas. Si se añade
  otra fuente, no hace falta reconstruir los 122 591 fragmentos: se puede ingerir y añadir
  solo los suyos (mismo procedimiento que se usó para B4 y el FRUS).
- La cuota de OpenRouter marca el ritmo: una evaluación de los tres bancos son unas 110–150
  llamadas y una pregunta gasta de 3 a 5.
