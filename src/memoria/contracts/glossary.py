"""Glosario inglés → español (``config/glossary.yaml``)."""

from __future__ import annotations

from pydantic import Field, model_validator

from memoria.contracts.base import Contract


class GlossaryTerm(Contract):
    """Un término en inglés y cómo se dice en español."""

    en: str = Field(min_length=1, description="Término en inglés")
    es: str = Field(min_length=1, description="Traducción en español")


class Glossary(Contract):
    """Contenido de ``config/glossary.yaml``."""

    terms: list[GlossaryTerm] = Field(default_factory=list, description="Términos")

    @model_validator(mode="after")
    def _check_unique(self) -> Glossary:
        seen: set[str] = set()
        for term in self.terms:
            key = term.en.lower()
            if key in seen:
                raise ValueError(f"término repetido «{term.en}»")
            seen.add(key)
        return self
