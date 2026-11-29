# La memoria económica: ¿puede una inteligencia artificial explicar un siglo de crisis?

*Un caso sobre el diseño de sistemas de recuperación y generación de conocimiento histórico-económico.*

En noviembre de 2026, la directora de un instituto de investigación económica se enfrentaba a una decisión. Su organización quería facilitar el acceso a más de un siglo de conocimiento económico mediante un asistente de inteligencia artificial. Los investigadores dedicaban una parte considerable de su tiempo a localizar informes, contrastar publicaciones y consultar series estadísticas que procedían de organismos diferentes.

Durante una demostración interna, un analista había preguntado al asistente por las diferencias entre la Gran Depresión de 1929 y la crisis financiera de 2008. La respuesta parecía convincente, pero no permitía verificar el origen de varias afirmaciones. En otra consulta, el sistema había mezclado magnitudes nominales y reales. La directora comprendió que una respuesta bien redactada no era necesariamente una respuesta fiable.

El instituto debía decidir si era posible construir una herramienta que no solo respondiera preguntas, sino que también mostrara las evidencias utilizadas para responderlas. Para ello, encargó a un equipo de especialistas en datos e inteligencia artificial el desarrollo de un prototipo basado en Retrieval-Augmented Generation (RAG).

## El problema de negocio

El conocimiento disponible estaba fragmentado. Los documentos históricos explicaban las decisiones de política económica y sus consecuencias, mientras que las bases estadísticas permitían medir la evolución de los indicadores. Una misma pregunta podía exigir consultar ambos tipos de información.

La dirección quería que el asistente fuera útil tanto para un estudiante que preguntase por Bretton Woods como para un investigador que necesitase comparar la evolución del desempleo durante dos crisis. No bastaba con encontrar documentos relacionados: era necesario identificar qué información respaldaba cada conclusión y cuándo los datos no permitían establecer una respuesta.

La institución no había impuesto ningún proveedor tecnológico. El equipo tendría que decidir cómo organizar el conocimiento, cómo recuperarlo y cómo evaluar la calidad del sistema. La dirección esperaba una demostración en funcionamiento, no únicamente una propuesta de arquitectura.

## Un siglo de información heterogénea

El alcance temporal del proyecto abarcaba desde 1900 hasta la actualidad. El equipo debía incorporar la Gran Depresión, Bretton Woods y la reconstrucción de posguerra, las crisis del petróleo y la estanflación, la globalización y la integración europea, la crisis financiera de 2008, la crisis de deuda europea y las transformaciones económicas posteriores a la pandemia de COVID-19.

La dificultad no residía únicamente en el volumen de información. Las fuentes podían utilizar distintas definiciones, unidades, años base y metodologías. Una comparación entre países o periodos podía resultar engañosa si el asistente ignoraba estas diferencias. Además, las interpretaciones históricas podían discrepar sin que una de ellas fuera necesariamente falsa.

El equipo debía integrar obligatoriamente los formatos y mecanismos descritos en el anexo 1. Podía seleccionar las fuentes concretas y las tecnologías, pero debía justificar su elección y conservar la procedencia de la información.

## La decisión tecnológica

Antes de desarrollar el prototipo, el equipo debía resolver varias cuestiones. 
- ¿Cómo representar documentos extensos sin perder su contexto histórico? 
- ¿Cómo recuperar conjuntamente datos estructurados y textos? 
- ¿Qué hacer cuando dos fuentes ofrecen cifras distintas? 
- ¿Cómo evitar que un modelo genere una explicación sin respaldo documental?

Cada equipo utilizará un único modelo de lenguaje (LLM) en todo el flujo, ya sea local o accedido mediante API. La API, si se utiliza, se limitará a interpretar la pregunta y redactar la respuesta a partir de las evidencias suministradas por la aplicación. La recuperación se ejecutará sobre las fuentes incorporadas al sistema. Quedan excluidas las llamadas a APIs para recuperar información, la búsqueda web y las herramientas de navegación del LLM.

Las consultas cuantitativas debían resolverse mediante código o consultas reproducibles. En cada resultado se identificarían el indicador, el país, el periodo, las unidades y, cuando procediera, el año base. No se admitirían cifras generadas sin respaldo en los datos.

## El encargo

1. **Aplicación conversacional funcional.** Debéis ejecutarla en directo y contestar preguntas desconocidas de antemano.
2. **Repositorio de GitHub.** Entregad el código de la aplicación, las instrucciones de ejecución y la configuración del único LLM utilizado.
3. **Documentación técnica.** Incluid el diagrama de arquitectura, la justificación de las decisiones, el inventario de fuentes y los procesos de ingesta, recuperación y generación. Documentad las pruebas y las limitaciones.
4. **Plantilla Excel.** Registrad las cinco respuestas de la demostración con sus referencias o con la indicación de evidencia insuficiente.

**Requisito prioritario.** Si la evidencia disponible resulta insuficiente, la aplicación debe responder claramente: «No dispongo de evidencia suficiente para responder». Si solo puede justificar una parte, debe distinguirla de lo que desconoce. Toda afirmación presentada como respuesta debe poder verificarse en las fuentes citadas.

## Anexo 1. Fuentes de información

| Formato | Información que debe integrarse |
|---|---|
| PDF | Informes económicos, artículos académicos y documentos históricos. |
| TXT | Discursos, transcripciones y documentos de política económica. |
| Descargas | Datos o documentos descargados previamente de fuentes como el Banco Mundial, FRED o Eurostat. Conservad la URL de origen y la fecha de descarga. |
| CSV y Excel | Series históricas de PIB, inflación, desempleo, deuda u otros indicadores. |
| Bases de datos | Persistencia relacional o vectorial de la información y sus metadatos. |

## Anexo 2. Ámbitos de consulta y preguntas ilustrativas

**Hitos históricos orientativos.** Las preguntas pueden abordar el contexto, las causas, las respuestas de política económica, las consecuencias o la comparación entre episodios como los siguientes:

- Patrón oro, Primera Guerra Mundial y economía de entreguerras.
- Gran Depresión, Bretton Woods y reconstrucción de posguerra.
- Crisis del petróleo, estanflación y crisis de deuda latinoamericana.
- Globalización, integración europea y creación del euro.
- Crisis financiera de 2008, crisis de deuda europea y consecuencias económicas de la pandemia de COVID-19.

**Indicadores y escala geográfica.** Se podrá preguntar por el PIB nominal, el PIB real, el crecimiento del PIB, el PIB por habitante, la inflación, el desempleo, la deuda pública o el comercio exterior. Las consultas podrán referirse a países, continentes, regiones, áreas económicas o al conjunto del mundo. También podrán comparar territorios o periodos. En los resultados agregados, el asistente identificará los territorios incluidos y el método de agregación cuando proceda.

### Preguntas ilustrativas

1. ¿Qué factores contribuyeron a la Gran Depresión y qué políticas se adoptaron para combatirla?
2. ¿Cómo cambió el sistema monetario internacional tras Bretton Woods?
3. ¿Qué diferencias existen entre las crisis de 1929 y 2008?
4. ¿Cómo evolucionó el desempleo en España entre 2008 y 2015?
5. ¿Qué relación existió entre las crisis del petróleo y la inflación de los años setenta?
6. ¿Cómo evolucionó el PIB real de España durante la pandemia y la recuperación posterior?
7. ¿Cómo evolucionó el crecimiento del PIB real mundial entre 2019 y 2023 y cómo se comparó con el de Europa y Asia?
8. ¿Cómo evolucionó el PIB real por habitante de España frente al de la zona euro entre 2000 y 2023?

**Alcance de la evaluación.** Los hitos, indicadores y preguntas de este anexo son orientativos. Se podrá preguntar por cualquier asunto histórico o económico comprendido en el alcance del caso, desde 1900 hasta la actualidad. Si las fuentes disponibles resultan insuficientes, el asistente deberá indicarlo.

## Anexo 3. Presentación ante la dirección

**Primera fase (5 minutos).** Presentación de la arquitectura, integración de fuentes, estrategia de recuperación y mecanismos de trazabilidad.

**Segunda fase.** El equipo ejecutará la aplicación en directo y responderá cinco preguntas seleccionadas aleatoriamente por el profesor, desconocidas previamente. Se observarán la recuperación de evidencias, la latencia y la capacidad de abstenerse cuando falte respaldo.

**Tercera fase.** El profesor revisará el repositorio de GitHub y formulará preguntas de control al equipo para comprobar de dónde salen las evidencias, qué se envía al LLM y cómo se comporta la aplicación ante consultas sin respaldo. El equipo copiará las cinco respuestas completas en la plantilla Excel facilitada por el profesor. Se evaluarán la exactitud, la fidelidad a las fuentes, la relevancia y la completitud de las respuestas que puedan sustentarse.

---

Caso ficticio elaborado con fines docentes. Inspirado en el método del caso; no constituye una publicación de Harvard Business School.