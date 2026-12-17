<div align="center">

# economic-rag

**Botín · Asistente de historia económica con documentos y series estadísticas desde 1900.**

[![Presentación](https://img.shields.io/badge/Presentación-PDF-d1242f?style=for-the-badge)](docs/presentacion/botin.pdf)
[![Arquitectura](https://img.shields.io/badge/Arquitectura-0760ab?style=for-the-badge&logo=bookstack&logoColor=white)](docs/arquitectura.md)
[![Fuentes](https://img.shields.io/badge/Fuentes-b08800?style=for-the-badge)](docs/fuentes.md)
[![Evaluación](https://img.shields.io/badge/Evaluación-8250df?style=for-the-badge)](docs/evaluacion.md)
[![Guía de uso](https://img.shields.io/badge/Guía_de_uso-2da44e?style=for-the-badge&logo=readthedocs&logoColor=white)](docs/guia.md)

</div>

<a href="docs/presentacion/diapositivas/02-Arquitectura.svg">
  <img src="docs/presentacion/arquitectura.gif" width="100%" alt="Arquitectura de Botín. La búsqueda documental y la consulta de series convergen en un control de evidencia. Nemotron redacta la respuesta y Botín verifica las citas y las cifras.">
</a>

Botín combina **búsqueda documental** y **consultas SQL** en una misma respuesta. Cada cita lleva al pasaje original y cada cifra conserva su fuente, periodo y unidad.

## Cómo responde

| Documentos | Series estadísticas |
| :--- | :--- |
| Qdrant busca por significado y BM25 por palabras clave. Botín fusiona ambas listas y selecciona hasta ocho pasajes. | DuckDB filtra las series por indicador, territorio y periodo. Python calcula las variaciones y compara las fuentes. |

**Nemotron** redacta la respuesta con las evidencias recuperadas. Botín comprueba las citas y las cifras, y contrasta cada afirmación con su fuente. Si falta respaldo, señala qué queda por resolver o se abstiene.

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
