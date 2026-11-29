"""Observaciones: datos estadísticos en formato largo."""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum

from pydantic import Field, model_validator

from memoria.contracts.base import Contract
from memoria.contracts.catalog import Measure, PriceBasis

PERIOD_PATTERNS = {
    "A": re.compile(r"^(\d{4})$"),
    "Q": re.compile(r"^(\d{4})-Q([1-4])$"),
    "M": re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$"),
}


class Frequency(StrEnum):
    """Frecuencia: anual, trimestral o mensual."""

    A = "A"
    Q = "Q"
    M = "M"


def parse_period(period: str) -> tuple[Frequency, int]:
    """Devuelve la frecuencia y el año de un periodo ``2015``, ``2015-Q2`` o ``2015-03``."""
    for freq, pattern in PERIOD_PATTERNS.items():
        match = pattern.match(period)
        if match:
            return Frequency(freq), int(match.group(1))
    raise ValueError(f"periodo «{period}» no tiene el formato 2015, 2015-Q2 o 2015-03")


class Observation(Contract):
    """Un valor de un indicador para un territorio y un periodo según una fuente."""

    source_id: str = Field(description="Fuente registrada")
    series_code: str = Field(description="Código original de la serie en la fuente")
    indicator_id: str = Field(description="Id del catálogo de indicadores")
    territory: str = Field(description="Código del catálogo de territorios")
    period: str = Field(description="2015, 2015-Q2 o 2015-03")
    frequency: Frequency = Field(description="A, Q o M")
    year: int = Field(description="Año del periodo")
    value: float = Field(description="Valor")
    unit: str = Field(description="Unidad")
    measure: Measure = Field(description="Tipo de magnitud")
    price_basis: PriceBasis = Field(description="nominal | real | not_applicable")
    base_year: int | None = Field(
        default=None, description="Año base (obligatorio en niveles e índices reales)"
    )
    currency: str | None = Field(default=None, description="Moneda, si aplica")
    downloaded_at: date = Field(description="Fecha de descarga de la fuente")
    notes: str = Field(default="", description="Notas")

    @model_validator(mode="after")
    def _check_rules(self) -> Observation:
        # Una tasa de crecimiento real no depende de un año base único (cada país usa el
        # suyo); un nivel real sí, y sin él la cifra no se puede interpretar.
        if (
            self.price_basis == PriceBasis.real
            and self.measure != Measure.growth_rate
            and self.base_year is None
        ):
            raise ValueError("base_year es obligatorio si price_basis es real")
        freq, year = parse_period(self.period)
        if freq != self.frequency:
            raise ValueError(f"frequency {self.frequency} no coincide con el periodo {self.period}")
        if year != self.year:
            raise ValueError(f"year {self.year} no coincide con el periodo {self.period}")
        return self
