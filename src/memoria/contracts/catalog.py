"""Catálogos de indicadores, territorios y episodios."""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum
from typing import Literal

from pydantic import Field, model_validator

from memoria.contracts.base import Contract


def normalize_text(text: str) -> str:
    """Minúsculas, sin tildes y con espacios simples."""
    decomposed = unicodedata.normalize("NFKD", text)
    no_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", no_accents.lower()).strip()


class Measure(StrEnum):
    """Tipo de magnitud."""

    level = "level"
    growth_rate = "growth_rate"
    ratio = "ratio"
    index = "index"


class PriceBasis(StrEnum):
    """Base de precios."""

    nominal = "nominal"
    real = "real"
    not_applicable = "not_applicable"


class Aggregation(StrEnum):
    """Cómo se agrega el indicador entre territorios."""

    sum = "sum"
    weighted_mean = "weighted_mean"
    source_only = "source_only"
    none = "none"


class IndicatorDef(Contract):
    """Definición de un indicador del catálogo."""

    id: str = Field(description="Identificador del indicador")
    name_es: str = Field(description="Nombre en español")
    description_es: str = Field(description="Descripción en español")
    measure: Measure = Field(description="Tipo de magnitud")
    price_basis: PriceBasis = Field(description="nominal | real | not_applicable")
    unit: str = Field(description="Unidad por defecto")
    base_year: int | None = Field(default=None, description="Año base (lo fija cada fuente)")
    aggregation: Aggregation = Field(description="Método de agregación entre territorios")
    weight_indicator: str | None = Field(
        default=None, description="Indicador de ponderación (obligatorio si weighted_mean)"
    )
    note_es: str | None = Field(
        default=None, description="Aviso de lectura que acompaña a las tablas del indicador"
    )
    synonyms_es: list[str] = Field(default_factory=list, description="Sinónimos en español")
    name_en: str | None = Field(default=None, description="Nombre en inglés")
    synonyms_en: list[str] = Field(
        default_factory=list,
        description="Términos en inglés que se añaden a la búsqueda léxica (textos en inglés)",
    )

    @model_validator(mode="after")
    def _check_weight(self) -> IndicatorDef:
        if self.aggregation == Aggregation.weighted_mean and not self.weight_indicator:
            raise ValueError(f"{self.id}: weighted_mean exige weight_indicator")
        return self


class TerritoryType(StrEnum):
    """Tipo de territorio."""

    country = "country"
    region = "region"
    economic_area = "economic_area"
    world = "world"


class SeriesBreak(Contract):
    """Ruptura de las series de un territorio (cambio de fronteras o de Estado)."""

    year: int = Field(description="Primer año del territorio nuevo (Alemania reunificada: 1991)")
    note_es: str = Field(description="Aviso para la respuesta si el periodo cruza la ruptura")


class TerritoryDef(Contract):
    """Definición de un territorio del catálogo."""

    code: str = Field(description="Código (ISO3 para países)")
    name_es: str = Field(description="Nombre en español")
    type: TerritoryType = Field(description="Tipo de territorio")
    iso2: str | None = Field(
        default=None,
        description="Código ISO alfa-2, para las fuentes que lo usan (Eurostat); no se busca "
        "en las preguntas («ES» sería la palabra «es»)",
    )
    members: list[str] = Field(
        default_factory=list, description="Miembros para calcular el agregado"
    )
    source_codes: dict[str, str] = Field(
        default_factory=dict, description="source_id → código del agregado en esa fuente"
    )
    coverage_countries: list[str] = Field(
        default_factory=list,
        description="Países del catálogo para explorar series por separado, sin agregarlas",
    )
    components: list[str] = Field(
        default_factory=list,
        description=(
            "Agregados con los que se representa cuando ninguna fuente lo publica; "
            "se muestran por separado, sin combinarlos"
        ),
    )
    synonyms_es: list[str] = Field(default_factory=list, description="Sinónimos en español")
    breaks: list[SeriesBreak] = Field(
        default_factory=list, description="Rupturas de las series (reunificación, disolución…)"
    )
    notes: str = Field(default="", description="Notas")

    @property
    def is_aggregate(self) -> bool:
        """Verdadero si no es un país."""
        return self.type != TerritoryType.country


Article = Literal["el", "la", "los", "las", ""]


class EventDef(Contract):
    """Hecho concreto dentro de un episodio, con su territorio y fechas (p. ej. los Pactos
    de la Moncloa): al nombrarlo, la pregunta hereda episodio, territorio y periodo."""

    id: str = Field(description="Identificador del hecho")
    name_es: str = Field(description="Nombre en español")
    period: tuple[int, int] = Field(description="Primer y último año")
    territories: list[str] = Field(
        default_factory=list, description="Territorios a los que se refiere (vacío: varios)"
    )
    synonyms_es: list[str] = Field(default_factory=list, description="Sinónimos en español")
    article_es: Article | None = Field(
        default=None,
        description="Artículo para las preguntas sugeridas cuando la regla falla («» = ninguno)",
    )


class EpisodeDef(Contract):
    """Episodio histórico del catálogo."""

    id: str = Field(description="Identificador del episodio")
    name_es: str = Field(description="Nombre en español")
    period: tuple[int, int] = Field(description="Primer y último año")
    synonyms_es: list[str] = Field(default_factory=list, description="Sinónimos en español")
    name_en: str | None = Field(default=None, description="Nombre en inglés")
    synonyms_en: list[str] = Field(
        default_factory=list,
        description="Términos en inglés que se añaden a la búsqueda léxica (textos en inglés)",
    )
    description_es: str = Field(description="Descripción breve")
    article_es: Article | None = Field(
        default=None,
        description="Artículo para las preguntas sugeridas cuando la regla falla («» = ninguno)",
    )
    events: list[EventDef] = Field(default_factory=list, description="Hechos concretos")


class Catalog(Contract):
    """Los tres catálogos con búsqueda por sinónimo (sin tildes y en minúsculas)."""

    indicators: list[IndicatorDef] = Field(description="Indicadores")
    territories: list[TerritoryDef] = Field(description="Territorios")
    episodes: list[EpisodeDef] = Field(description="Episodios")
    places: list[str] = Field(
        default_factory=list,
        description="Países y Estados históricos sin datos (config/places.yaml): si una "
        "pregunta de datos nombra uno, el territorio no está disponible",
    )

    @model_validator(mode="after")
    def _check_places(self) -> Catalog:
        territory_terms = self.synonym_index("territories")
        for place in self.places:
            if normalize_text(place) in territory_terms:
                raise ValueError(f"places: «{place}» ya es un territorio del catálogo")
        return self

    def place_terms(self) -> dict[str, str]:
        """Nombre normalizado → nombre tal como se muestra, de ``places``."""
        return {normalize_text(p): p for p in self.places}

    @model_validator(mode="after")
    def _check_unique(self) -> Catalog:
        for kind, entries in self._entries().items():
            ids: set[str] = set()
            owner: dict[str, str] = {}
            for entry_id, terms in entries:
                if entry_id in ids:
                    raise ValueError(f"{kind}: id repetido «{entry_id}»")
                ids.add(entry_id)
                for term in terms:
                    key = normalize_text(term)
                    if key in owner and owner[key] != entry_id:
                        raise ValueError(
                            f"{kind}: el sinónimo «{term}» está en «{owner[key]}» y «{entry_id}»"
                        )
                    owner[key] = entry_id
        return self

    def _entries(self) -> dict[str, list[tuple[str, list[str]]]]:
        return {
            "indicators": [(i.id, [i.id, i.name_es, *i.synonyms_es]) for i in self.indicators],
            "territories": [
                (t.code, [t.code, t.name_es, *t.synonyms_es]) for t in self.territories
            ],
            "episodes": [(e.id, [e.id, e.name_es, *e.synonyms_es]) for e in self.episodes],
            "indicators_en": [(i.id, [i.id, *i.synonyms_en]) for i in self.indicators],
            "episodes_en": [(e.id, [e.id, *e.synonyms_en]) for e in self.episodes],
            "events": [
                (ev.id, [ev.id, ev.name_es, *ev.synonyms_es])
                for e in self.episodes
                for ev in e.events
            ],
        }

    def match_terms(self, kind: str) -> dict[str, str]:
        """Nombre o sinónimo normalizado → id, sin los códigos (para buscar en preguntas)."""
        return {
            normalize_text(term): entry_id
            for entry_id, terms in self._entries()[kind]
            for term in terms[1:]
        }

    def synonym_index(self, kind: str) -> dict[str, str]:
        """Sinónimo normalizado → id, para ``indicators``, ``territories`` o ``episodes``."""
        return {
            normalize_text(term): entry_id
            for entry_id, terms in self._entries()[kind]
            for term in terms
        }

    def find_indicator(self, term: str) -> IndicatorDef | None:
        """Indicador por id o sinónimo."""
        entry_id = self.synonym_index("indicators").get(normalize_text(term))
        return self.indicator(entry_id) if entry_id else None

    def find_territory(self, term: str) -> TerritoryDef | None:
        """Territorio por código o sinónimo."""
        code = self.synonym_index("territories").get(normalize_text(term))
        return self.territory(code) if code else None

    def find_episode(self, term: str) -> EpisodeDef | None:
        """Episodio por id o sinónimo."""
        entry_id = self.synonym_index("episodes").get(normalize_text(term))
        return self.episode(entry_id) if entry_id else None

    def indicator(self, indicator_id: str) -> IndicatorDef | None:
        """Indicador por id exacto."""
        return next((i for i in self.indicators if i.id == indicator_id), None)

    def territory(self, code: str) -> TerritoryDef | None:
        """Territorio por código exacto."""
        return next((t for t in self.territories if t.code == code), None)

    def expand(self, code: str) -> list[str]:
        """Territorios cuyos datos representan a ``code``: sus componentes o él mismo."""
        territory = self.territory(code)
        return list(territory.components) if territory and territory.components else [code]

    def episode(self, episode_id: str) -> EpisodeDef | None:
        """Episodio por id exacto."""
        return next((e for e in self.episodes if e.id == episode_id), None)

    def event(self, event_id: str) -> tuple[EpisodeDef, EventDef] | None:
        """Hecho por id exacto, con el episodio al que pertenece."""
        return next(((e, ev) for e in self.episodes for ev in e.events if ev.id == event_id), None)
