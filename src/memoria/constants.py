"""Constantes estables del proyecto."""

ABSTENTION_MESSAGE = "No dispongo de evidencia suficiente para responder"
# Respaldo sin LLM (pipeline.llm_fallback): encabeza la respuesta que solo muestra evidencias.
LLM_FALLBACK_NOTICE = (
    "**Aviso:** el modelo de lenguaje no está disponible ahora mismo. Se muestran las "
    "evidencias recuperadas (pasajes citados y cifras calculadas) sin redactar."
)

UNKNOWNS_SECTION_TITLE = "Lo que no puedo afirmar con la evidencia disponible"
SOURCES_SECTION_TITLE = "Fuentes"

# Nombres estables de las comprobaciones de la etapa de verificación.
CHECK_CITATIONS_EXIST = "citations_exist"
CHECK_CLAIM_HAS_CITATION = "claim_has_citation"
CHECK_PLACEHOLDERS_RESOLVE = "placeholders_resolve"
CHECK_NO_LITERAL_NUMBERS = "no_literal_numbers"
CHECK_YEARS_IN_EVIDENCE_RANGE = "years_in_evidence_range"
CHECK_PRICE_BASIS_CONSISTENT = "price_basis_consistent"
CHECK_SUBQUESTIONS_COVERED = "subquestions_covered"
CHECK_CONFLICTS_DISCLOSED = "conflicts_disclosed"
CHECK_SEMANTIC_SUPPORT = "semantic_support"
CHECK_NO_REPEATED_DATA = "no_repeated_data"
CHECK_DATES_COHERENT = "dates_coherent"
CHECK_ATTRIBUTION = "attribution"
CHECK_LEVEL_COMPARISON = "level_comparison"
CHECK_DIFFERENCE_SIGN = "difference_sign"
CHECK_NO_INTERNAL_NAMES = "no_internal_names"

ALL_CHECKS = (
    CHECK_CITATIONS_EXIST,
    CHECK_CLAIM_HAS_CITATION,
    CHECK_PLACEHOLDERS_RESOLVE,
    CHECK_NO_LITERAL_NUMBERS,
    CHECK_YEARS_IN_EVIDENCE_RANGE,
    CHECK_PRICE_BASIS_CONSISTENT,
    CHECK_SUBQUESTIONS_COVERED,
    CHECK_CONFLICTS_DISCLOSED,
    CHECK_NO_REPEATED_DATA,
    CHECK_DATES_COHERENT,
    CHECK_ATTRIBUTION,
    CHECK_LEVEL_COMPARISON,
    CHECK_DIFFERENCE_SIGN,
    CHECK_NO_INTERNAL_NAMES,
)

# Estadísticas admitidas en los marcadores {{E<n>:<territorio>:<estadística>}}.
MARKER_STATS = ("start", "end", "min", "max", "mean", "change_abs", "change_pct", "cagr")

RAW_META_FILENAME = "_meta.yaml"
MAX_VERSIONED_BYTES = 20 * 1024 * 1024
