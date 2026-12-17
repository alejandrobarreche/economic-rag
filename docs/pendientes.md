# Pendientes a 17-12

B4, X085, X086 y anexo_03 están revisados (detalle en
[`experimentos/mejoras-14-12.md`](experimentos/mejoras-14-12.md)). El índice y el almacén locales
están al día: no hace falta `memoria build`.

| Banco | Resultado | Ejecución |
|---|---:|---|
| Principal | 17/18 | `20261217-163928-6044e4` |
| v2 | 28/30 | `20261217-165111-b797c8` |
| v3 | 20/21 | `20261217-165729-e773db` |
| Guía docente | 7/7 | `20261217-170049-a4fcf5` |

Los prompts quedan congelados desde `5f33bf5`. Los aciertos son los mismos que el 15-12 en los tres
bancos comunes, y cada ejecución tiene su Excel para puntuar (`memoria eval --audit`).

## 1. Afinar la búsqueda por apartados

`anexo_03` ya explica las políticas monetaria y fiscal (`retrieval.section_passages`). Quedan:

- **Episodios cercanos**: un pasaje de 2008 puede acabar atribuido a la crisis del euro.
- **Huecos**: `anexo_03` no declara en «Lo que no puedo afirmar» que falta la política fiscal de 1929;
  solo lo dice en la síntesis.

## 2. B4: X002 sigue citando solo Wikipedia

La recuperación ampliada (45/45 y 55 candidatos) no se adopta: no arregla X002 y añade de 3 a 5
segundos por pregunta. El problema está en la selección del reranker, no en el corpus.

## 3. Redacción: lo visto el 17-12

- **Frases eliminadas por enumerar años** (X048, X049, X051): el LLM repite la enumeración en el
  reintento y se pierden 2 o 3 frases; los datos siguen en la tabla.
- **Códigos de fuente en el texto** (anexo_08): «eurostat: EA21, wb_wdi: EMU», copiado de la nota del
  agregado. `no_internal_names` no lo rechaza porque son ids de fuente, no campos.
- **Frase rescatada sin sentido** (X069): «8,4 % (IAPC, media anual)» suelto en las notas.

## 4. Opcional: medir el intérprete LLM (E1)

```bash
conda run -n economic-rag --no-capture-output memoria eval --bank v2 --set pipeline.interpreter=llm
```

Comparar `type_accuracy` y `llm_calls` con `20261215-093124-4058d1` (28/30 y 78 llamadas).

## 5. Opcional: banco común con el compañero (A4)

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
