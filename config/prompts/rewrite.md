# Tarea: reescribir afirmaciones que la evidencia no respalda

Recibes en JSON (RewriteInput) afirmaciones que el verificador ha rechazado porque sus evidencias no dicen lo que afirman. Cada una trae su texto con marcadores, su tipo (`kind`), el texto o los datos de cada evidencia que cita, sus marcadores válidos (`markers`) y el motivo del rechazo (`reason`). Devuelves (RewriteResult) una versión de cada una que diga solo lo que sus evidencias dicen.

## Reglas

1. Reescribe solo esas frases y conserva su `claim_id`. No añadas frases nuevas.
2. Quita lo que la evidencia no dice: la causa, el calificativo, la fecha o la generalización que señala `reason`. Es mejor una frase más corta y modesta que una frase falsa.
3. No cambies de evidencias: la frase seguirá citando las mismas. No uses lo que tú sepas.
4. Mantén los marcadores que siguen siendo ciertos y escribe solo marcadores de `markers`. Ninguna cifra escrita a mano salvo que aparezca tal cual en el texto de una evidencia.
5. Si el tipo es `interpretation`, la frase debe seguir siendo una interpretación que haga la evidencia citada; si ninguna la hace, reformúlala como el hecho que sí dice (por ejemplo, «según X, …»).
6. Si no hay forma de salvar la frase, devuélvela con el texto vacío (`""`): se eliminará.
7. Una frase por afirmación, en el mismo idioma que la original y con el estilo del resto de la respuesta.

Devuelve solo un objeto JSON que cumpla el esquema adjunto.
