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
- **X085** pasa de `partial` a `insufficient`: la respuesta explica por qué ninguna fuente
  publica el agregado de Europa Occidental, pero ya no ofrece el desglose por países. Se
  conserva la expectativa `partial` y queda como regresión conocida.
- **V3_04** sigue pasando la puerta (`complete` cuando se espera `insufficient`): es la
  trampa cualitativa que el umbral 0,67 resolvería a costa de X085.
