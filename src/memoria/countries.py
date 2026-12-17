"""Países del catálogo generados desde una fuente de referencia, sin listas fijas.

``config/territories.yaml`` nombra en ``countries_source`` una fuente de ``kind: reference``.
Sus archivos de ``data/raw/<id>/`` se reconocen por su estructura, no por su nombre:

- CLDR, nombres de territorios en español (``main.es.localeDisplayNames.territories``):
  el nombre común de cada país («Somalia», «Kazajistán», «Vietnam»).
- CLDR, tabla de códigos (``supplemental.codeMappings``): ISO 3166 alfa-2 → alfa-3.
- Banco Mundial, lista de países en español (``[meta, filas]``): los nombres oficiales
  («República Federal de Somalia») y las economías que CLDR no codifica (Kosovo, ``XKX``).

Cada país que no está en ``territories.yaml`` entra con su nombre común y, como sinónimos,
las variantes de CLDR y el nombre oficial del Banco Mundial. Lo escrito a mano manda:
``territories.yaml`` añade sinónimos, rupturas y agregados, y un sinónimo automático que
coincide con otro territorio se descarta (p. ej. «Congo» queda para la República del Congo).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from memoria.contracts import TerritoryDef, TerritoryType
from memoria.contracts.catalog import normalize_text

# Códigos alfa-3 reservados para usos propios (QUU = Unión Europea, XKK…): no son países.
USER_ASSIGNED_ALPHA3 = re.compile(r"^(Q[M-Z]|X|AA|ZZ)")
MIN_SYNONYM_CHARS = 3  # «RU» (Reino Unido) o «EE» se confundirían con palabras


@dataclass
class ReferenceCountry:
    """País leído de la fuente de referencia."""

    code: str
    name: str
    synonyms: list[str] = field(default_factory=list)


def _variants(name: str) -> list[str]:
    """«Myanmar (Birmania)» → Myanmar, Birmania; «Congo, República del» → República del Congo."""
    out = [name]
    paren = re.fullmatch(r"(.+?)\s*\((.+)\)", name)
    if paren:
        out += [paren.group(1), paren.group(2)]
    comma = re.fullmatch(r"([^,]+),\s*(.+)", name)
    if comma:
        out += [f"{comma.group(2)} {comma.group(1)}", comma.group(1)]
    return [v.strip() for v in out if len(v.strip()) >= MIN_SYNONYM_CHARS]


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def read_reference_countries(raw_dir: Path) -> list[ReferenceCountry]:
    """Países de los archivos de ``raw_dir``; lista vacía si la carpeta no existe."""
    names: dict[str, str] = {}
    alt: dict[str, list[str]] = {}
    alpha3: dict[str, str] = {}
    worldbank: list[dict] = []
    for path in sorted(raw_dir.glob("*.json")) if raw_dir.is_dir() else []:
        data = _read_json(path)
        if isinstance(data, dict) and "main" in data:
            for locale in data["main"].values():
                for key, value in locale["localeDisplayNames"]["territories"].items():
                    base, _, variant = key.partition("-alt-")
                    if variant:
                        alt.setdefault(base, []).append(value)
                    else:
                        names[base] = value
        elif isinstance(data, dict) and "supplemental" in data:
            for iso2, codes in data["supplemental"].get("codeMappings", {}).items():
                if len(iso2) == 2 and codes.get("_alpha3"):
                    alpha3[iso2] = codes["_alpha3"]
        elif isinstance(data, list) and len(data) == 2 and isinstance(data[1], list):
            worldbank += [r for r in data[1] if (r.get("region") or {}).get("id") != "NA"]

    countries: dict[str, ReferenceCountry] = {}
    for iso2, name in names.items():
        code = alpha3.get(iso2)
        if code and not USER_ASSIGNED_ALPHA3.match(code):
            synonyms = _variants(name)[1:] + [v for a in alt.get(iso2, []) for v in _variants(a)]
            countries[code] = ReferenceCountry(code, name, synonyms)
    for row in worldbank:
        code, official = row["id"], row["name"].strip()
        if code in countries:
            countries[code].synonyms += _variants(official)
        else:
            variants = _variants(official)
            countries[code] = ReferenceCountry(code, variants[0], variants[1:])
    return sorted(countries.values(), key=lambda c: c.code)


def merge_countries(
    territories: list[TerritoryDef], reference: list[ReferenceCountry]
) -> list[TerritoryDef]:
    """Los territorios escritos a mano más los países de referencia que faltan.

    Prioridad de los términos: ``territories.yaml`` > nombres comunes > sinónimos. Un
    sinónimo automático que ya pertenece a otro territorio, o que comparten dos países de
    referencia, se descarta: es ambiguo.
    """
    owner: dict[str, str] = {}
    for ter in territories:
        for term in (ter.code, ter.name_es, *ter.synonyms_es):
            owner.setdefault(normalize_text(term), ter.code)
    for country in reference:
        owner.setdefault(normalize_text(country.name), country.code)
    claims: dict[str, set[str]] = {}
    for country in reference:
        for term in country.synonyms:
            claims.setdefault(normalize_text(term), set()).add(country.code)

    def free(term: str, code: str) -> bool:
        key = normalize_text(term)
        return owner.get(key, code) == code and claims.get(key, {code}) == {code}

    by_code = {t.code: t for t in territories}
    added: list[TerritoryDef] = []
    for country in reference:
        own = {normalize_text(t) for t in (country.code, country.name)}
        extra: list[str] = []
        for term in country.synonyms:
            key = normalize_text(term)
            if key not in own and free(term, country.code):
                own.add(key)
                extra.append(term)
        manual = by_code.get(country.code)
        if manual is not None:
            known = {normalize_text(t) for t in (manual.code, manual.name_es, *manual.synonyms_es)}
            new = [t for t in [country.name, *extra] if normalize_text(t) not in known]
            new = [t for t in new if owner.get(normalize_text(t), manual.code) == manual.code]
            if new:
                by_code[country.code] = manual.model_copy(
                    update={"synonyms_es": [*manual.synonyms_es, *new]}
                )
        else:
            # Si otro territorio ya usa el nombre común, se muestra con el primer sinónimo libre.
            terms = [t for t in [country.name, *extra] if free(t, country.code)]
            if owner.get(normalize_text(country.name)) == country.code:
                terms = [country.name, *extra]
            if not terms:
                continue
            added.append(
                TerritoryDef(
                    code=country.code,
                    name_es=terms[0],
                    type=TerritoryType.country,
                    synonyms_es=terms[1:],
                    notes="Generado desde la fuente de referencia de países",
                )
            )
    return [by_code[t.code] for t in territories] + added
