<div align="center">

# De la fuente a la respuesta

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../README.md)
[![Arquitectura](https://img.shields.io/badge/Arquitectura-0760ab?style=for-the-badge)](arquitectura.md)
[![Evaluación](https://img.shields.io/badge/Evaluación-8250df?style=for-the-badge)](evaluacion.md)
[![Guía](https://img.shields.io/badge/Guía-2da44e?style=for-the-badge)](guia.md)

</div>

[01 · Preparar el corpus](#a-preparar-el-corpus) · [02 · Recuperar](#b-entender-y-buscar) · [03 · Verificar](#c-redactar-y-comprobar)

Botín prepara los archivos antes de recibir preguntas. Cuando llega una consulta, busca en dos lugares distintos. Los documentos explican los hechos y las series permiten calcular cifras.

> **Ejemplo de una consulta real**
> ¿Por qué la crisis del petróleo de 1973 generó inflación y frenó la actividad?

Seguiremos este ejemplo para ver por qué Botín devolvió una respuesta parcial. El [diagrama de respuesta](diagramas/flujo-respuesta.md) muestra las rutas posibles con la configuración actual.

---

## A. Preparar el corpus

### 1. Identificar la fuente

Cada entrada de [sources.yaml](../config/sources.yaml) tiene un identificador, editor, procedencia, licencia y cobertura. Tres campos determinan qué ocurre con sus archivos.

| Campo | Función |
|---|---|
| `status` | Solo las fuentes `active` se ingieren. Las cuatro candidatas quedan fuera. |
| `kind` | Distingue documentos (`document`) y conjuntos estadísticos (`dataset`). |
| `format` | Selecciona el adaptador que lee los archivos. |

Una fuente puede agrupar muchas publicaciones. La lista `downloads` permite indicar título, autor, fecha y episodios para cada archivo.

### 2. Guardar los originales

[fetch.py](../src/memoria/ingest/fetch.py) descarga con `memoria fetch --source <id>` o registra un archivo manual con `memoria import --source <id> <archivo>`. Guarda el original en `data/raw/<id>/` y la procedencia y huella del archivo en `_meta.yaml`.

### 3. Separar por formato

Al ejecutar `memoria build`, la [ingesta](../src/memoria/ingest/run.py) selecciona un [adaptador](../src/memoria/ingest/adapters/) por formato y después se construye el índice.

| Entrada activa | Fuentes | Resultado |
|---|---:|---|
| PDF | 39 | Texto estructurado con referencias a páginas |
| HTML y TXT | 19 y 2 | Texto limpio con metadatos |
| CSV, XLSX y JSON | 3, 2 y 1 | Observaciones normalizadas |

**Una tabla dentro de un PDF sigue siendo texto.** Botín puede citar su página. Para calcular una serie necesita observaciones estructuradas.

### 4. Extraer documentos

Docling convierte los PDF a Markdown con OCR habilitado. El adaptador registra qué tramo de texto corresponde a cada página. En HTML prioriza el contenido principal y conserva los títulos.

Los documentos heredan la cobertura de la fuente cuando corresponde. La reparación por reglas trata caracteres ilegibles como `�`. Cada documento se guarda como una línea JSON.

### 5. Normalizar las series

El campo `tabular_mapping` indica cómo leer cada tabla. Si los años o indicadores aparecen como columnas, el adaptador los convierte en filas. Traduce los códigos originales a los del catálogo y normaliza periodos, unidades y valores.

Cada observación identifica el indicador, territorio, periodo, valor y fuente. La ingesta guarda las filas en Parquet y reconstruye DuckDB con las fuentes activas.

### 6. Dividir el texto sin perder el contexto

[chunking.py](../src/memoria/indexing/chunking.py) elimina líneas repetitivas, separa por títulos y agrupa secciones cortas. Los pasajes de prosa tienen un objetivo de 1.000 caracteres y un solapamiento de 150. Las tablas de más de 3.000 caracteres se dividen por filas y repiten la cabecera.

Cada fragmento conserva el vínculo al documento. Para indexarlo se añade una cabecera con título, año, sección y páginas disponibles. Así, un párrafo que empieza por «estas medidas» conserva pistas sobre su tema.

### 7. Construir los índices

[Qwen3-Embedding-0.6B](../config/settings.yaml) convierte los pasajes en vectores locales. Qdrant guarda esos vectores para buscar por significado. BM25 indexa palabras y resulta útil para siglas, nombres y fechas. Las consultas numéricas usan DuckDB directamente.

---

## B. Entender y buscar

### 8. Interpretar y validar

[interpret.py](../src/memoria/pipeline/interpret.py) reconoce sinónimos de episodios, territorios e indicadores, además de años y periodos. Por defecto utiliza reglas. En una pregunta de seguimiento puede heredar información del plan anterior.

El resultado es un plan con subpreguntas y una [plantilla](../config/answer_templates.yaml). Puede pedir una explicación, una serie, un agregado, una comparación de episodios o una respuesta mixta. Comparar dos países solo por sus cifras es una consulta cuantitativa.

[validate.py](../src/memoria/pipeline/validate.py) descarta identificadores desconocidos, ajusta periodos y registra problemas. Si la pregunta queda fuera del alcance o no quedan subpreguntas válidas, Botín se abstiene.

**En el ejemplo**, el plan separó la explicación histórica de la inflación de 1973. Como la pregunta no nombraba un país, el intérprete pidió el agregado mundial para el IPC.

### 9. Elegir la búsqueda para cada subpregunta

| Subpregunta | Qué hace Botín |
|---|---|
| Sin indicadores | [Busca pasajes](../src/memoria/pipeline/retrieve.py) aplicando filtros de episodio y periodo. |
| Con indicadores | [Consulta series](../src/memoria/data/queries.py) mediante SQL parametrizado. El código calcula estadísticas y señala discrepancias entre fuentes. |

Para un agregado se prefiere la serie publicada. Si hay miembros definidos, el cálculo exige datos de todos ellos en la misma fuente para cada periodo. Algunos grupos se presentan por componentes.

### 10. Ordenar los pasajes

1. Recupera hasta 20 resultados por significado y 20 por palabras clave.
2. Combina las posiciones de ambas listas mediante RRF. Nemotron Rerank vuelve a puntuar hasta 30 candidatos.
3. Selecciona hasta 8 pasajes por búsqueda, limita a 2 por documento y evita copias muy similares.
4. Añade el fragmento anterior y el siguiente a los 3 primeros cuando están disponibles y no se repiten.

Al comparar episodios, puede buscar hasta dos pasajes adicionales por apartado y episodio. Por ejemplo, busca política fiscal por separado para que la comparación cubra ese aspecto.

### 11. Decidir qué tiene respaldo

[gate.py](../src/memoria/pipeline/gate.py) evalúa cada subpregunta antes de redactar.

- **Texto.** Debe pasar al menos un fragmento. Se exige similitud de 0,58 y puntuación del reranker de 0,07. Por debajo de 0,11 también debe alcanzar la mitad de la mejor puntuación de su grupo.
- **Datos.** Cada combinación de indicador y territorio necesita datos para al menos el 80 % de los años solicitados. Si solo algunas combinaciones cumplen, la cobertura es parcial.

Si todo el plan era numérico y no hay respaldo suficiente para ninguna parte, Botín intenta buscar también en documentos. Si sigue sin respaldo, se abstiene antes de redactar.

**En el ejemplo**, pasaron dos fragmentos de Wikipedia en español. Faltaba la serie mundial de IPC para 1973 y el catálogo no definía miembros para calcularla. La explicación podía continuar con ese hueco explícito.

---

## C. Redactar y comprobar

### 12. Preparar el contexto

[draft.py](../src/memoria/pipeline/draft.py) prepara un objeto `DraftInput` con la pregunta, subpreguntas, idioma, apartados, huecos y términos relevantes del glosario. Cada evidencia recibe un identificador como `E1`.

- Los textos incluyen fuente, sección, páginas, pasaje y contexto vecino.
- Las series incluyen filas, estadísticas, marcadores, conflictos y avisos sobre cambios en la serie.
- Si una evidencia supera 15 filas, se envían los extremos temporales, máximos, mínimos y años mencionados. La tabla completa sigue disponible para la respuesta.

### 13. Enviar las instrucciones

El mensaje de sistema combina [reglas comunes](../config/prompts/system.md), un inventario resumido del corpus, instrucciones de la tarea y su esquema JSON. El mensaje de usuario contiene los datos de esa tarea.

| Instrucciones | Entrada y resultado |
|---|---|
| [Redacción](../config/prompts/draft.md) | Convierte el contexto en afirmaciones con citas y una lista de huecos. |
| [Revisión semántica](../config/prompts/semantic_check.md) | Contrasta cada afirmación con sus evidencias citadas y emite un veredicto. |
| [Reescritura](../config/prompts/rewrite.md) | Intenta corregir afirmaciones cuyo único fallo fue la revisión semántica. |

El recorrido habitual usa dos llamadas al modelo de lenguaje. La [interpretación con modelo](../config/prompts/interpret.md) es opcional y está desactivada. La reparación de texto durante la ingesta usa reglas.

### 14. Verificar y corregir

[verify.py](../src/memoria/pipeline/verify.py) comprueba referencias, cifras, fechas, atribuciones y comparaciones. Para citar un dato, el modelo puede escribir `{{E3:ESP:2015}}`. La aplicación toma el valor de España en 2015 de la evidencia E3.

Tras los controles de código, el mismo modelo revisa el respaldo semántico. Si hay errores, se permite un segundo borrador con los fallos anteriores. El [orquestador](../src/memoria/pipeline/run.py) vuelve a comprobar las correcciones y descarta las afirmaciones que no superan los controles.

### 15. Presentar y guardar

[assemble.py](../src/memoria/pipeline/assemble.py) sustituye marcadores, agrupa las afirmaciones por apartado y añade tablas y fuentes citadas.

| Estado | Qué recibe el lector |
|---|---|
| `complete` | Respuesta sin huecos registrados. |
| `partial` | Parte respaldada y explicación de lo que falta, como en el ejemplo de 1973. |
| `insufficient` | Motivo de la abstención. |
| `evidence_only` | Pasajes y tablas sin redacción, por elección o por fallo del modelo. |

La traza en `data/traces/` permite reconstruir la respuesta. Revisa primero `validated_plan`, después `gate_decision` y `evidence_set`, y por último `llm_calls`, `verifications` y `answer`. Si una llamada falló y se recuperó de la caché, la respuesta lleva `replayed`.
