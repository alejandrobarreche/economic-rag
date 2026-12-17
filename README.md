<div align="center">

# economic-rag

**Botín · Asistente de historia económica con documentos y series estadísticas desde 1900.**

[![Presentación](https://img.shields.io/badge/Presentación-PDF-d1242f?style=for-the-badge)](docs/presentacion/botin.pdf)
[![Arquitectura](https://img.shields.io/badge/Arquitectura-0760ab?style=for-the-badge&logo=bookstack&logoColor=white)](docs/arquitectura.md)
[![Fuentes](https://img.shields.io/badge/Fuentes-b08800?style=for-the-badge)](docs/fuentes.md)
[![Evaluación](https://img.shields.io/badge/Evaluación-8250df?style=for-the-badge)](docs/evaluacion.md)
[![Guía de uso](https://img.shields.io/badge/Guía_de_uso-2da44e?style=for-the-badge&logo=readthedocs&logoColor=white)](docs/guia.md)

</div>

<a href="docs/arquitectura.md">
  <img src="docs/presentacion/arquitectura.gif" width="100%" alt="Arquitectura de Botín. La búsqueda documental y la consulta de series convergen en un control de evidencia. Nemotron redacta la respuesta y Botín verifica las citas y las cifras.">
</a>

## El caso

**¿Qué diferencias hubo entre las crisis de 1929 y 2008?** En el [enunciado de la UAX](docs/enunciado/enunciado.md), un instituto de investigación recibe una respuesta convincente, pero sus analistas no pueden rastrear varias afirmaciones. En otra consulta, el asistente mezcla magnitudes nominales y reales.

Botín permite volver desde cada cita al pasaje original y desde cada cifra a su serie. Para la demostración, el profesor plantea **cinco preguntas desconocidas** y pide las respuestas con sus referencias.

## Dos formas de buscar

| | Documentos | Series estadísticas |
| :--- | :--- | :--- |
| **Corpus** | 559 documentos de 60 fuentes | 44.237 observaciones de 6 fuentes |
| **Preparación** | PDF, HTML y TXT en 122.591 fragmentos | CSV, Excel y JSON en 14 indicadores |
| **Consulta** | Qdrant y BM25 combinan significado y palabras clave. Un modelo reordena los pasajes. | DuckDB filtra por indicador, territorio y periodo. Python calcula las variaciones. |
| **Referencia** | Documento, sección y página cuando está disponible | Fuente, unidad, periodo y año base cuando corresponde |

Una pregunta puede activar ambas rutas. **Nemotron 3.5 Super** redacta la respuesta con las evidencias seleccionadas. El código comprueba citas y cifras, y el mismo modelo revisa cada afirmación. Si solo hay respaldo para una parte, Botín explica qué queda pendiente. Si ninguna parte tiene respaldo, el mensaje es el que exige el enunciado.

> No dispongo de evidencia suficiente para responder

## Resultados

![Estado esperado en 17 de 18, 28 de 30, 20 de 21 y 7 de 7 respuestas. Tiempos medios de 16,8 a 28,0 segundos.](docs/diagramas/resultados.svg)

En **72 de 76 respuestas evaluables (94,7 %)**, Botín tomó la decisión esperada entre responder por completo, responder en parte o abstenerse. Una de las 77 consultas falló durante la reordenación.

**¿Qué opinaba Keynes sobre la crisis financiera de 2008?** Botín respondió a [esta pregunta](eval/questions_v3.yaml) cuando debía abstenerse. Keynes murió en 1946. Un texto sobre el keynesianismo en 2008 no permite atribuirle una opinión personal.

El 94,7 % mide la decisión de responder. La exactitud histórica requiere revisar las afirmaciones y sus citas.

[Ver los fallos y sus causas](docs/evaluacion.md#qué-falló) · [Consultar las ejecuciones](eval/experiments.csv)

## Documentación técnica

[Flujo del RAG](docs/flujo-rag.md) · [Cobertura de las series](docs/cobertura.md) · [Embeddings](docs/proveedores/embeddings.md) · [Rerankers](docs/proveedores/rerankers.md) · [Modelos de lenguaje](docs/proveedores/llm.md)

---

<div align="center">

![Python](https://img.shields.io/badge/Python_3.12-3776ab?style=flat-square&logo=python&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-b52251?style=flat-square)
![DuckDB](https://img.shields.io/badge/DuckDB-ffef00?style=flat-square&logo=duckdb&logoColor=black)
![OpenRouter](https://img.shields.io/badge/OpenRouter-222222?style=flat-square&logo=openrouter&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)

<sub>Alejandro Barreche Ruiz · Aprendizaje Automático · Universidad Alfonso X el Sabio</sub>

</div>
