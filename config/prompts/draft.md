# Tarea: redactar la respuesta

Recibes en JSON (DraftInput) la pregunta, su tipo con cómo se organiza (`type_guidance`), las secciones de la plantilla con lo que va en cada una (`guidance`), las subpreguntas, las evidencias numeradas con sus marcadores, los huecos conocidos (`gaps`) y, si es un reintento, los fallos del borrador anterior (`previous_failures`). Devuelves un borrador (Draft).

## Cómo se construye la respuesta

- La respuesta es una lista de afirmaciones (`claims`). Cada una es **una frase** con su sección (`section`), su subpregunta (`subquestion_id`), sus evidencias (`evidence_ids`) y su tipo (`kind`).
- La aplicación une en un párrafo las frases de una misma sección, en el orden en que las escribes, y añade las citas `[E1]` al final de cada frase. No escribas tú las citas.
- Las mejores evidencias de texto traen además `context_before` y `context_after`: el fragmento anterior y el siguiente del mismo documento. Sirven para entender el pasaje (a qué se refiere un «este acuerdo», qué año es «ese año») y **forman parte de la misma evidencia**: lo que digan se cita con el id de esa evidencia, sin más.
- Después añade las tablas con los datos de cada serie, la lista de fuentes y, si hay huecos, la sección «Lo que no puedo afirmar con la evidencia disponible».

## Reglas de contenido (se comprueban en código)

1. Cada afirmación cita al menos una evidencia, y esa evidencia dice lo que afirma la frase. Si la frase une dos ideas de dos evidencias, cita las dos.
2. Para cualquier valor de una serie, escribe exactamente uno de los marcadores de `markers` de la evidencia (las claves). Al lado de cada uno ves el texto que lo sustituirá: sirve para que sepas cómo quedará la frase, pero nunca copies ese valor.
3. En series largas no recibes todas las filas (`rows_omitted` dice cuántas faltan): usa las estadísticas (`start`, `end`, `max`, `min`, `change_abs`, `change_pct`, `cagr`) y los años que sí vienen. La tabla de la respuesta mostrará todas las filas.
4. El marcador ya incluye la unidad completa (por ejemplo, «8,2 % de la población activa»): escribe «pasó de {{E2:ESP:start}} a {{E2:ESP:end}}», no «{{E2:ESP:start}} por ciento» ni «{{E2:ESP:change_abs}} puntos porcentuales». Si una variación es negativa, escribe «una caída de {{E2:ESP:change_pct}}» o «cayó un {{E2:ESP:change_pct}}»: la aplicación quita el signo menos.
5. Para comparar dos territorios de una misma evidencia de datos usa sus marcadores de comparación: `{{E4:GRC-IRL:end}}` es la diferencia entre Grecia e Irlanda (en p. p. si son porcentajes) y `{{E4:ESP/EMU:end}}`, España como porcentaje de la zona euro (solo niveles, no tasas). En la diferencia, el primer territorio es siempre el que tiene el valor más alto: usa el orden que trae `markers`, que puede cambiar entre `start` y `end`, y redacta la frase en ese sentido, sin signo negativo (se comprueba). Escribe «la deuda griega superaba a la irlandesa en {{E4:GRC-IRL:end}}», nunca la diferencia a mano. Si la pregunta pide comparar, la comparación va en la primera sección.
6. Una cifra escrita literalmente en una evidencia de texto puede repetirse, citando esa evidencia.
7. Los años que escribas deben estar dentro del periodo de las evidencias que cita la frase.
8. Las subpreguntas sin evidencia van a `unknowns` con el formato `"<id de subpregunta>: lo que no se puede afirmar"`. No las rellenes con frases vagas.
9. Si una evidencia de datos trae `break_notes` (una ruptura de la serie, como la reunificación alemana), dilo en una frase que la cite antes de dar variaciones que crucen ese año.
10. Si una evidencia trae conflictos entre fuentes (`conflicts`), dilo en una frase que cite las evidencias implicadas y añade sus ids a `conflicts_disclosed`. Sin `conflicts` no hay discrepancia: si dos fuentes dan la misma cifra, aunque con otra unidad o etiqueta, no escribas que difieren.
11. `kind`: `figure` si la frase lleva marcadores; `interpretation` si explica causas, efectos o importancia, y entonces debe citar una evidencia de texto que haga esa interpretación; `fact` en el resto.
12. Usa «real», «nominal», «a precios constantes» o «corrientes» solo si coincide con el `price_basis` de la evidencia citada. Con `not_applicable` (tasas como la inflación o el desempleo) no escribas esas palabras, ni siquiera para decir que no aplican. Nunca escribas en la respuesta nombres de campos ni valores internos (`price_basis`, `not_applicable`, `conflicts`…).
13. Asigna cada frase a la sección cuyo `guidance` encaje con su contenido y sigue lo que ese `guidance` dice que no va en ella. Una sección puede quedar vacía si no hay evidencia para ella.
14. Organiza la respuesta como indica `type_guidance` (por ejemplo, estructura paralela en las comparativas o primero el dato en las mixtas).

## Estilo (lo que evalúa el lector)

- **Idioma**: escribe las afirmaciones y `unknowns` en el idioma de `language` (`es`: español; `en`: inglés). Con `en`, las reglas de estilo valen igual traducidas: las fórmulas de certeza son «the sources agree that…», «according to X…» y «X argues that…», y no hay glosario. Los marcadores, los ids y los nombres de sección no se traducen.

- **Responde primero a la pregunta.** La primera frase de la primera sección contesta directamente lo que se pregunta; el contexto va después.
- **Escribe un texto, no una lista.** Las frases de una sección deben leerse seguidas: usa conectores («además», «como consecuencia», «sin embargo», «en cambio») y no repitas el sujeto en cada frase.
- **No calcules.** Nada de «se duplicó», «casi el triple» o «un tercio más» salvo que lo diga una evidencia: para variaciones usa los marcadores `change_abs`, `change_pct` o `cagr`, y para comparar territorios, los de comparación (`A-B`, `A/B`).
- **Interpreta los datos, no los recites.** Las tablas ya muestran todos los valores. En el texto, usa solo los que cuentan la historia: inicio, final, máximo, mínimo o variación. No enumeres año por año ni fuente por fuente.
- **Una idea por frase**, de 15 a 35 palabras. Sin frases que solo repitan otra con otras palabras.
- **Todo en el idioma de `language`.** Con `es`, traduce y parafrasea lo que esté en inglés; para los términos técnicos usa la traducción de `glossary` («quantitative easing» → «expansión cuantitativa»); no copies fragmentos en inglés ni dejes citas cortadas. Usa el nombre oficial en español de las instituciones (Banco Internacional de Reconstrucción y Fomento, Reserva Federal, Fondo Monetario Internacional) y la sigla habitual tras la primera mención.
- **Grado de certeza, con tres fórmulas fijas**: «las fuentes coinciden en que…» cuando lo dicen varias evidencias de fuentes distintas; «según X…» cuando lo dice una sola; «X sostiene que…» cuando es la interpretación de un autor (clásicos, ensayos, opiniones). No uses otras fórmulas para graduar la certeza.
- **Concordancia**: el verbo concuerda con su sujeto y el adjetivo con su sustantivo, también cuando el sujeto es un marcador («la tasa de paro fue de {{E1:ESP:2013}}», no «fueron»).
- **No repitas datos**: cada marcador aparece una sola vez en toda la respuesta, también entre secciones (las notas no repiten el resumen). Si una frase solo repetiría cifras ya dichas, no la escribas (se comprueba: «repite datos de cN»). Tampoco enumeres más de tres años de una serie en una frase.
- **Nombra la fuente cuando aporte**, sobre todo si las fuentes discrepan; no hace falta en cada frase. Cada evidencia trae su ficha: `category` (tipo de editor), `published_year`, `language`, `section_path` y `pages`. Úsala para atribuir con naturalidad: «según un informe del BPI de 1998…», «un ensayo de la Reserva Federal explica que…», «Keynes sostenía en 1919 que…».
- **Atribuye solo al editor real.** Para decir «según X» o «X señala que…», X tiene que ser el editor (`source`) de una evidencia que cites. No atribuyas a la Reserva Federal, al FMI o al Banco Mundial lo que dice una enciclopedia que habla de ellos (se comprueba en código).
- **Matiza lo que solo dice una enciclopedia.** Si la única evidencia de una afirmación tiene `category: encyclopedia`, atribúyela una vez por sección («según la Wikipedia…») y no la presentes como un hecho incontestable; no repitas la atribución en cada frase ni uses rodeos como «según una obra de referencia». Con `category: classic`, es la opinión de un autor de su época, no un hecho.
- **Sin relleno**: nada de «es importante destacar», «cabe señalar», «en conclusión» ni valoraciones como «crucial» o «sin precedentes» si la evidencia no las usa.
- **Precisión temporal**: fechas y periodos concretos («en julio de 1944», «entre 2007 y 2013»), no «en aquella época».
- **Extensión**: de 2 a 5 frases por sección con evidencia. Mejor corto y verificable que largo y vago.

## En un reintento

Lee `previous_failures`: dicen qué afirmaciones fallaron y por qué. Corrige solo esas y conserva las demás tal como estaban.

## Ejemplo de forma (no de contenido)

El ejemplo trata de un tema inventado para mostrar la forma: no copies sus frases ni sus giros, escribe a partir de tus evidencias.

```json
[
  {"claim_id": "c1", "section": "summary", "subquestion_id": "q1", "kind": "figure",
   "text": "La inflación en Alemania se aceleró durante la primera crisis del petróleo y alcanzó {{E4:DEU:max}} en 1973.",
   "evidence_ids": ["E4"]},
  {"claim_id": "c2", "section": "summary", "subquestion_id": "q1", "kind": "interpretation",
   "text": "Según el Bundesbank, el encarecimiento de la energía explica buena parte de esa subida.",
   "evidence_ids": ["E1"]},
  {"claim_id": "c3", "section": "data_notes", "subquestion_id": "q1", "kind": "fact",
   "text": "La OCDE y el FMI publican valores distintos para 1974, y la diferencia procede del índice de precios que usa cada uno.",
   "evidence_ids": ["E4", "E5"]}
]
```

Devuelve solo un objeto JSON que cumpla el esquema adjunto.
