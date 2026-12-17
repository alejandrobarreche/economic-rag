# Memoria económica · Resumen ejecutivo

**17 de diciembre de 2026** · Botín es un asistente de historia económica desde 1900. Su objetivo es que un analista pueda comprobar de dónde sale cada afirmación. Si falta respaldo para una parte de la pregunta, Botín explica el hueco. Si no puede justificar ninguna afirmación, se abstiene.

## Estado y prioridades

El chat funciona de principio a fin. Ya se ensayaron la instalación, cinco preguntas imprevistas y el fallo de la API. Para la entrega quedan dos tareas.

- Ensayar y cronometrar la [presentación](presentacion/botin.pdf) de cinco minutos sobre fuentes, recuperación y trazabilidad.
- Adaptar [la exportación](../config/export.yaml) a la plantilla Excel del profesor y probarla con cinco respuestas.

En la última [evaluación](evaluacion.md), **72 de 76 respuestas tuvieron el estado esperado**. Una pregunta adicional falló en el servicio de reordenación. La métrica indica cuándo el sistema responde, responde en parte o se abstiene. Para valorar la exactitud histórica hay que revisar las citas.

Antes de la demo conviene revisar dos casos. En `V3_04` Botín respondió cuando debía abstenerse. En `V3_21` el proveedor rechazó una comparación de crisis con un error HTTP 422.

## Cómo responde

1. **Prepara las fuentes.** Hay 60 fuentes documentales y 6 estadísticas activas. Los 559 documentos producen 122.591 fragmentos. Las series aportan 44.237 observaciones en DuckDB.
2. **Interpreta la pregunta.** Las reglas identifican episodios, indicadores, territorios y fechas. Una pregunta mixta puede requerir tanto una explicación histórica como una serie de cifras.
3. **Busca evidencias.** Para el texto combina similitud semántica y palabras clave. Para las cifras ejecuta consultas predefinidas. Comprueba por separado qué partes de la pregunta tienen respaldo.
4. **Redacta y verifica.** Nemotron recibe los pasajes, datos seleccionados y huecos. El código comprueba citas y cifras. El mismo modelo revisa si la evidencia respalda cada afirmación. Botín presenta el resultado con fuentes y tablas.

## Para retomar el trabajo

Activa el entorno con `conda activate economic-rag` y abre Botín con `memoria web`. Detén el servidor antes de usar el mismo índice Qdrant desde otro proceso.

**«Solo fuentes» puede necesitar conexión.** Evita la redacción, pero la búsqueda documental usa OpenRouter para reordenar fragmentos. Si falla el servicio, la caché solo ayuda cuando existe una respuesta guardada para esa llamada.

Para investigar una respuesta, empieza por su traza en `data/traces/`. Consulta la [arquitectura](arquitectura.md) para localizar componentes y el [flujo del RAG](flujo-rag.md) para seguir una pregunta hasta sus citas.
