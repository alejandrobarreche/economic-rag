# Pendientes al cierre del 14-12

Estado al terminar la sesión del 14-12, para continuar mañana sin repetir trabajo.

- `main` con el plan del 14-12 cerrado y esta nota commiteada, **sin push**.
- `ruff check .`, `ruff format --check .` y `pytest` en verde.
- Índice y almacén locales al día: 559 documentos, 122 591 fragmentos, con las cinco fuentes
  de B4 y `frus_european_recovery`. No hace falta `memoria build`.
- El worktree `../economic-rag-wt` y la rama `wip/plan-1412-c` están borrados; su contenido
  se fusionó en `main` (`da58aac`, `f83883f`).

Resultados de la evaluación final (detalle en
[`experimentos/mejoras-14-12.md`](experimentos/mejoras-14-12.md)):

| Banco | Línea base | Ahora |
|---|---:|---:|
| Principal | 16/18 | 17/18 |
| v2 | 24/30 | 26/30 (27/30 con X086 corregido) |
| v3 | 16/21 | 20/21 |

Ejecuciones de referencia: `20261214-194141-acaf43` (principal), `20261214-194741-86e5e8`
(v2), `20261214-195157-172175` (v3).

## 1. Cerrar B4: probar la recuperación ampliada

**Por qué.** Las cinco fuentes nuevas están ingeridas, pero con los valores actuales
(`top_k_dense` y `top_k_bm25` en 20, 30 candidatos para el reranker) X002 y X029 siguen
citando Wikipedia. Con 45/45 y 55 candidatos, X029 pasa a citar al Departamento de Estado
(Economic Cooperation Act, más de 12 000 millones autorizados) y un estudio académico sobre
la Unión Europea de Pagos. Está comprobado en una sola pregunta; falta ver que no rompa el
resto.

**Comprobar rápido una pregunta, sin evaluación completa** (gasta 3–5 llamadas):

```bash
conda run -n economic-rag --no-capture-output memoria ask \
  "¿Qué papel desempeñó el Plan Marshall en la reconstrucción comercial y financiera de Europa tras la Segunda Guerra Mundial?" \
  --set retrieval.top_k_dense=45 --set retrieval.top_k_bm25=45 \
  --set retrieval.reranker.candidates=55
```

Hay que ver `state_economic_milestones` o `varios_historia` entre las fuentes.

**Evaluación de los tres bancos** (unas 110–150 llamadas; la cuota gratuita es de 1000 al día):

```bash
conda run -n economic-rag --no-capture-output sh -ec '
memoria eval --set retrieval.top_k_dense=45 --set retrieval.top_k_bm25=45 --set retrieval.reranker.candidates=55
memoria eval --bank v2 --set retrieval.top_k_dense=45 --set retrieval.top_k_bm25=45 --set retrieval.reranker.candidates=55
memoria eval --bank v3 --set retrieval.top_k_dense=45 --set retrieval.top_k_bm25=45 --set retrieval.reranker.candidates=55
'
```

Si la cuota está justa, añadir `--set llm.max_retries=0 --set retrieval.reranker.max_retries=0`;
así un fallo se cuenta como error en vez de reintentar.

**Criterio para adoptarlo.** Ningún banco baja de `status_accuracy` ni de `type_accuracy`,
`retrieval_hit` sigue en 1,00 y X002/X029 citan fuentes institucionales o académicas. Las
filas nuevas quedan en `eval/experiments.csv` con la columna `overrides`.

**Si mejora:**

1. Cambiar en `config/settings.yaml`: `retrieval.top_k_dense: 45`,
   `retrieval.top_k_bm25: 45`, `retrieval.reranker.candidates: 55`.
2. `memoria docs` (regenera `docs/fuentes.md`, `docs/cobertura.md`, `docs/schemas/` y
   `docs/diagramas/`).
3. Repetir una evaluación sin `--set` para dejar la fila definitiva.
4. Marcar B4 `[x]` en [`plan.md`](plan.md) y anotar el resultado en
   [`experimentos/mejoras-14-12.md`](experimentos/mejoras-14-12.md).
5. Commit `feat(retrieval): ampliar el conjunto de candidatos` (o `fix`, según el caso).

**Si no mejora.** Dejar `config/settings.yaml` como está, anotar la decisión en el plan (como
se hizo con D1 y D2) y mantener B4 sin marcar.

## 2. Revisar la regresión de X085

`20261214-194741-86e5e8` dejó X085 en `insufficient` cuando el banco espera `partial`. La
respuesta explica que ninguna fuente publica el agregado de Europa Occidental en los años
setenta, pero ya no ofrece el desglose por países que daba antes. Decidir entre:

- recuperar el desglose por países en la respuesta (lo que espera el banco), o
- cambiar la expectativa a `insufficient` porque la abstención es correcta.

No cambiar la expectativa sin justificarlo en el informe: es el caso que D2 usa para explicar
por qué no se sube `min_dense_similarity` a 0,67.

## 3. Opcional: medir el intérprete LLM (E1)

```bash
conda run -n economic-rag --no-capture-output memoria eval --bank v2 --set pipeline.interpreter=llm
```

Comparar `type_accuracy` y `llm_calls` con la fila `20261214-194741-86e5e8` (28/30 y 69
llamadas). El heurístico ya acierta el tipo en 28/30, así que solo compensa si el LLM sube
claramente el tipo sin disparar las llamadas.

## 4. Opcional: banco común con el compañero (A4)

Las 5 preguntas del Excel y las del anexo, ejecutadas en los dos repositorios. Es la única
forma de comparar los dos sistemas; no hay nada preparado en el repo.

## 5. Push

`main` tiene los commits locales sin subir. Preguntar antes de hacerlo; después:

```bash
git push origin main
```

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
