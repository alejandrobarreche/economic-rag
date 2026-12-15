# Medición del plan de mejora del 14-12

Las ejecuciones están en [`eval/experiments.csv`](../../eval/experiments.csv). Los detalles y
las respuestas por pregunta se guardan localmente en `eval/runs/`.

| Banco | Línea base | Tras el plan (índice con B4) |
|---|---:|---:|
| Principal | 16/18 | 17/18 |
| v2 | 24/30 | 26/30 |
| v3 | 16/21 | 20/21 |

Las cifras son aciertos de estado; un error del proveedor queda fuera del denominador.
En v3, el reranker rechazó V3_21 con HTTP 422 y quedó fuera del cálculo. Los aciertos del
tipo pasaron de 23/30 a 28/30 en v2, de 12/18 a 18/18 en el principal y a 22/22 en v3.
La fila de v2 se midió con la expectativa antigua de X086 (`partial`); corregida a
`complete`, esa misma ejecución da 27/30. Las comparaciones incluyen cambios de
expectativas para los países que ganaron cobertura (B1) y para X086; no miden una
intervención sobre un banco congelado.

- **A1–A3.** La línea base registra `retrieval_hit` de 1,00 en el banco principal y 0,88 en
  v2. Esas filas medían las fuentes que sobrevivieron a la puerta. Las nuevas trazas guardan
  las fuentes recuperadas *antes* del filtro, de modo que un pasaje descartado por suficiencia
  no se cuente como fallo de búsqueda. Las métricas finales de citas y cifras cuentan las
  afirmaciones del borrador que se entrega, incluidas las afirmaciones reescritas.
- **B1.** X042 devuelve una variación del PIB real surcoreano del −4,9 %. X062 recupera
  cifras de Nigeria y mantiene el estado parcial por el contexto que falta. X044 usa
  `TX.VAL.MRCH.CD.WT` de WDI para consultar mercancías sin sumar los servicios.
- **B2.** X084 en modo solo evidencias muestra el aviso de reunificación para la serie de
  WDI (1985–1995). Eurostat empieza en 1991, de modo que esa serie no cruza la ruptura.
- **B3.** `memoria coverage --text` ordena los episodios por número de fragmentos
  etiquetados. Antes de incorporar las fuentes de B4, los cuatro últimos en cobertura eran
  el plan de estabilización de Israel (0), la crisis del FMI en el Reino Unido (34), la
  deuda pública italiana (132) y las crisis bancarias nórdicas (263). Un fragmento con varias
  etiquetas cuenta en cada episodio; el recuento no mide la relevancia de sus pasajes.
- **E2, D3.** X049 recupera la serie de crecimiento real estadounidense. X051 usa la
  ventana 2006–2010 para texto y datos.
- **F1, F2.** Las trazas descartaban diferencias escritas como cifras literales y notas
  que el verificador semántico no podía contrastar porque solo recibía las filas de las
  series. En los informes nuevos, anexo_08 compara el PIB por habitante con la zona euro,
  X043 cuantifica la diferencia en 45,1 p. p. y X086 conserva el aumento del 16,9 %.

## B4 · Fuentes nuevas

Se incorporaron cinco fuentes: `state_economic_milestones` (Departamento de Estado de
EE. UU.: Plan Dawes y Plan Marshall), `frus_european_recovery` (documentos diplomáticos
sobre la OECE y la Unión Europea de Pagos), `bis_history`, `eu_integration_history` y
`bundesbank_history`. El corpus pasa a 559 documentos y 122 591 fragmentos.

Con los valores actuales de recuperación (`top_k_dense` y `top_k_bm25` en 20, 30 candidatos
para el reranker), las tres preguntas siguen como estaban: X015 ya citaba al BCE y al
Riksbank desde antes de B4, y X002 y X029 siguen citando la enciclopedia. El problema no es
el corpus: en X002 se recupera `state_economic_milestones`, pero el reranker prefiere el
artículo del patrón oro.

Con el conjunto de candidatos ampliado a 45/45 y 55 para el reranker, X029 sí cita el
Departamento de Estado (Economic Cooperation Act, más de 12 000 millones autorizados) y un
estudio académico sobre la Unión Europea de Pagos. Esa mejora exige una evaluación completa
de los tres bancos antes de cambiar `config/settings.yaml`; queda pendiente. Por eso B4
sigue sin marcar.

## D1 y D2 · Calibración de la puerta

Se usó el índice anterior a B4 y `llm.provider=none` para aislar la recuperación y la puerta.
En esa modalidad, `evidence_only` cuenta como acierto tanto para `complete` como para
`partial`; las cifras se comparan solo dentro de este experimento.

| Variante | Principal | v2 | v3 |
|---|---:|---:|---:|
| Umbrales vigentes (`0,07` reranker y `0,58` denso) | 18/18 | 29/30 | 20/21 |
| Consulta ampliada en inglés, umbrales vigentes | — | — | 20/21 |
| Consulta ampliada, umbrales `0,08` y `0,60` | — | — | 20/21 |
| Consulta original, umbral denso `0,67` | 18/18 | 28/30 | 21/21 |

La ampliación en inglés subió el mejor pasaje inglés de V3_11 de 0,085 a 0,090,
pero bajó el de V3_12 de 0,160 a 0,135 y dejó pasar la misma trampa, V3_04. Se mantiene
desactivada. El umbral denso de 0,67 rechaza V3_04, pero pierde X085 y los pasajes de la
Reserva Federal de X008 (conserva un pasaje enciclopédico). Se mantienen los umbrales
vigentes. V3_21 quedó fuera de las tres variantes de v3 por un HTTP 422 del reranker.

## F3 · Atribución y estilo

En las 32 preguntas con afirmaciones finales en ambas muestras, los informes iniciales
(`20261214-171544-9e63cb`, `20261214-172207-40eaa1`) tenían 33 de 200 afirmaciones con
«según la enciclopedia», «según una obra de referencia» o variantes. Los informes posteriores
(`20261214-192036-6449df`, `20261214-192750-a7889d`) tienen 36 de 219: 16,5 % frente a
16,4 %. Las respuestas con dos o más atribuciones de este tipo pasan de 7 a 8.

El recuento no muestra una reducción apreciable de la fórmula de estilo. La regla
`attribution` comprueba si el editor nombrado coincide con una fuente citada; el recuento,
que además compara ejecuciones con otros cambios, no mide causalmente ese control.

## Discrepancias de estado en la última ejecución

- **X086** pasa de `partial` a `complete`: conserva la variación del 16,9 % que antes
  eliminaba la verificación. La expectativa se actualizó a `complete`.
- **X085** pasa de `partial` a `insufficient`: el reintento llegó sin afirmaciones y sustituyó
  al primer borrador, que tenía una válida. Corregido el 15-12 (ver abajo).
- **V3_04** sigue pasando la puerta (`complete` cuando se espera `insufficient`): es la
  trampa cualitativa que el umbral 0,67 resolvería a costa de X085.

## Revisión del 15-12

### B4: recuperación ampliada, no se adopta

`top_k_dense` y `top_k_bm25` en 45 y 55 candidatos para el reranker, frente a 20/20 y 30:

| Banco | Referencia | Ampliada | Ejecución |
|---|---:|---:|---|
| Principal | 17/18 | 16/18 | `20261215-082336-9bc92e` |
| v2 | 26/30 | 27/30 | `20261215-083157-58f90c` |
| v3 | 20/21 | 20/21 | `20261215-083712-343dc3` |

- `retrieval_hit` sigue en 1,00 y el acierto de tipo no cambia.
- X029 cita dos fuentes nuevas (`varios_historia` y `state_economic_milestones`) entre siete.
- X002 sigue citando solo Wikipedia y `anexo_03` baja de `complete` a `partial`: no se cumple el
  criterio de adopción.
- La latencia media sube entre 3 y 5 segundos por pregunta.

`anexo_03` y X086 bajan porque el LLM añade huecos al borrador. X086 también baja con la
configuración vigente (`20261215-084428-85ec7f`) y `anexo_03` también
(`20261215-085434-e8d495`): ninguna de las dos bajadas se debe a la recuperación. La decisión se
apoya en que X002 no mejora y en la latencia, no en el banco principal.

### X085: dos fallos corregidos

- **Reintento vacío**: si el último borrador no tiene afirmaciones válidas, se parte del más
  reciente que sí las tenga.
- **Desglose por países**: las respuestas `partial` anteriores citaban solo la enciclopedia y
  llegaban a decir que no había series por países. JST tiene la tasa anual de 1970–1979 de nueve,
  y «Europa Occidental» (`WEU`) los muestra ahora por separado, sin calcular una media. La
  expectativa sigue en `partial`, porque ninguna fuente publica la cifra conjunta.

Con los dos arreglos y la configuración vigente, v2 queda en 27/30 (`20261215-084428-85ec7f`):
X085 pasa a `partial`, X086 baja a `partial` y siguen fallando X061 y X077.

### X086: se corrige la expectativa, no el sistema

El 14-12 se cambió de `partial` a `complete` por una ejecución que no avisaba de que falta el PIB en
moneda local y que además decía, en contra de su propia tabla, que el PIB de 1990 quedó por debajo
del de 1980. `partial` es lo correcto. Con esa expectativa, la ejecución `20261215-084428-85ec7f`
pasa de 27/30 a 28/30. La del 14-12 (`20261214-194741-86e5e8`) sigue en 26/30, porque se midió
con la expectativa `partial`. Las filas de `experiments.csv` conservan el valor original.

En el código, si se pide moneda local y solo hay series en dólares, la respuesta lo declara y avisa
cuando la inflación anual alcanza `retrieval.high_inflation_pct`. La comprobación
`level_comparison` rechaza comparaciones con el nivel de un año que los datos desmienten: de las
5243 afirmaciones de las trazas guardadas rechaza solo la de X086.

### Medición final del 15-12

| Banco | Resultado | Ejecución |
|---|---:|---|
| Principal | 16/18 | `20261215-085434-e8d495` |
| v2 | 28/30 | `20261215-085523-244094` |
| v3 | 20/21 | `20261215-085754-2df608` |

Parte de las respuestas salió de la caché, así que la latencia de estas filas no es comparable.

### anexo_03: búsqueda por apartados, se adopta

La pregunta «¿Qué diferencias existen entre las crisis de 1929 y 2008?» solo hacía dos búsquedas
generales y recuperaba Wikipedia, aunque el corpus tiene pasajes sobre las políticas de ambas
crisis. Ahora, al comparar episodios, los apartados con `search_query` en
`config/answer_templates.yaml` (política monetaria y fiscal) se buscan también por episodio y
añaden hasta `retrieval.section_passages` pasajes cada uno (2; con 0 se desactiva).

| Banco | Sin ella | Con ella | Ejecución |
|---|---:|---:|---|
| Principal | 16/18 | 17/18 | `20261215-093034-7581be` |
| v2 | 28/30 | 28/30 | `20261215-093124-4058d1` |
| v3 | 20/21 | 20/21 | `20261215-093205-712394` |

`anexo_03` pasa de `partial` a `complete` y cita `bde_crisis_2008_2014`. Es la única pregunta de los
bancos que la activa y llega a responderse (V3_21 también compara episodios, pero falla antes con
el HTTP 422 del reranker): el resultado descarta efectos en las demás, pero no mide si funciona
en general. Se probaron aparte otras cuatro comparaciones:

- 1973 y 2008, y 2008 y la covid-19: explican las políticas de las dos crisis con citas.
- Gran Depresión y deuda europea: pasa de `partial` a `complete`, pero atribuye a la crisis del
  euro las bajadas de tipos de septiembre de 2008, que están en un pasaje añadido por esta búsqueda.
- Crisis asiática y 2008: sin cambios, porque «se diferencian» no se reconocía como comparación.
  Corregido después en `COMPARATIVE_TERMS`; ningún plan de los tres bancos cambia.

Son cuatro llamadas más al reranker por pregunta de dos episodios. Si el reranker rechaza una de
esas búsquedas, la respuesta sigue sin ella y queda anotado en `Trace.notes`.
