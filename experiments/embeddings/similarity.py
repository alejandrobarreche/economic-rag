"""Similitudes densas reales del índice actual: preguntas con respuesta en el corpus
frente a preguntas sin ella, para calibrar ``retrieval.min_dense_similarity``."""

from memoria.config import get_settings
from memoria.indexing.run import load_index

ANSWERABLE = [
    "¿Qué se acordó en la conferencia de Bretton Woods?",
    "¿Qué medidas incluyeron los Pactos de la Moncloa contra la inflación?",
    "¿Cómo afectó la crisis de 2008 a las cajas de ahorros españolas?",
    "Why did Keynes criticise the reparations imposed on Germany?",
    "¿Qué condiciones impuso el programa de ajuste a Grecia en 2010?",
    "¿Cuánto cayó el PIB de la zona euro por la COVID-19 según la Comisión?",
    "What caused the Latin American debt crisis of the 1980s?",
]
UNANSWERABLE = [
    "¿Cuál es la receta tradicional de la paella valenciana?",
    "¿Quién ganó el Mundial de fútbol de 2010?",
    "¿Cómo se configura un router wifi doméstico?",
    "¿Qué efectos tuvo la hiperinflación de Zimbabue en 2008?",
]


def main() -> None:
    index = load_index(get_settings())
    for label, questions in (("CON respuesta", ANSWERABLE), ("SIN respuesta", UNANSWERABLE)):
        print(f"\n{label}")
        for q in questions:
            hits = index.vector_store.search(index.embedder.embed_query(q), top_k=5)
            top = index.chunks[hits[0].chunk_id]
            scores = " ".join(f"{h.score:.2f}" for h in hits)
            print(
                f"  {scores} | {q[:60]}\n      → {top.source_id} p.{top.page_start}: "
                f"{top.text[:90]!r}"
            )


if __name__ == "__main__":
    main()
