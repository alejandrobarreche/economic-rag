# Flujo de respuesta

**Finalidad**: describir qué ocurre entre la pregunta y la respuesta, qué contrato sale de cada etapa y qué se envía al LLM.
**Código**: `src/memoria/pipeline/`. **Contratos**: `src/memoria/contracts/` (esquemas en `docs/schemas/`).

## 1. Las 7 etapas

| # | Etapa | Módulo | Entrada | Salida (contrato) | ¿LLM? |
|---|---|---|---|---|---|
| 1 | Interpretar | `interpret.py` | Pregunta + catálogos | `QueryPlan` | Opcional (`pipeline.interpreter: llm`); por defecto, reglas en código |
| 2 | Validar | `validate.py` | `QueryPlan` | `ValidatedPlan` (plan limpio + `PlanIssue`) | No |
| 3 | Recuperar | `retrieve.py`, `data_tool.py` | `ValidatedPlan` | `EvidenceSet` (evidencias `E1…En`) | No |
| 4 | Puerta de suficiencia | `gate.py` | `EvidenceSet` | `GateDecision` + `EvidenceSet` filtrado | No |
| 5 | Redactar | `draft.py`, `render.py` | `DraftInput` (pregunta, plan, plantilla, evidencias, marcadores, huecos) | `Draft` | **Sí** |
| 6 | Verificar | `verify.py` | `Draft` + `EvidenceSet` | `VerificationReport` | 6a en código; 6b con el LLM (`semantic_check`, activada) |
| 7 | Ensamblar | `assemble.py` | Todo lo anterior | `Answer` + `Trace` | No |

`pipeline/run.py` encadena las etapas en `answer_question(question, settings, evidence_only=False)` y mide el tiempo de cada una en `Trace.timings_ms`.

### Etapa 1 · Interpretar

- **`heuristic`** (sin LLM): busca en la pregunta, sin tildes y en minúsculas, los sinónimos de los catálogos (primero episodios, luego indicadores y territorios, siempre la coincidencia más larga), años, rangos («entre 2008 y 2015», «desde 2000 hasta 2010»), décadas («años setenta») y episodios («durante la pandemia» → `covid19`).
- Divide la pregunta en cláusulas por «y + interrogativo» («… y qué opinaban…»). Una cláusula con indicadores es un bloque cuantitativo; sin ellos, cualitativo. Una cláusula elíptica («y cómo se comparó con el de Europa») hereda los indicadores de la anterior.
- Reglas de tipo, en este orden: `out_of_scope` (años futuros, todo anterior a `year_min`, tema ajeno, peticiones de inventar datos o consejos de inversión) → `aggregate` (cifras de territorios agregados) → `comparative` («diferencias», «se diferencian», «se parecen», «comparar», «frente a», «vs», o varios episodios) → `mixed` (cifras y causas/políticas/relación, o bloques de ambos tipos) → `quantitative` → `qualitative`.
- Subpreguntas: una por episodio comparado y una por bloque cualitativo o cuantitativo. Una pregunta con cifras sin territorio usa `WLD`; un nombre propio tras «de/en» (con o sin artículo) que no está en los catálogos es un territorio desconocido, no `WLD`.
- **Seguimiento** (`memoria ask --follow <traza>`): antes de interpretar, lo que la pregunta no dice (indicador o episodio, territorio, periodo) se toma del plan de la traza anterior y se añade entre paréntesis (`pipeline/follow.py`, sin LLM). La traza guarda `follows` y `resolved_question`.
- **`llm`**: envía `config/prompts/interpret.md`, el catálogo resumido (ids y nombres) y el JSON Schema de `QueryPlan`. Si el JSON no valida, reintenta una vez con el error; si vuelve a fallar, usa `heuristic` y lo anota en `Trace.notes`.

### Etapa 2 · Validar

- Elimina indicadores y territorios que no están en los catálogos (`unknown_indicator`, `unknown_territory`).
- Recorta los periodos a `[year_min, año actual]` (`period_out_of_range`, `future_period`).
- Si una subpregunta se queda sin territorios, sin indicadores o sin periodo dentro del alcance, se elimina (`PlanIssue.dropped = true`) y pasa a «Lo que no puedo afirmar».
- Si el plan es `out_of_scope` o no queda ninguna subpregunta, el flujo salta a ensamblar con `insufficient`: **0 llamadas al LLM**.

### Etapa 3 · Recuperar

- **Texto** (subpreguntas sin indicadores): búsqueda densa (`top_k_dense`) y BM25 (`top_k_bm25`) con filtros por periodo y episodio, fusión RRF (`k = rrf_k`) y `top_k_final`. BM25 recibe además los términos en inglés (`name_en`, `synonyms_en`) de los episodios e indicadores y `query_en` del intérprete LLM; la densa y el reranker, solo la consulta en español. Se guarda la similitud densa (coseno) de cada fragmento para la puerta. Con `retrieval.reranker.enabled`, el reranker registrado en `retrieval.reranker.provider` (`api` por OpenRouter o `cross_encoder` local) reordena los `candidates` primeros de la fusión antes de cortar a `top_k_final`.
- **Vecinos**: las `neighbor_top_n` mejores evidencias de texto de cada subpregunta llevan el fragmento anterior y el siguiente del documento (`context_before`, `context_after`) si no son ya evidencias. Forman parte de la misma evidencia: las cifras y años que contienen valen en la verificación.
- **Variedad**: como mucho `max_per_document` fragmentos por documento; las copias (coseno ≥ `dedup_similarity`) y lo que sobra del mismo artículo en otro idioma (`same_article`) se anotan en `Evidence.concordant` y no se envían al LLM.
- **Apartados al comparar episodios**: si al menos dos subpreguntas de texto tratan episodios distintos, cada apartado de la plantilla con `search_query` se busca también por episodio y añade hasta `section_passages` pasajes nuevos (`Evidence.section_id`), sin vecinos. Cada uno supera los umbrales de la puerta dentro de su propia búsqueda y solo se conserva si la subpregunta ya tiene respaldo general. Si el reranker rechaza la búsqueda, se omite y se anota en `Trace.notes`.
- **Caché**: las puntuaciones del reranker y las respuestas del LLM se guardan en `data/cache/` (`retrieval.reranker.cache`, `llm.cache`); con `pipeline.replay_on_failure`, si la API falla se usa la guardada y `Answer.replayed` lo dice.
- **Respaldo sin LLM** (`pipeline.llm_fallback`): si el LLM falla y no hay respuesta guardada, el flujo puede interpretar por reglas y muestra solo las evidencias (pasajes citados y tablas con sus cifras), con un aviso, estado `evidence_only` y `Answer.fallback`. La puerta de suficiencia sigue aplicándose. `memoria eval` cuenta este respaldo como error.
- **Datos** (subpreguntas con indicadores): `data/queries.py` con plantillas SQL y parámetros enlazados (`?`). El LLM nunca escribe SQL. Agregados: primero el publicado por la fuente (`source_codes`); si no, se calcula con `members` y el método del catálogo solo para los periodos en que todos los miembros tienen dato, con `aggregation_note`.
- Una evidencia de datos por indicador y fuente, con filas, estadísticas por territorio (`SeriesStats`), conflictos con otras fuentes (`Conflict`, sin promediar) y el SQL exacto con sus parámetros.
- Las evidencias se numeran `E1…En` por orden de subpregunta.

### Etapa 4 · Puerta de suficiencia

| Subpregunta | Suficiente si |
|---|---|
| Texto | Al menos `min_evidence_per_subquestion` fragmentos con similitud ≥ `min_dense_similarity`. Con reranker, además: puntuación ≥ `min_rerank_score` y ≥ `min_rerank_ratio` × la mejor de la subpregunta (salvo que llegue a `strong_rerank_score`); la similitud densa solo se exige con `require_dense_with_rerank`. Los que no llegan se descartan |
| Datos | Para cada indicador × territorio, la fracción de años pedidos con dato ≥ `min_period_coverage`. Los años que faltan van a `missing_periods` |

`GateDecision.status`: `sufficient` (todas), `partial` (alguna) o `insufficient` (ninguna). Con `insufficient` no se llama al LLM. Las subpreguntas sin evidencia van a `EvidenceSet.gaps`.

### Etapa 5 · Redactar

Se envía al LLM `config/prompts/draft.md` como instrucciones y un `DraftInput` en JSON con la pregunta, el tipo y cómo se organiza (`type_guidance`), las secciones de la plantilla con lo que va en cada una (`guidance`), las subpreguntas, las evidencias (texto, o filas y estadísticas de datos), **la lista explícita de marcadores** de cada evidencia de datos, los huecos y, en un reintento, los fallos del borrador anterior. En una serie con más de `pipeline.max_rows_to_llm` filas solo van las de inicio, fin, máximo, mínimo y los años de la pregunta, con `rows_omitted`; los marcadores de todos los años siguen siendo válidos. Si alguna evidencia de texto contiene términos de `config/glossary.yaml`, van en `glossary`. El LLM devuelve un `Draft`. `render.py` sustituye después cada marcador por el valor real.

### Etapa 6 · Verificar

Comprobaciones en código (sección 3). Si alguna falla, se reintenta la redacción una vez (`max_draft_retries`) con la lista de fallos. Si vuelve a fallar:

- Se parte del último borrador; si no le queda ninguna afirmación válida, del más reciente que sí la tenga.
- Si el último borrador no llegó a la comprobación semántica (falló en código), las afirmaciones que sí pasan las comprobaciones en código la pasan ahora (1 llamada): ninguna afirmación llega a la respuesta sin ella.
- Con `pipeline.rescue_claims`, las afirmaciones cuyo único fallo es `semantic_support` se envían al LLM con la tarea `rewrite` (`config/prompts/rewrite.md`) para limitarlas a lo que dice su evidencia; se verifican otra vez en código y con la comprobación semántica, y las que pasan quedan con `rescued: true`.
- Las demás afirmaciones que fallan se eliminan y las subpreguntas que se quedan sin afirmaciones pasan a «Lo que no puedo afirmar».

Cada afirmación guarda el veredicto semántico en `support` (`partial` = respaldada en parte, para que la interfaz pueda señalarla). El borrador final queda en `Trace.final_draft`.

### Etapa 7 · Ensamblar

Construye el `Answer` (secciones de la plantilla, tablas, «Lo que no puedo afirmar…» y «Fuentes») y guarda la `Trace` en `data/traces/<AAAAMMDD-HHMMSS>-<id>.json` si `pipeline.save_traces`.

## 2. Marcadores

Sintaxis: `{{E<n>:<territorio>:<periodo|estadística>}}`.

| Ejemplo | Valor |
|---|---|
| `{{E3:ESP:2015}}` | Valor de la evidencia E3 para España en el periodo `2015` |
| `{{E3:ESP:2015-Q2}}` | Valor trimestral |
| `{{E3:ESP:change_abs}}` | Estadística de la serie de España en E3 |
| `{{E3:GRC-ESP:end}}` | Diferencia entre Grecia y España al final del periodo. Se ofrece con el valor más alto delante, así que siempre es positiva |

Estadísticas: `start`, `end`, `min`, `max`, `mean`, `change_abs` (final − inicial), `change_pct` (variación porcentual), `cagr` (tasa anual compuesta, %).

Formato al renderizar: coma decimal, punto de miles, un decimal para porcentajes y dos para el resto, ninguno a partir de 1.000, seguido de la unidad. `change_abs` de una serie en % se expresa en puntos porcentuales (`p. p.`). Una variación negativa tras «caída de», «cayó un» y similares se escribe sin signo. Al ensamblar, cada sección escribe la unidad completa la primera vez y después la abrevia («euros por habitante»), salvo que haya salido otra unidad con la misma forma breve (dólares corrientes y constantes). La comprobación semántica recibe las unidades completas.

## 3. Comprobaciones

| Nombre (`constants.py`) | Falla si |
|---|---|
| `citations_exist` | Una afirmación cita un id que no existe |
| `claim_has_citation` | Una afirmación no tiene citas, o una interpretación no cita ninguna evidencia de texto |
| `placeholders_resolve` | Un marcador no corresponde a una evidencia de datos citada, territorio, periodo o estadística disponible |
| `no_literal_numbers` | Hay cifras que no son años permitidos ni aparecen literalmente en una evidencia de texto citada |
| `years_in_evidence_range` | Un año queda fuera del periodo de las evidencias citadas (salvo que aparezca literalmente en un texto citado) |
| `price_basis_consistent` | El texto dice «real», «nominal», «a precios constantes» o «corrientes» y contradice el `price_basis` citado. Negarlo («una tasa no es real ni nominal») no cuenta como decirlo |
| `subquestions_covered` | Una subpregunta con evidencia no tiene afirmaciones ni entrada en `unknowns` |
| `conflicts_disclosed` | Se cita una evidencia con conflicto que no está en `conflicts_disclosed` |
| `dates_coherent` | La afirmación solo cita textos con fecha de publicación y todos son anteriores a un año que menciona (salvo que ese año esté escrito en el texto). Sin fecha, no se comprueba |
| `attribution` | La afirmación atribuye algo a una institución («según la Reserva Federal…», «el FMI señala…») y ninguna evidencia citada es de ese editor. Las instituciones y sus editores están en `INSTITUTIONS` (`pipeline/verify.py`) |
| `level_comparison` | La afirmación compara con un año («por debajo del nivel de 1980») y los datos citados dicen lo contrario en todas las lecturas posibles. Si la frase es ambigua, lleva una negación o cita textos, no se comprueba |
| `difference_sign` | Un marcador de diferencia `A-B` da un valor negativo («superaba en −2,9 p. p.»). El detalle indica el marcador en el orden correcto para el reintento |
| `no_internal_names` | La afirmación escribe un campo o un valor interno de los contratos (`price_basis`, `not_applicable`…). Los de una sola palabra (`conflicts`) solo cuentan entre comillas invertidas |
| `no_repeated_data` | Todos los marcadores de la afirmación ya han salido en frases anteriores de la misma sección (detalle: «repite datos de cN») |
| `semantic_support` | Con `pipeline.semantic_check` (activada): el LLM juzga la afirmación `unsupported`. Solo se ejecuta si el borrador ha pasado las comprobaciones en código; si falla, se reintenta la redacción como con cualquier otra comprobación |

## 4. Estados de la respuesta

| Estado | Cuándo | Markdown |
|---|---|---|
| `complete` | Todas las subpreguntas respondidas y verificadas, sin huecos ni problemas de validación | Secciones + tablas + Fuentes |
| `partial` | Hay afirmaciones verificadas y también huecos | Igual + «Lo que no puedo afirmar con la evidencia disponible» |
| `insufficient` | Fuera de alcance, puerta `insufficient` o ninguna afirmación verificada | Empieza exactamente con «No dispongo de evidencia suficiente para responder» y, en la segunda línea, el motivo |
| `evidence_only` | `--evidence-only`: sin LLM | Evidencias con citas y tablas, sin redacción |

## 5. Plantillas por tipo

| Tipo | Secciones |
|---|---|
| `qualitative` | Contexto, Causas, Respuestas de política económica, Consecuencias |
| `quantitative` | Resumen, Datos, Notas sobre los datos |
| `comparative` | Origen, Transmisión, Política monetaria, Política fiscal, Impacto, Síntesis |
| `aggregate` | Resumen, Datos, Método de agregación |
| `mixed` | Explicación, Datos, Notas sobre los datos |

Siempre se añaden al final «Fuentes» y, si hay huecos, «Lo que no puedo afirmar con la evidencia disponible». Solo se muestran las secciones con contenido.

## 6. Coste por pregunta

| Caso | Llamadas al LLM |
|---|---|
| Fuera de alcance o puerta `insufficient` | 0 |
| `--evidence-only` | 0 |
| Normal (intérprete heurístico, comprobación semántica activada) | 2 (redactar + comprobar) |
| Normal con `pipeline.semantic_check: false` | 1 (redactar) |
| Normal con `pipeline.interpreter: llm` | 3 (interpretar + redactar + comprobar) |
| Con un reintento de redacción | Hasta 4 (6 si además el intérprete LLM reintenta) |
| Con rescate de afirmaciones (`rescue_claims`) | 2 más: reescribir y volver a comprobar |

El diagrama con la configuración actual, con cada paso opcional encendido o apagado en su sitio, se genera en [`diagramas/flujo-respuesta.md`](diagramas/flujo-respuesta.md) (`memoria docs`). Para ver una variante: `memoria diagram --set pipeline.semantic_check=false`.

## 7. Ejemplo completo

Pregunta: «¿Cómo evolucionó el desempleo en España entre 2008 y 2015?». **Todos los valores son ficticios.**

**Plan (`QueryPlan`)**

```json
{
  "question": "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?",
  "type": "quantitative",
  "language": "es",
  "subquestions": [
    {"id": "q1", "text": "¿Cómo evolucionó el desempleo en España entre 2008 y 2015?",
     "type": "quantitative", "episodes": ["gfc_2008"], "period": [2008, 2015],
     "territories": ["ESP"], "indicators": ["unemployment_rate"]}
  ],
  "template": "quantitative",
  "out_of_scope_reason": null
}
```

**Evidencia (`EvidenceSet`, resumida)**

```json
{
  "evidences": [{
    "evidence_id": "E1", "kind": "data", "subquestion_ids": ["q1"],
    "citation": {"source_id": "fuente_ficticia", "title": "Serie ficticia de desempleo",
                 "publisher": "Editor ficticio", "url": null, "downloaded_at": "2026-01-15",
                 "series_code": "UNEMP"},
    "rows": [{"indicator_id": "unemployment_rate", "territory": "ESP", "period": "2008",
              "value": 12.0, "unit": "% de la población activa",
              "price_basis": "not_applicable", "base_year": null, "source_id": "fuente_ficticia"},
             {"indicator_id": "unemployment_rate", "territory": "ESP", "period": "2015",
              "value": 21.5, "unit": "% de la población activa",
              "price_basis": "not_applicable", "base_year": null, "source_id": "fuente_ficticia"}],
    "stats": [{"indicator_id": "unemployment_rate", "territory": "ESP",
               "source_id": "fuente_ficticia", "start_period": "2008", "end_period": "2015",
               "start": 12.0, "end": 21.5, "max": 25.0, "max_period": "2013",
               "change_abs": 9.5, "n": 8, "missing_periods": []}],
    "sql": "SELECT … FROM observations WHERE … \n-- parámetros: [[\"unemployment_rate\"], [\"ESP\"], 2008, 2015, null, null]"
  }],
  "coverage": {"q1": ["E1"]},
  "gaps": {}
}
```

**Marcadores enviados al LLM para E1**: `{{E1:ESP:2008}}` … `{{E1:ESP:2015}}`, `{{E1:ESP:start}}`, `{{E1:ESP:end}}`, `{{E1:ESP:max}}`, `{{E1:ESP:change_abs}}`…

**Borrador (`Draft`)**

```json
{
  "claims": [
    {"claim_id": "c1", "section": "summary", "subquestion_id": "q1", "kind": "figure",
     "text": "La tasa de desempleo de España pasó de {{E1:ESP:start}} en 2008 a {{E1:ESP:end}} en 2015, con un máximo de {{E1:ESP:max}} en 2013.",
     "evidence_ids": ["E1"]}
  ],
  "unknowns": [],
  "conflicts_disclosed": []
}
```

**Respuesta (`Answer.markdown`, resumida)**

```markdown
## Resumen
La tasa de desempleo de España pasó de 12,0 % de la población activa en 2008 a 21,5 % de la población activa en 2015, con un máximo de 25,0 % de la población activa en 2013. [E1]

## Tablas de datos
| Indicador | Territorio | Periodo | Valor | Unidad | Nominal/real | Año base | Fuente |
| … |

## Fuentes
- [E1] Serie ficticia de desempleo — Editor ficticio. Serie UNEMP. Descargado el 2026-01-15.
```
